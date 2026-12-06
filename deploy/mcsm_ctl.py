"""MCSM daemon 控制小工具（只依赖标准库）：重启/启动/停止 musicdl-web 实例。

面板的 HTTP API 里没有 start/stop 路由，这些动作走 daemon 的 socket.io 事件，
所以这里直接连 daemon（默认 https://127.0.0.1:24444，key 从 daemon 配置里读）。

用法：
  MCSM_INSTANCE=<uuid> python3 deploy/mcsm_ctl.py restart   # 重启指定实例
  python3 deploy/mcsm_ctl.py open|stop|status
  MCSM_DAEMON=https://127.0.0.1:24444 MCSM_INSTANCE=<uuid> python3 ...
"""

from __future__ import annotations

import json
import os
import ssl
import sys
import time
import urllib.request

DAEMON = os.environ.get("MCSM_DAEMON", "https://127.0.0.1:24444")
INSTANCE = os.environ.get("MCSM_INSTANCE", "").strip()
KEY_FILE = os.environ.get("MCSM_KEY_FILE", "/opt/mcsmanager/daemon/data/Config/global.json")

_ctx = ssl.create_default_context()
_ctx.check_hostname = False
_ctx.verify_mode = ssl.CERT_NONE


def _key() -> str:
    with open(KEY_FILE, "r", encoding="utf-8") as fp:
        return json.load(fp)["key"]


def _post(url: str, data: str) -> str:
    req = urllib.request.Request(url, data=data.encode(), method="POST")
    return urllib.request.urlopen(req, context=_ctx, timeout=8).read().decode()


def _get(url: str, timeout: int = 4) -> str | None:
    try:
        return urllib.request.urlopen(url, context=_ctx, timeout=timeout).read().decode()
    except Exception:
        return None


def connect() -> tuple[str, str]:
    key = _key()
    raw = urllib.request.urlopen(DAEMON + "/socket.io/?EIO=4&transport=polling", context=_ctx, timeout=10).read().decode()
    sid = json.loads(raw[1:])["sid"]
    q = DAEMON + "/socket.io/?EIO=4&transport=polling&sid=" + sid
    _post(q, "40")
    _get(q)
    _post(q, '42["auth",{"data":"%s"}]' % key)
    _get(q)
    return q, key


def emit(q: str, event: str, data: dict, timeout: int = 10):
    _post(q, "42" + json.dumps([event, {"uuid": None, "data": data}], ensure_ascii=False))
    time.sleep(0.6)
    raw = _get(q, timeout)
    try:
        return json.loads(raw[2:])[1].get("data")
    except Exception:
        return raw


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    uuid = sys.argv[2] if len(sys.argv) > 2 else INSTANCE
    q, _ = connect()

    if action in ("restart", "open", "stop"):
        if not uuid:
            print("缺少实例 uuid：用 MCSM_INSTANCE=<uuid> 或第二个参数指定", file=sys.stderr)
            return 2
        event = {"restart": "instance/restart", "open": "instance/open", "stop": "instance/stop"}[action]
        payload = {"instanceUuids": [uuid]} if action != "open" else {"instanceUuids": [uuid], "disableResponse": False}
        print(json.dumps(emit(q, event, payload, 15), ensure_ascii=False)[:400])
        return 0

    if action == "status":
        data = emit(q, "instance/overview", {}, 6)
        if isinstance(data, list):
            for item in data:
                print(item.get("instanceUuid", "")[:8], "started=%s" % item.get("started"), "status=%s" % item.get("status"))
        else:
            print(data)
        return 0

    print("用法: mcsm_ctl.py restart|open|stop|status [uuid]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
