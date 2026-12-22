# -*- mode: python; coding: utf-8 -*-
"""从新版「加工计算单.xlsx」生成后端全部元数据（一次性迁移脚本）。

运行：python scripts/migrate_20261222.py
只读源 Excel，不修改它；输出写到 backend/data/。
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string, get_column_letter

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
DATA = BACKEND / "data"
sys.path.insert(0, str(BACKEND))
from app.engine.parser import parse, extract_refs  # noqa: E402

CALC_XLSX = Path(r"D:\文档\Desktop\加工计算单.xlsx")
TPL_XLSX = Path(r"D:\文档\Desktop\加工单导出模板 .xlsx")

# ---------------------------------------------------------------- 输入字段规格
# (分组, 字段业务名, 字典类型, 多行)
INPUT_SPECS: dict[str, tuple[str, str, str | None, bool]] = {}

def _add(cells: list[str], group: str, names: list[str], dict_type=None, multiline=False):
    assert len(cells) == len(names), (cells, names)
    for c, name in zip(cells, names):
        INPUT_SPECS[c] = (group, name, dict_type, multiline)

# 基本信息
_add(["AK3", "AK4", "AK5", "AK6", "AK7", "AK8", "AK9", "AK10", "AK11", "AK12"], "基本信息",
     ["合同编号", "交货日期", "客户代码", "项目名称", "执行标准", "产品图号", "变压器型号",
      "生产编号", "订货重量", "订货长度"])
INPUT_SPECS["AK5"] = ("基本信息", "客户代码", "customer", False)
INPUT_SPECS["AK6"] = ("基本信息", "项目名称", "project", False)
INPUT_SPECS["AK7"] = ("基本信息", "执行标准", "standard", False)
INPUT_SPECS["AK9"] = ("基本信息", "变压器型号", "transformer_model", False)
_add(["AK14", "AL14", "AM14", "AN14", "AO14"], "基本信息",
     ["型号", "纸绝缘", "导体a", "导体b", "根数"])
INPUT_SPECS["AK14"] = ("基本信息", "型号", "product_model", False)
_add(["AK17", "AL17", "AM17", "AN17", "AO17", "AP17"], "基本信息",
     ["分盘1-长度", "分盘1-盘数", "分盘1-台数", "分盘2-长度", "分盘2-盘数", "分盘2-台数"])

# 挤压工序
_add(["AK22", "AL22", "AM22", "AN22", "AO22", "AP22"], "挤压工序",
     ["内控-导体a偏差-", "内控-导体a偏差+", "内控-导体b偏差-", "内控-导体b偏差+",
      "内控-导体r角偏差-", "内控-导体r角偏差+"])
_add(["AK24", "AL24", "AM24", "AN24", "AO24", "AP24"], "挤压工序",
     ["客户-导体a偏差-", "客户-导体a偏差+", "客户-导体b偏差-", "客户-导体b偏差+",
      "客户-导体r角偏差-", "客户-导体r角偏差+"])
_add(["AK26", "AN26", "AK27", "AN27", "AK28", "AN28"], "挤压工序",
     ["挤压首轮长度", "挤压首轮盘数", "挤压次轮长度", "挤压次轮盘数",
      "挤压末轮长度", "挤压末轮盘数"])
_add(["AK30", "AL30", "AM30", "AN30", "AO30", "AP30"], "挤压工序",
     ["屈服强度符号", "屈服强度", "电阻率符号", "电阻率", "伸长率符号", "伸长率"])
_add(["AK31"], "挤压工序", ["挤压盘具"], "reel_extrude")
_add(["AI36"], "挤压工序", ["特殊性说明"], None, True)

# 漆包工序
_add(["AT4", "AU4", "AV4", "AW4", "AX4", "AY4"], "漆包工序",
     ["缩醛漆膜最小", "缩醛漆膜最大", "缩醛模具道数", "自粘漆膜最小", "自粘漆膜最大", "自粘模具道数"])
_add(["AT6", "AU6", "AV6", "AW6"], "漆包工序", ["外形A最小", "外形A最大", "外形B最小", "外形B最大"])
_add(["AT8", "AU8", "AV8", "AW8", "AX8", "AY8"], "漆包工序",
     ["屈服强度符号", "屈服强度", "电阻率符号", "电阻率", "伸长率符号", "伸长率"])
_add(["AT10", "AV10", "AX10"], "漆包工序", ["合盘次数", "首轮每盘+", "次轮每盘+"])
_add(["AU12", "AU13", "AV12", "AV13", "AX12", "AX13"], "漆包工序",
     ["首轮长度", "首轮盘数", "次轮长度", "次轮盘数", "末轮长度", "末轮盘数"])
_add(["AT17"], "漆包工序", ["漆包盘具"], "reel_enamel")
_add(["AR24"], "漆包工序", ["特殊性说明"], None, True)

# 换位导线：四层纸包
for row, layer in ((4, "最内层"), (5, "中间层"), (6, "中间层2"), (7, "最外层")):
    _add([f"{c}{row}" for c in ("BD", "BE", "BF", "BG", "BH", "BI")], "换位导线",
         [f"{layer}-{n}" for n in ("纸种类", "纸厚度", "用纸宽度", "层数", "绕包方式", "绕包宽度")])
    INPUT_SPECS[f"BD{row}"] = ("换位导线", f"{layer}-纸种类", "paper_type", False)
    INPUT_SPECS[f"BH{row}"] = ("换位导线", f"{layer}-绕包方式", "wrap_req", False)
_add(["BD8", "BE8", "BF8", "BG8"], "换位导线",
     ["中间衬纸-纸种类", "中间衬纸-纸厚度", "中间衬纸-用纸宽度", "中间衬纸-层数"])
INPUT_SPECS["BD8"] = ("换位导线", "中间衬纸-纸种类", "paper_type", False)
_add(["BD9"], "换位导线", ["绕包方向"], "wrap_direction")
_add(["BD11", "BE11", "BF11"], "换位导线", ["成品高度H", "成品宽度W", "换位节距"])
_add(["BD12", "BD13", "BE12", "BE13", "BF13", "BG13", "BI13"], "换位导线",
     ["高度偏差-", "高度偏差+", "宽度偏差-", "宽度偏差+", "纸绝缘厚度", "纸绝缘偏差-", "纸绝缘偏差+"])
_add(["BD15", "BE15", "BF15", "BG15", "BH15"], "换位导线",
     ["屈服强度", "电阻率", "伸长率", "内径", "外径"])
_add(["BD17", "BE17", "BE18", "BF17", "BG17", "BG18", "BH17", "BI17", "BI18"], "换位导线",
     ["分盘1长度", "分盘1盘数", "分盘1台数", "分盘2长度", "分盘2盘数", "分盘2台数",
      "分盘3长度", "分盘3盘数", "分盘3台数"])
_add(["BD19"], "换位导线", ["换位导线盘具"])
_add(["BB24"], "换位导线", ["特殊性说明"], None, True)

# 系数（13 个，版本化管理，不进入录入字段）
COEFF_SPECS = {
    "BE36": "电话纸密度", "BE37": "电缆纸密度", "BE38": "高密度纸密度",
    "BE39": "耐热纸密度", "BE40": "代尼松密度", "BE41": "网格带密度",
    "AT39": "铜密度(g/cm3)", "AU39": "铜密度-计算用", "AT40": "铝密度(g/cm3)",
    "AR46": "干漆密度", "AT46": "湿漆固含", "AU46": "自粘密度", "AV46": "湿自粘固含",
}
PAPER_NAMES = {f"BD{r}": f"BE{r}" for r in range(36, 42)}

# 辅助计算格的语义名（列 > AG）
HELPER_LABELS = {
    "AU21": "漆包线总长度", "AI46": "r角截面积", "AK46": "导体截面积",
    "AL46": "导体周长", "AM46": "r角系数", "AO46": "漆膜截面积", "AP46": "自粘截面积",
    "BH38": "线芯高度H", "BI38": "线芯宽度W", "BJ38": "线芯周长L",
}

def _section_of(cell: str) -> str:
    m = re.fullmatch(r"([A-Z]+)(\d+)", cell)
    col = column_index_from_string(m.group(1))
    if col <= 9:      # B:I
        return "工序1-挤压"
    if col <= 22:     # J:V
        return "工序2-漆包"
    if col <= 33:     # W:AG
        return "工序3-换位导线"
    return "辅助计算"

def _output_label(cell: str, tpl) -> str:
    if cell in HELPER_LABELS:
        return HELPER_LABELS[cell]
    m = re.fullmatch(r"([A-Z]+)(\d+)", cell)
    col, row = column_index_from_string(m.group(1)), int(m.group(2))
    # 辅助区：取同列上方或同行左侧最近的固定文字表头
    if col > 33:
        for r in range(row - 1, 0, -1):
            v = tpl.cell(r, col).value
            if isinstance(v, str) and v.strip() and not v.startswith("="):
                return f"{v.strip()}({cell})"
        return cell
    # 输出区：同行左侧最近固定文字
    for c in range(col - 1, 1, -1):
        v = tpl.cell(row, c).value
        if isinstance(v, str) and v.strip() and not v.startswith("="):
            return v.strip().replace("\n", "")
    # 其次同列上方最近固定文字
    for r in range(row - 1, 0, -1):
        v = tpl.cell(r, col).value
        if isinstance(v, str) and v.strip() and not v.startswith("="):
            return v.strip().replace("\n", "")
    return cell

def _is_output_area(cell: str) -> bool:
    m = re.fullmatch(r"([A-Z]+)(\d+)", cell)
    return column_index_from_string(m.group(1)) <= 33

def main():
    wf = load_workbook(CALC_XLSX, data_only=False)
    wv = load_workbook(CALC_XLSX, data_only=True)
    sf, sv = wf["加工单"], wv["加工单"]
    tpl = load_workbook(TPL_XLSX, data_only=False)["加工单"]

    # 1) 225 条规则
    rules_raw = []
    expected = {}
    for row in sf.iter_rows():
        for c in row:
            if isinstance(c.value, str) and c.value.startswith("="):
                expr = c.value
                ast = parse(expr)
                rules_raw.append({
                    "cell": c.coordinate,
                    "expr": expr,
                    "deps": extract_refs(ast),
                    "label": _output_label(c.coordinate, tpl),
                })
                expected[c.coordinate] = sv[c.coordinate].value
    rules_raw.sort(key=lambda r: (int(re.search(r"\d+", r["cell"]).group()),
                                  column_index_from_string(re.match(r"[A-Z]+", r["cell"]).group())))
    rule_cells = {r["cell"] for r in rules_raw}
    assert len(rules_raw) == 225, len(rules_raw)

    # 2) output_meta
    output_meta = []
    for r in rules_raw:
        cell = r["cell"]
        c = sf[cell]
        output_meta.append({
            "cell": cell,
            "key": f"{_section_of(cell)}.{r['label']}",
            "label": r["label"],
            "section": _section_of(cell),
            "unit": "" if c.number_format == "General" else c.number_format,
            "in_output": _is_output_area(cell),
        })

    # 3) 系数
    coefficients = {cell: float(sf[cell].value) for cell in COEFF_SPECS}
    density_table = {str(sf[doc].value).strip(): float(sf[dens].value)
                     for doc, dens in PAPER_NAMES.items()}
    coeffs = {
        "coefficients": coefficients,
        "coeff_labels": COEFF_SPECS,
        "density_table": density_table,
    }

    # 4) 录入字段（subgroup 仅用于前端展示归类，不改变 key / group / cell）
    # subgroup 仅用于前端展示归类，不改变 key / group / cell
    _sub_orders = {
        "基本信息": ["订单信息", "订货数量", "导体规格", "分盘1", "分盘2"],
        "挤压工序": ["内控公差", "客户公差", "首轮", "次轮", "末轮", "性能指标", "盘具", "特殊性说明"],
        "漆包工序": ["缩醛漆膜", "自粘漆膜", "外形尺寸", "性能指标", "合盘参数", "首轮", "次轮", "末轮", "盘具", "特殊性说明"],
        "换位导线": ["最内层", "中间层", "中间层2", "最外层", "中间衬纸", "绕包方向", "成品尺寸",
                     "尺寸偏差", "纸绝缘", "性能指标", "分盘1", "分盘2", "分盘3", "盘具", "特殊性说明"],
    }
    _perf = {"屈服强度符号", "屈服强度", "电阻率符号", "电阻率", "伸长率符号", "伸长率"}

    def _subgroup(group: str, label: str) -> str:
        if group == "基本信息":
            if label.startswith("分盘1-"):
                return "分盘1"
            if label.startswith("分盘2-"):
                return "分盘2"
            if label in {"型号", "纸绝缘", "导体a", "导体b", "根数"}:
                return "导体规格"
            if label in {"订货重量", "订货长度"}:
                return "订货数量"
            return "订单信息"
        if group == "挤压工序":
            if label.startswith("内控-"):
                return "内控公差"
            if label.startswith("客户-"):
                return "客户公差"
            if "首轮" in label:
                return "首轮"
            if "次轮" in label:
                return "次轮"
            if "末轮" in label:
                return "末轮"
            if label in _perf:
                return "性能指标"
            if label == "挤压盘具":
                return "盘具"
            if label == "特殊性说明":
                return "特殊性说明"
        if group == "漆包工序":
            if label.startswith("缩醛"):
                return "缩醛漆膜"
            if label.startswith("自粘"):
                return "自粘漆膜"
            if label.startswith("外形"):
                return "外形尺寸"
            if label in _perf:
                return "性能指标"
            if label in {"合盘次数", "首轮每盘+", "次轮每盘+"}:
                return "合盘参数"
            if "首轮" in label:
                return "首轮"
            if "次轮" in label:
                return "次轮"
            if "末轮" in label:
                return "末轮"
            if label == "漆包盘具":
                return "盘具"
            if label == "特殊性说明":
                return "特殊性说明"
        if group == "换位导线":
            for layer in ("最内层", "中间层2", "中间层", "最外层", "中间衬纸"):
                if label.startswith(layer + "-"):
                    return layer
            if label == "绕包方向":
                return "绕包方向"
            if label in {"成品高度H", "成品宽度W", "换位节距"}:
                return "成品尺寸"
            if label in {"高度偏差-", "高度偏差+", "宽度偏差-", "宽度偏差+"}:
                return "尺寸偏差"
            if label.startswith("纸绝缘"):
                return "纸绝缘"
            if label in {"屈服强度", "电阻率", "伸长率"}:
                return "性能指标"
            if label.startswith("分盘1"):
                return "分盘1"
            if label.startswith("分盘2"):
                return "分盘2"
            if label.startswith("分盘3"):
                return "分盘3"
            if label in {"内径", "外径", "换位导线盘具"}:
                return "盘具"
            if label == "特殊性说明":
                return "特殊性说明"
        raise ValueError(f"未归类录入字段: {group}.{label}")

    field_meta = []
    for cell, (group, label, dict_type, multiline) in INPUT_SPECS.items():
        c = sf[cell]
        field_meta.append({
            "key": f"{group}.{label}",
            "cell": cell,
            "label": label,
            "group": group,
            "subgroup": _subgroup(group, label),
            "dictType": dict_type,
            "value": c.value,
            "numberFormat": c.number_format,
            "multiline": multiline,
        })

    # 字段值类型：number / text
    # 1) 编号类一律放宽为 text（可能带后缀，如 202609108-2）
    # 2) 业务上确定为数值、但源表恰好为空的字段显式指定
    # 3) 源表该格有值 → 按实际值类型；4) 空值 → 参照其它分组同名标签；5) 兜底 text
    FREE_TEXT_LABELS = {"合同编号", "生产编号", "产品图号", "变压器型号", "型号"}
    NUMBER_OVERRIDE = {
        "挤压次轮长度", "挤压次轮盘数", "挤压末轮长度", "挤压末轮盘数",
        "电阻率", "分盘2长度", "分盘2盘数", "分盘2台数",
        "分盘3长度", "分盘3盘数", "分盘3台数",
    }
    _label_types: dict[str, set[str]] = {}
    for f in field_meta:
        v = f["value"]
        if isinstance(v, bool):
            t = "text"
        elif isinstance(v, (int, float)):
            t = "number"
        elif isinstance(v, str):
            t = "text"
        else:
            continue
        if f["label"] in FREE_TEXT_LABELS:
            t = "text"
        f["valueType"] = t
        _label_types.setdefault(f["label"], set()).add(t)
    for f in field_meta:
        if "valueType" in f:
            continue
        if f["label"] in NUMBER_OVERRIDE:
            f["valueType"] = "number"
            continue
        cands = _label_types.get(f["label"], set())
        f["valueType"] = "number" if cands == {"number"} else "text"

    grouped = []
    for group, sub_order in _sub_orders.items():
        grp = [f for f in field_meta if f["group"] == group]
        grp.sort(key=lambda f: sub_order.index(f["subgroup"]))
        grouped.extend(grp)
    field_meta = grouped
    keys = [f["key"] for f in field_meta]
    assert len(keys) == len(set(keys)), "输入 key 重复"
    assert not (set(f["cell"] for f in field_meta) & rule_cells), "输入与规则格冲突"
    assert not (set(f["cell"] for f in field_meta) & set(COEFF_SPECS)), "输入与系数格冲突"

    # 5) 固定文本（含纸种密度表名称、输出区表头符号、特殊性长文本等）
    field_cells = {f["cell"] for f in field_meta}
    static_values = {}
    for row in sf.iter_rows():
        for c in row:
            v = c.value
            if not isinstance(v, str) or v.startswith("="):
                continue
            if c.coordinate in field_cells:
                continue
            if c.coordinate in COEFF_SPECS or c.coordinate in rule_cells:
                continue
            static_values[c.coordinate] = v

    # 6) 回归输入 = 全表所有非公式格的值（含固定文字，保证与 Excel 逐格一致）
    reg_inputs = {c.coordinate: c.value for row in sf.iter_rows() for c in row
                  if c.coordinate not in rule_cells and c.value is not None}

    # 7) 可导入格清单
    input_cells = {"editable": sorted(f["cell"] for f in field_meta),
                   "source": str(CALC_XLSX)}

    out = {
        "seed_rules.json": rules_raw,
        "output_meta.json": output_meta,
        "seed_coeffs.json": coeffs,
        "field_meta.json": field_meta,
        "static_values.json": static_values,
        "input_cells.json": input_cells,
        "regression.json": {
            "source": str(CALC_XLSX),
            "inputs": reg_inputs,
            "expected": expected,
            "excluded": [],
        },
    }
    for name, data in out.items():
        (DATA / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"写入 {name}: {len(data) if isinstance(data,(list,dict)) else '-'}")

    # 检查所有公式依赖是否有着落
    missing = set()
    for r in rules_raw:
        for d in r["deps"]:
            if d not in rule_cells and d not in reg_inputs:
                missing.add(d)
    print("未覆盖的公式依赖（按 Excel 空格=0 处理）:", sorted(missing))
    print("系数:", coefficients)
    print("密度表:", density_table)

if __name__ == "__main__":
    main()
