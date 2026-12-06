"""musicdl-web 入口。

启动方式（在 /opt/musicdl-web 下）：
    .venv/bin/uvicorn backend.app:app --host 0.0.0.0 --port 8778
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from backend import __version__
from backend.api import playlist, preview, search, source, task
from backend.core import db
from backend.core.settings import settings
from backend.integrations import fnos

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("musicdl.web")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_dirs()
    db.init_db()
    stale = db.mark_interrupted()
    if stale["batches"] or stale["tasks"]:
        log.info("清理上次未完成的任务：批次 %s，任务 %s", stale["batches"], stale["tasks"])
    log.info("musicdl-web %s 启动，音乐库目录 %s", __version__, settings.library_dir)
    if not fnos.library_ready():
        log.warning("音乐库目录不可写，下载会失败：%s", settings.library_dir)
    yield


app = FastAPI(title="musicdl-web", version=__version__, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Range", "Accept-Ranges", "Content-Length"],
)

app.include_router(source.router)
app.include_router(search.router)
app.include_router(task.router)
app.include_router(preview.router)
app.include_router(playlist.router)


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "version": __version__,
        "library": str(settings.library_dir),
        "library_writable": fnos.library_ready(),
        "search_size": settings.search_size,
        "host": settings.host,
        "port": settings.port,
        "scheme": "https" if settings.tls_ready else "http",
        "tls_cert": str(settings.tls_cert),
        "tls_ready": settings.tls_ready,
    }


_PLACEHOLDER = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>musicdl-web</title>
<style>body{font:15px/1.7 system-ui;margin:60px auto;max-width:640px}
code{background:#f2f2f2;padding:2px 5px;border-radius:4px}</style>
<h2>musicdl-web 后端已就绪</h2>
<p>前端页面还没做。可以先用接口试：</p>
<ul>
<li><code>GET /api/health</code></li>
<li><code>GET /api/sources</code></li>
<li><code>GET /api/search?q=晴天&amp;sources=NeteaseMusicClient</code></li>
<li><code>GET /api/search/stream?q=晴天</code>（SSE）</li>
</ul>
</html>"""


if (settings.frontend_dir / "index.html").exists():
    app.mount("/", StaticFiles(directory=str(settings.frontend_dir), html=True), name="frontend")
else:
    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return _PLACEHOLDER
