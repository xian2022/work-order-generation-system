"""Excel 导出与在线预览服务：把计算结果 + 直填字段作为值填入 A:AE 模板。

模板本身是纯版式（用户提供的「导出模板.xlsx」，仅含 A:AE），
不含任何计算公式——所有值由后端计算好后写入，Excel 只负责展示。
"""
from __future__ import annotations
import html
import re
from pathlib import Path
from datetime import datetime
from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.utils import get_column_letter, column_index_from_string
from ..config import OUTPUT_TEMPLATE, EXCEL_OUTPUT_DIR
from typing import Optional

# 新导出模板输出区 B1:AG49（列 2..33，行 1..49）；辅助计算列 AH 以后不写入导出文件
MIN_OUTPUT_COL = 2
MAX_OUTPUT_COL = 33
MAX_OUTPUT_ROW = 49


def _in_output_area(cell: str) -> bool:
    m = re.fullmatch(r"([A-Z]{1,3})(\d+)", cell)
    if not m:
        return False
    col = column_index_from_string(m.group(1))
    return MIN_OUTPUT_COL <= col <= MAX_OUTPUT_COL and int(m.group(2)) <= MAX_OUTPUT_ROW


def _normalize_inputs(inputs: Optional[dict]) -> dict[str, object]:
    """把前端对象化输入摊平成 cell→value（复用 calc_service 的映射逻辑）。"""
    if not inputs:
        return {}
    from .calc_service import normalize_inputs
    return normalize_inputs(inputs)


def _merged_top_left(ws) -> set[str]:
    return {str(rng).split(":")[0] for rng in ws.merged_cells.ranges}


def _fill_workbook(values: dict, inputs: Optional[dict]):
    """加载模板、清空残留公式、写入结果值和直填字段，返回 (wb, ws)。"""
    if not OUTPUT_TEMPLATE.exists():
        raise FileNotFoundError(f"输出模板不存在: {OUTPUT_TEMPLATE}，请先放置导出模板.xlsx")

    wb = load_workbook(OUTPUT_TEMPLATE)
    ws = wb["加工单"]

    # 1) 清掉模板里残留的公式格（如用户模板里的 Y49 =HLOOKUP(...,#REF!,...)）。
    #    输出只允许是值，绝不能带 Excel 公式或 #REF! 错误。
    top_left = _merged_top_left(ws)
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str) and c.value.startswith("="):
                c.value = None

    # 2) 写入计算结果（只写输出区 B1:AG49；辅助计算格不进导出文件）
    written = 0
    for cell, val in values.items():
        if not _in_output_area(cell):
            continue
        try:
            c = ws[cell]
        except Exception:
            continue
        if isinstance(c, MergedCell):
            continue
        c.value = val
        written += 1

    # 3) 写入输出区内的人工直填字段（若有）。
    direct_written = []
    for cell, val in _normalize_inputs(inputs).items():
        if not _in_output_area(cell):
            continue
        try:
            c = ws[cell]
        except Exception:
            continue
        if isinstance(c, MergedCell):
            continue
        c.value = val
        direct_written.append(cell)

    return wb, ws, written, direct_written


def export_excel(values: dict, inputs: Optional[dict] = None, filename: str = "") -> Path:
    """生成填充后的加工单 xlsx。A:AE 写结果值 + 直填字段；无公式。"""
    wb, ws, written, direct = _fill_workbook(values, inputs)

    if not filename:
        filename = f"加工单_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    out = EXCEL_OUTPUT_DIR / filename
    wb.save(out)
    return out


def export_excel_to(values: dict, inputs: Optional[dict] = None, target_path: str = "") -> Path:
    """直接保存到用户指定的绝对路径（桌面版「另存为」）。

    与 export_excel 的区别：不落到服务端临时目录，而是写到用户自己挑的文件夹，
    避免用户找不到下载到哪儿去了。
    """
    if not target_path:
        raise ValueError("未指定保存路径")
    target = Path(target_path).expanduser()
    if not target.is_absolute():
        raise ValueError("保存路径必须是绝对路径")
    if target.suffix.lower() != ".xlsx":
        target = target.with_suffix(".xlsx")
    parent = target.parent
    if not parent.exists():
        raise ValueError(f"目标文件夹不存在：{parent}")
    if not parent.is_dir():
        raise ValueError(f"目标路径不是文件夹：{parent}")
    if target.exists():
        try:
            with open(target, "ab"):
                pass
        except PermissionError:
            raise ValueError(f"目标文件被占用，请先关闭它再导出：{target}")
    wb, ws, written, direct = _fill_workbook(values, inputs)
    try:
        wb.save(target)
    except PermissionError:
        raise ValueError(f"没有写入权限：{target}")
    except OSError as e:
        raise ValueError(f"保存失败：{e}")
    return target


# ---------------- 在线预览 ----------------

