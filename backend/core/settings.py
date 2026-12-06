"""运行期配置。

两种给法，环境变量优先：
1. 项目根目录的 config.json（和 mcpanel 一样的部署习惯）
2. MUSICDL_* 环境变量（MCSM 实例的启动参数里可以临时覆盖）
"""

import json
import os
from pathlib import Path


def _env_path(name: str, default: str) -> Path:
    return Path(os.environ.get(name, default)).expanduser()


class Settings:
    def __init__(self) -> None:
        self.root = _env_path("MUSICDL_WEB_ROOT", "/opt/musicdl-web")
        cfg = self._load_config(self.root / "config.json")
        self._cfg = cfg
        self.data_dir = self.root / "data"
        self.tmp_dir = self.data_dir / "tmp"
        self.search_tmp = self.tmp_dir / "search"
        self.download_tmp = self.tmp_dir / "downloads"
        self.db_path = _env_path("MUSICDL_DB", str(self.data_dir / "musicdl.db"))
        # 下载完成后落库的位置（fnOS 音乐库目录，NFS 挂载点）
        self.library_dir = _env_path("MUSICDL_LIBRARY_DIR", "/mnt/fnos-music")
        # 监听地址：默认 IPv6 通配 ::（Linux 双栈，同时接受 IPv4）
        self.host = os.environ.get("MUSICDL_HOST", str(cfg.get("bind", "::")))
        self.port = int(os.environ.get("MUSICDL_PORT", cfg.get("port", 8778)))
        # TLS 证书：默认放在 项目根/certs/，由 deploy/run.sh 检测后启用 https
        self.tls_cert = _env_path("MUSICDL_TLS_CERT", str(self.root / "certs" / "fullchain.pem"))
        self.tls_key = _env_path("MUSICDL_TLS_KEY", str(self.root / "certs" / "privkey.pem"))
        self.tls_ready = self.tls_cert.is_file() and self.tls_key.is_file()
        # 每个源返回条数
        self.search_size = int(os.environ.get("MUSICDL_SEARCH_SIZE", cfg.get("search_size", 10)))
        # 单一源搜索超时（秒），超时直接放弃该源
        self.source_timeout = int(os.environ.get("MUSICDL_SOURCE_TIMEOUT", cfg.get("source_timeout", 90)))
        # 搜索结果缓存时间（秒）
        self.cache_ttl = int(os.environ.get("MUSICDL_CACHE_TTL", cfg.get("cache_ttl", 1800)))
        # 并发下载任务数（2G 内存的机器别开大）
        self.max_downloads = int(os.environ.get("MUSICDL_MAX_DOWNLOADS", cfg.get("max_downloads", 2)))
        self.playlist_limit = int(self._get("MUSICDL_PLAYLIST_LIMIT", "playlist_limit", 300))
        # 静态页面目录（免构建，直接是这个仓库里的 frontend/）
        self.frontend_dir = Path(os.environ.get("MUSICDL_FRONTEND_DIR", str(self.root / "frontend"))).expanduser()

    def _get(self, env_name: str, cfg_key: str, default):
        if env_name in os.environ:
            return os.environ[env_name]
        return self._cfg.get(cfg_key, default)

    @staticmethod
    def _load_config(path: Path) -> dict:
        try:
            return json.loads(path.read_text(encoding="utf-8")) or {}
        except FileNotFoundError:
            return {}
        except Exception:
            return {}

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.tmp_dir, self.search_tmp, self.download_tmp):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
