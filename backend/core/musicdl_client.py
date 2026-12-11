"""musicdl 适配层。

musicdl 是给命令行设计的，塞进服务进程要处理四件事：
1. 静音：它用 rich Progress 往 stderr 画进度条、用 LoggerHandle 往终端打印。
   这里把 base 模块里的 Progress 换成空实现，日志重定向到 data 目录。
2. 逐源返回：MusicClient.search 会等所有源都跑完才返回，网页等不起。
   这里绕过 MusicClient，直接拿每个源的 client 自己搜，谁先回谁先出。
3. 下载要能重来：搜索拿到的直链会过期，所以在内存里留一份 SongInfo，
   下载时优先用，失效了再按关键词重搜同源。
4. 落库：下完的文件搬进 fnOS 音乐库目录（NFS 挂载点）。
"""

from __future__ import annotations

import os
import re
import shutil
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Iterator

import musicdl.modules.sources.base as _basemod  # noqa: E402
from musicdl.modules import BuildMusicClient, LoggerHandle, SongInfo

from backend.core import db
from backend.core.settings import settings
from backend.core.sources import DEFAULT_SOURCES


# --------------------------------------------------------------- 静音改道
class _FakeTask:
    """rich.progress.TaskColumn 用到的那几个字段，够 musicdl 读就行。"""

    __slots__ = ("id", "description", "total", "completed", "visible", "kind", "fields")

    def __init__(self, task_id: int, description: str = "", total: float | None = None, **kw: Any) -> None:
        self.id = task_id
        self.description = description
        self.total = total
        self.completed = 0
        self.visible = True
        self.kind = kw.pop("kind", None)
        self.fields = kw

    def __getattr__(self, name: str) -> Any:  # 未定义的属性一律读成 None
        return self.fields.get(name)


class _NullProgress:
    """替掉 rich.progress.Progress：搜索/下载时不再往终端画进度条。

    必须真的实现 tasks/add_task/advance/update —— musicdl 的 base.search
    会读 main_process_context.tasks[progress_id].completed。
    """

    def __init__(self, *a: Any, **k: Any) -> None:
        self.tasks: dict[int, _FakeTask] = {}
        self._next = 0
        self._lock = threading.Lock()

    def __enter__(self) -> "_NullProgress":
        return self

    def __exit__(self, *a: Any) -> bool:
        return False

    def add_task(self, description: str = "", total: float | None = None, **kw: Any) -> int:
        with self._lock:
            task_id = self._next
            self._next += 1
            self.tasks[task_id] = _FakeTask(task_id, description, total, **kw)
        return task_id

    def advance(self, task_id: int, advance: float = 1) -> None:
        task = self.tasks.get(task_id)
        if task is not None:
            task.completed += advance

    def update(self, task_id: int, **kw: Any) -> None:
        task = self.tasks.get(task_id)
        if task is None:
            return
        for key, value in kw.items():
            setattr(task, key, value)

    def remove_task(self, task_id: int) -> None:
        self.tasks.pop(task_id, None)

    def start(self) -> None: ...
    def stop(self) -> None: ...


_basemod.Progress = _NullProgress  # type: ignore[assignment]

settings.ensure_dirs()
_LOG_FILE = settings.data_dir / "musicdl.log"
LoggerHandle.log_file_path = str(_LOG_FILE)  # type: ignore[attr-defined]

_LOGGER = LoggerHandle()
_clients: dict[str, Any] = {}
_client_lock = threading.Lock()
# key: f"{source}|{identifier}" -> (SongInfo, 时间戳)
_song_store: dict[str, tuple[SongInfo, float]] = {}
_store_lock = threading.Lock()
SONG_STORE_TTL = 3600


# ----------------------------------------------------------------- 客户端
def _cookies_for(source: str) -> dict[str, str]:
    """config.json 里的 cookies.QQMusicClient 可以是整串，也可以已经是字典。"""
    raw = settings.cookies.get(source) if isinstance(settings.cookies, dict) else None
    if isinstance(raw, dict):
        return {str(k): str(v) for k, v in raw.items()}
    if not isinstance(raw, str) or "=" not in raw:
        return {}
    out: dict[str, str] = {}
    for part in raw.split(";"):
        if "=" in part:
            key, _, val = part.partition("=")
            key = key.strip()
            if key:
                out[key] = val.strip()
    return out


