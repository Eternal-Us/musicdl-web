"""搜索：一次性 JSON + SSE 渐进两条路。

SSE 事件序列：
    event: start   data: {keyword, sources}
    event: source  data: {source, songs, elapsed, cached, error}   # 每个源一条，谁快谁先
    event: done    data: {sources, songs}
"""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from backend.api.source import parse_sources
from backend.core import musicdl_client

router = APIRouter(prefix="/api", tags=["search"])


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.get("/search")
def search(
    q: str = Query(..., min_length=1, max_length=100),
    sources: str | None = None,
    cache: bool = True,
) -> dict:
    picked = parse_sources(sources)
    results = musicdl_client.search_all(q.strip(), picked, use_cache=cache)
    return {
        "keyword": q.strip(),
        "sources": picked,
        "results": results,
        "total": sum(len(r["songs"]) for r in results),
    }


@router.get("/search/stream")
def search_stream(
    q: str = Query(..., min_length=1, max_length=100),
    sources: str | None = None,
    cache: bool = True,
) -> StreamingResponse:
    keyword = q.strip()
    if not keyword:
        raise HTTPException(status_code=400, detail="关键词为空")
    picked = parse_sources(sources)

    def gen():
        yield _sse("start", {"keyword": keyword, "sources": picked})
        total = 0
        for res in musicdl_client.search_stream(keyword, picked, use_cache=cache):
            total += len(res["songs"])
            yield _sse("source", res)
        yield _sse("done", {"sources": len(picked), "songs": total})

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )
