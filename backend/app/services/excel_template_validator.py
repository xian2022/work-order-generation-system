"""Excel 导入版式校验：所有导入必须先符合官方模板格式。"""
from __future__ import annotations
import json
import re
import shutil
from functools import lru_cache
from pathlib import Path
from openpyxl import load_workbook
from ..config import DATA_DIR, TEMPLATE_DIR, SOURCE_XLSX

FORMULA_TEMPLATE_NAME = "加工单公式模板.xlsx"
INPUT_TEMPLATE_NAME = "加工单录入模板.xlsx"
SHEET_NAME = "加工单"


def formula_template_path() -> Path:
    """官方公式模板：与《加工计算单.xlsx》同版式，含 225 条规则和示例输入。"""
    tpl = TEMPLATE_DIR / FORMULA_TEMPLATE_NAME
    if not tpl.exists():
        if not SOURCE_XLSX.exists():
            raise FileNotFoundError("官方公式模板缺失，且未找到源计算单")
        shutil.copy2(SOURCE_XLSX, tpl)
    return tpl


@lru_cache(maxsize=1)
def _meta() -> dict:
    load = lambda name: json.load(open(DATA_DIR / name, encoding="utf-8"))
    return {
        "static": load("static_values.json"),
        "rules": {r["cell"]: r["expr"] for r in load("seed_rules.json")},
        "fields": {f["cell"]: f["label"] for f in load("field_meta.json")},
        "coeffs": load("seed_coeffs.json")["coefficients"],
    }


def _is_formula(v) -> bool:
    return isinstance(v, str) and v.strip().startswith("=")


def _norm_text(s: str) -> str:
    return re.sub(r"\s+", "", s)


def _brief(cells: list[str], limit: int = 6) -> str:
    shown = ", ".join(cells[:limit])
    return f"{shown}" + (f" 等 {len(cells)} 处" if len(cells) > limit else "")


def validate_xlsx(path: str | Path, sheet: str = SHEET_NAME) -> dict:
    """校验上传 Excel 是否符合官方模板版式。

    检查项：
    1. 工作表存在；
    2. 固定表头/文字锚点（430 格）内容一致，防止插入/删除行列导致坐标错位；
    3. 225 个规则格必须都是公式；
    4. 129 个人工输入格不能写成公式；
    5. 13 个系数格必须是数值；
    6. 额外公式格仅作警告，不阻断。
    """
    p = Path(path)
    if not p.exists():
        return {"ok": False, "errors": [f"文件不存在: {p.name}"], "warnings": []}
    try:
        wb = load_workbook(p, data_only=False)
    except Exception as e:
        return {"ok": False, "errors": [f"不是有效的 .xlsx 文件：{e}"], "warnings": []}

    if sheet not in wb.sheetnames:
        return {"ok": False,
                "errors": [f"缺少工作表「{sheet}」（当前工作表：{', '.join(wb.sheetnames)}）"],
                "warnings": []}
    ws = wb[sheet]
    meta = _meta()
    errors: list[str] = []
    warnings: list[str] = []

    # 1) 固定文本锚点
    bad_static = []
    for cell, expected in meta["static"].items():
        v = ws[cell].value
        if not isinstance(v, str) or _norm_text(v) != _norm_text(expected):
            bad_static.append(cell)
    if bad_static:
        errors.append(
            f"版式与官方模板不符：{_brief(bad_static)} 的固定表头/文字缺失或位置错乱，"
            "请勿插入/删除行、列或改动表头，请基于「公式模板」修改"
        )

    # 2) 规则格必须全为公式
    missing_rules = [cell for cell in meta["rules"] if not _is_formula(ws[cell].value)]
    if missing_rules:
        errors.append(
            f"缺少 {len(missing_rules)} 个输出公式格（{_brief(missing_rules)}），"
            "请基于「公式模板」填写公式，不要清空或粘贴为数值"
        )

    # 3) 输入格不能是公式
    bad_inputs = [cell for cell in meta["fields"] if _is_formula(ws[cell].value)]
    if bad_inputs:
        errors.append(
            f"{len(bad_inputs)} 个人工输入格被写成了公式（{_brief(bad_inputs)}），"
            "输入区只允许填写具体数值或文字"
        )

    # 4) 系数格必须是数值
    bad_coeffs = []
    for cell in meta["coeffs"]:
        v = ws[cell].value
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            bad_coeffs.append(cell)
    if bad_coeffs:
        errors.append(f"系数格必须是数值：{_brief(bad_coeffs)}")

    # 5) 额外公式格提示
    extra = [c.coordinate for row in ws.iter_rows() for c in row
             if _is_formula(c.value) and c.coordinate not in meta["rules"]]
    if extra:
        warnings.append(f"检测到 {len(extra)} 个模板外的公式格（{_brief(extra)}），导入时不会纳入规则")

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "anchors": len(meta["static"]),
        "rule_cells": len(meta["rules"]),
        "input_cells": len(meta["fields"]),
    }
