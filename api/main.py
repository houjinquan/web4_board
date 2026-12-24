"""FastAPI 入口：挂载鉴权/看板路由与静态前端。"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from api.auth import bootstrap_auth
from api.auth_routes import router as auth_router
from api.macro_routes import router as macro_router
from api.options_routes import router as options_router
from api.routes import router
from api.tune_routes import router as tune_router
from config import PROJECT_ROOT


def create_app(data_dir: Path | None = None) -> FastAPI:
    """创建应用。`data_dir` 可覆盖默认 `data/`（测试用临时目录）。"""
    app = FastAPI(title="Web4 Board", version="0.1.0")
    app.state.data_dir = data_dir if data_dir is not None else PROJECT_ROOT / "data"
    bootstrap_auth(Path(app.state.data_dir))

    @app.middleware("http")
    async def no_store_api(request, call_next):
        """禁止浏览器缓存 /api，避免看板拿到过期 summary。"""
        response = await call_next(request)
        path = request.url.path
        if path.startswith("/api/") or path.startswith("/js/") or path.endswith((".css", ".html")) or path in {"", "/"}:
            response.headers["Cache-Control"] = "no-store"
        return response

    # 叠加序列可达 9MB+，gzip 后传输量明显下降；小响应压缩收益可忽略。
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    app.include_router(auth_router)
    app.include_router(router)
    app.include_router(macro_router)
    app.include_router(options_router)
    app.include_router(tune_router)
    web_dir = Path(__file__).resolve().parent.parent / "web"
    if web_dir.exists():
        app.mount("/", StaticFiles(directory=str(web_dir), html=True), name="web")
    return app


app = create_app()
