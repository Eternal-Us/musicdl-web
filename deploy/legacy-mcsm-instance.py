#!/usr/bin/env python3
"""在 MCSM 里登记一个 musicdl-web 实例（写 InstanceConfig，重启 daemon 后生效）。

用法（在 web 节点上）：
    python3 /opt/musicdl-web/deploy/mcsm-instance.py             # 创建/更新
    python3 /opt/musicdl-web/deploy/mcsm-instance.py --print     # 只打印将要写入的配置
    python3 /opt/musicdl-web/deploy/mcsm-instance.py --remove    # 删掉

实例和市场里的 "MC监控面板" 同一个套路：type=universal、cwd 指向项目目录、
启动命令跑 deploy/run.sh，eventTask.autoStart/autoRestart 打开，
这样 MCSM 面板和 systemd 重启后都会自动把服务拉起来。
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

CONFIG_DIR = Path("/opt/mcsmanager/daemon/data/InstanceConfig")
GLOBAL_INSTANCE = "global0001.json"
NICKNAME = "musicdl-web"
ROOT = "/opt/musicdl-web"
PORT = 8778


def find_existing() -> Path | None:
    for path in CONFIG_DIR.glob("*.json"):
        if path.name == GLOBAL_INSTANCE:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("nickname") == NICKNAME:
            return path
    return None


def template() -> dict:
    return {
        "nickname": NICKNAME,
        "startCommand": f"bash {ROOT}/deploy/run.sh",
        "stopCommand": "^c",
        "stopTimeout": 0,
        "cwd": ROOT,
        "ie": "utf8",
        "oe": "utf8",
        "createDatetime": 0,
        "lastDatetime": 0,
        "type": "universal",
        "tag": ["music"],
        "endTime": 0,
        "fileCode": "utf8",
        "processType": "general",
        "updateCommand": "",
        "runAs": "",
        "crlf": 1,
        "category": 0,
        "basePort": PORT,
        "enableRcon": False,
        "rconPassword": "",
        "rconPort": 0,
        "rconIp": "",
        "actionCommandList": [],
        "terminalOption": {"haveColor": False, "pty": True, "ptyWindowCol": 164, "ptyWindowRow": 40},
        "eventTask": {"autoStart": True, "autoRestart": True, "autoRestartMaxTimes": -1, "ignore": True},
        "java": {"id": ""},
        "docker": {
            "updateCommandImage": "HOST",
            "containerName": "",
            "image": "",
            "uploadSpeedLimit": 0,
            "downloadSpeedLimit": 0,
            "ports": [],
            "extraVolumes": [],
            "capAdd": [],
            "capDrop": [],
            "devices": [],
            "privileged": False,
            "memory": 0,
            "networkMode": "bridge",
            "networkAliases": [],
            "cpusetCpus": "",
            "cpuUsage": 0,
            "maxSpace": 0,
            "io": 0,
            "network": 0,
            "workingDir": "/data",
            "env": [],
            "changeWorkdir": True,
            "labels": [],
            "gpuEnabled": False,
            "gpuCount": -1,
            "gpuDeviceIds": [],
            "gpuDriver": "nvidia",
            "deviceReadBps": [],
            "deviceWriteBps": [],
        },
        "pingConfig": {"ip": "", "port": PORT, "type": 1},
        "extraServiceConfig": {"openFrpTunnelId": "", "openFrpToken": ""},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--print", action="store_true", help="只打印配置，不写文件")
    ap.add_argument("--remove", action="store_true", help="删除实例配置")
    args = ap.parse_args()

    if not CONFIG_DIR.is_dir():
        print(f"找不到 MCSM 实例目录：{CONFIG_DIR}", file=sys.stderr)
        return 1

    existing = find_existing()
    if args.remove:
        if not existing:
            print("没有找到 musicdl-web 实例")
            return 0
        existing.unlink()
        print(f"已删除 {existing}")
        print("重启 mcsm-daemon 后生效：systemctl restart mcsm-daemon")
        return 0

    data = template()
    if existing:
        try:
            old = json.loads(existing.read_text(encoding="utf-8"))
            data["createDatetime"] = old.get("createDatetime") or 0
        except Exception:
            pass
        target = existing
    else:
        target = CONFIG_DIR / f"{uuid.uuid4().hex}.json"

    if args.print:
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return 0

    target.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已写入 {target}")
    print("重启 mcsm-daemon 后生效：systemctl restart mcsm-daemon")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
