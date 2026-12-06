#!/usr/bin/env bash
# MCSM 实例的启动脚本：直接 exec，保证进程号就是 MCSM 托管的那个。
# 入口是 deploy/serve.py：自己建双栈 socket（IPv6 :: + IPv4 映射），再交给 uvicorn。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

export MUSICDL_WEB_ROOT="$ROOT"
export MUSICDL_LIBRARY_DIR="${MUSICDL_LIBRARY_DIR:-/mnt/fnos-music}"
export MUSICDL_PORT="${MUSICDL_PORT:-8778}"

# 监听地址默认 IPv6 通配 ::（双栈，IPv4 走 v4-mapped 也能进）
export MUSICDL_HOST="${MUSICDL_HOST:-::}"
# 证书放这里；两个文件都在就自动走 https，缺了退回 http
export MUSICDL_TLS_CERT="${MUSICDL_TLS_CERT:-$ROOT/certs/fullchain.pem}"
export MUSICDL_TLS_KEY="${MUSICDL_TLS_KEY:-$ROOT/certs/privkey.pem}"

exec "$ROOT/.venv/bin/python" "$ROOT/deploy/serve.py"
