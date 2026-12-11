"""对象维度规则视图：把 Excel 单元格/公式翻译成「输出对象属性 ← 输入对象属性 + 计算逻辑」。

设计要点（对应技术方案与用户 2026-12-11 的要求）：
- 输入、输出在系统里都是对象（{分组: {属性: 值}}），单元格地址只是存储层细节。
- 规则台按对象维度展示：每条规则说明「哪个输出属性，由哪些输入/输出属性，怎么算出来」。
- 语义化表达式仅用于展示；真正的计算仍走引擎（按单元格地址求值），二者共用同一份规则。
"""
from __future__ import annotations
import json
import re
from functools import lru_cache
from ..config import DATA_DIR
from typing import Optional


@lru_cache(maxsize=1)
def _meta():
    om = json.load(open(DATA_DIR / "output_meta.json", encoding="utf-8"))
    fm = json.load(open(DATA_DIR / "field_meta.json", encoding="utf-8"))
    co = json.load(open(DATA_DIR / "seed_coeffs.json", encoding="utf-8"))
    sv = json.load(open(DATA_DIR / "static_values.json", encoding="utf-8"))
    out = {x["cell"]: x for x in om}
    inp = {x["cell"]: x for x in fm}
    coeff = co.get("coefficients", {})
    labels = co.get("coeff_labels", {})
    return out, inp, coeff, labels, sv


def cell_semantics(cell: str) -> dict:
    """返回某单元格的对象语义：类型、对象属性路径、中文名。"""
    out, inp, coeff, labels, sv = _meta()
    if cell in inp:
        f = inp[cell]
        return {"kind": "input", "key": f["key"], "label": f["label"], "group": f["group"]}
    if cell in out:
        o = out[cell]
        return {"kind": "output", "key": o["key"], "label": o["label"], "section": o["section"], "unit": o.get("unit", "")}
    if cell in coeff:
        return {"kind": "coefficient", "key": cell, "label": labels.get(cell, cell), "value": coeff[cell]}
    if cell in sv:
        return {"kind": "constant", "key": cell, "label": "固定值", "value": sv[cell]}
    return {"kind": "unknown", "key": cell, "label": cell}


_CELL_RE = re.compile(r"\$?([A-Z]{1,3})\$?(\d+)")


def semantic_expr(expr: str, current_cell: Optional[str] = None) -> str:
    """把公式里的单元格地址替换为语义名，供展示。

    - 输入/输出格 → 「属性名」
    - 系数 → 「系数名」
    - 常量 → 固定文本值
    - 当前输出格自身 → 保留（一般不会出现）
    """
    out, inp, coeff, labels, sv = _meta()

    def repl(m):
        cell = f"{m.group(1)}{m.group(2)}"
        if cell in inp:
            return inp[cell]["label"]
        if cell in out:
            return out[cell]["label"]
        if cell in coeff:
            return labels.get(cell, cell)
        if cell in sv:
            return str(sv[cell])
        return cell

    s = _CELL_RE.sub(repl, expr or "")
    return s.lstrip("=")


def classify(rule: dict) -> str:
    """计算逻辑分类：直接引用 / 条件判断 / 公式计算。"""
    expr = rule.get("expr", "") or ""
    if re.fullmatch(r"=[A-Z]+\d+", expr):
        return "直接引用"
    if "IF(" in expr.upper():
        return "条件判断"
    return "公式计算"


def build_object_rules(rules: Optional[list[dict]] = None) -> list[dict]:
    """构建对象维度规则列表。"""
    if rules is None:
        rules = json.load(open(DATA_DIR / "seed_rules.json", encoding="utf-8"))
    result = []
    for r in rules:
        cell = r["cell"]
        sem = cell_semantics(cell)
        deps = []
        for d in r.get("deps", []):
            info = cell_semantics(d)
            deps.append({"cell": d, **info})
        result.append({
            "cell": cell,
            "output": {"key": sem.get("key", cell), "label": sem.get("label", cell),
                       "section": sem.get("section", ""), "unit": sem.get("unit", "")},
            "kind": classify(r),
            "expr": r["expr"],
            "expr_semantic": semantic_expr(r["expr"], cell),
            "deps": deps,
        })
    return result
