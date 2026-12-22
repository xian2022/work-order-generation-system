"""FastAPI 入口。"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from .config import FRONTEND_DIST
from .database import init_db, SessionLocal
from .routers import calc, data
from .services.calc_service import init_database

app = FastAPI(title="加工单计算系统", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # 自用，本地开发
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(calc.router)
app.include_router(data.router)


@app.on_event("startup")
def startup():
    init_db()
    db = SessionLocal()
    try:
        init_database(db)
        # 字典首次从数据验证导入
        from .services.dict_service import import_dict_from_xlsx
        import_dict_from_xlsx(db)
    finally:
        db.close()


@app.get("/api/health")
def health():
    return {"ok": True, "version": "v0.7"}


# ---- 打包模式：托管前端构建产物（开发模式走 vite dev server，此目录不存在则跳过）----
_index_html = FRONTEND_DIST / "index.html"
if _index_html.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")

    @app.get("/{path:path}")
    def spa_fallback(path: str):                     # vue-router history 模式回退
        candidate = FRONTEND_DIST / path
        if path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_index_html)
