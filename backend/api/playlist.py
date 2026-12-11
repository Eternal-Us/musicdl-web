"""歌单：保存歌单（只导入不下载）、按歌单下载、飞牛歌单读取。"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.core import batches, db, musicdl_client, playlist_harvest
from backend.core.settings import settings

router = APIRouter(prefix="/api", tags=["playlist"])

_FNOS_CACHE: dict[str, tuple[float, dict]] = {}


class ListCreate(BaseModel):
    name: str | None = None
    kind: str = Field("text", description="text | url")
    value: str = Field(..., description="歌单文本（一行一首）或歌单链接")
    # 只解析入库，不下载


class ListDownload(BaseModel):
    indexes: list[int] | None = Field(None, description="只下载这几首；空=全部")
    sources: list[str] | None = None
    workers: int | None = Field(None, ge=1, le=8, description="并发线程数，1-8，空=默认")


def _parse_url(url: str) -> tuple[list[dict[str, str]], str]:
    """返回 (歌曲清单, 歌单标题)。先走快通道，不认识的站点再退回 musicdl 慢通道。"""
    url = (url or "").strip()
    if not url.startswith("http"):
        raise HTTPException(status_code=400, detail="需要 http(s) 歌单链接")
    try:
        fast = playlist_harvest.harvest(url, limit=settings.playlist_limit)
        items = [
            {"name": str(t.get("name") or "").strip(), "singers": str(t.get("singers") or "").strip()}
            for t in fast.get("tracks") or []
        ]
        return items, str(fast.get("title") or "")
    except playlist_harvest.UnsupportedHost:
        pass
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"歌单解析失败：{exc}"[:400]) from exc

    try:
        parsed = musicdl_client.parse_playlist(url, timeout=90)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"解析失败：{exc}"[:400]) from exc
    items = [
        {"name": s.get("name") or "", "singers": " / ".join(s.get("singers") or [])}
        for s in (parsed.get("songs") or [])[: settings.playlist_limit]
    ]
    return items, ""


@router.post("/lists")
def create_list(req: ListCreate) -> dict:
    kind = (req.kind or "text").lower()
    value = (req.value or "").strip()
    if not value:
        raise HTTPException(status_code=400, detail="内容为空")
    title = ""
    if kind == "url":
        items, title = _parse_url(value)
    else:
        items = batches.parse_text(value)
    items = [it for it in items if (it.get("name") or "").strip()]
    if not items:
        raise HTTPException(status_code=400, detail="没有解析出任何歌曲")
    list_id = uuid.uuid4().hex[:12]
    name = (req.name or "").strip() or (title.strip() or f"新歌单 {time.strftime('%m-%d %H:%M')}")
    db.list_create({"id": list_id, "name": name[:120], "kind": kind}, items)
    return {"list_id": list_id, "name": name, "count": len(items)}


@router.get("/lists")
def lists(limit: int = 50) -> dict:
    return {"lists": db.lists_all(limit=max(1, min(limit, 200)))}


@router.get("/lists/{list_id}")
def list_detail(list_id: str) -> dict:
    data = db.list_get(list_id)
    if data is None:
        raise HTTPException(status_code=404, detail="歌单不存在")
    return data


@router.delete("/lists/{list_id}")
def delete_list(list_id: str) -> dict:
    if db.list_get(list_id) is None:
        raise HTTPException(status_code=404, detail="歌单不存在")
    db.list_delete(list_id)
    return {"ok": True}


@router.post("/lists/{list_id}/download")
def download_list(list_id: str, req: ListDownload) -> dict:
    try:
        return batches.download_list(list_id, req.indexes, req.sources, req.workers)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/batches/{batch_id}/pause")
def pause_batch(batch_id: str) -> dict:
    rec = db.batch_get(batch_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="批次不存在")
    if rec.get("status") not in ("running", "queued"):
        raise HTTPException(status_code=400, detail="这个批次已经结束")
    db.batch_update(batch_id, status="paused", message="已暂停")
    return {"ok": True, "status": "paused"}


@router.post("/batches/{batch_id}/resume")
def resume_batch(batch_id: str) -> dict:
    rec = db.batch_get(batch_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="批次不存在")
    if rec.get("status") != "paused":
        raise HTTPException(status_code=400, detail="这个批次没在暂停")
    db.batch_update(batch_id, status="running", message="继续下载")
    return {"ok": True, "status": "running"}


@router.delete("/batches/{batch_id}")
def delete_batch(batch_id: str, with_tasks: bool = True) -> dict:
    rec = db.batch_get(batch_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="批次不存在")
    if rec.get("status") == "running":
        raise HTTPException(status_code=409, detail="批次还在跑，先暂停再删")
    removed = db.batch_delete(batch_id, with_tasks=with_tasks)
    return {"ok": True, "tasks_removed": removed}


@router.get("/batches")
def list_batches(limit: int = 20, list_id: str | None = None) -> dict:
    return {"batches": db.batch_list(limit=max(1, min(limit, 100)), list_id=list_id)}


@router.get("/batches/{batch_id}")
def get_batch(batch_id: str) -> dict:
    data = db.batch_get(batch_id)
    if data is None:
        raise HTTPException(status_code=404, detail="批次不存在")
    return data


@router.get("/fnos/playlists")
def fnos_playlists(detail: bool = False) -> dict:
    """读取 fnOS 导出的歌单快照（NAS 上定时任务写到音乐库根目录）。"""
    path = Path(settings.library_dir) / ".fnos-playlists.json"
    now = time.time()
    cached = _FNOS_CACHE.get("data")
    if cached and now - cached[0] < 30:
        payload = cached[1]
    else:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="飞牛歌单快照不存在，先在 NAS 上跑一次导出脚本") from None
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"快照读取失败：{exc}"[:300]) from exc
        _FNOS_CACHE["data"] = (now, payload)

    return {
        "exported_at": payload.get("exported_at"),
        "playlists": [
            {
                "id": p.get("id"),
                "name": p.get("name"),
                "count": p.get("count") or len(p.get("tracks") or []),
                "created_at": p.get("created_at"),
                **({"tracks": p.get("tracks") or []} if detail else {}),
            }
            for p in payload.get("playlists") or []
        ],
    }
