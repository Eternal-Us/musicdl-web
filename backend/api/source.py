"""音源列表 + 健康度。"""

from __future__ import annotations

from fastapi import APIRouter

from backend.core import db, sources

router = APIRouter(prefix="/api", tags=["source"])


def parse_sources(raw: str | None) -> list[str]:
    """把 "A,B,C" 解析成合法的音源名列表，非法项直接丢掉。"""
    valid = set(sources.registered())
    if not raw:
        return [s for s in sources.DEFAULT_SOURCES if s in valid]
    picked = [s.strip() for s in raw.split(",") if s.strip()]
    picked = [s for s in picked if s in valid]
    return picked or [s for s in sources.DEFAULT_SOURCES if s in valid]


@router.get("/sources")
def list_sources() -> dict:
    health = db.health_all()
    items = sources.catalog()
    for item in items:
        stat = health.get(item["name"], {})
        item["ok"] = stat.get("ok", 0)
        item["fail"] = stat.get("fail", 0)
        item["avg_ms"] = stat.get("avg_ms", 0)
    return {"defaults": sources.DEFAULT_SOURCES, "sources": items}
