"""计算服务：加载当前规则版本 + 系数，对输入求值。"""
from __future__ import annotations
import json
import re
from functools import lru_cache
from sqlalchemy.orm import Session
from ..models import RuleVersion, Meta
from ..engine import RuleDef, EvalContext, evaluate_all, EvalError
from ..config import DATA_DIR


def load_seed_data():
    """首次启动时把 seed 数据写入数据库，返回当前版本。"""
    rules_raw = json.load(open(DATA_DIR / "seed_rules.json", encoding="utf-8"))
    coeffs = json.load(open(DATA_DIR / "seed_coeffs.json", encoding="utf-8"))
    return rules_raw, coeffs


def get_current_version(db: Session) -> RuleVersion:
    v = db.query(RuleVersion).filter(RuleVersion.is_current == True).first()
    if v is None:
        raise RuntimeError("没有当前规则版本，请先初始化数据库")
    return v


@lru_cache(maxsize=1)
def static_values() -> dict:
    """规则引用但不需用户输入的固定文本（特殊性说明等）。"""
    p = DATA_DIR / "static_values.json"
    if not p.exists():
        return {}
    return json.load(open(p, encoding="utf-8"))


@lru_cache(maxsize=1)
def field_index():
    """字段对象路径 → 单元格，用于把前端对象化数据摊平成引擎用的 cell map。"""
    fields = json.load(open(DATA_DIR / "field_meta.json", encoding="utf-8"))
    mapping = {(f["group"], f["label"]): f["cell"] for f in fields}
    mapping_flat = {f["key"]: f["cell"] for f in fields}
    return fields, mapping, mapping_flat


@lru_cache(maxsize=1)
def output_meta() -> list[dict]:
    p = DATA_DIR / "output_meta.json"
    if not p.exists():
        return []
    return json.load(open(p, encoding="utf-8"))


def normalize_inputs(inputs: dict) -> dict:
    """接受对象化输入 {分组: {字段: 值}}；同时兼容扁平 key 和旧版单元格 key。"""
    if not inputs:
        return {}
    fields, mapping, mapping_flat = field_index()
    out: dict[str, object] = {}
    cell_like = re.compile(r"^[A-Z]{1,3}\d+$")
    for k, v in inputs.items():
        if cell_like.match(k):
            out[k] = v
        elif isinstance(v, dict):
            for label, val in v.items():
                cell = mapping.get((k, label))
                if cell:
                    out[cell] = val
        else:
            cell = mapping_flat.get(k)
            if cell:
                out[cell] = v
    return out


def display_for(values: dict) -> list[dict]:
    """把 cell→value 转成带业务含义的结果列表。"""
    return [
        {**m, "value": values.get(m["cell"])}
        for m in output_meta()
    ]


def parse_version(v: RuleVersion):
    rules_raw = json.loads(v.rules_json)
    coeffs = json.loads(v.coeff_json)
    rules = [RuleDef(cell=r["cell"], expr=r["expr"], deps=r.get("deps", []), label=r.get("label", ""))
             for r in rules_raw]
    density = coeffs.get("density_table", {})
    coefficients = coeffs.get("coefficients", {})
    return rules, coefficients, density, rules_raw, coeffs


def calculate(db: Session, inputs: dict, with_trace: bool = False):
    """对给定输入求值。返回 (values, trace)。"""
    v = get_current_version(db)
    rules, coefficients, density, _, _ = parse_version(v)
    merged = dict(static_values())
    merged.update(normalize_inputs(inputs))
    ctx = EvalContext(inputs=merged, coefficients=coefficients, rules=rules, coeff_table=density)
    result = evaluate_all(ctx)
    trace = result.trace if with_trace else {}
    return result.values, trace


BASELINE = "2026-12-22-225"   # 规则基准标识：变化时自动创建新版本，保留用户字典与历史单据


def init_database(db: Session):
    """幂等初始化：首次或规则基准变更时写入新的当前规则版本。"""
    marker = db.query(Meta).filter(Meta.key == "rule_baseline").first()
    if marker and marker.value == BASELINE and db.query(RuleVersion).filter(RuleVersion.is_current == True).count() > 0:
        return
    rules_raw, coeffs = load_seed_data()
    max_no = db.query(RuleVersion).order_by(RuleVersion.version_no.desc()).first()
    no = (max_no.version_no + 1) if max_no else 1
    db.query(RuleVersion).update({RuleVersion.is_current: False})
    v = RuleVersion(
        version_no=no,
        note=f"新公式单基准（{len(rules_raw)} 条公式，支持 IFERROR/VLOOKUP/区域求值）",
        rules_json=json.dumps(rules_raw, ensure_ascii=False),
        coeff_json=json.dumps(coeffs, ensure_ascii=False),
        is_current=True,
    )
    db.add(v)
    if marker:
        marker.value = BASELINE
    else:
        db.add(Meta(key="rule_baseline", value=BASELINE))
    db.commit()
    return v
