"""语义化公式服务：单元格公式 ↔ 语义令牌，校验与试算。

设计要点（用户 2026-12-11 要求）：
- 界面上公式由「属性标签」组成（挤压工序.内控a偏差+ 等），不再是 AI3 这种坐标。
- 属性名含 + - , 等运算符字符，且存在重名，因此必须用「语义令牌」表示，
  每个令牌绑定真实单元格地址；纯文本公式仍以单元格地址存储，内核不变。
- 编辑后先做 Excel 语法校验 + 引用合法性 + 环检测，通过才允许保存。
- 试算：给定标签赋值，临时替换目标规则后求值，并给出改前值对比。
"""
from __future__ import annotations
import json
from collections import defaultdict
from functools import lru_cache
from sqlalchemy.orm import Session

from ..config import DATA_DIR
from ..engine.lexer import tokenize, TokenType
from ..engine.parser import parse, extract_refs, ParseError, _col_letters
from ..engine.evaluator import RuleDef, EvalContext, evaluate_all, EvalError
from .calc_service import get_current_version, parse_version, static_values, field_index
from typing import Optional

_TOKEN_KIND = {
    TokenType.NUMBER: "num",
    TokenType.STRING: "str",
    TokenType.CELL: "ref",
    TokenType.RANGE: "range",
    TokenType.IDENT: "func",
    TokenType.OP: "op",
    TokenType.LPAREN: "lparen",
    TokenType.RPAREN: "rparen",
    TokenType.COMMA: "comma",
}


@lru_cache(maxsize=1)
def _meta():
    fields = json.load(open(DATA_DIR / "field_meta.json", encoding="utf-8"))
    outputs = json.load(open(DATA_DIR / "output_meta.json", encoding="utf-8"))
    coeffs = json.load(open(DATA_DIR / "seed_coeffs.json", encoding="utf-8"))
    return fields, outputs, coeffs


@lru_cache(maxsize=1)
def _cell_semantic_map():
    """单元格 → 语义信息（输入/输出/系数）。输出优先于输入（同名 label 用完整路径区分）。"""
    fields, outputs, coeffs = _meta()
    m: dict[str, dict] = {}
    for f in fields:
        m[f["cell"]] = {
            "value": f["value"],
            "semantic": f["key"],
            "label": f["label"],
            "group": f["group"],
            "kind": "input",
            "unit": "",
        }
    for o in outputs:
        m[o["cell"]] = {
            "value": None,
            "semantic": o["key"],
            "label": o["label"],
            "group": o["section"],
            "kind": "output",
            "unit": o.get("unit", ""),
        }
    for cell, label in coeffs.get("coeff_labels", {}).items():
        m[cell] = {
            "value": coeffs["coefficients"][cell],
            "semantic": f"系数.{label}",
            "label": label,
            "group": "系数",
            "kind": "coefficient",
            "unit": "",
        }
    return m


def _static_map() -> dict[str, str]:
    return static_values()


def semantic_label(cell: str) -> str:
    """单元格 → 语义路径；固定值返回其文本（截断）。"""
    m = _cell_semantic_map()
    if cell in m:
        return m[cell]["semantic"]
    sv = _static_map()
    if cell in sv:
        text = str(sv[cell]).replace("\n", " ")
        return "固定值." + (text[:18] + "…" if len(text) > 18 else text)
    return cell


def tokenize_formula(expr: str) -> list[dict]:
    """Excel 公式 → 语义令牌序列。令牌携带真实单元格与语义路径。"""
    toks = tokenize(expr)
    result: list[dict] = []
    cmap = _cell_semantic_map()
    sv = _static_map()
    for t in toks:
        if t.type == TokenType.EOF:
            continue
        kind = _TOKEN_KIND[t.type]
        item: dict = {"type": kind, "value": t.value, "display": t.value}
        if t.type == TokenType.CELL:
            item["cell"] = t.value  # 单元格地址（ref 令牌专用，前端绑定输入框用）
            info = cmap.get(t.value)
            if info:
                item["semantic"] = info["semantic"]
                item["label"] = info["label"]
                item["group"] = info["group"]
                item["refKind"] = info["kind"]
                item["unit"] = info["unit"]
                item["defaultValue"] = info["value"]
            elif t.value in sv:
                text = str(sv[t.value]).replace("\n", " ")
                item["semantic"] = "固定值." + (text[:18] + "…" if len(text) > 18 else text)
                item["label"] = "固定值"
                item["group"] = "固定值"
                item["refKind"] = "static"
                item["unit"] = ""
                item["defaultValue"] = sv[t.value]
            else:
                item["semantic"] = t.value
                item["refKind"] = "unknown"
            item["display"] = item["semantic"]
        result.append(item)
    return result


