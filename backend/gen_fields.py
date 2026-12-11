"""从新表提取输入字段元数据，生成 data/field_meta.json。
字段 = 录入表单上的一项，对应一个 AG:BI 输入单元格。
"""
from __future__ import annotations
import json
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

BASE = Path(__file__).resolve().parent
XLSX = Path(r"D:\xwechat_files\wxid_wzt28p636i4721_f42f\msg\file\2026-12\改进（计算）.xlsx")
OUT = BASE / "data" / "field_meta.json"

# 字段分组：按输入单元格所在区域划分
GROUPS = [
    ("基本信息", 33, 38, 2, 24),      # AG..AL
    ("挤压工序", 39, 44, 2, 24),      # AM..AR
    ("漆包工序", 45, 50, 2, 24),      # AU..AZ
    ("换位导线", 51, 61, 2, 38),      # BA..BI
]

# 字典类型映射（v0.7 定稿 10 类）
DICT_FIELDS = {
    "AI3": "customer",        # 客户代码
    "AI5": "project",         # 项目名称
    "AI7": "transformer_model",  # 变压器型号
    "AI8": "product_model",   # 产品型号
    "BF3": "paper_type", "BF9": "paper_type", "BF15": "paper_type", "BF21": "paper_type",
    "BF7": "wrap_req", "BF13": "wrap_req", "BF19": "wrap_req",
    "BF24": "wrap_direction",
    "AI24": "standard",
    "AP21": "reel_extrude", "BF37": "reel_enamel",
}

# A:AE 输出区里的人工直填字段（不属于 AG:BI 输入区，不参与计算，导出时直接写入对应格）
DIRECT_FIELDS = [
    ("X21", "换位导线", "纸绝缘厚度-最小", 0.075),
    ("Y21", "换位导线", "纸绝缘厚度-最大", None),
    ("X22", "换位导线", "塑料盘-内径", 590),
    ("Y22", "换位导线", "塑料盘-外径", 630),
]

# 标签映射：右侧标签单元格 → 字段
LABEL_OVERRIDE = {
    "AI3": "客户代码", "AI4": "合同编号", "AI5": "项目名称", "AI6": "交货日期",
    "AI7": "变压器型号", "AI8": "产品型号", "AI9": "产品数量", "AI10": "生产编号",
    "AI11": "订货重量", "AI12": "订货长度", "AI13": "纸绝缘", "AI14": "a边",
    "AI15": "b边", "AI16": "根数", "AI17": "分盘1长度", "AI18": "分盘1数量",
    "AI19": "分盘1台数", "AI20": "分盘2长度", "AI21": "分盘2数量", "AI22": "分盘2台数",
    "AI23": "图号", "AI24": "执行标准",
    "BF3": "最内层-纸种类", "BF4": "最内层-纸厚度", "BF5": "最内层-纸带宽",
    "BF6": "最内层-层数", "BF7": "最内层-绕包要求",
    "BF9": "中间层-纸种类", "BF10": "中间层-纸厚度", "BF11": "中间层-纸带宽",
    "BF12": "中间层-层数", "BF13": "中间层-绕包要求",
    "BF15": "最外层-纸种类", "BF16": "最外层-纸厚度", "BF17": "最外层-纸带宽",
    "BF18": "最外层-层数", "BF19": "最外层-绕包要求",
    "BF21": "衬纸-纸种类", "BF22": "衬纸-纸厚度", "BF23": "衬纸-纸带宽",
    "BF24": "绕包方向", "BF25": "换位节距", "BF26": "屈服强度",
    "BF27": "成品高度H", "BF28": "成品宽度W",
    "AQ3": "内控a偏差+", "AQ4": "内控a偏差-", "AQ5": "内控b偏差+", "AQ6": "内控b偏差-",
    "AQ7": "内控r角偏差+", "AQ8": "内控r角偏差-",
    "AQ9": "客户a偏差+", "AQ10": "客户a偏差-", "AQ11": "客户b偏差+", "AQ12": "客户b偏差-",
    "AQ13": "客户r角偏差+", "AQ14": "客户r角偏差-",
    "AX3": "漆膜最小", "AX4": "漆膜最大", "AX5": "自粘最小", "AX6": "自粘最大",
    "AX7": "模具", "AX8": "自粘", "AX9": "外形A边最小", "AX10": "外形A边最大",
    "AX11": "外形B边最小", "AX12": "外形B边最大", "AX13": "屈服强度", "AX14": "合盘次数",
    "AX15": "首轮每盘+", "AX16": "次轮末盘+", "AX17": "分盘首轮", "AX18": "分盘次轮",
    "AX19": "分盘末轮", "AX20": "首轮", "AX21": "次轮", "AX22": "末轮",
    "AP18": "挤压首轮（米）", "AP19": "挤压次轮（米）", "AP20": "挤压末轮（米）",
    "AP21": "挤压盘具", "BF33": "分盘长度", "BF34": "分盘1（米）", "BF35": "分盘2（米）",
    "BF36": "分盘3（米）", "BF37": "漆包盘具",
    "BF29": "H公差+", "BF30": "H公差-", "BF31": "W公差+", "BF32": "W公差-",
    "AQ15": "屈服强度(≥)", "AQ16": "电阻率(≤)",
    "AR18": "挤压分盘1盘数", "AR19": "挤压分盘2盘数", "AR20": "挤压分盘3盘数",
    "AX23": "漆包使用盘具", "BF37": "换位漆包盘具",
    "BG34": "分盘1盘数", "BG35": "分盘2盘数", "BG36": "分盘3盘数",
    "BH34": "分盘1台数", "BH35": "分盘2台数", "BH36": "分盘3台数",
}


