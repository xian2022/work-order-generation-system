"""数据字典服务：从新表数据验证导入 + CRUD + 模糊查询。"""
from __future__ import annotations
import json, re
from pathlib import Path
from sqlalchemy.orm import Session
from ..models import DictItem
from ..config import DATA_DIR, SOURCE_XLSX
from typing import Optional

# 字典类型 → 数据验证所在单元格（新表）
DV_TARGETS = {
    "customer": ["AK5"],
    "project": ["AK6"],
    "product_model": ["AK14"],
    "transformer_model": ["AK9"],
    "paper_type": ["BD4", "BD5", "BD6", "BD7", "BD8"],
    "wrap_req": ["BH4", "BH5", "BH6", "BH7"],
    "wrap_direction": ["BD9"],
    "standard": ["AK7"],
    "reel_extrude": ["AK31"],
    "reel_enamel": ["AT17"],
}

DICT_LABELS = {
    "customer": "客户代码", "project": "项目名称", "product_model": "产品型号",
    "transformer_model": "变压器型号", "paper_type": "纸种类", "wrap_req": "绕包要求",
    "wrap_direction": "绕包方向", "standard": "执行标准", "reel_extrude": "挤压盘具",
    "reel_enamel": "漆包盘具",
}

# 纸种类默认密度键（为将来联动预留，当前不启用）
PAPER_DENSITY_KEY = {
    "高密度": "density_high", "高密度纸": "density_high", "电缆纸": "density_cable",
    "代尼松": "density_dainisong", "网格带": "density_mesh", "耐热纸": "density_heat",
}


def _extract_dv_options(xlsx: Path) -> dict[str, list[str]]:
    """从 xlsx 数据验证公式里提取候选值列表。"""
    from openpyxl import load_workbook
    wb = load_workbook(xlsx)
    ws = wb["加工单"]
    options: dict[str, list[str]] = {}
    # 收集所有 list 型数据验证：{归一化sqref: [values]}
    dv_map = {}
    for dv in ws.data_validations.dataValidation:
        if dv.type != "list" or not dv.formula1:
            continue
        f = dv.formula1.strip('"').strip()
        vals = [v.strip() for v in f.split(",") if v.strip()] if "," in f else [f]
        dv_map[str(dv.sqref)] = vals
    for dtype, cells in DV_TARGETS.items():
        found = []
        for cell in cells:
            for sqref, vals in dv_map.items():
                # 直接命中或区间包含
                if cell.upper() == sqref.upper() or cell in sqref:
                    for v in vals:
                        if v not in found:
                            found.append(v)
                    break
        if found:
            options[dtype] = found
    return options


def import_dict_from_xlsx(db: Session, xlsx: Optional[Path] = None) -> dict:
    """从数据验证导入字典初始值（幂等：已存在的 value 不重复添加）。"""
    xlsx = xlsx or SOURCE_XLSX
    if not xlsx.exists():
        return {"ok": False, "error": f"源表不存在: {xlsx}"}
    options = _extract_dv_options(xlsx)
    added = 0
    for dtype, vals in options.items():
        for i, val in enumerate(vals):
            exists = db.query(DictItem).filter_by(dict_type=dtype, value=val).first()
            if exists:
                continue
            extra = {}
            if dtype == "paper_type" and val in PAPER_DENSITY_KEY:
                extra["default_density_key"] = PAPER_DENSITY_KEY[val]
            db.add(DictItem(dict_type=dtype, value=val, label=val, extra=extra, sort_order=i))
            added += 1
    db.commit()
    total = db.query(DictItem).count()
    return {"ok": True, "added": added, "total": total, "types": {k: len(v) for k, v in options.items()}}


def list_dict(db: Session, dict_type: str, keyword: str = ""):
    q = db.query(DictItem).filter(DictItem.dict_type == dict_type, DictItem.enabled == True)
    if keyword:
        from sqlalchemy import or_
        q = q.filter(or_(DictItem.value.like(f"%{keyword}%"), DictItem.label.like(f"%{keyword}%")))
    return q.order_by(DictItem.sort_order, DictItem.id).all()


_INVALID_DICT_VALUES = {"undefined", "null", "nan", "none", "nan"}


def add_item(db: Session, dict_type: str, value: str, label: str = "", extra: Optional[dict] = None):
    value = (value or "").strip()
    if not value:
        raise ValueError("词条值不能为空")
    if value.lower() in _INVALID_DICT_VALUES:
        raise ValueError(f"非法词条值：{value}")
    if len(value) > 200:
        raise ValueError("词条值过长")
    if dict_type not in DICT_LABELS:
        raise ValueError(f"未知字典类型：{dict_type}")
    exists = db.query(DictItem).filter_by(dict_type=dict_type, value=value).first()
    if exists:
        return exists
    item = DictItem(dict_type=dict_type, value=value, label=label or value, extra=extra or {},
                    sort_order=db.query(DictItem).filter_by(dict_type=dict_type).count())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item
