"""数据源导入服务：只读 AG:BI 人工输入列，按 excel_cell 映射。"""
from __future__ import annotations
import json
from functools import lru_cache
from pathlib import Path
from openpyxl import load_workbook
from ..config import DATA_DIR
from typing import Optional


@lru_cache(maxsize=1)
def editable_cells() -> Optional[set[str]]:
    p = DATA_DIR / "input_cells.json"
    if not p.exists():
        return None
    return set(json.load(open(p, encoding="utf-8"))["editable"])


def parse_input_xlsx(xlsx_path: str | Path, sheet: str = "加工单") -> dict:
    """解析历史 xlsx 的输入区（AG:BI，列号>=33），返回 {cell: value}。
    绝不读取 A:AE 的任何公式或缓存值。
    """
    p = Path(xlsx_path)
    if not p.exists():
        raise FileNotFoundError(f"文件不存在: {p}")
    wb = load_workbook(p, data_only=True)
    if sheet not in wb.sheetnames:
        raise ValueError(f"工作表 {sheet} 不存在，可选: {wb.sheetnames}")
    ws = wb[sheet]
    inputs: dict[str, object] = {}
    allowed = editable_cells()
    for row in ws.iter_rows():
        for c in row:
            if c.column >= 33 and c.value is not None:
                # 只取真实的人工输入格，跳过固定标签/标题/单位/系数
                if allowed is not None and c.coordinate not in allowed:
                    continue
                inputs[c.coordinate] = c.value
    return inputs
