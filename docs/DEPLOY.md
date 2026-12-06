# 部署

目标机：`<web 节点 IP>`（Ubuntu 24.04），项目目录 `/opt/musicdl-web`。

## 一次性准备

```bash
# 系统依赖
apt-get install -y python3-venv nfs-common ffmpeg

# 代码落地
tar xzf web.tgz -C /opt/musicdl-web
cd /opt/musicdl-web
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 音乐库（fnOS 的 <音乐库目录，例如 /vol1/1000/music/musicdl>）
grep -q fnos-music /etc/fstab || echo '<NAS IP>:<音乐库目录，例如 /vol1/1000/music/musicdl> /mnt/fnos-music nfs rw,soft,timeo=100,retrans=2,_netdev,nofail 0 0' >> /etc/fstab
mkdir -p /mnt/fnos-music && mount -a
```

fnOS 侧 `/etc/exports` 需要一行：

```
<音乐库目录，例如 /vol1/1000/music/musicdl> <web 节点 IP>(rw,sync,no_subtree_check,all_squash,anonuid=1000,anongid=1001)
```

## MCSM 实例

面板（`https://<web 节点 IP>:23333`）里新建「通用实例」，或直接调面板 API：

| 项 | 值 |
| --- | --- |
| 昵称 | `musicdl-web` |
| 启动命令 | `bash /opt/musicdl-web/deploy/run.sh` |
| 工作目录 | `/opt/musicdl-web` |
| 类型 | universal |
| 端口 | 8778 |
| 自动启动 / 自动重启 | 开 |

实例 uuid 从面板实例列表里取，脚本里用 `MCSM_INSTANCE` 环境变量传入。

启停不走面板 HTTP（面板没有 start/stop 路由），用 socket.io 直连 daemon：

```bash
.venv/bin/python deploy/mcsm_ctl.py status
.venv/bin/python deploy/mcsm_ctl.py restart
```

`deploy/run.sh` 会 `exec` 到 `deploy/serve.py`，所以 MCSM 托管的进程号就是 python 本身，停实例即停服务。

## 证书

`certs/fullchain.pem` + `certs/privkey.pem` 存在就自动启用 HTTPS（缺失则 HTTP）。
用证书工具自动续期时，前置/后置命令填：

```bash
# 前置
mkdir -p /opt/musicdl-web/certs; cp -f /opt/musicdl-web/certs/fullchain.pem /opt/musicdl-web/certs/fullchain.prev.pem 2>/dev/null || true

# 后置
bash /opt/musicdl-web/deploy/reload-cert.sh
```

`reload-cert.sh` 会校验证书与私钥是否配对、改好属主与权限、重启实例、轮询 `/api/health`。

域名只有 AAAA 记录时，服务必须监听 `::`（双栈），纯 IPv4 网络访问不到。

## 飞牛歌单同步

飞牛音乐只读展示，不写回。同步方式是定时把歌单导出成 JSON，服务端从 NFS 读取：

```bash
# fnOS 上
install -m755 fnos-playlists-export.py /usr/local/bin/fnos-playlists-export.py
install -m644 fnos-playlists.cron /etc/cron.d/fnos-playlists
```

导出文件：`<音乐库目录，例如 /vol1/1000/music/musicdl>/.fnos-playlists.json`，每 5 分钟刷新一次。

## 日常操作

```bash
cd /opt/musicdl-web
bash deploy/restart.sh                 # 不动实例，直接按端口重启
.venv/bin/python deploy/mcsm_ctl.py restart   # 走 MCSM 重启
tail -f data/musicdl.log               # musicdl 的日志
```

静态页面改动不用重启（每次请求都从磁盘读）；`backend/` 改动需要重启。
