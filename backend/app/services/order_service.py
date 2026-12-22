"""单据服务：保存、查询、复制、软删除、导出。"""
from __future__ import annotations
import json, re
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import or_
from ..models import Order
from .calc_service import get_current_version, calculate
from typing import Optional


def _next_order_no(db: Session) -> str:
    today = __import__("datetime").date.today().strftime("%Y%m%d")
    prefix = f"JG{today}"
    cnt = db.query(Order).filter(Order.order_no.like(f"{prefix}%")).count()
    return f"{prefix}-{cnt+1:03d}"


def save_order(db: Session, inputs: dict, *, order_no: str = "", customer: str = "",
               project: str = "", contract_no: str = "", product_model: str = "",
               transformer_model: str = "", source="manual", source_file="", note="",
               order_id: Optional[int] = None):
    v = get_current_version(db)
    values, _ = calculate(db, inputs, with_trace=False)
    # 装载系数快照
    vv = json.loads(v.coeff_json)

    if order_id:
        order = db.query(Order).filter_by(id=order_id, deleted=False).first()
        if order is None:
            raise ValueError("单据不存在")
    else:
        order = Order()
        db.add(order)

    order.order_no = order_no or _next_order_no(db)
    order.customer = customer or str(inputs.get("AK5", ""))
    order.project = project or str(inputs.get("AK6", ""))
    order.contract_no = contract_no or str(inputs.get("AK3", ""))
    order.product_model = product_model or str(inputs.get("AK14", ""))
    order.transformer_model = transformer_model or str(inputs.get("AK9", ""))
    order.input_data = json.dumps(inputs, ensure_ascii=False)
    order.output_data = json.dumps(values, ensure_ascii=False)
    order.rule_version_id = v.id
    order.coeff_snapshot = json.dumps(vv, ensure_ascii=False)
    order.source = source
    order.source_file = source_file
    order.note = note
    db.commit()
    db.refresh(order)
    return order


def list_orders(db: Session, *, keyword: str = "", page: int = 1, size: int = 20):
    q = db.query(Order).filter(Order.deleted == False)
    if keyword:
        kw = f"%{keyword}%"
        q = q.filter(or_(
            Order.order_no.like(kw), Order.customer.like(kw), Order.project.like(kw),
            Order.contract_no.like(kw), Order.product_model.like(kw),
        ))
    total = q.count()
    items = q.order_by(Order.created_at.desc()).offset((page - 1) * size).limit(size).all()
    return total, items


def get_order(db: Session, order_id: int) -> Order:
    o = db.query(Order).filter_by(id=order_id, deleted=False).first()
    if o is None:
        raise ValueError("单据不存在")
    return o


def soft_delete(db: Session, order_id: int):
    o = get_order(db, order_id)
    o.deleted = True
    db.commit()


def recompute(db: Session, order_id: int):
    """用当前规则版本重算已有单据（不覆盖原输入）。"""
    o = get_order(db, order_id)
    inputs = json.loads(o.input_data)
    values, _ = calculate(db, inputs)
    v = get_current_version(db)
    o.output_data = json.dumps(values, ensure_ascii=False)
    o.rule_version_id = v.id
    o.coeff_snapshot = json.dumps(json.loads(v.coeff_json), ensure_ascii=False)
    db.commit()
    db.refresh(o)
    return o
