"""为 A:AE 的 146 个计算结果生成业务语义元数据（不再用单元格地址展示）。

输出 data/output_meta.json，每项：
  cell   —— 输出单元格地址（仅内部使用，导出 Excel 时定位）
  key    —— 对象路径，如 "挤压工序.首轴理论重量"
  label  —— 业务含义，如 "首轴理论重量"
  section—— 所属工序分组
  unit   —— 单位（能识别时）
"""
from __future__ import annotations
import json, re
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, column_index_from_string

BASE = Path(__file__).resolve().parent
XLSX = Path(r"D:\xwechat_files\wxid_wzt28p636i4721_f42f\msg\file\2026-12\改进（计算）.xlsx")
OUT = BASE / "data" / "output_meta.json"

UNITS = {"mm", "kg", "m", "台", "盘", "道", "层", "根", "%", "Ω.mm2/m", "N/mm2", "/", "米", "次", "张"}

# 计算型单元格的业务含义（纯映射格从输入字段继承标签）
COMPUTED = {
    "Z9": "进料A边最小(含客户公差)",
    "AC9": "进料B边最小(含客户公差)",
    "Z10": "进料A边最大(含客户公差)",
    "AC10": "进料B边最大(含客户公差)",
    "D12": "出料r角",
    "AE12": "最内层绝缘耗用",
    "S13": "缩醛层耗用",
    "AE13": "中间层绝缘耗用",
    "S14": "自粘漆耗用",
    "AE14": "最外层绝缘耗用",
    "L15": "外形A边最小(含客户公差)",
    "R15": "外形B边最小(含客户公差)",
    "L16": "外形A边最大(含客户公差)",
    "R16": "外形B边最大(含客户公差)",
    "D40": "首轴理论重量",
    "L40": "首轴理论重量",
    "Y40": "分盘1理论重量",
    "D41": "分轴理论重量",
    "L41": "分轴理论重量",
    "Y41": "分盘2理论重量",
    "D42": "理论总量",
    "L42": "理论总重",
    "Y42": "铜净重",
    "AC42": "总重量",
}

STATIC_TEXT = {
    "B27": "特殊性说明",
    "J27": "特殊性说明",
    "W27": "特殊性说明",
}

# 同一标签在不同行含义不同时加上下文
ROW_CONTEXT = {
    9: lambda label: "进料a边" if label == "a边" else label,
    10: lambda label: "出料a边" if label == "a边" else label,
    11: lambda label: "出料b边" if label == "b边" else label,
    12: lambda label: "出料r角" if label == "r角" else label,
}


def section_of(cell: str) -> str:
    m = re.fullmatch(r"([A-Z]+)(\d+)", cell)
    col = column_index_from_string(m.group(1))
    if col <= 9:
        return "挤压工序"
    if col <= 21:
        return "漆包工序"
    if col >= 23:
        return "换位导线"
    return "基本信息"


def unit_of(ws, cell: str) -> str:
    m = re.fullmatch(r"([A-Z]+)(\d+)", cell)
    c = column_index_from_string(m.group(1))
    r = int(m.group(2))
    for cc in range(c + 1, min(c + 7, 32)):
        v = ws.cell(row=r, column=cc).value
        if v is None:
            continue
        s = str(v).strip()
        if s in UNITS:
            return s
        if re.fullmatch(r"[-+]?\d+(\.\d+)?", s):
            continue
        break
    return ""


def main():
    wb = load_workbook(XLSX, data_only=True)
    ws = wb["加工单"]
    rules = json.load(open(BASE / "data" / "seed_rules.json", encoding="utf-8"))
    fields = json.load(open(BASE / "data" / "field_meta.json", encoding="utf-8"))

    input_label = {f["cell"]: f["label"] for f in fields}
    cell_keys = {f["cell"]: f["key"] for f in fields}
    by_cell = {r["cell"]: r for r in rules}

    items = []
    for r in rules:
        cell = r["cell"]
        expr = r["expr"]
        section = section_of(cell)
        m = re.fullmatch(r"=([A-Z]+\d+)", expr)
        if cell in COMPUTED:
            label = COMPUTED[cell]
        elif cell in STATIC_TEXT:
            label = STATIC_TEXT[cell]
        elif m:
            ref = m.group(1)
            if ref in input_label:
                label = input_label[ref]
                row = int(re.search(r"\d+", cell).group())
                col = re.match(r"[A-Z]+", cell).group()
                if cell in {"N5", "Q5", "U5"} or cell in {"N6", "Q6", "U6"}:
                    if not label.startswith("分盘"):
                        label = ("分盘1" if row == 5 else "分盘2") + label
                if row in ROW_CONTEXT:
                    label = ROW_CONTEXT[row](label)
            elif ref in by_cell:
                label = COMPUTED.get(ref, STATIC_TEXT.get(ref, by_cell[ref]["cell"]))
            else:
                label = f"{cell}对应值"
        else:
            label = COMPUTED.get(cell, f"{cell}计算值")

        items.append({
            "cell": cell,
            "label": label,
            "section": section,
            "unit": unit_of(ws, cell),
            "input_key": cell_keys.get(m.group(1)) if m else None,
        })

    # key 唯一化：同工序同含义时加行号
    seen: dict[str, int] = {}
    for it in items:
        base = f"{it['section']}.{it['label']}"
        seen[base] = seen.get(base, 0) + 1
        it["key"] = base if seen[base] == 1 else f"{base}({seen[base]})"

    json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    from collections import Counter
    print(f"输出字段数: {len(items)}")
    print("分组:", dict(Counter(i["section"] for i in items)))
    print("前8项:", [(i["label"], i["unit"]) for i in items[:8]])


if __name__ == "__main__":
    main()