def tokens_to_expr(tokens: list[dict]) -> str:
    """令牌序列 → Excel 公式（用于校验/保存，单元格地址写回）。"""
    parts: list[str] = []
    for t in tokens:
        typ = t.get("type")
        if typ == "ref":
            parts.append(t.get("value", ""))
        elif typ == "lparen":
            parts.append("(")
        elif typ == "rparen":
            parts.append(")")
        elif typ == "comma":
            parts.append(",")
        else:
            parts.append(str(t.get("value", "")))
    return "=" + "".join(parts)


def semantic_expr(expr: str) -> str:
    """公式的语义展示串，供版本对比等纯文本场景使用。"""
    items = tokenize_formula(expr)
    return "".join(t.get("display", t.get("value", "")) for t in items)


def _split_top_level(tokens: list[dict], sep: str) -> list[list[dict]]:
    """按顶层逗号/分隔符切分令牌序列（忽略括号内）。"""
    parts: list[list[dict]] = []
    buf: list[dict] = []
    depth = 0
    for t in tokens:
        if t["type"] == "lparen":
            depth += 1
        elif t["type"] == "rparen":
            depth -= 1
        if t["type"] == "comma" and depth == 0 and sep == ",":
            parts.append(buf); buf = []; continue
        buf.append(t)
    parts.append(buf)
    return parts


def decompose_if(expr: str) -> Optional[dict]:
    """把顶层 IF(...) 链拆成条件→结果分支表；非 IF 返回 None。

    返回 { branches: [{condition: 令牌[], result: 令牌[]}], else: 令牌[] }
    IF(a,v1,IF(b,v2,v3)) → 两条分支 + else=v3。
    """
    tokens = tokenize_formula(expr)
    if not tokens or tokens[0]["type"] != "func" or tokens[0]["value"].upper() != "IF":
        return None
    # tokens = IF ( args ) —— 取括号内内容（配对最外层括号）
    if len(tokens) < 2 or tokens[1]["type"] != "lparen":
        return None
    depth = 0
    close = -1
    for i, t in enumerate(tokens):
        if t["type"] == "lparen": depth += 1
        elif t["type"] == "rparen":
            depth -= 1
            if depth == 0:
                close = i; break
    if close == -1:
        return None
    args = _split_top_level(tokens[2:close], ",")
    if len(args) not in (2, 3):
        return None
    branches: list[dict] = []
    cond, result = args[0], args[1]
    tail = args[2] if len(args) == 3 else []
    branches.append({"condition": cond, "result": result})
    # 递归拆解 else 分支（若也是 IF）
    if tail and tail[0]["type"] == "func" and tail[0]["value"].upper() == "IF":
        sub = decompose_if(tokens_to_expr(tail))
        if sub:
            branches.extend(sub["branches"])
            tail = sub["else"]
    return {"branches": branches, "else": tail}


def _tokens_body(tokens: list[dict]) -> str:
    """令牌序列 → 公式体（不含 =）。"""
    parts: list[str] = []
    for t in tokens:
        typ = t["type"]
        if typ == "ref":
            parts.append(t["value"])
        elif typ == "lparen":
            parts.append("(")
        elif typ == "rparen":
            parts.append(")")
        elif typ == "comma":
            parts.append(",")
        elif typ == "str":
            parts.append(f'"{t["value"]}"')
        else:
            parts.append(str(t["value"]))
    return "".join(parts)


def compose_if(branches: list[dict], else_tokens: list[dict]) -> str:
    """由分支表组装 IF 链公式：IF(c1,r1,IF(c2,r2,else))。"""
    def build(idx: int) -> str:
        if idx >= len(branches):
            return _tokens_body(else_tokens)
        b = branches[idx]
        cond = _tokens_body(b.get("condition", []))
        result = _tokens_body(b.get("result", []))
        return f"IF({cond},{result},{build(idx + 1)})"
    return "=" + build(0)


