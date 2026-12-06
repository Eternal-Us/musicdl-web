#!/usr/bin/env python3
"""把 frontend/ 打包成 GitHub Pages 可用的静态演示目录。

用法：
    python3 tools/build_demo.py [输出目录]

做的事：复制 frontend/、给每张页面插入 js/demo.js（演示数据层）、加 .nojekyll。
产物可以直接推到 gh-pages 分支。
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "frontend"
TAG = '<script src="js/demo.js?v=1"></script>'


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "demo"
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SRC, out)

    pages = sorted(out.glob("*.html"))
    for page in pages:
        html = page.read_text(encoding="utf-8")
        if TAG in html:
            continue
        if "<head>" in html:
            html = html.replace("<head>", f"<head>\n  {TAG}", 1)
        else:
            html = TAG + "\n" + html
        page.write_text(html, encoding="utf-8")

    (out / ".nojekyll").write_text("", encoding="utf-8")
    total = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"demo 目录: {out}")
    print(f"页面: {', '.join(p.name for p in pages)}")
    print(f"体积: {total / 1024 / 1024:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
