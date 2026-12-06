"""下载任务与本地文件。"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.core import db, tasks

router = APIRouter(prefix="/api/tasks", tags=["task"])


def _singers(raw: list[str] | str | None) -> list[str]:
    """前端历史上发的是 "A / B" 字符串，这里统一成列表，避免 422。"""
    if not raw:
        return []
    if isinstance(raw, str):
        for sep in (" / ", "/", "、", ",", "&"):
            raw = raw.replace(sep, "\x00")
        return [x.strip() for x in raw.split("\x00") if x.strip()]
    return [str(x).strip() for x in raw if str(x).strip()]


class DownloadRequest(BaseModel):
    key: str = Field(..., description="搜索结果里的 key = source|identifier")
    name: str | None = None
    singers: list[str] | str | None = None
    album: str | None = None
    source: str | None = None
    keyword: str | None = None


@router.post("")
def create(req: DownloadRequest) -> dict:
    song = {
        "key": req.key,
        "name": req.name,
        "singers": _singers(req.singers),
        "album": req.album,
        "source": req.source or req.key.split("|", 1)[0],
    }
    task_id = tasks.submit_download(song, keyword=req.keyword, title=req.name)
    return {"task_id": task_id}


@router.get("")
def list_tasks(limit: int = 50, offset: int = 0, status: str | None = None) -> dict:
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    return {
        "tasks": db.task_list(limit=limit, status=status or None, offset=offset),
        "total": db.task_count(status=status or None),
    }


@router.get("/{task_id}")
def get_task(task_id: str) -> dict:
    task = db.task_get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


@router.get("/{task_id}/file")
def get_file(task_id: str) -> FileResponse:
    task = db.task_get(task_id)
    if not task or not task.get("file_path"):
        raise HTTPException(status_code=404, detail="文件不存在")
    path = Path(task["file_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="文件已被移动或删除")
    return FileResponse(path, filename=path.name)