def _cfg(source: str) -> dict[str, Any]:
    return {
        "search_size_per_source": settings.search_size,
        "auto_set_proxies": False,
        "random_update_ua": False,
        "max_retries": 2,
        "maintain_session": False,
        "logger_handle": _LOGGER,
        "disable_print": True,
        "work_dir": str(settings.search_tmp),
        "default_search_cookies": _cookies_for(source),
        "default_download_cookies": _cookies_for(source),
        "default_parse_cookies": {},
        "type": source,
        "search_size_per_page": 10,
        "strict_limit_search_size_per_page": True,
        "quark_parser_config": {},
        "freeproxy_settings": None,
        "enable_download_curl_cffi": False,
        "enable_parse_curl_cffi": False,
        "enable_search_curl_cffi": False,
        **((settings.source_options.get(source) or {}) if isinstance(settings.source_options, dict) else {}),
    }


def client_for(source: str):
    with _client_lock:
        c = _clients.get(source)
        if c is None:
            c = BuildMusicClient(module_cfg=_cfg(source))
            _clients[source] = c
        return c


# ------------------------------------------------------------- 数据整形
def _singers(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [x.strip() for x in re.split(r"[/,&、]", value) if x.strip()]
    try:
        return [str(x).strip() for x in value if str(x).strip()]
    except Exception:
        return [str(value)]


def song_key(source: str, identifier: str) -> str:
    return f"{source}|{identifier}"


def song_to_dict(si: SongInfo) -> dict[str, Any]:
    url = si.download_url if isinstance(si.download_url, str) else None
    return {
        "source": si.source,
        "root_source": si.root_source,
        "name": si.song_name,
        "singers": _singers(si.singers),
        "album": si.album or "",
        "ext": (si.ext or "").lower(),
        "size": si.file_size or "",
        "size_bytes": int(si.file_size_bytes or 0),
        "duration": si.duration or "",
        "duration_s": int(si.duration_s or 0),
        "bitrate": si.bitrate or "",
        "codec": si.codec or "",
        "samplerate": si.samplerate or "",
        "channels": si.channels or "",
        "cover": si.cover_url or "",
        "identifier": si.identifier,
        "protocol": si.protocol,
        "has_lyric": bool(si.lyric),
        "episodes": len(si.episodes or []),
        "key": song_key(si.source, si.identifier),
        "url": url,
    }


def remember(si: SongInfo) -> None:
    with _store_lock:
        _song_store[song_key(si.source, si.identifier)] = (si, time.time())
        if len(_song_store) > 500:
            cutoff = time.time() - SONG_STORE_TTL
            for k, (_, ts) in list(_song_store.items()):
                if ts < cutoff:
                    _song_store.pop(k, None)


def recall(key: str) -> SongInfo | None:
    with _store_lock:
        hit = _song_store.get(key)
    if not hit:
        return None
    si, ts = hit
    return si if time.time() - ts < SONG_STORE_TTL else None


# ----------------------------------------------------------------- 搜索
SOURCE_GAP = float(os.environ.get("MUSICDL_SOURCE_GAP", "0.5"))
_gap_lock = threading.Lock()
_gap_next: dict[str, float] = {}


def _throttle(source: str) -> None:
    """同一个源两次请求之间至少隔 SOURCE_GAP 秒（多线程共用）。"""
    if SOURCE_GAP <= 0:
        return
    with _gap_lock:
        now = time.monotonic()
        at = _gap_next.get(source, 0.0)
        wait = at - now
        _gap_next[source] = max(now, at) + SOURCE_GAP
    if wait > 0:
        time.sleep(wait)


def search_source(source: str, keyword: str, use_cache: bool = True) -> dict[str, Any]:
    """搜一个源，返回 {source, songs, elapsed, cached, error}。"""
    if use_cache:
        cached = db.cache_get(keyword, source)
        if cached is not None:
            return {"source": source, "songs": cached, "elapsed": 0, "cached": True, "error": None}

    _throttle(source)
    t0 = time.time()
    try:
        client = client_for(source)
        infos = client.search(keyword=keyword, num_threadings=5) or []
        songs = []
        for si in infos:
            if not isinstance(si, SongInfo):
                continue
            remember(si)
            songs.append(song_to_dict(si))
        elapsed = time.time() - t0
        db.cache_put(keyword, source, songs)
        db.health_bump(source, True, int(elapsed * 1000))
        return {"source": source, "songs": songs, "elapsed": round(elapsed, 1), "cached": False, "error": None}
    except Exception as exc:  # 单源失败不影响别的源
        elapsed = time.time() - t0
        db.health_bump(source, False)
        return {"source": source, "songs": [], "elapsed": round(elapsed, 1), "cached": False, "error": str(exc)[:300]}


def search_source_bounded(source: str, keyword: str, timeout: int | None = None) -> dict[str, Any]:
    """带超时的单源搜索。

    网易云/QQ 的搜索会去挨个试第三方解析接口，偶尔一挂就是好几分钟，
    下载链路里不能无限等——超时就把这个源当成没结果。
    """
    limit = int(timeout or settings.source_timeout)
    box: dict[str, Any] = {}

    def worker() -> None:
        try:
            box["result"] = search_source(source, keyword)
        except Exception as exc:  # noqa: BLE001
            box["result"] = {"source": source, "songs": [], "elapsed": 0, "cached": False, "error": str(exc)[:300]}

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(limit)
    if thread.is_alive():
        return {"source": source, "songs": [], "elapsed": limit, "cached": False, "error": f"{source} 搜索超时（>{limit}s）"}
    return box.get("result") or {"source": source, "songs": [], "elapsed": 0, "cached": False, "error": "no result"}


def search_stream(keyword: str, sources: list[str], use_cache: bool = True) -> Iterator[dict[str, Any]]:
    """按完成顺序产出各源结果（给 SSE 用）。"""
    pool = ThreadPoolExecutor(max_workers=max(1, len(sources)))
    futures = {pool.submit(search_source, s, keyword, use_cache): s for s in sources}
    try:
        for future in as_completed(futures):
            try:
                yield future.result()
            except Exception as exc:  # pragma: no cover - 兜底
                yield {"source": futures[future], "songs": [], "elapsed": 0, "cached": False, "error": str(exc)[:300]}
    finally:
        pool.shutdown(wait=False)


def search_all(keyword: str, sources: list[str], use_cache: bool = True) -> list[dict[str, Any]]:
    results = list(search_stream(keyword, sources, use_cache))
    order = {s: i for i, s in enumerate(sources)}
    results.sort(key=lambda r: order.get(r["source"], 99))
    return results


# ----------------------------------------------------------------- 下载
_BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL"}


def safe_name(text: str, limit: int = 80) -> str:
    text = unicodedata.normalize("NFC", str(text or "")).strip()
    text = _BAD_CHARS.sub("_", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    if text.upper() in _RESERVED:
        text = "_" + text
    if len(text) > limit:
        text = text[:limit].rstrip(" .")
    return text or "unknown"


def library_target(si: SongInfo) -> Path:
    """<library>/<歌手>/<歌名>.<ext>，重名自动加 (n)。"""
    singers = _singers(si.singers)
    artist = safe_name("、".join(singers) if singers else "未知歌手", 60)
    name = safe_name(si.song_name, 80)
    ext = (si.ext or "mp3").lower().lstrip(".")
    folder = settings.library_dir / artist
    path = folder / f"{name}.{ext}"
    idx = 1
    while path.exists():
        path = folder / f"{name} ({idx}).{ext}"
        idx += 1
    return path


def download_song(task_id: str, key: str, keyword: str | None = None) -> dict[str, Any]:
    """下载一条歌并搬到音乐库。返回 {ok, path, error, size}。"""
    si = recall(key)
    if si is None and keyword:
        source = key.split("|", 1)[0]
        res = search_source(source, keyword, use_cache=False)
        for song in res["songs"]:
            if song["key"] == key:
                si = recall(key)
                break
    if si is None:
        return {"ok": False, "error": "找不到这首歌的下载信息（链接已过期），请重新搜索", "path": None, "size": 0}

    workdir = settings.download_tmp / task_id
    workdir.mkdir(parents=True, exist_ok=True)
    si.work_dir = str(workdir)
    db.task_update(task_id, status="downloading", message="获取下载链接")
    try:
        client = client_for(si.source)
        done = client.download([si], num_threadings=1) or []
    except Exception as exc:
        return {"ok": False, "error": f"下载失败: {exc}"[:300], "path": None, "size": 0}
    if not done:
        return {"ok": False, "error": "下载失败（源返回空结果，链接可能已失效）", "path": None, "size": 0}

    got = done[0]
    local = Path(got._save_path or got.save_path)
    if not local.exists():
        return {"ok": False, "error": "下载完成但文件不存在", "path": None, "size": 0}

    target = library_target(got)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.move(str(local), str(target))
    except Exception:
        # 跨设备/权限问题退化成拷贝
        shutil.copy2(str(local), str(target))
        local.unlink(missing_ok=True)
    shutil.rmtree(workdir, ignore_errors=True)
    return {"ok": True, "error": None, "path": str(target), "size": target.stat().st_size}


# 有些平台直链带 Referer 校验（酷我 403、网易部分 403），musicdl 的下载路径自己带上了，
# 但试听是我们自己发请求，得补一份。
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

_SOURCE_REFERERS = {
    "KuwoMusicClient": "https://www.kuwo.cn/",
    "QQMusicClient": "https://y.qq.com/",
    "NeteaseMusicClient": "https://music.163.com/",
    "MiguMusicClient": "https://music.migu.cn/",
    "QianqianMusicClient": "https://music.91q.com/",
    "KugouMusicClient": "https://www.kugou.com/",
    "SodaMusicClient": "https://music.douyin.com/",
    "BodianMusicClient": "https://music.bodian.com/",
}


def playable_headers(si: SongInfo) -> dict[str, str]:
    """直链请求头：先用手上的，缺 Referer 按源补一个。"""
    headers = dict(si.default_download_headers or {})
    if not any(k.lower() == "user-agent" for k in headers):
        headers["User-Agent"] = _UA
    if not any(k.lower() == "referer" for k in headers):
        referer = _SOURCE_REFERERS.get(si.source)
        if referer:
            headers["Referer"] = referer
    return headers


def ensure_song(key: str, keyword: str | None = None) -> SongInfo | None:
    """内存里没有这首歌就按 (源, 关键词) 重搜一次。缓存命中时内存里是空的。"""
    si = recall(key)
    if si is not None or not keyword or "|" not in key:
        return si
    source = key.split("|", 1)[0]
    try:
        search_source(source, keyword, use_cache=False)
    except Exception:  # 重搜失败就当没有
        return None
    return recall(key)


def remote_for(key: str, keyword: str | None = None) -> tuple[str, dict[str, str], dict[str, str]] | None:
    """试听用：返回 (url, headers, cookies)。"""
    si = ensure_song(key, keyword)
    if si is None:
        return None
    url = si.download_url if isinstance(si.download_url, str) else None
    if not url:
        return None
    return url, playable_headers(si), dict(si.default_download_cookies or {})


# ----------------------------------------------------------------- 歌单解析
_PLAYLIST_HINTS = (
    ("music.163.com", "NeteaseMusicClient"),
    ("163cn.tv", "NeteaseMusicClient"),
    ("y.qq.com", "QQMusicClient"),
    ("c6.y.qq.com", "QQMusicClient"),
    ("i.y.qq.com", "QQMusicClient"),
    ("kugou.com", "KugouMusicClient"),
    ("kuwo.cn", "KuwoMusicClient"),
    ("migu.cn", "MiguMusicClient"),
    ("music.91q.com", "QianqianMusicClient"),
    ("bilibili.com", "BilibiliMusicClient"),
    ("youtube.com", "YoutubeMusicClient"),
    ("spotify.com", "SpotifyMusicClient"),
    ("bodian.net", "BodianMusicClient"),
)


def _playlist_sources(url: str) -> list[str]:
    low = url.lower()
    first = [src for hint, src in _PLAYLIST_HINTS if hint in low]
    out: list[str] = []
    for src in first + list(DEFAULT_SOURCES):
        if src not in out:
            out.append(src)
    return out


def parse_playlist(url: str, timeout: int = 60) -> dict[str, Any]:
    """按链接域名优先挑源解析歌单，失败再退回默认源，返回 {count, songs, source}。"""
    from concurrent.futures import ThreadPoolExecutor
    from concurrent.futures import TimeoutError as FutTimeout

    url = (url or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("歌单链接要以 http(s):// 开头")
    errors: list[str] = []
    for source in _playlist_sources(url):
        client = client_for(source)
        with ThreadPoolExecutor(max_workers=1) as ex:
            future = ex.submit(client.parseplaylist, url, request_overrides={})
            try:
                infos = future.result(timeout=timeout) or []
            except FutTimeout:
                errors.append(f"{source}: 解析超时")
                continue
            except Exception as err:  # noqa: BLE001
                errors.append(f"{source}: {err}")
                continue
        songs: list[dict[str, Any]] = []
        for si in infos:
            if not isinstance(si, SongInfo):
                continue
            remember(si)
            item = song_to_dict(si)
            songs.append({"name": item.get("name"), "singers": item.get("singers") or [], "key": item.get("key")})
        if songs:
            return {"count": len(songs), "songs": songs, "source": source}
    detail = "；".join(errors[-3:]) or "没有可用音源"
    raise RuntimeError(f"没能解析这个歌单链接（{detail}）")
