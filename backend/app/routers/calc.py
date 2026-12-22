"""计算与导出 API。"""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Any
from sqlalchemy.orm import Session
from ..database import get_db
from ..services import (calc_service, export_service, dict_service, semantic_service,
                       formula_service, input_validation)
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api", tags=["计算"])


class CalcRequest(BaseModel):
    inputs: dict[str, Any]
    with_trace: bool = False


@router.post("/calculate")
def calculate(req: CalcRequest, db: Session = Depends(get_db)):
    # 表单格式校验（数值字段不能是字母等），不通过直接拒绝计算
    errors = input_validation.validate_inputs(req.inputs)
    if errors:
        return JSONResponse(
            status_code=422,
            content={
                "detail": f"有 {len(errors)} 个字段格式不正确，请修正后再计算",
                "errors": errors,
            },
        )
    try:
        values, trace = calc_service.calculate(db, req.inputs, with_trace=req.with_trace)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "values": values,
        "display": calc_service.display_for(values),
        "trace": trace,
        "count": len(values),
    }


class ValidateInputsRequest(BaseModel):
    inputs: dict[str, Any] = {}


@router.post("/validate-inputs")
def validate_inputs(req: ValidateInputsRequest):
    """只做格式校验，不计算（前端可单独调用）。"""
    errors = input_validation.validate_inputs(req.inputs)
    return {"ok": not errors, "count": len(errors), "errors": errors}


class ExportRequest(BaseModel):
    inputs: dict[str, Any] = {}
    values: dict[str, Any]
    filename: str = ""


@router.post("/export")
def export_excel(req: ExportRequest):
    try:
        path = export_service.export_excel(req.values, req.inputs, req.filename)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=path.name,
    )


@router.get("/export/default-dir")
def export_default_dir():
    """默认保存目录（程序同级 output 文件夹），用于保存对话框不可用时的兜底。"""
    from ..config import EXCEL_OUTPUT_DIR
    EXCEL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return {"dir": str(EXCEL_OUTPUT_DIR)}


class SaveAsRequest(BaseModel):
    inputs: dict[str, Any] = {}
    values: dict[str, Any]
    path: str


@router.post("/export/save-as")
def export_save_as(req: SaveAsRequest):
    """桌面版「另存为」：把加工单直接写入用户自己选择的路径。"""
    try:
        path = export_service.export_excel_to(req.values, req.inputs, req.path)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "path": str(path), "name": path.name, "folder": str(path.parent)}


class SaveFileRequest(BaseModel):
    path: str
    content_b64: str = ""


@router.post("/files/save-as")
def save_file_as(req: SaveFileRequest):
    """把已有文件内容（base64）写到用户选择的路径，用于模板等静态文件另存。"""
    import base64
    from pathlib import Path
    try:
        if not req.path:
            raise ValueError("未指定保存路径")
        target = Path(req.path).expanduser()
        if not target.is_absolute():
            raise ValueError("保存路径必须是绝对路径")
        if not target.parent.exists():
            raise ValueError(f"目标文件夹不存在：{target.parent}")
        try:
            data = base64.b64decode(req.content_b64 or "")
        except Exception:
            raise ValueError("文件内容编码错误")
        target.write_bytes(data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "path": str(target), "name": target.name, "folder": str(target.parent)}


class PreviewRequest(BaseModel):
    inputs: dict[str, Any] = {}
    values: dict[str, Any]


@router.post("/preview")
def preview_excel(req: PreviewRequest):
    """生成只读 HTML 预览，前端无需下载即可查看填充后的加工单。"""
    try:
        html_str = export_service.build_preview_html(req.values, req.inputs)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html_str)


@router.get("/fields")
def get_fields():
    import json
    from ..config import DATA_DIR
    fields = json.load(open(DATA_DIR / "field_meta.json", encoding="utf-8"))
    return fields


@router.get("/output-fields")
def get_output_fields():
    return calc_service.output_meta()


@router.get("/dict-types")
def get_dict_types(db: Session = Depends(get_db)):
    result = {}
    for dtype, label in dict_service.DICT_LABELS.items():
        result[dtype] = label
    return result


# ---------------- 语义化公式编辑 ----------------
@router.get("/formula/tree")
def formula_tree():
    """属性树：输入属性/输出属性/系数/固定值，叶子可插入为公式令牌。"""
    return formula_service.build_tree()


class FormulaParseRequest(BaseModel):
    expr: str


@router.post("/formula/parse")
def formula_parse(req: FormulaParseRequest):
    """Excel 公式 → 语义令牌序列（供编辑器载入）。"""
    return {"tokens": formula_service.tokenize_formula(req.expr),
            "semantic": formula_service.semantic_expr(req.expr)}


@router.post("/formula/if-decompose")
def formula_if_decompose(req: FormulaParseRequest):
    """IF 链公式 → 条件→结果分支表；非 IF 返回 is_if=False。"""
    result = formula_service.decompose_if(req.expr)
    if result is None:
        return {"is_if": False}
    for b in result["branches"]:
        b["condition_semantic"] = formula_service.semantic_expr("=" + formula_service._tokens_body(b["condition"]))
        b["result_semantic"] = formula_service.semantic_expr("=" + formula_service._tokens_body(b["result"]))
    result["else_semantic"] = formula_service.semantic_expr("=" + formula_service._tokens_body(result["else"]))
    result["is_if"] = True
    return result


class IfComposeRequest(BaseModel):
    branches: list[dict]
    else_tokens: list[dict] = []


@router.post("/formula/if-compose")
def formula_if_compose(req: IfComposeRequest):
    """分支表 → IF 链公式（供前端可视化编辑后回写）。"""
    return {"expr": formula_service.compose_if(req.branches, req.else_tokens)}


class FormulaValidateRequest(BaseModel):
    cell: str
    expr: str


@router.post("/formula/validate")
def formula_validate(req: FormulaValidateRequest, db: Session = Depends(get_db)):
    """校验公式：语法 + 引用合法性 + 自引用 + 环检测。"""
    return formula_service.validate(db, req.cell, req.expr)


class FormulaTrialRequest(BaseModel):
    cell: str
    expr: str
    values: dict[str, Any] = {}


@router.post("/formula/trial")
def formula_trial(req: FormulaTrialRequest, db: Session = Depends(get_db)):
    """试算：临时替换目标规则求值，返回改前/改后。"""
    return formula_service.trial(db, req.cell, req.expr, req.values)


@router.get("/rules/object-view")
def rules_object_view(db: Session = Depends(get_db)):
    """对象维度规则视图：输出属性 ← 依赖属性 + 语义化计算逻辑。

    支持传 version_id 查看历史版本的规则；默认取当前版本的规则。
    """
    import json
    v = calc_service.get_current_version(db)
    rules = json.loads(v.rules_json)
    items = semantic_service.build_object_rules(rules)
    return {"version_no": v.version_no, "rules": items}
