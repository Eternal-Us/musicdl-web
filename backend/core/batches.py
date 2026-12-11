"""批量下载：把歌单条目逐首跨源搜索后提交下载，并记录批次进度。"""

from __future__ import annotations

import os
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from backend.core import db, musicdl_client
from backend.core.sources import DEFAULT_SOURCES
from backend.core.tasks import submit_download

_executor = ThreadPoolExecutor(max_workers=1)
BATCH_WORKERS = int(os.environ.get("MUSICDL_BATCH_WORKERS", "3"))
LOSSLESS_EXT = {"flac", "wav", "ape", "alac", "wv", "tta", "dsf", "dff", "aiff", "dsd"}
_SPLIT = re.compile(r"\s+[-–—]\s+|\t+|\s{2,}")


def _score(song: dict[str, Any]) -> tuple[int, int]:
    ext = str(song.get("ext") or "").lower()
    return (0 if ext in LOSSLESS_EXT else 1, -(int(song.get("bitrate") or 0)))


def parse_text(text: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for raw in (text or "").splitlines():
        line = raw.strip().lstrip("0123456789.、) ").strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in _SPLIT.split(line, maxsplit=1) if p.strip()]
        if len(parts) >= 2:
            items.append({"name": parts[0], "singers": parts[1]})
        else:
            items.append({"name": line, "singers": ""})
    return items


RESOLVE_TIMEOUT = 45


def resolve_one(name: str, singers: str, sources: list[str]) -> tuple[dict[str, Any] | None, str]:
    """并发搜所有选中音源，汇总后按（无损 > 比特率 > 体积）挑最好的一首。"""
    keyword = f"{name} {singers}".strip()
    picked_sources = sources or list(DEFAULT_SOURCES)
    pool = ThreadPoolExecutor(max_workers=max(1, len(picked_sources)))
    songs: list[dict[str, Any]] = []
    try:
        futures = [
            pool.submit(musicdl_client.search_source_bounded, src, keyword, RESOLVE_TIMEOUT)
            for src in picked_sources
        ]
        for future in as_completed(futures):
            try:
                result = future.result()
            except Exception:
                continue
            songs.extend([s for s in (result.get("songs") or []) if s.get("url")])
    finally:
        pool.shutdown(wait=True)

    if not songs:
        return None, keyword
    songs.sort(key=lambda s: (_score(s), -int(s.get("file_size_bytes") or 0)))
    best = songs[0]
    if singers:
        wanted = {x.lower() for x in re.split(r"[/、,&]", singers) if x.strip()}
        hit = [s for s in songs if wanted & {x.lower() for x in (s.get("singers") or [])}]
        if hit:
            best = hit[0]
    return best, keyword


def _run(
    batch_id: str,
    items: list[dict[str, str]],
    sources: list[str],
    list_id: str | None = None,
    orig_indexes: list[int] | None = None,
    workers: int | None = None,
) -> None:
    total = len(items)
    lock = threading.Lock()
    counter = {"done": 0, "failed": 0}
    cursor = {"pos": 0}

    def mark(pos: int, **fields: Any) -> None:
        with lock:
            db.batch_item_set(batch_id, pos, **fields)
            if list_id is not None:
                orig = orig_indexes[pos] if orig_indexes else pos
                keep = {k: v for k, v in fields.items() if k in {"status", "task_id", "song_key"}}
                db.list_item_update(list_id, orig, **keep)

    def wait_if_paused(pos: int) -> bool:
        """暂停时就地等；被取消返回 False。"""
        while True:
            cur = db.batch_get(batch_id) or {}
            st = cur.get("status")
            if st == "canceled":
                db.batch_update(batch_id, status="canceled", message=f"已取消（{pos}/{total}）")
                return False
            if st == "paused":
                db.batch_update(batch_id, message=f"已暂停（{pos}/{total}）")
                time.sleep(1)
                continue
            return True

    def worker() -> None:
        while True:
            with lock:
                if cursor["pos"] >= total:
                    return
                pos = cursor["pos"]
                cursor["pos"] += 1
            item = items[pos]
            if not wait_if_paused(pos):
                return
            mark(pos, status="searching", message="搜索中")
            with lock:
                db.batch_update(
                    batch_id, status="running", message=f"搜索中 {pos + 1}/{total}：{item.get('name', '')}"
                )
            song, keyword = resolve_one(item.get("name", ""), item.get("singers", ""), sources)
            if not song:
                with lock:
                    counter["failed"] += 1
                mark(pos, status="failed", message="没搜到")
            else:
                try:
                    task_id = submit_download(song, keyword=keyword, title=item.get("name"))
                    with lock:
                        counter["done"] += 1
                    mark(pos, status="queued", task_id=task_id, song_key=song.get("key"))
                except Exception as exc:  # pragma: no cover
                    with lock:
                        counter["failed"] += 1
                    mark(pos, status="failed", message=str(exc)[:120])
            with lock:
                db.batch_update(
                    batch_id,
                    done=counter["done"],
                    failed=counter["failed"],
                    message=f"已提交 {counter['done']} 首 / 失败 {counter['failed']} 首",
                )

    workers = max(1, min(int(workers or BATCH_WORKERS), 8, total))
    threads = [threading.Thread(target=worker, daemon=True) for _ in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    if (db.batch_get(batch_id) or {}).get("status") == "canceled":
        return
    db.batch_update(
        batch_id,
        status="done",
        done=counter["done"],
        failed=counter["failed"],
        message=f"完成：{counter['done']} 首已提交下载 / {counter['failed']} 首失败",
    )


def submit(
    items: list[dict[str, str]],
    sources: list[str] | None = None,
    kind: str = "text",
    title: str = "",
    list_id: str | None = None,
    orig_indexes: list[int] | None = None,
    workers: int | None = None,
) -> str:
    items = [it for it in items if (it.get("name") or "").strip()]
    if not items:
        raise ValueError("空歌单")
    picked = [s for s in (sources or []) if s] or list(DEFAULT_SOURCES)
    batch_id = uuid.uuid4().hex[:12]
    label = title or f"下载 {len(items)} 首"
    db.batch_create({
        "id": batch_id,
        "kind": kind,
        "title": label[:120],
        "total": len(items),
        "sources": picked,
        "list_id": list_id,
        "status": "running",
        "message": "排队中",
    })
    db.batch_items_add(batch_id, items)
    _executor.submit(_run, batch_id, items, picked, list_id, orig_indexes, workers)
    return batch_id


def download_list(
    list_id: str,
    indexes: list[int] | None = None,
    sources: list[str] | None = None,
    workers: int | None = None,
) -> dict[str, Any]:
    """把已保存的歌单（全部或选中几首）逐首搜索并下载。"""
    rec = db.list_get(list_id)
    if rec is None:
        raise ValueError("歌单不存在")
    items = rec.get("items") or []
    if indexes:
        wanted = {int(i) for i in indexes}
        items = [it for it in items if int(it.get("idx")) in wanted]
    if not items:
        raise ValueError("没有可下载的曲目")
    picked = [s for s in (sources or []) if s] or list(DEFAULT_SOURCES)
    batch_id = submit(
        [{"name": it.get("name"), "singers": it.get("singers")} for it in items],
        sources=picked,
        kind="list",
        title=f"歌单 · {rec.get('name')}（{len(items)} 首）",
        list_id=list_id,
        orig_indexes=[int(it.get("idx")) for it in items],
        workers=workers,
    )
    return {"batch_id": batch_id, "total": len(items)}
