"""从修改过公式的 Excel 解析规则，与当前版本比对并升级保存。"""
from __future__ import annotations
import copy
import time
import uuid
from pathlib import Path
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from ..engine import RuleDef, EvalContext, evaluate_all, EvalError
from .calc_service import get_current_version, parse_version
from . import formula_service
from .rule_service import save_new_version

# 系数格 -> 密度表纸种（与 seed_coeffs.json 的 density_table 对应）
DENSITY_CELLS = {
    "BE36": "电话纸",
    "BE37": "电缆纸",
    "BE38": "高密度",
    "BE39": "耐热纸",
    "BE40": "代尼松",
    "BE41": "网格带",
}

# 解析结果暂存（上传解析 -> 用户确认升级），30 分钟过期
_PENDING: dict[str, dict] = {}
_TTL = 30 * 60


def _gc():
    now = time.time()
    for k in list(_PENDING):
        if now - _PENDING[k]["ts"] > _TTL:
            del _PENDING[k]
    while len(_PENDING) > 10:
        del _PENDING[next(iter(_PENDING))]


def _is_formula(v) -> bool:
    return isinstance(v, str) and v.strip().startswith("=")


def _deps_from_tokens(expr: str, cell: str) -> list[str]:
    deps: list[str] = []
    for t in formula_service.tokenize_formula(expr):
        if t.get("type") == "ref":
            ref = t.get("value")
            if ref and ref != cell and ref not in deps:
                deps.append(ref)
    return deps


def parse_rules_xlsx(db: Session, xlsx_path: str | Path, filename: str = "", sheet: str = "加工单") -> dict:
    """解析 Excel 中的公式并与当前规则版本比对，返回可预览的差异清单。"""
    p = Path(xlsx_path)
    if not p.exists():
        raise FileNotFoundError(f"文件不存在: {p}")
    wb = load_workbook(p, data_only=False)
    if sheet not in wb.sheetnames:
        raise ValueError(f"工作表 {sheet} 不存在，可选: {wb.sheetnames}")
    ws = wb[sheet]

    cur = get_current_version(db)
    _, _, _, rules_raw, coeffs_raw = parse_version(cur)
    cur_map = {r["cell"]: r for r in rules_raw}

    excel_formulas: dict[str, str] = {}
    for row in ws.iter_rows():
        for c in row:
            if _is_formula(c.value):
                excel_formulas[c.coordinate] = c.value.strip()

    changes = []
    for cell, rule in cur_map.items():
        new_expr = excel_formulas.get(cell)
        if new_expr is None or new_expr == rule["expr"].strip():
            continue
        check = formula_service.validate(db, cell, new_expr)
        changes.append({
            "cell": cell,
            "label": rule.get("label") or formula_service.semantic_label(cell),
            "old_expr": rule["expr"],
            "new_expr": new_expr,
            "old_semantic": formula_service.semantic_expr(rule["expr"]),
            "new_semantic": check.get("semantic") or new_expr,
            "ok": check["ok"],
            "errors": check["errors"],
        })

    # 当前规则格在 Excel 中已不是公式（被删/改成常量）：仅提示，不自动删规则
    removed = [
        {"cell": cell, "label": rule.get("label") or formula_service.semantic_label(cell)}
        for cell, rule in cur_map.items()
        if cell not in excel_formulas
    ]
    # Excel 中新增的规则格：不在当前版本内，仅提示，不自动纳入
    added = [
        {"cell": cell, "expr": expr}
        for cell, expr in excel_formulas.items()
        if cell not in cur_map
    ]

    # 系数变化
    coeff_changes = []
    old_coeffs = copy.deepcopy(coeffs_raw)
    for cell, old_val in (coeffs_raw.get("coefficients") or {}).items():
        v = ws[cell].value
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            continue
        if abs(float(v) - float(old_val)) <= 1e-9:
            continue
        coeff_changes.append({
            "cell": cell,
            "label": (coeffs_raw.get("coeff_labels") or {}).get(cell, cell),
            "old": old_val,
            "new": v,
        })

    # 组装待保存的新规则集（仅替换校验通过的变更规则）
    new_rules_raw = copy.deepcopy(rules_raw)
    change_map = {c["cell"]: c for c in changes if c["ok"]}
    for r in new_rules_raw:
        ch = change_map.get(r["cell"])
        if ch:
            r["expr"] = ch["new_expr"]
            r["deps"] = _deps_from_tokens(ch["new_expr"], r["cell"])

    _gc()
    token = uuid.uuid4().hex
    _PENDING[token] = {
        "ts": time.time(),
        "filename": filename or p.name,
        "base_version": cur.version_no,
        "rules_raw": new_rules_raw,
        "coeffs_raw": old_coeffs,
        "coeff_changes": coeff_changes,
        "changes": changes,
        "error_count": sum(1 for c in changes if not c["ok"]),
    }
    return {
        "token": token,
        "filename": filename or p.name,
        "base_version": cur.version_no,
        "change_count": len(changes),
        "error_count": sum(1 for c in changes if not c["ok"]),
        "changes": changes,
        "coeff_changes": coeff_changes,
        "removed": removed,
        "added": added,
    }


def apply_import(db: Session, token: str, note: str = "", sync_coeffs: bool = True) -> dict:
    """确认升级：把解析出的新规则/系数保存为新的全局版本。"""
    data = _PENDING.get(token)
    if not data:
        raise ValueError("解析结果已过期，请重新上传 Excel")
    if data["error_count"]:
        raise ValueError(f"存在 {data['error_count']} 条公式校验未通过，请先修正 Excel 后重新导入")

    rules_raw = data["rules_raw"]
    # 整体拓扑校验，防止多条规则组合产生循环依赖
    rules = [RuleDef(cell=r["cell"], expr=r["expr"], deps=r.get("deps", []), label=r.get("label", ""))
             for r in rules_raw]
    try:
        evaluate_all(EvalContext(inputs={}, coefficients={}, rules=rules))
    except EvalError as e:
        if "循环依赖" in str(e) or "尚未计算" in str(e):
            raise ValueError(f"导入后的规则存在循环依赖：{e}")

    coeffs = copy.deepcopy(data["coeffs_raw"])
    if sync_coeffs and data["coeff_changes"]:
        for ch in data["coeff_changes"]:
            coeffs.setdefault("coefficients", {})[ch["cell"]] = ch["new"]
            paper = DENSITY_CELLS.get(ch["cell"])
            if paper:
                coeffs.setdefault("density_table", {})[paper] = ch["new"]

    v = save_new_version(
        db,
        rules_raw=rules_raw,
        coeffs=coeffs,
        note=note or f"导入 Excel 公式升级（{data['filename']}，基于 v{data['base_version']}）",
    )
    del _PENDING[token]
    return {"id": v.id, "version_no": v.version_no, "change_count": len(data["changes"]),
            "coeff_change_count": len(data["coeff_changes"]) if sync_coeffs else 0}
