"""运行期配置。

按优先级从高到低取：
1. `MUSICDL_*` 环境变量（适合在 MCSM 实例的启动参数里临时覆盖）
2. 项目根目录的 `config.json`（**不入版本控制**，每台机器自己维护）
3. `config.example.json` 里的默认值 / 代码里的默认值

所以"本机才有的东西"——音乐库路径、证书位置、端口——只写在 `config.json`，
`git pull` 永远碰不到它。
"""

import json
import os
from pathlib import Path


def _env_path(name: str, default: Path | str) -> Path:
    return Path(os.environ.get(name, str(default))).expanduser()


class Settings:
    def __init__(self) -> None:
        # 项目根：默认按本文件位置推导（backend/core/settings.py 的上两级），
        # 这样在任何目录下直接跑 deploy/serve.py 都能找到同级的 config.json
        _here = Path(__file__).resolve().parents[2]
        self.root = _env_path("MUSICDL_WEB_ROOT", _here)
        self._cfg = self._load_config(self.root / "config.json")

        # 数据目录：运行期生成的缓存、任务库、临时下载，全部在自己名下
        self.data_dir = _env_path("MUSICDL_DATA_DIR", self._get("data_dir", self.root / "data"))
        self.tmp_dir = self.data_dir / "tmp"
        self.search_tmp = self.tmp_dir / "search"
        self.download_tmp = self.tmp_dir / "downloads"
        self.db_path = _env_path("MUSICDL_DB", self._get("db", self.data_dir / "musicdl.db"))

        # 下载完成后落库的位置（NAS 音乐库，NFS 挂载点）
        self.library_dir = _env_path("MUSICDL_LIBRARY_DIR", self._get("library", str(self.root / "music")))

        # 监听地址：默认 IPv6 通配 ::（Linux 双栈，同时接受 IPv4）
        self.host = str(self._get("bind", "::"))
        self.port = self._get_int("port", 8778)

        # TLS 证书；两个文件都在才启用 https，否则跑 http
        self.tls_cert = _env_path("MUSICDL_TLS_CERT", self._get("tls_cert", self.root / "certs" / "fullchain.pem"))
        self.tls_key = _env_path("MUSICDL_TLS_KEY", self._get("tls_key", self.root / "certs" / "privkey.pem"))
        self.tls_ready = self.tls_cert.is_file() and self.tls_key.is_file()

        # 静态页面目录（免构建，直接是这个仓库里的 frontend/）
        self.frontend_dir = _env_path("MUSICDL_FRONTEND_DIR", self._get("frontend_dir", self.root / "frontend"))

        # 行为参数
        self.search_size = self._get_int("search_size", 10)  # 每个源返回条数
        self.source_timeout = self._get_int("source_timeout", 90)  # 单源搜索超时（秒）
        self.cache_ttl = self._get_int("cache_ttl", 1800)  # 搜索结果缓存时间（秒）
        self.max_downloads = self._get_int("max_downloads", 2)  # 并发下载数
        self.playlist_limit = self._get_int("playlist_limit", 300)  # 单个歌单最多导入多少首
        # 各音源的 cookies（可选）：{"QQMusicClient": "uin=...; qm_keyst=..."}，
        # 只是缓解限流，不写也能跑；放在 config.json 里，不入库
        self.cookies = self._get("cookies", {})
        # 单源参数覆盖（可选）：{"QQMusicClient": {"search_size_per_page": 3}}
        self.source_options = self._get("source_options", {})

    # --- 读取辅助 ---------------------------------------------------------
    def _get(self, cfg_key: str, default):
        return self._cfg.get(cfg_key, default)

    def _get_int(self, cfg_key: str, default: int) -> int:
        env_name = "MUSICDL_" + cfg_key.upper()
        raw = os.environ.get(env_name, self._cfg.get(cfg_key, default))
        try:
            return int(raw)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _load_config(path: Path) -> dict:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except Exception:
            return {}

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.tmp_dir, self.search_tmp, self.download_tmp):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