def build_tree() -> dict:
    """属性树（用户 2026-12-11 要求）：两棵大类——数据源（输入）/ 表格数据（输出），
    大类下挂分组，分组下挂具体属性；系数与固定值不进树。"""
    fields, outputs, _coeffs = _meta()

    def node(cell: str, semantic: str, label: str, kind: str, value, unit: str = "") -> dict:
        return {
            "id": cell, "cell": cell, "semantic": semantic, "label": label,
            "kind": kind, "value": value, "unit": unit, "leaf": True,
        }

    in_groups: dict[str, dict] = {}
    out_groups: dict[str, dict] = {}

    for f in fields:
        g = in_groups.setdefault(f["group"], {"id": "in:" + f["group"], "label": f["group"],
                                              "kind": "input", "children": []})
        g["children"].append(node(f["cell"], f["key"], f["label"], "input", f["value"]))

    for o in outputs:
        g = out_groups.setdefault("out:" + o["section"], {"id": "out:" + o["section"],
                                                          "label": o["section"], "kind": "output",
                                                          "children": []})
        g["children"].append(node(o["cell"], o["key"], o["label"], "output", None, o.get("unit", "")))

    root_in = {"id": "root-input", "label": "数据源（输入）", "kind": "input",
               "children": list(in_groups.values())}
    root_out = {"id": "root-output", "label": "表格数据（输出）", "kind": "output",
                "children": list(out_groups.values())}
    return {"groups": [root_in, root_out]}


def _known_cells() -> set[str]:
    """已命名单元格 + 固定文本 + 新版加工单使用范围内的空白格（Excel 允许引用空格）。"""
    known = set(_cell_semantic_map()) | set(static_values())
    for col in range(2, 71):      # B:BR
        for row in range(1, 50):  # 1..49
            known.add(f"{_col_letters(col)}{row}")
    return known


def validate(db: Session, target_cell: str, expr: str) -> dict:
    """校验公式：语法 + 引用合法性 + 自引用 +（替换后）循环依赖。"""
    errors: list[str] = []
    try:
        ast = parse(expr)
    except (ParseError, ValueError) as e:
        return {"ok": False, "errors": [f"语法错误：{e}"]}

    refs = extract_refs(ast)
    known = _known_cells()
    for ref in refs:
        if ref == target_cell:
            errors.append(f"公式引用了自身 {ref}，会形成循环")
        elif ref not in known:
            errors.append(f"引用了未知单元格 {ref}（不在输入/输出/系数/固定值中）")

    # 循环依赖：仅当无基础错误时，用新公式替换目标规则后跑拓扑排序
    if not errors:
        v = get_current_version(db)
        rules, _, _, raw, _ = parse_version(v)
        replaced = [RuleDef(cell=r.cell, expr=expr if r.cell == target_cell else r.expr,
                            deps=r.deps, label=r.label) for r in rules]
        try:
            ctx = EvalContext(inputs={}, coefficients={}, rules=replaced)
            evaluate_all(ctx)
        except EvalError as e:
            if "循环依赖" in str(e) or "尚未计算" in str(e):
                errors.append(f"该公式使依赖链成环（{target_cell} 被其它规则间接引用）")
            # 其它求值错误（除零/文本转数字）在空输入下可能出现，不作为校验错误

    if errors:
        return {"ok": False, "errors": errors, "refs": refs}
    return {"ok": True, "errors": [], "refs": refs,
            "tokens": tokenize_formula(expr), "semantic": semantic_expr(expr)}


def trial(db: Session, target_cell: str, expr: str, values: dict[str, object]) -> dict:
    """试算：临时替换目标规则，用给定值求值；返回改前/改后。"""
    fields, _, _ = _meta()
    fields_map, _, _ = field_index()
    # 基线输入：字段示例值 + 固定文本
    base: dict[str, object] = {}
    for f in fields:
        if f.get("value") not in (None, ""):
            base[f["cell"]] = f["value"]
    base.update(static_values())
    # 覆盖用户输入（兼容 cell / 语义key / 对象化，交给 normalize_inputs）
    from .calc_service import normalize_inputs
    base.update(normalize_inputs(values))

    v = get_current_version(db)
    rules, coefficients, density, _, _ = parse_version(v)
    before_rule = next((r for r in rules if r.cell == target_cell), None)
    if before_rule is None:
        return {"ok": False, "errors": [f"目标 {target_cell} 不是计算格"]}

    def run(expr_text: str):
        replaced = [RuleDef(cell=r.cell, expr=expr_text if r.cell == target_cell else r.expr,
                            deps=r.deps, label=r.label) for r in rules]
        ctx = EvalContext(inputs=dict(base), coefficients=coefficients,
                          rules=replaced, coeff_table=density)
        return evaluate_all(ctx).values.get(target_cell)

    try:
        before = run(before_rule.expr)
    except Exception:
        before = None
    try:
        after = run(expr)
        return {"ok": True, "before": before, "value": after}
    except Exception as e:
        return {"ok": False, "errors": [f"试算失败：{e}"], "before": before}
