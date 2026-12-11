"""字典、单据、导入、规则 API。"""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import Optional, Any
from sqlalchemy.orm import Session
from pathlib import Path
from ..database import get_db
from ..services import dict_service, order_service, import_service, rule_service, calc_service, formula_service
from ..config import DATA_DIR
from ..models import RuleVersion, DictItem

router = APIRouter(prefix="/api", tags=["数据"])

# ---------------- 字典 ----------------
@router.get("/dict/{dict_type}")
def list_dict(dict_type: str, keyword: str = "", db: Session = Depends(get_db)):
    items = dict_service.list_dict(db, dict_type, keyword)
    return [{"id": i.id, "value": i.value, "label": i.label, "extra": i.extra} for i in items]


class DictAdd(BaseModel):
    dict_type: str
    value: str
    label: str = ""
    extra: dict = {}


@router.post("/dict")
def add_dict(req: DictAdd, db: Session = Depends(get_db)):
    try:
        item = dict_service.add_item(db, req.dict_type, req.value, req.label, req.extra)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": item.id, "value": item.value, "label": item.label}


@router.post("/dict/import")
def import_dict(db: Session = Depends(get_db)):
    return dict_service.import_dict_from_xlsx(db)


@router.delete("/dict/item/{item_id}")
def delete_dict_item(item_id: int, db: Session = Depends(get_db)):
    item = db.query(DictItem).filter_by(id=item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="词条不存在")
    db.delete(item)
    db.commit()
    return {"ok": True, "deleted": item.value}


# ---------------- 单据 ----------------
class OrderSave(BaseModel):
    inputs: dict[str, Any]
    order_no: str = ""
    customer: str = ""
    project: str = ""
    contract_no: str = ""
    product_model: str = ""
    transformer_model: str = ""
    source: str = "manual"
    source_file: str = ""
    note: str = ""
    order_id: Optional[int] = None


