"""制作输出模板：从新表复制，保留 A:AE 版式，清空输入区与公式格。"""
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell

SOURCE_XLSX = Path(r"D:\xwechat_files\wxid_wzt28p636i4721_f42f\msg\file\2026-12\改进（计算）.xlsx")
OUTPUT_TEMPLATE = Path(__file__).resolve().parent / "templates" / "加工单输出模板.xlsx"


def main():
    wb = load_workbook(SOURCE_XLSX)
    ws = wb["加工单"]

    # 1) 清空 AG:BI（列>=33）所有值 —— 输入区不留数据
    cleared = 0
    for row in ws.iter_rows():
        for c in row:
            if c.column >= 33 and not isinstance(c, MergedCell):
                c.value = None
                cleared += 1

    # 2) 清空 A:AE（列<=31）中的公式格 —— 导出时填计算值
    formula_cells = 0
    for row in ws.iter_rows():
        for c in row:
            if c.column <= 31 and not isinstance(c, MergedCell) and isinstance(c.value, str) and c.value.startswith("="):
                c.value = None
                formula_cells += 1

    wb.save(OUTPUT_TEMPLATE)
    print(f"模板已生成: {OUTPUT_TEMPLATE}")
    print(f"清空输入格: {cleared}, 清空公式格: {formula_cells}")


if __name__ == "__main__":
    main()
