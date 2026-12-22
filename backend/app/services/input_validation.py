"""录入字段格式校验。

字段类型由 field_meta.json 的 valueType 决定：
- number：必须能解析成数字（允许负号、小数点；不接受字母、百分号、文本）
- text：  不做格式限制

校验点：
1) 表单提交计算前（后端权威校验，防止绕过前端）
2) 导入历史单据时（与模板版式校验同一入口）
3) 前端输入即时提示（即时红字，不允许把字母填进数值字段）
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any, Optional

from ..config import DATA_DIR

# 整数 / 小数，可带正负号
NUM_PATTERN = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)$")


@lru_cache(maxsize=1)
def load_fields() -> tuple:
    """读取录入字段元数据（含 valueType）。"""
    path = DATA_DIR / "field_meta.json"
    with open(path, encoding="utf-8") as f:
        fields = json.load(f)
    return tuple(fields)


def is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    return bool(NUM_PATTERN.match(str(value).strip()))


def check_value(field: dict, value: Any) -> Optional[str]:
    """校验单个字段值，返回错误信息（None = 通过）。"""
    if is_blank(value):
        return None
    if field.get("valueType") != "number":
        return None
    if is_number(value):
        return None
    return f"「{field['label']}」应为数值，不能输入字母等内容（当前：{str(value).strip()}）"


def _error(field: dict, value: Any, message: str) -> dict:
    return {
        "key": field["key"],
        "group": field["group"],
        "label": field["label"],
        "cell": field["cell"],
        "value": "" if value is None else str(value),
        "message": message,
    }


def validate_inputs(inputs: dict, fields: Optional[list] = None) -> list[dict]:
    """校验对象化输入 {分组: {字段: 值}}，返回错误清单。"""
    fields = fields if fields is not None else load_fields()
    errors: list[dict] = []
    for field in fields:
        group = inputs.get(field["group"]) if isinstance(inputs, dict) else None
        if not isinstance(group, dict):
            continue
        value = group.get(field["label"])
        msg = check_value(field, value)
        if msg:
            errors.append(_error(field, value, msg))
    return errors


def validate_cells(cells: dict, fields: Optional[list] = None) -> list[dict]:
    """校验扁平输入 {单元格: 值}（导入历史单据用），返回错误清单。"""
    fields = fields if fields is not None else load_fields()
    errors: list[dict] = []
    for field in fields:
        if field["cell"] not in cells:
            continue
        value = cells[field["cell"]]
        msg = check_value(field, value)
        if msg:
            errors.append(_error(field, value, msg))
    return errors
