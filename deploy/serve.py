"""启动入口：显式建一个双栈监听 socket（IPv6 :: + IPv4 映射），再交给 uvicorn。

uvicorn 自己的 bind_socket 建 AF_INET6 socket 时不显式关闭 IPV6_V6ONLY，
在这台机器上实测只监听 IPv6、IPv4 连不上；这里自己 setsockopt(V6ONLY, 0) 后
把 socket 直接塞给 uvicorn.Config，保证 v4/v6 都能进。

用法：.venv/bin/python deploy/serve.py            # 读 settings / 环境变量
"""

from __future__ import annotations

import os
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MUSICDL_WEB_ROOT", str(ROOT))

import uvicorn  # noqa: E402

from backend.core.settings import settings  # noqa: E402


def make_socket(host: str, port: int) -> socket.socket:
    if host in ("0.0.0.0", ""):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host or "0.0.0.0", port))
        return sock

    sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    except OSError:
        pass
    sock.bind((host, port))
    return sock


def main() -> None:
    host = settings.host
    port = settings.port
    try:
        sock = make_socket(host, port)
    except OSError as exc:
        print(f"[serve] 无法监听 [{host}]:{port} -> {exc}", flush=True)
        raise SystemExit(1)
    sock.listen(2048)

    ssl_args = {}
    if settings.tls_ready:
        ssl_args = {"ssl_certfile": str(settings.tls_cert), "ssl_keyfile": str(settings.tls_key)}
    scheme = "https" if ssl_args else "http"

    print(f"[serve] {scheme} 双栈监听 [{host}]:{port}  cert={ssl_args.get('ssl_certfile', '-')}", flush=True)

    config = uvicorn.Config(
        "backend.app:app",
        host=host,
        port=port,
        workers=1,
        log_level="info",
        access_log=False,
        **ssl_args,
    )
    # 直接把建好的 socket 交给 uvicorn（官方 sockets 参数），不让它自己 bind
    uvicorn.Server(config).run(sockets=[sock])


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