def main():
    wb = load_workbook(XLSX, data_only=True)
    ws = wb["加工单"]
    reg = json.load(open(BASE / "data" / "regression.json", encoding="utf-8"))
    values = reg["inputs"]

    fields = []
    editable = set(json.load(open(BASE / "data" / "input_cells.json", encoding="utf-8"))["editable"])
    for addr in sorted(editable, key=lambda a: (int(''.join(filter(str.isdigit, a))), a)):
        val = values.get(addr)
        col = ''.join(filter(str.isalpha, addr))
        row = int(''.join(filter(str.isdigit, addr)))
        colnum = 0
        for ch in col:
            colnum = colnum * 26 + (ord(ch) - 64)
        # 归组
        group = "其他"
        for gname, c0, c1, r0, r1 in GROUPS:
            if c0 <= colnum <= c1 and r0 <= row <= r1:
                group = gname
                break
        label = LABEL_OVERRIDE.get(addr, addr)
        fields.append({
            "key": f"{group}.{label}",
            "cell": addr,
            "label": label,
            "group": group,
            "dictType": DICT_FIELDS.get(addr),
            "value": val,
            "numberFormat": ws[addr].number_format,
        })

    # A:AE 区的人工直填字段：不参与计算，录入后导出时直接写入对应格
    for addr, dgroup, dlabel, ddefault in DIRECT_FIELDS:
        fields.append({
            "key": f"{dgroup}.{dlabel}",
            "cell": addr,
            "label": dlabel,
            "group": dgroup,
            "dictType": None,
            "value": ddefault,
            "numberFormat": ws[addr].number_format,
        })

    # 同一分组内 key 必须唯一，否则对象存储会互相覆盖
    from collections import Counter
    dup = [k for k, n in Counter(f["key"] for f in fields).items() if n > 1]
    if dup:
        raise SystemExit(f"字段 key 重复，请补全 LABEL_OVERRIDE: {dup}")

    json.dump(fields, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    from collections import Counter
    print(f"字段总数: {len(fields)}")
    print("分组:", dict(Counter(f["group"] for f in fields)))
    print("字典字段:", [f["cell"] for f in fields if f["dictType"]][:20])


if __name__ == "__main__":
    main()
