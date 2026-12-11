"""规则版本服务：编辑、校验、试算对比、存新版本、回滚。"""
from __future__ import annotations
import json
from sqlalchemy.orm import Session
from ..models import RuleVersion
from ..engine import parse, RuleDef, EvalContext, evaluate_all, EvalError
from .calc_service import get_current_version, parse_version
from typing import Optional


def validate_expr(expr: str) -> tuple[bool, str]:
    """语法校验：能否解析成 AST。"""
    try:
        parse(expr)
        return True, ""
    except Exception as e:
        return False, str(e)


def list_versions(db: Session):
    return db.query(RuleVersion).order_by(RuleVersion.version_no.desc()).all()


def save_new_version(db: Session, *, rules_raw: list, coeffs: dict, note: str = "") -> RuleVersion:
    """保存为新全局版本，并设为当前。"""
    cur = get_current_version(db)
    max_no = db.query(RuleVersion).count()
    # 校验所有规则表达式
    for r in rules_raw:
        ok, err = validate_expr(r["expr"])
        if not ok:
            raise ValueError(f"规则 {r['cell']} 语法错误: {err}")
    new = RuleVersion(
        version_no=max_no + 1,
        note=note or f"基于 v{max_no} 修改",
        rules_json=json.dumps(rules_raw, ensure_ascii=False),
        coeff_json=json.dumps(coeffs, ensure_ascii=False),
        is_current=True,
    )
    cur.is_current = False
    db.add(new)
    db.commit()
    db.refresh(new)
    return new


def rollback_to(db: Session, version_id: int) -> RuleVersion:
    """回滚到历史版本：复制出一个新版本（保持版本链完整），设为当前。"""
    target = db.query(RuleVersion).filter_by(id=version_id).first()
    if target is None:
        raise ValueError("版本不存在")
    n = db.query(RuleVersion).count()
    new = RuleVersion(
        version_no=n + 1,
        note=f"回滚自 v{target.version_no}",
        rules_json=target.rules_json,
        coeff_json=target.coeff_json,
        is_current=True,
    )
    get_current_version(db).is_current = False
    db.add(new)
    db.commit()
    db.refresh(new)
    return new


def trial(db: Session, version: Optional[RuleVersion], inputs: dict, expected: Optional[dict] = None):
    """试算：用指定版本（默认当前）计算，可与期望值对比。"""
    v = version or get_current_version(db)
    rules, coeffs, density, _, _ = parse_version(v)
    ctx = EvalContext(inputs=inputs, coefficients=coeffs, rules=rules, coeff_table=density)
    result = evaluate_all(ctx)
    diffs = []
    if expected:
        for cell, e in expected.items():
            actual = result.values.get(cell)
            if isinstance(e, (int, float)) and isinstance(actual, (int, float)):
                d = abs(float(e) - float(actual))
                if d > 1e-6:
                    diffs.append({"cell": cell, "expected": e, "actual": actual, "diff": d})
            elif str(e).strip() != str(actual).strip():
                diffs.append({"cell": cell, "expected": e, "actual": actual})
    return {"values": result.values, "trace": result.trace, "diffs": diffs, "version": v.version_no}
