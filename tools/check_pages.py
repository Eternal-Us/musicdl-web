"""页面冒烟检查：三个页面能打开、状态栏是「就绪」、没有 JS 报错。

用法：
    .venv/bin/python tools/check_pages.py --base https://127.0.0.1:8778
    .venv/bin/python tools/check_pages.py --base https://music.example.com:8778 --shot /tmp/shots
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

PAGES = ["/", "/playlists.html", "/downloads.html"]
CHROME = "/root/.cache/ms-playwright/chromium_headless_shell-1200/chrome-headless-shell-linux64/chrome-headless-shell"


async def check(base: str, shot_dir: Path | None, viewport: tuple[int, int]) -> int:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("需要 playwright：.venv/bin/pip install -r requirements-dev.txt", file=sys.stderr)
        return 2

    failed = 0
    async with async_playwright() as p:
        launch = {"args": ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]}
        if Path(CHROME).is_file():
            launch["executable_path"] = CHROME
        browser = await p.chromium.launch(**launch)
        ctx = await browser.new_context(
            viewport={"width": viewport[0], "height": viewport[1]},
            ignore_https_errors=True,
        )
        for path in PAGES:
            page = await ctx.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: m.type == "error" and errors.append(m.text[:100]))
            await page.goto(base + path, wait_until="networkidle")
            await page.wait_for_timeout(1500)
            status = (await page.text_content("#statusText") or "").strip()
            ok = status.startswith("就绪") and not errors
            print(f"{path:20} {status or '-':28} {'OK' if ok else 'FAIL'} {errors[:2] if errors else ''}")
            if not ok:
                failed += 1
            if shot_dir:
                shot_dir.mkdir(parents=True, exist_ok=True)
                name = (path.strip("/") or "index").replace("/", "_")
                await page.screenshot(path=str(shot_dir / f"{name}.png"))
            await page.close()
        await browser.close()
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://127.0.0.1:8778")
    ap.add_argument("--shot", type=Path, default=None)
    ap.add_argument("--viewport", default="1280x900")
    args = ap.parse_args()
    w, _, h = args.viewport.partition("x")
    return asyncio.run(check(args.base.rstrip("/"), args.shot, (int(w), int(h or 900))))


if __name__ == "__main__":
    raise SystemExit(main())
