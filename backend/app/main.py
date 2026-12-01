# -*- coding: utf-8 -*-
"""FastAPI 装配：中间件顺序、异常收敛、静态托管。"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import auth, consultations, expert, predict, prescriptions, records, system
from .config import BACKEND_DIR, PROJECT_DIR, settings
from .core.errors import NotFound
from .core.handlers import register_exception_handlers
from .core.logging import log_event, setup_logging
from .core.middleware import RateLimitMiddleware, RequestContextMiddleware
from .db import init_db
from .runtime import get_kb

setup_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_: FastAPI):
    start = time.time()
    init_db()
    kb = get_kb()
    log_event("app_start", env=settings.app_env,
              nodes=len(kb.nodes), edges=sum(len(v) for v in kb.edges.values()),
              load_ms=round((time.time() - start) * 1000, 1),
              llm_enabled=settings.llm_enabled, model=settings.llm_model)
    yield
    log_event("app_stop")


app = FastAPI(title="羊病诊断智能体 API", version="1.0.0", lifespan=lifespan)
register_exception_handlers(app)

# 顺序：CORS 最外 → 请求上下文 → 限流 → 业务
app.add_middleware(RateLimitMiddleware, rpm=settings.rate_limit_rpm)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list or ["*"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)

for r in (auth.router, consultations.router, predict.router, records.router,
          expert.router, prescriptions.router, system.router):
    app.include_router(r)

app.mount("/uploads", StaticFiles(directory=str(BACKEND_DIR / "uploads")), name="uploads")

DIST = Path(PROJECT_DIR) / "web" / "dist"
DIST_ROOT = DIST.resolve() if DIST.exists() else None


def resolve_static(full_path: str, root: Path | None = None) -> Path | None:
    """把 URL 路径映射到 dist 内的真实文件；越界或不存在返回 None。

    目录穿越防护：/..%2f..%2fbackend%2f.env 解析后落在 dist 外，一律拒绝。
    """
    base = root if root is not None else DIST_ROOT
    if not base or not full_path:
        return None
    try:
        target = (base / full_path).resolve()
    except (OSError, ValueError):
        return None
    if target.is_relative_to(base) and target.is_file():
        return target
    return None


if DIST_ROOT:
    app.mount("/assets", StaticFiles(directory=str(DIST / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("v1/") or full_path == "v1":
            raise NotFound("接口不存在")
        target = resolve_static(full_path)
        if target:
            return FileResponse(target)
        # index.html 不缓存，避免发版后引用已被删除的 hash 资源
        return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}
