"""SQLite 存储：搜索缓存 / 下载任务 / 源健康度。

单进程使用，每线程一个连接（check_same_thread=False + 线程局部变量）。
"""

import json
import sqlite3
import threading
import time
from typing import Any

from backend.core.settings import settings

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS search_cache (
    key        TEXT PRIMARY KEY,
    payload    TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id         TEXT PRIMARY KEY,
    type       TEXT NOT NULL,
    title      TEXT,
    artist     TEXT,
    album      TEXT,
    source     TEXT,
    status     TEXT NOT NULL,
    progress   REAL DEFAULT 0,
    message    TEXT,
    file_path  TEXT,
    size_bytes INTEGER DEFAULT 0,
    keyword    TEXT,
    error      TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at DESC);
CREATE TABLE IF NOT EXISTS source_health (
    source    TEXT PRIMARY KEY,
    ok        INTEGER DEFAULT 0,
    fail      INTEGER DEFAULT 0,
    avg_ms    INTEGER DEFAULT 0,
    last_ok   REAL,
    last_fail REAL
);
CREATE TABLE IF NOT EXISTS batches (
    id         TEXT PRIMARY KEY,
    kind       TEXT NOT NULL,
    title      TEXT,
    total      INTEGER DEFAULT 0,
    done       INTEGER DEFAULT 0,
    failed     INTEGER DEFAULT 0,
    status     TEXT NOT NULL,
    message    TEXT,
    sources    TEXT,
    list_id    TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS batch_items (
    batch_id   TEXT NOT NULL,
    idx        INTEGER NOT NULL,
    name       TEXT,
    singers    TEXT,
    status     TEXT,
    message    TEXT,
    task_id    TEXT,
    song_key   TEXT,
    PRIMARY KEY (batch_id, idx)
);
CREATE INDEX IF NOT EXISTS idx_batches_created ON batches(created_at DESC);
CREATE TABLE IF NOT EXISTS lists (
    id         TEXT PRIMARY KEY,
    name       TEXT,
    kind       TEXT,
    count      INTEGER DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS list_items (
    list_id    TEXT NOT NULL,
    idx        INTEGER NOT NULL,
    name       TEXT,
    singers    TEXT,
    status     TEXT DEFAULT 'new',
    task_id    TEXT,
    song_key   TEXT,
    PRIMARY KEY (list_id, idx)
);
"""


def conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None:
        settings.ensure_dirs()
        c = sqlite3.connect(str(settings.db_path), timeout=20, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        _local.conn = c
    return c


def init_db() -> None:
    with conn() as c:
        c.executescript(SCHEMA)
        cols = {r[1] for r in c.execute("PRAGMA table_info(batches)")}
        if "list_id" not in cols:
            c.execute("ALTER TABLE batches ADD COLUMN list_id TEXT")


# ---------------------------------------------------------------- 搜索缓存
def cache_get(keyword: str, source: str) -> list[dict[str, Any]] | None:
    key = f"{keyword.strip().lower()}|{source}"
    row = conn().execute(
        "SELECT payload, created_at FROM search_cache WHERE key = ?", (key,)
    ).fetchone()
    if not row:
        return None
    if time.time() - row["created_at"] > settings.cache_ttl:
        return None
    try:
        return json.loads(row["payload"])
    except Exception:
        return None


def cache_put(keyword: str, source: str, songs: list[dict[str, Any]]) -> None:
    key = f"{keyword.strip().lower()}|{source}"
    with conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO search_cache(key, payload, created_at) VALUES (?,?,?)",
            (key, json.dumps(songs, ensure_ascii=False), time.time()),
        )
    # 顺手清理过期缓存，避免库无限长大
    with conn() as c:
        c.execute(
            "DELETE FROM search_cache WHERE created_at < ?",
            (time.time() - settings.cache_ttl * 4,),
        )


# ------------------------------------------------------------------ 任务表
def task_create(task: dict[str, Any]) -> None:
    now = time.time()
    with conn() as c:
        c.execute(
            """INSERT INTO tasks(id,type,title,artist,album,source,status,progress,message,
                                 file_path,size_bytes,keyword,error,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                task["id"], task.get("type", "download"), task.get("title"), task.get("artist"),
                task.get("album"), task.get("source"), task.get("status", "queued"),
                task.get("progress", 0), task.get("message"), task.get("file_path"),
                task.get("size_bytes", 0), task.get("keyword"), task.get("error"), now, now,
            ),
        )


def task_update(task_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = time.time()
    cols = ", ".join(f"{k} = ?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE tasks SET {cols} WHERE id = ?", (*fields.values(), task_id))


def task_list(limit: int = 50, status: str | None = None, offset: int = 0) -> list[dict[str, Any]]:
    if status:
        rows = conn().execute(
            "SELECT * FROM tasks WHERE status = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (status, limit, offset),
        ).fetchall()
    else:
        rows = conn().execute(
            "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset)
        ).fetchall()
    return [dict(r) for r in rows]


def task_count(status: str | None = None) -> int:
    if status:
        row = conn().execute("SELECT COUNT(*) AS n FROM tasks WHERE status = ?", (status,)).fetchone()
    else:
        row = conn().execute("SELECT COUNT(*) AS n FROM tasks").fetchone()
    return int(row["n"]) if row else 0


def task_get(task_id: str) -> dict[str, Any] | None:
    row = conn().execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return dict(row) if row else None


# -------------------------------------------------------------- 源健康度
def health_bump(source: str, ok: bool, elapsed_ms: int = 0) -> None:
    row = conn().execute("SELECT * FROM source_health WHERE source = ?", (source,)).fetchone()
    now = time.time()
    if not row:
        with conn() as c:
            c.execute(
                "INSERT INTO source_health(source,ok,fail,avg_ms,last_ok,last_fail) VALUES(?,?,?,?,?,?)",
                (source, 1 if ok else 0, 0 if ok else 1, elapsed_ms if ok else 0,
                 now if ok else None, None if ok else now),
            )
        return
    ok_cnt, fail_cnt = row["ok"], row["fail"]
    avg = row["avg_ms"]
    if ok:
        avg = int((avg * ok_cnt + elapsed_ms) / (ok_cnt + 1)) if ok_cnt else elapsed_ms
        ok_cnt += 1
    else:
        fail_cnt += 1
    with conn() as c:
        c.execute(
            "UPDATE source_health SET ok=?, fail=?, avg_ms=?, last_ok=?, last_fail=? WHERE source=?",
            (ok_cnt, fail_cnt, avg, now if ok else row["last_ok"],
             None if ok else now, source),
        )


def health_all() -> dict[str, dict[str, Any]]:
    rows = conn().execute("SELECT * FROM source_health").fetchall()
    return {r["source"]: dict(r) for r in rows}


# ------------------------------------------------------------------ 批次表
def batch_create(batch: dict[str, Any]) -> None:
    now = time.time()
    with conn() as c:
        c.execute(
            """INSERT INTO batches(id,kind,title,total,done,failed,status,message,sources,list_id,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                batch["id"], batch.get("kind", "import"), batch.get("title"),
                batch.get("total", 0), 0, 0, batch.get("status", "running"),
                batch.get("message"), json.dumps(batch.get("sources") or [], ensure_ascii=False),
                batch.get("list_id"), now, now,
            ),
        )


def batch_update(batch_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = time.time()
    cols = ", ".join(f"{k} = ?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE batches SET {cols} WHERE id = ?", (*fields.values(), batch_id))


def batch_item_set(batch_id: str, idx: int, **fields: Any) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE batch_items SET {cols} WHERE batch_id = ? AND idx = ?", (*fields.values(), batch_id, idx))


def batch_items_add(batch_id: str, items: list[dict[str, Any]]) -> None:
    with conn() as c:
        c.executemany(
            "INSERT OR REPLACE INTO batch_items(batch_id,idx,name,singers,status,message) VALUES(?,?,?,?,?,?)",
            [
                (batch_id, i, it.get("name"), it.get("singers", ""), "pending", "")
                for i, it in enumerate(items)
            ],
        )


def batch_list(limit: int = 20, list_id: str | None = None) -> list[dict[str, Any]]:
    with conn() as c:
        if list_id:
            rows = c.execute(
                "SELECT * FROM batches WHERE list_id = ? ORDER BY created_at DESC LIMIT ?", (list_id, limit)
            ).fetchall()
        else:
            rows = c.execute("SELECT * FROM batches ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def mark_interrupted() -> dict[str, int]:
    """进程重启后，上一轮还在跑的批次/任务线程已经没了，标成中断而不是永远转圈。"""
    now = time.time()
    with conn() as c:
        b = c.execute(
            "UPDATE batches SET status = 'error', message = '服务重启，任务中断', updated_at = ? WHERE status IN ('running','queued')",
            (now,),
        ).rowcount
        t = c.execute(
            "UPDATE tasks SET status = 'error', message = '服务重启，任务中断', updated_at = ? WHERE status IN ('queued','downloading')",
            (now,),
        ).rowcount
    return {"batches": b, "tasks": t}


def batch_delete(batch_id: str, with_tasks: bool = False) -> int:
    """删批次；with_tasks 时把它派生的任务一起删掉。返回删除的任务数。"""
    with conn() as c:
        rows = c.execute(
            "SELECT task_id FROM batch_items WHERE batch_id=? AND task_id IS NOT NULL",
            (batch_id,),
        ).fetchall()
        task_ids = [r["task_id"] for r in rows]
        c.execute("DELETE FROM batch_items WHERE batch_id=?", (batch_id,))
        c.execute("DELETE FROM batches WHERE id=?", (batch_id,))
        removed = 0
        if with_tasks and task_ids:
            marks = ",".join("?" * len(task_ids))
            removed = c.execute(f"DELETE FROM tasks WHERE id IN ({marks})", task_ids).rowcount
    return removed


def batch_get(batch_id: str) -> dict[str, Any] | None:
    with conn() as c:
        row = c.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if row is None:
            return None
        items = c.execute("SELECT * FROM batch_items WHERE batch_id = ? ORDER BY idx", (batch_id,)).fetchall()
    data = dict(row)
    data["items"] = [dict(r) for r in items]
    try:
        data["sources"] = json.loads(data.get("sources") or "[]")
    except Exception:
        data["sources"] = []
    return data


# ------------------------------------------------------------------ 歌单表
def list_create(rec: dict[str, Any], items: list[dict[str, Any]]) -> None:
    now = time.time()
    with conn() as c:
        c.execute(
            "INSERT INTO lists(id,name,kind,count,created_at) VALUES(?,?,?,?,?)",
            (rec["id"], rec.get("name"), rec.get("kind", "text"), len(items), now),
        )
        c.executemany(
            "INSERT OR REPLACE INTO list_items(list_id,idx,name,singers,status) VALUES(?,?,?,?,?)",
            [(rec["id"], i, it.get("name"), it.get("singers", ""), "new") for i, it in enumerate(items)],
        )


def lists_all(limit: int = 50) -> list[dict[str, Any]]:
    with conn() as c:
        rows = c.execute("SELECT * FROM lists ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def list_get(list_id: str) -> dict[str, Any] | None:
    with conn() as c:
        row = c.execute("SELECT * FROM lists WHERE id = ?", (list_id,)).fetchone()
        if row is None:
            return None
        items = c.execute("SELECT * FROM list_items WHERE list_id = ? ORDER BY idx", (list_id,)).fetchall()
    data = dict(row)
    data["items"] = [dict(r) for r in items]
    return data


def list_delete(list_id: str) -> None:
    with conn() as c:
        c.execute("DELETE FROM list_items WHERE list_id = ?", (list_id,))
        c.execute("DELETE FROM lists WHERE id = ?", (list_id,))


def list_item_update(list_id: str, idx: int, **fields: Any) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE list_items SET {cols} WHERE list_id = ? AND idx = ?", (*fields.values(), list_id, idx))
