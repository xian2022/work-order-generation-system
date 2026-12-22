# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：加工单生成系统（单文件桌面程序）。

打包前需先构建前端：cd frontend && npm install && npm run build
产物：单文件可执行程序，双击启动桌面窗口（pywebview 内嵌页面）。
"""
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent              # jiagongdan/
BACKEND = ROOT / "backend"

datas = []
# 随包资源：元数据 JSON + 输出模板 → 运行时释放到 _MEIPASS，首次运行复制到 exe 同级 data/
for f in BACKEND.glob("data/*.json"):
    datas.append((str(f), "app_resources"))
for tpl in (BACKEND / "templates").glob("*.xlsx"):
    if not tpl.name.endswith(".bak.xlsx"):
        datas.append((str(tpl), "app_resources"))
# 前端构建产物 → _MEIPASS/frontend-dist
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
    "app.services.dict_service",
    "app.services.order_service", "app.services.rule_service", "app.services.rule_import_service",
    "app.services.excel_template_validator", "app.services.import_service",
    "app.services.input_validation",
    "app.services.semantic_service", "app.services.formula_service",
    "app.engine.lexer", "app.engine.parser", "app.engine.ast_nodes", "app.engine.evaluator",
    # pywebview 桌面窗口（Windows 走 WebView2）+ 另存为对话框（pythonnet 加载 WinForms）
    "webview.platforms.edgechromium", "webview.platforms.winforms",
    "clr_loader", "clr_loader.core", "pythonnet", "clr",
]

binaries = []
# pywebview / pythonnet 的数据文件与动态库整体收集（未安装的平台自动跳过）
for mod in ("webview", "clr_loader", "pythonnet"):
    try:
        d, b, h = collect_all(mod)
    except Exception:
        continue
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    ["run.py"],
    pathex=[str(BACKEND)],
    datas=datas,
    binaries=binaries,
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
    console=False,          # 桌面程序：无黑色 cmd 窗口
    disable_windowed_traceback=False,
)
