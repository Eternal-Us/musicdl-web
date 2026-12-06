#!/usr/bin/env bash
# 一条命令发布 GitHub Pages 演示：构建 build/demo，再强推到 gh-pages 分支。
#
#   bash tools/publish_demo.sh              # 推到当前仓库的 origin
#   bash tools/publish_demo.sh <git 地址>    # 推到指定仓库
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/build/demo"
REMOTE="${1:-$(git -C "$ROOT" remote get-url origin)}"
NAME="$(git -C "$ROOT" config user.name || echo musicdl-web)"
MAIL="$(git -C "$ROOT" config user.email || echo musicdl-web@users.noreply.github.com)"

python3 "$ROOT/tools/build_demo.py" "$OUT"

cd "$OUT"
rm -rf .git
git init -q -b gh-pages
git add -A
git -c "user.name=$NAME" -c "user.email=$MAIL" commit -qm "演示站点：$(date '+%Y-%m-%d %H:%M')"
git push -f "$REMOTE" gh-pages

echo "已推送 gh-pages，Pages 构建通常 20-60 秒后生效。"
