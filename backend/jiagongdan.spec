# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：加工单生成系统（单文件后端 + 前端静态资源）。

打包前需先构建前端：cd frontend && npm install && npm run build
产物：dist/加工单生成系统-server（或 .exe），同目录附带 frontend-dist/ 与启动脚本。
"""
import shutil
from pathlib import Path

ROOT = Path(SPECPATH).parent              # jiagongdan/
BACKEND = ROOT / "backend"
DIST_OUT = ROOT / "output" / "package"

datas = []
# 随包资源：元数据 JSON + 输出模板 → 运行时释放到 exe 同级
for f in BACKEND.glob("data/*.json"):
    datas.append((str(f), "app_resources"))
tpl = BACKEND / "templates" / "加工单输出模板.xlsx"
if tpl.exists():
    datas.append((str(tpl), "app_resources"))
# 前端构建产物 → frontend-dist/（与 exe 同级）
fe_dist = ROOT / "frontend" / "dist"
if not fe_dist.exists():
    raise SystemExit("请先构建前端: cd frontend && npm run build")
for f in fe_dist.rglob("*"):
    if f.is_file():
        datas.append((str(f), f"frontend-dist/{f.parent.relative_to(fe_dist).as_posix()}"))

hiddenimports = [
    "uvicorn.logging", "uvicorn.loops", "uvicorn.loops.asyncio",
    "uvicorn.protocols", "uvicorn.protocols.http", "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets", "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.lifespan", "uvicorn.lifespan.on",
    "app.routers.calc", "app.routers.data",
    "app.services.calc_service", "app.services.export_service",
    "app.services.dict_service", "app.services.import_service",
    "app.services.order_service", "app.services.rule_service",
    "app.services.semantic_service", "app.services.formula_service",
    "app.engine.lexer", "app.engine.parser", "app.engine.ast_nodes", "app.engine.evaluator",
]

a = Analysis(
    ["run.py"],
    pathex=[str(BACKEND)],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="加工单生成系统",
    console=True,
    disable_windowed_traceback=False,
)
