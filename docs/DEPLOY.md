# 部署

先试一键脚本：`bash deploy/install.sh`。它把下面 0–3 节和 6 节的常规路径都做了
（装依赖、建虚拟环境、写配置、挂 systemd 或给出 MCSM 参数、健康检查），
只有 NAS 挂载和飞牛歌单需要你按第 5、7 节手工补。

想自己一步步来，或者脚本在你的发行版上跑不通，就按下面的顺序做。

常驻方式有两种，**选一种就行**：有 systemd 的机器用第一种，已经装了 MCSM 面板的用第二种。

---

## 0. 先确认环境

- 一台 Linux（Ubuntu 22.04+ / Debian 12 都验证过，其他发行版同理，把 `apt` 换成对应包管理器）
- 有 sudo 权限的账号
- 能出网：搜索、试听、下载全部依赖第三方平台接口，纯内网环境跑不起来
- 一个存歌的目录：本机磁盘、外挂硬盘、NFS 挂载的 NAS 都可以，后面只需要在 `config.json` 里写它的绝对路径

装系统依赖：

```bash
sudo apt update
sudo apt install -y python3-venv ffmpeg
```

`ffmpeg` 只有部分源（HLS 分片）和写入音频标签时会用到，不装也能跑，但建议装上。

---

## 1. 放代码、装依赖（手工）

放到哪都行，下面以 `/opt/musicdl-web` 为例：

```bash
sudo mkdir -p /opt/musicdl-web
sudo chown "$USER" /opt/musicdl-web

git clone https://github.com/Eternal-Us/musicdl-web.git /opt/musicdl-web
cd /opt/musicdl-web

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
# 国内网络慢就加：-i https://pypi.tuna.tsinghua.edu.cn/simple
```

`.venv` 会占 400–600MB，主要是 musicdl 的依赖，属正常。

---

## 2. 写配置

```bash
cd /opt/musicdl-web
cp config.example.json config.json
```

`config.json` 只放"这台机器才有"的东西，它不会被提交到仓库，`git pull` 也不会覆盖。

一般只需要改三处：

```json
{
  "bind": "::",
  "port": 8778,
  "library": "/srv/music"
}
```

- **`library`**：歌下完存这里，必须是绝对路径。目录不存在会自动创建。
- **`port`**：被占用就换一个，记得同步改防火墙规则。
- **`bind`**：默认 `::` 表示 IPv6/IPv4 双栈。如果你的机器没开 IPv6、或者只想监听 IPv4，改 `"0.0.0.0"`。反过来，如果域名只有 AAAA 记录（纯 IPv6），必须保持 `::`，否则外部访问不到。

其余参数（缓存时间、单源返回条数、并发下载数）一般不用动，含义见 README 的配置表。

---

## 3. 用 systemd 常驻

新建 `/etc/systemd/system/musicdl-web.service`：

```ini
[Unit]
Description=musicdl-web
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=musicdl
WorkingDirectory=/opt/musicdl-web
ExecStart=/opt/musicdl-web/.venv/bin/python /opt/musicdl-web/deploy/serve.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

把 `User=` 换成实际运行账号（要有 `library` 目录的写权限）。然后：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now musicdl-web
systemctl status musicdl-web        # 看是否 active (running)
journalctl -u musicdl-web -f        # 跟日志
```

以后改代码只要 `cd /opt/musicdl-web && git pull && sudo systemctl restart musicdl-web`。

> 注意：musicdl 内部有全局状态，`serve.py` 是**单进程**跑 uvicorn 的，不要改多 worker。

---

## 4. 或者用 MCSM 面板托管

面板地址形如 `https://<面板IP>:23333`，新建一个「通用实例（universal）」：

| 项 | 填什么 |
| --- | --- |
| 昵称 | `musicdl-web` |
| 启动命令 | `bash /opt/musicdl-web/deploy/run.sh` |
| 工作目录 | `/opt/musicdl-web` |
| 端口 | 8778（和 `config.json` 里一致） |
| 自动启动 / 自动重启 | 都打开 |

`deploy/run.sh` 最后会 `exec` 成 python 进程，所以面板里看到的进程号就是服务本身，停实例即停服务。

MCSM 面板的 HTTP API 没有启停路由，启停走 daemon 的 socket.io，仓库里带了个小工具：

```bash
cd /opt/musicdl-web

# 实例 uuid 在面板实例列表的 URL 或详情里能看到
export MCSM_INSTANCE=<你的实例uuid>

.venv/bin/python deploy/mcsm_ctl.py status    # 看状态
.venv/bin/python deploy/mcsm_ctl.py restart   # 重启
.venv/bin/python deploy/mcsm_ctl.py stop      # 停止
```

不想走面板，也可以直接按端口重启（两种托管方式都适用）：

```bash
bash deploy/restart.sh
```

---

## 5. 把 NAS 上的目录挂过来（可选）

如果歌要存到 NAS（比如 fnOS、群晖），把共享目录 NFS 挂到本机，再让 `library` 指向挂载点。

**NAS 侧**（以 fnOS 为例，编辑 `/etc/exports`）追加一行：

```
/vol1/1000/music/musicdl  <本机IP>(rw,sync,no_subtree_check,all_squash,anonuid=1000,anongid=1001)
```

然后 `exportfs -ra` 生效。`all_squash` 那组参数决定写进来的文件属主，要和你 NAS 上音乐应用的运行账号对得上，否则应用扫不到。

**本机侧**：