@router.post("/orders")
def save_order(req: OrderSave, db: Session = Depends(get_db)):
    try:
        o = order_service.save_order(
            db, req.inputs, order_no=req.order_no, customer=req.customer, project=req.project,
            contract_no=req.contract_no, product_model=req.product_model,
            transformer_model=req.transformer_model, source=req.source, source_file=req.source_file,
            note=req.note, order_id=req.order_id,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": o.id, "order_no": o.order_no}


@router.get("/orders")
def list_orders(keyword: str = "", page: int = 1, size: int = 20, db: Session = Depends(get_db)):
    total, items = order_service.list_orders(db, keyword=keyword, page=page, size=size)
    return {
        "total": total, "page": page, "size": size,
        "items": [{
            "id": o.id, "order_no": o.order_no, "customer": o.customer, "project": o.project,
            "contract_no": o.contract_no, "product_model": o.product_model,
            "source": o.source, "version": o.rule_version_id,
            "created_at": str(o.created_at),
        } for o in items],
    }


@router.get("/orders/{order_id}")
def get_order(order_id: int, db: Session = Depends(get_db)):
    try:
        o = order_service.get_order(db, order_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {
        "id": o.id, "order_no": o.order_no,
        "inputs": o.input_data and __import__("json").loads(o.input_data),
        "outputs": o.output_data and __import__("json").loads(o.output_data),
        "version": o.rule_version_id, "source": o.source, "note": o.note,
        "created_at": str(o.created_at),
    }


@router.delete("/orders/{order_id}")
def delete_order(order_id: int, db: Session = Depends(get_db)):
    try:
        order_service.soft_delete(db, order_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"ok": True}


@router.post("/orders/{order_id}/recompute")
def recompute(order_id: int, db: Session = Depends(get_db)):
    try:
        o = order_service.recompute(db, order_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"ok": True, "outputs": __import__("json").loads(o.output_data)}


# ---------------- 数据源导入 ----------------
class ImportPreview(BaseModel):
    inputs: dict[str, Any]


@router.post("/import/parse")
async def parse_import(file: UploadFile = File(...)):
    """上传 xlsx，只解析 AG:BI 输入列。"""
    try:
        content = await file.read()
        tmp = DATA_DIR / f"tmp_{file.filename}"
        tmp.write_bytes(content)
        inputs = import_service.parse_input_xlsx(tmp)
        tmp.unlink(missing_ok=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"filename": file.filename, "inputs": inputs, "count": len(inputs)}


@router.post("/import/calculate")
def import_calculate(req: ImportPreview, db: Session = Depends(get_db)):
    """对导入的输入按当前规则计算（预览）。"""
    try:
        values, _ = calc_service.calculate(db, req.inputs)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"values": values, "count": len(values)}


# ---------------- 规则版本 ----------------
@router.get("/versions")
def list_versions(db: Session = Depends(get_db)):
    vs = rule_service.list_versions(db)
    return [{"id": v.id, "version_no": v.version_no, "note": v.note,
             "is_current": v.is_current, "created_at": str(v.created_at)} for v in vs]


@router.get("/versions/current")
def current_version(db: Session = Depends(get_db)):
    v = calc_service.get_current_version(db)
    import json
    rules = json.loads(v.rules_json)
    coeffs = json.loads(v.coeff_json)
    return {"id": v.id, "version_no": v.version_no, "note": v.note,
            "rules": rules, "coeffs": coeffs}


@router.get("/versions/{version_id}")
def version_detail(version_id: int, db: Session = Depends(get_db)):
    """查看任意历史版本的完整规则与系数（用于公式/系数版本管理）。"""
    import json
    v = db.query(RuleVersion).filter_by(id=version_id).first()
    if v is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    rules = json.loads(v.rules_json)
    for r in rules:
        r["semantic"] = formula_service.semantic_expr(r.get("expr", ""))
    return {"id": v.id, "version_no": v.version_no, "note": v.note,
            "is_current": v.is_current, "created_at": str(v.created_at),
            "rules": rules, "coeffs": json.loads(v.coeff_json)}


@router.post("/versions/compare")
def compare_versions(a: int, b: int, db: Session = Depends(get_db)):
    """比较两个版本的规则与系数差异。a=基准版本id，b=对比版本id。"""
    import json
    va = db.query(RuleVersion).filter_by(id=a).first()
    vb = db.query(RuleVersion).filter_by(id=b).first()
    if not va or not vb:
        raise HTTPException(status_code=404, detail="版本不存在")
    ra = {r["cell"]: r["expr"] for r in json.loads(va.rules_json)}
    rb = {r["cell"]: r["expr"] for r in json.loads(vb.rules_json)}
    ca = json.loads(va.coeff_json).get("coefficients", {})
    cb = json.loads(vb.coeff_json).get("coefficients", {})
    rule_diffs = []
    for cell in sorted(set(ra) | set(rb)):
        if ra.get(cell) != rb.get(cell):
            rule_diffs.append({"cell": cell, "a": ra.get(cell, ""), "b": rb.get(cell, ""),
                               "a_semantic": formula_service.semantic_expr(ra.get(cell, "")),
                               "b_semantic": formula_service.semantic_expr(rb.get(cell, ""))})
    coeff_diffs = []
    for k in sorted(set(ca) | set(cb)):
        if ca.get(k) != cb.get(k):
            coeff_diffs.append({"key": k, "a": ca.get(k), "b": cb.get(k)})
    return {"a": va.version_no, "b": vb.version_no,
            "rule_diffs": rule_diffs, "coeff_diffs": coeff_diffs}


class VersionSave(BaseModel):
    rules: list[dict]
    coeffs: dict
    note: str = ""


@router.post("/versions")
def save_version(req: VersionSave, db: Session = Depends(get_db)):
    try:
        v = rule_service.save_new_version(db, rules_raw=req.rules, coeffs=req.coeffs, note=req.note)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": v.id, "version_no": v.version_no}


@router.post("/versions/{version_id}/rollback")
def rollback(version_id: int, db: Session = Depends(get_db)):
    try:
        v = rule_service.rollback_to(db, version_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": v.id, "version_no": v.version_no}


class TrialRequest(BaseModel):
    inputs: dict[str, Any]
    expected: dict[str, Any] = {}


@router.post("/versions/trial")
def trial(req: TrialRequest, db: Session = Depends(get_db)):
    try:
        return rule_service.trial(db, None, req.inputs, req.expected)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/regression")
def regression():
    import json
    reg = json.load(open(DATA_DIR / "regression.json", encoding="utf-8"))
    return {"inputs": reg["inputs"], "expected": reg["expected"], "excluded": reg["excluded"]}
