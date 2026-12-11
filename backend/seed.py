"""种子生成器：从新表 analysis.json + xlsx 生成
  1) data/seed_rules.json   —— 146 条规则（AE12/AE13 的 HLOOKUP 固化为 BC43）
  2) data/seed_coeffs.json  —— 可编辑系数（5 个密度 + 命名常量）
  3) data/regression.json   —— 回归测试集（输入 + 146 格期望值）
  4) templates/加工单输出模板.xlsx —— 手工制作说明见 README
"""
from __future__ import annotations
import json, re, sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
ANALYSIS = BASE.parent.parent / "new_table_analysis" / "analysis.json"
XLSX = Path(r"D:\xwechat_files\wxid_wzt28p636i4721_f42f\msg\file\2026-12\改进（计算）.xlsx")
DATA = BASE / "data"
DATA.mkdir(exist_ok=True)

EXCLUDED = {"Y49", "AK40"}   # 按 v0.7 定稿忽略

# 命名系数：早期从公式提取常量的尝试，但规则里始终保留字面量（零转译误差），
# 这批命名系数从未被任何规则引用，已确认是死数据，2026-12-11 清理移除。
# BC43/BE43/BF43/BG43/BH43 是真实密度系数，在 coeffs 里单独从 Excel 提取，不受影响。
NAMED_COEFFS = {}

COEFF_LABELS = {
    "BC43": "高密度密度系数", "BE43": "电缆纸密度系数", "BF43": "代尼松密度系数",
    "BG43": "网格带密度系数", "BH43": "耐热纸密度系数",
}

# 纸种类→密度表（供将来 HLOOKUP 演进用，当前不启用）
DENSITY_TABLE = {
    "高密度": 0.8, "电缆纸": 0.9, "代尼松": 1.05, "网格带": 0.85, "耐热纸": 0.85,
    "高密度纸": 0.8,   # 别名兼容
}


def col_to_num(col: str) -> int:
    n = 0
    for ch in col:
        n = n * 26 + (ord(ch.upper()) - 64)
    return n


def is_input_cell(ref: str) -> bool:
    m = re.match(r"([A-Z]+)(\d+)", ref)
    return bool(m) and col_to_num(m.group(1)) >= 33   # AG=33


def build_input_cells() -> tuple[set[str], set[str]]:
    """按输入区真实布局区分：可编辑输入格 vs 公式需要的固定文本格。

    输入区结构：标签列 + 值列 + 单位列。只有"值列"是需要人工输入的。
    - 基本信息：标签 AG/AH，值 AI，单位 AL
    - 挤压工序：标签 AN/AO/AP，值 AQ/AP/AR，单位 AS
    - 漆包工序：标签 AU/AV/AW，值 AX，单位 BA
    - 换位导线：标签 BC/BD/BE，值 BF/BG/BH，单位 BI
    AG29/AN29/AU29 是"特殊性"固定备注文本，被输出公式引用，需作为常量保留，
    但不出现在录入表单中。
    """
    editable: set[str] = set()
    def add(col: str, rows):
        editable.update(f"{col}{r}" for r in rows)

    add("AI", range(3, 25))
    add("AQ", range(3, 17))
    add("AP", range(18, 22))
    add("AR", range(18, 21))
    add("AX", range(3, 24))
    add("BF", list(range(3, 33)) + list(range(34, 38)))
    add("BG", range(34, 37))
    add("BH", range(34, 37))
    static = {"AG29", "AN29", "AU29"}
    return editable, static


def normalize_formula(expr: str) -> str:
    """v0.7 定稿：AE12/AE13 的 HLOOKUP 固化为 BC43。"""
    e = expr
    e = re.sub(r"HLOOKUP\(\s*X12\s*,\s*\$BC\$42:\$BH\$43\s*,\s*2\s*,\s*FALSE\s*\)", "BC43", e, flags=re.I)
    e = re.sub(r"HLOOKUP\(\s*X13\s*,\s*\$BC\$42:\$BH\$43\s*,\s*2\s*,\s*FALSE\s*\)", "BC43", e, flags=re.I)
    return e


def main():
    from openpyxl import load_workbook
    d = json.load(open(ANALYSIS, encoding="utf-8"))
    wb = load_workbook(XLSX, data_only=True)
    ws = wb["加工单"]

    # ---- 1. 系数 ----
    coeffs: dict[str, float] = {}
    for cell in ("BC43", "BE43", "BF43", "BG43", "BH43"):
        v = ws[cell].value
        if isinstance(v, (int, float)):
            coeffs[cell] = float(v)
    coeffs.update(NAMED_COEFFS)

    # ---- 2. 规则 ----
    rules = []
    for f in d["formulas"]:
        cell = f["cell"]
        if cell in EXCLUDED:
            continue
        expr = normalize_formula(f["formula"])
        # 依赖：从公式文本提取单元格引用
        refs = []
        for m in re.finditer(r"\$?([A-Z]{1,3})\$?(\d+)", expr):
            ref = f"{m.group(1).upper()}{m.group(2)}"
            if ref not in refs:
                refs.append(ref)
        rules.append({
            "cell": cell,
            "expr": expr,
            "expr_original": f["formula"],
            "deps": refs,
            "label": "",
            "number_format": f.get("number_format", "General"),
        })
    json.dump(rules, open(DATA / "seed_rules.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # ---- 3. 输入格清单与回归基准 ----
    editable, static_cells = build_input_cells()
    json.dump(
        {
            "editable": sorted(editable),
            "static": sorted(static_cells),
            "description": "editable=录入表单字段；static=规则引用但不可编辑的固定文本",
        },
        open(DATA / "input_cells.json", "w", encoding="utf-8"),
        ensure_ascii=False,
        indent=2,
    )
    static_values = {ref: ws[ref].value for ref in sorted(static_cells) if ws[ref].value is not None}
    json.dump(static_values, open(DATA / "static_values.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    inputs: dict[str, object] = {}
    for ref in sorted(editable | set(static_values)):
        v = ws[ref].value
        if v is not None:
            inputs[ref] = v

    expected: dict[str, object] = {}
    for f in d["formulas"]:
        cell = f["cell"]
        if cell in EXCLUDED:
            continue
        v = f.get("cached_value")
        if v is not None:
            expected[cell] = v

    regression = {
        "source": str(XLSX),
        "inputs": inputs,
        "expected": expected,
        "excluded": sorted(EXCLUDED),
        "description": "v0.7 基准：146 格，HLOOKUP 已固化 BC43",
    }
    json.dump(regression, open(DATA / "regression.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # ---- 4. 系数表文件 ----
    meta = {
        "coefficients": coeffs,
        "coeff_labels": COEFF_LABELS,
        "density_table": DENSITY_TABLE,
    }
    json.dump(meta, open(DATA / "seed_coeffs.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print(f"规则数: {len(rules)}")
    print(f"系数数: {len(coeffs)}")
    print(f"可编辑输入字段数: {len(editable)}")
    print(f"固定文本常量数: {len(static_values)}")
    print(f"回归基准格数: {len(expected)}")
    print(f"排除: {sorted(EXCLUDED)}")
    # 校验 AE12/AE13 已固化
    for r in rules:
        if r["cell"] in ("AE12", "AE13"):
            print(f"  {r['cell']}: {'HLOOKUP' in r['expr'] and '仍含HLOOKUP' or '已固化BC43'}")


if __name__ == "__main__":
    main()
