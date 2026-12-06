#!/usr/bin/env bash
# MCSM 实例的启动脚本：直接 exec，保证进程号就是 MCSM 托管的那个。
# 入口是 deploy/serve.py：自己建双栈 socket（IPv6 :: + IPv4 映射），再交给 uvicorn。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

export MUSICDL_WEB_ROOT="$ROOT"

# 其余参数：外面显式给了才导出，没给就交给 config.json（库路径、端口、证书都在那里配）
for _k in MUSICDL_LIBRARY_DIR MUSICDL_PORT MUSICDL_HOST MUSICDL_TLS_CERT MUSICDL_TLS_KEY; do
  if [ -n "${!_k:-}" ]; then export "$_k"; fi
done

exec "$ROOT/.venv/bin/python" "$ROOT/deploy/serve.py"
