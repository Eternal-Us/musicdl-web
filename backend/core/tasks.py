"""下载任务调度：一个线程池 + SQLite 任务表。"""

from __future__ import annotations

import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from backend.core import db, musicdl_client
from backend.core.settings import settings

_executor = ThreadPoolExecutor(max_workers=settings.max_downloads, thread_name_prefix="musicdl-dl")


def submit_download(song: dict[str, Any], keyword: str | None = None, title: str | None = None) -> str:
    task_id = uuid.uuid4().hex[:12]
    db.task_create(
        {
            "id": task_id,
            "type": "download",
            "title": title or song.get("name"),
            "artist": "、".join(song.get("singers") or []),
            "album": song.get("album"),
            "source": song.get("source"),
            "status": "queued",
            "message": "排队中",
            "keyword": keyword,
        }
    )
    _executor.submit(_run, task_id, song, keyword)
    return task_id


def _run(task_id: str, song: dict[str, Any], keyword: str | None) -> None:
    try:
        result = musicdl_client.download_song(task_id, song["key"], keyword)
    except Exception:
        result = {"ok": False, "error": traceback.format_exc(limit=2)[-300:], "path": None, "size": 0}
    if result.get("ok"):
        db.task_update(
            task_id,
            status="done",
            progress=1,
            file_path=result["path"],
            size_bytes=result.get("size") or 0,
            message="已入库",
        )
    else:
        db.task_update(task_id, status="error", error=result.get("error"), message=result.get("error"))
