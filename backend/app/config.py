"""全局配置。

开发模式：路径都在 backend/ 下。
打包模式（PyInstaller onefile）：随包资源在 sys._MEIPASS，首次运行释放到
exe 同级的 data/ 与 templates/（可写，数据库与用户数据存这里）。
"""
import sys
import shutil
from pathlib import Path

if getattr(sys, "frozen", False):                     # PyInstaller 打包运行
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    APP_DIR = Path(sys.executable).parent             # exe 所在目录（可写）
    DATA_DIR = APP_DIR / "data"
    TEMPLATE_DIR = APP_DIR / "templates"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    # 首次运行：释放随包的元数据与模板（不覆盖已有用户数据）
    _RES = BUNDLE_DIR / "app_resources"
    if _RES.exists():
        for _f in _RES.iterdir():
            _dst = (TEMPLATE_DIR / _f.name) if _f.suffix == ".xlsx" else (DATA_DIR / _f.name)
            if not _dst.exists():
                shutil.copy2(_f, _dst)
else:                                                 # 源码开发运行
    BASE_DIR = Path(__file__).resolve().parent.parent          # .../backend
    DATA_DIR = BASE_DIR / "data"
    TEMPLATE_DIR = BASE_DIR / "templates"
    DATA_DIR.mkdir(exist_ok=True)
    TEMPLATE_DIR.mkdir(exist_ok=True)

DB_PATH = DATA_DIR / "app.db"
OUTPUT_TEMPLATE = TEMPLATE_DIR / "加工单输出模板.xlsx"      # 手工从新表删 AG:BI 制作

# 源表：用于数据源导入、回归测试（用户本机路径，打包后此功能不可用时自动跳过）
SOURCE_XLSX = Path(r"D:\xwechat_files\wxid_wzt28p636i4721_f42f\msg\file\2026-12\改进（计算）.xlsx")

EXCEL_OUTPUT_DIR = DATA_DIR / "output"
EXCEL_OUTPUT_DIR.mkdir(exist_ok=True)

# 前端静态目录：开发时为空（走 vite），打包时随包释放到 exe 同级
FRONTEND_DIST = (Path(sys.executable).parent / "frontend-dist") if getattr(sys, "frozen", False) \
    else Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
