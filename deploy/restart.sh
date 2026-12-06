#!/usr/bin/env bash
# 开发期重启脚本：按端口找到旧进程干掉，再拉起来。
# 正式跑的时候由 MCSM 托管，不需要这个文件。
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${1:-8778}"
cd "$ROOT"

PID="$(ss -lntp 2>/dev/null | awk -v p=":${PORT}" '$4 ~ p {print}' | grep -oE 'pid=[0-9]+' | head -1 | cut -d= -f2)"
if [ -n "${PID:-}" ]; then
  echo "stopping old server pid=$PID"
  kill "$PID" 2>/dev/null
  for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$PID" 2>/dev/null || break; sleep 0.5; done
  kill -9 "$PID" 2>/dev/null || true
fi

nohup .venv/bin/uvicorn backend.app:app --host 0.0.0.0 --port "$PORT" --workers 1 >> logs/server.log 2>&1 &
echo "started, waiting..."
for _ in $(seq 1 30); do
  if curl -sf -m 2 "http://127.0.0.1:${PORT}/api/health" >/dev/null; then echo "up: $(curl -s -m 2 http://127.0.0.1:${PORT}/api/health)"; exit 0; fi
  sleep 1
done
echo "FAILED to start"; tail -20 logs/server.log; exit 1
