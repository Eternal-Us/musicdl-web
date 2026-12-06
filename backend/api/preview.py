"""试听代理：浏览器不直接连音乐平台（CORS + Referer 校验），走这里转发。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

import requests

from backend.core import musicdl_client

router = APIRouter(prefix="/api", tags=["preview"])

_PASS_HEADERS = (
    "Content-Type",
    "Content-Length",
    "Content-Range",
    "Accept-Ranges",
    "ETag",
    "Last-Modified",
)


@router.get("/preview")
def preview(key: str, request: Request, q: str | None = None) -> StreamingResponse:
    info = musicdl_client.remote_for(key, q)
    if not info:
        raise HTTPException(status_code=404, detail="试听链接不可用，请重新搜索")
    url, headers, cookies = info
    upstream_headers = dict(headers)
    rng = request.headers.get("range")
    if rng:
        upstream_headers["Range"] = rng
    try:
        resp = requests.get(url, headers=upstream_headers, cookies=cookies, stream=True,
                            timeout=(10, 30), verify=False)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"上游连接失败: {exc}") from exc
    if resp.status_code >= 400:
        resp.close()
        raise HTTPException(status_code=502, detail=f"上游拒绝: HTTP {resp.status_code}")

    out = {k: resp.headers[k] for k in _PASS_HEADERS if k in resp.headers}
    out.setdefault("Accept-Ranges", "bytes")
    out["Cache-Control"] = "no-store"

    def body():
        try:
            for chunk in resp.iter_content(chunk_size=64 * 1024):
                if chunk:
                    yield chunk
        finally:
            resp.close()

    return StreamingResponse(
        body(),
        status_code=resp.status_code,
        headers=out,
        media_type=resp.headers.get("Content-Type", "audio/mpeg"),
    )