def _fmt_value(v, number_format: str = "General") -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        # 与界面一致：保留 12 位有效数字，消除浮点尾巴
        if v == int(v) and abs(v) < 1e15:
            return str(int(v))
        return html.escape(str(float(f"{v:.12g}")))
    return html.escape(str(v))


def build_preview_html(values: dict, inputs: Optional[dict] = None) -> str:
    """把填充后的加工单转成只读 HTML 表格，用于前端在线预览（无需下载/更改）。"""
    wb, ws, written, direct = _fill_workbook(values, inputs)

    max_row = ws.max_row
    max_col = MAX_OUTPUT_COL
    top_left = _merged_top_left(ws)

    # 合并区 -> rowspan/colspan
    merges: dict[str, tuple[int, int]] = {}
    for rng in ws.merged_cells.ranges:
        parts = str(rng).split(":")
        if len(parts) != 2:
            continue
        start, end = parts[0], parts[1]
        m1 = re.fullmatch(r"([A-Z]+)(\d+)", start)
        m2 = re.fullmatch(r"([A-Z]+)(\d+)", end)
        if not m1 or not m2:
            continue
        c1, r1 = column_index_from_string(m1.group(1)), int(m1.group(2))
        c2, r2 = column_index_from_string(m2.group(1)), int(m2.group(2))
        if c1 > max_col:
            continue
        c2 = min(c2, max_col)
        merges[start] = (r2 - r1 + 1, c2 - c1 + 1)

    # 列宽
    colgroup = []
    for c in range(MIN_OUTPUT_COL, max_col + 1):
        L = get_column_letter(c)
        dim = ws.column_dimensions.get(L)
        width = dim.width if dim and dim.width else 8.4
        colgroup.append(f'<col style="width:{max(28, width * 7.2):.0f}px">')

    def cell_style(c) -> str:
        styles = []
        al = c.alignment
        if al.horizontal:
            styles.append(f"text-align:{al.horizontal}")
        if al.vertical:
            styles.append(f"vertical-align:{al.vertical}")
        if al.wrap_text:
            styles.append("white-space:pre-wrap")
        f = c.font
        if f.bold:
            styles.append("font-weight:bold")
        if f.sz:
            styles.append(f"font-size:{f.sz}pt")
        if f.name:
            styles.append(f"font-family:'{html.escape(f.name)}',serif")
        b = c.border
        sides = []
        for side in ("left", "right", "top", "bottom"):
            s = getattr(b, side).style
            if s:
                sides.append(f"border-{side}:1px solid #333")
        styles.extend(sides)
        if c.fill and c.fill.patternType == "solid":
            fg = c.fill.fgColor
            rgb = getattr(fg, "rgb", None)
            if isinstance(rgb, str) and len(rgb) == 8:
                styles.append(f"background:#{rgb[2:]}")
        return ";".join(styles)

    body = []
    for r in range(1, max_row + 1):
        rh = ws.row_dimensions[r].height
        row_style = f'height:{rh * 1.32:.0f}px' if rh else ""
        tds = []
        for c in range(MIN_OUTPUT_COL, max_col + 1):
            addr = f"{get_column_letter(c)}{r}"
            if addr in top_left and addr not in merges:
                # 合并区内非左上角从属格由 rowspan/colspan 覆盖，跳过
                pass
            skipped = False
            for start, (rs, cs) in merges.items():
                m = re.fullmatch(r"([A-Z]+)(\d+)", start)
                sr, sc = int(m.group(2)), column_index_from_string(m.group(1))
                if sr <= r < sr + rs and sc <= c < sc + cs and not (r == sr and c == sc):
                    skipped = True
                    break
            if skipped:
                continue
            cell = ws.cell(row=r, column=c)
            span = ""
            if addr in merges:
                rs, cs = merges[addr]
                if rs > 1:
                    span += f' rowspan="{rs}"'
                if cs > 1:
                    span += f' colspan="{cs}"'
            text = _fmt_value(cell.value, cell.number_format)
            if text == "":
                inner = "&nbsp;"
            else:
                inner = text.replace("\n", "<br>")
            tds.append(f'<td{span} style="{cell_style(cell)}">{inner}</td>')
        body.append(f'<tr style="{row_style}">' + "".join(tds) + "</tr>")

    table = (
        '<table class="jg-preview-table">'
        + "<colgroup>" + "".join(colgroup) + "</colgroup>"
        + "<tbody>" + "".join(body) + "</tbody></table>"
    )

    css = """
    .jg-preview-wrap{overflow:auto;background:#fff;padding:8px;}
    table.jg-preview-table{border-collapse:collapse;table-layout:fixed;background:#fff;margin:0 auto;}
    table.jg-preview-table td{padding:1px 3px;overflow:hidden;font-family:'宋体',serif;font-size:9pt;line-height:1.25;}
    """
    return f'<div class="jg-preview-wrap"><style>{css}</style>{table}</div>'
