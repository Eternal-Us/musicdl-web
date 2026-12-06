"""歌单链接 → 歌名清单（只取标题，不解析下载地址）。

musicdl 自带的 parseplaylist 会把歌单里每首歌都解析成可下载的 SongInfo，
网易云一个 200 首的榜单要跑十几分钟，还会因为第三方解析接口超时失败。
这里对网易云直接调它的两个公开接口，几秒就能拿到全部"歌名 + 歌手"，
真正的音源解析留到用户点下载的时候，走正常的搜索链路。
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

import requests

from backend.core.musicdl_client import _UA

_NETEASE_HOSTS = ("music.163.com", "y.music.163.com", "163cn.tv")


class UnsupportedHost(ValueError):
    """不认识的歌单域名，交给 musicdl 慢慢试。"""


def netease_playlist_id(url: str) -> str | None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not any(h in host for h in _NETEASE_HOSTS):
        return None
    for chunk in (parsed.query, parsed.fragment):
        ids = parse_qs(chunk).get("id") or []
        if ids and str(ids[0]).isdigit():
            return str(ids[0])
    found = re.search(r"playlist/(\d+)", parsed.path or "")
    if found:
        return found.group(1)
    found = re.search(r"(\d{5,})", url)
    return found.group(1) if found else None


def _singers(song: dict) -> str:
    artists = song.get("artists") or song.get("ar") or []
    names = [str((a or {}).get("name") or "").strip() for a in artists]
    return " / ".join([n for n in names if n])


def harvest_netease(url: str, limit: int = 300) -> dict:
    pid = netease_playlist_id(url)
    if not pid:
        raise UnsupportedHost("不是网易云歌单链接")
    session = requests.Session()
    session.headers.update({"User-Agent": _UA, "Referer": "https://music.163.com/"})

    resp = session.post("https://music.163.com/api/v6/playlist/detail", data={"id": pid}, timeout=20)
    resp.raise_for_status()
    playlist = (resp.json() or {}).get("playlist") or {}
    if not playlist:
        raise ValueError("网易云没有返回歌单内容（可能是私密歌单或需要登录）")

    title = str(playlist.get("name") or f"playlist-{pid}").strip()
    ids: list[str] = []
    for item in playlist.get("trackIds") or []:
        tid = str((item or {}).get("id") or "").strip()
        if tid.isdigit():
            ids.append(tid)
    ids = ids[: max(1, limit)]

    tracks: list[dict[str, str]] = []
    for start in range(0, len(ids), 100):
        chunk = ids[start : start + 100]
        detail = session.get(
            "https://music.163.com/api/song/detail",
            params={"ids": "[" + ",".join(chunk) + "]"},
            timeout=30,
        )
        detail.raise_for_status()
        for song in (detail.json() or {}).get("songs") or []:
            name = str(song.get("name") or "").strip()
            if not name:
                continue
            album = ((song.get("album") or song.get("al") or {}).get("name") or "").strip()
            tracks.append({"name": name, "singers": _singers(song), "album": album})
        if len(tracks) >= limit:
            break

    if not tracks:
        raise ValueError("歌单里没有解析出歌曲")
    return {"title": title, "source": "NeteaseMusicClient", "tracks": tracks[:limit], "count": len(tracks[:limit])}


def harvest(url: str, limit: int = 300) -> dict:
    """目前只对网易云做了快速通道；其它域名抛 UnsupportedHost 让调用方回退。"""
    if netease_playlist_id(url):
        return harvest_netease(url, limit=limit)
    raise UnsupportedHost("暂不支持快速解析这个站点")