```bash
sudo apt install -y nfs-common
sudo mkdir -p /mnt/music

# 先手动挂一次，确认能写
sudo mount -t nfs -o rw,soft,timeo=100,retrans=2 <NAS IP>:/vol1/1000/music/musicdl /mnt/music
touch /mnt/music/.write-test && rm /mnt/music/.write-test

# 没问题再写进 fstab，开机自动挂
echo '<NAS IP>:/vol1/1000/music/musicdl /mnt/music nfs rw,soft,timeo=100,retrans=2,_netdev,nofail 0 0' | sudo tee -a /etc/fstab
```

`_netdev` 表示等网络就绪再挂，`nofail` 表示挂不上也不阻塞开机。之后把 `config.json` 的 `library` 改成 `/mnt/music`。

---

## 6. HTTPS

程序自己就能终止 TLS，不需要 nginx：

1. 把证书放到 `/opt/musicdl-web/certs/fullchain.pem` 和 `/opt/musicdl-web/certs/privkey.pem`
2. 重启服务

两个文件都在就自动走 HTTPS，缺一个就回落 HTTP，配置文件不用改（路径要换就改 `config.json` 的 `tls_cert` / `tls_key`）。

证书续期如果用的是带「前置/后置命令」的工具（宝塔、acme.sh 之类），这样填：

```bash
# 前置命令
mkdir -p /opt/musicdl-web/certs; cp -f /opt/musicdl-web/certs/fullchain.pem /opt/musicdl-web/certs/fullchain.prev.pem 2>/dev/null || true

# 后置命令
bash /opt/musicdl-web/deploy/reload-cert.sh
```

`reload-cert.sh` 会校验证书和私钥是否配对、改好属主权限、重启服务，最后轮询 `/api/health` 确认起来了。

> 已有 nginx 反代的话，把 `config.json` 的 `bind` 改成 `127.0.0.1`，让 nginx 转发到 `127.0.0.1:8778` 也可以。

---

## 7. 读取飞牛音乐的现有歌单（可选）

飞牛音乐的歌单存在它自己的 SQLite 里，这边只读展示、不写回。做法是定时导出成 JSON，服务从挂载点读：

**NAS 上**：

```bash
install -m755 deploy/fnos/fnos-playlists-export.py /usr/local/bin/fnos-playlists-export.py
install -m644 deploy/fnos/fnos-playlists.cron /etc/cron.d/fnos-playlists
```

导出脚本要告诉它数据库和输出位置，编辑 `/etc/cron.d/fnos-playlists` 里的环境变量：

```
FNOS_MUSIC_DB=/usr/local/apps/@appdata/trim.music/db
FNOS_PLAYLISTS_OUT=/vol1/1000/music/musicdl/.fnos-playlists.json
```

每 5 分钟刷一次，页面上「飞牛歌单」那块就是读这个文件。没配也不影响其他功能，只是那块是空的。

---

## 8. 用 Docker 跑（可选）

不想在宿主机装 Python 的话：

```bash
cd deploy
mkdir -p data certs
sudo chown -R 1000:1001 data certs
MUSIC_DIR=/vol1/1000/music docker compose up -d
```

- 容器内 uid/gid 默认 1000（构建参数 `UID/GID`，`docker compose build --build-arg UID=...`），和 NFS 的 `all_squash` 对得上。**`data`、`certs` 和 `MUSIC_DIR` 三处宿主机目录的属主都要是 1000:1001**，否则容器启动就会报 `PermissionError: '/app/data/tmp'`。
- `MUSIC_DIR` 是宿主音乐库路径，`./data` 存 SQLite 和日志，`./certs` 放证书（有证书自动 https）。
- 端口默认 8778，改 `APP_PORT`。
- 国内构建慢：`docker compose build --build-arg APT_MIRROR=mirrors.aliyun.com --build-arg PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple`。
- 升级：`docker compose build --pull && docker compose up -d`。

## 9. 日常维护

```bash
cd /opt/musicdl-web

git pull                        # 更新代码
bash deploy/restart.sh          # 或 systemctl restart musicdl-web

tail -f data/musicdl.log        # musicdl 自己的日志（搜歌/下载细节）
journalctl -u musicdl-web -f    # systemd 托管时看服务日志
ls data/                        # musicdl.db 是任务/歌单/缓存库，备份它就够了
```

- 改 `frontend/` 下的页面**不用重启**，刷新浏览器即可（静态文件每次请求都从磁盘读）。
- 改 `backend/` 下的 Python 代码需要重启。
- 想清空所有历史：停服务后删 `data/musicdl.db*`，重启会自动建新库。

---

## 常见问题

**浏览器打不开页面**
先 `ss -lntp | grep 8778` 确认在监听，再查防火墙：`sudo ufw allow 8778/tcp`。如果 bind 是 `::` 而你是从纯 IPv4 网络访问，确认 `sysctl net.ipv6.bindv6only` 为 0。

**搜索一直转圈或很慢**
各平台接口偶发风控，单源 45 秒超时后会跳下一个源。整轮都失败就换几个源、隔一会儿再试。缓存命中时几乎立即返回。

**下载失败，提示 403 / 空文件**
部分平台的直链要求带 Referer。`backend/core/musicdl_client.py` 里的 `_SOURCE_REFERERS` 维护了已知源，新增源可以照着补一条。

**下完了但飞牛音乐里看不到**
确认该目录在飞牛的「共享库」范围内、文件属主是 `1000:1001`（`ls -l` 看一下），飞牛是 inotify 自动索引，通常几秒内出现；没有就手动点一次扫描。

**内存不够 / 机器很小**
`config.json` 里把 `max_downloads` 调成 1。2G 内存的机器够跑，但别同时开浏览器和下载。
