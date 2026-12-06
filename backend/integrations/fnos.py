"""fnOS 飞牛音乐联动。

现在的落库方式是「写进音乐库目录 + 飞牛音乐自己索引」：
- 目标目录是 settings.library_dir（默认 /mnt/fnos-music，NFS 挂到 NAS 的音乐库）；
- 前提是飞牛音乐里已经把这个目录加成了一个音乐库（App 内 inotify 会自己扫）。

也可以调它的 HTTP API 强制扫描（unix socket /var/run/trim_music.socket，
基址 /music/api/v1，需要 token），但拿 token 要飞牛账号密码，
所以 0.1 版先不做，留出接口位。
"""

from __future__ import annotations

import logging
from pathlib import Path

from backend.core.settings import settings

log = logging.getLogger("musicdl.fnos")


def library_ready() -> bool:
    """音乐库目录是否可写（NFS 挂载正常）。"""
    try:
        settings.library_dir.mkdir(parents=True, exist_ok=True)
        probe = settings.library_dir / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except Exception as exc:
        log.warning("音乐库目录不可写 %s: %s", settings.library_dir, exc)
        return False


def notify_new_file(path: str | Path) -> None:
    """留给以后接 scan API；现在飞牛音乐靠 inotify 自己发现。"""
    log.info("新文件入库: %s", path)
