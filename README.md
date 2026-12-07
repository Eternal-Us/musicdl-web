# 音流 · musicdl-web

音流是一个基于 [musicdl](https://pypi.org/project/musicdl/) 的音乐下载网页版，文件按 `歌手/歌名` 存入你的音乐库。挂在飞牛 NAS 上，下完就出现在飞牛音乐里。

- 想先看效果：<https://eternal-us.github.io/musicdl-web/>，静态演示。无实际功能
- 部署：[docs/DEPLOY.md](docs/DEPLOY.md)，或者直接用一键脚本（下面有）

## 能做什么

QQ、网易云、酷我、咪咕、酷狗、汽水、B 站、TIDAL、Spotify、Apple Music 这些都在里面，一次全搜，结果可以按无损、高品质、标准筛。

试听不用先下文件，后端把音频流转给浏览器。支持单首、多首首，也可以整张歌单一起；队列和历史分开两处看。

歌单可以先存：粘链接，或者一行一行写「歌名 - 歌手」，存成清单。飞牛音乐里已有的歌单能读出来，一键转成自己的清单。

文件在 `歌手/歌名.flac`，重名自动加序号，飞牛音乐会自己扫到。

## 怎么实现

后端 FastAPI + uvicorn，只跑一个进程（musicdl 里有全局状态，多 worker 会互相冲突）。前端是原生 HTML / CSS / ES module，没有构建步骤，后端直接托管。数据用 SQLite（WAL），存搜索缓存、下载任务、歌单和批次。

搜索、解析、下载基于 [musicdl](https://pypi.org/project/musicdl/) 

## 界面

页面用的是 **Lens 玻璃设计系统**：玻璃不是画出来的，是 WebGL 实时对身后的背景做折射采样——卡片边缘会把背后的网格和光斑推到一边，鼠标划过时高光跟着偏移，切换背景时玻璃里的颜色是"流"过去的，不是淡入淡出。

- **四套背景**：默认网格，加流光、日落、深海三套皮肤，右上角随时切换，程序生成而不是贴图。
- **深浅自适应**：深海是深色底，标题、按钮、筛选、标签整组换成浅色，不需要单独开暗色模式。
- **玻璃效果**：原生 HTML / CSS / ES module，没有框架和打包器，改完刷新即生效；无 WebGL 的浏览器自动回落到 CSS 玻璃。

三套背景：

**流光**

![流光背景](docs/screenshots/search-aurora.png)

**日落**

![日落背景](docs/screenshots/search-sunset.png)

**深海**

![深海背景](docs/screenshots/search-ocean.png)

多源并发搜索、音质筛选、内网代理试听；歌单「先存后下」；下载队列与历史分开看。

## 目录结构

```
musicdl-web/
├── backend/                 服务端
│   ├── app.py               入口：路由装配、静态目录、健康检查、启动清理
│   ├── api/                 路由层（薄，只做参数处理和返回）
│   │   ├── source.py        GET  /api/sources
│   │   ├── search.py        搜索 + SSE 流式搜索
│   │   ├── task.py          下载任务
│   │   ├── preview.py       试听（Range 透传）
│   │   └── playlist.py      歌单：保存、下载、批次、飞牛歌单
│   ├── core/                业务层
│   │   ├── settings.py      配置（config.json + MUSICDL_* 环境变量）
│   │   ├── db.py            SQLite（WAL）
│   │   ├── sources.py       音源目录与默认源
│   │   ├── musicdl_client.py musicdl 适配层（搜索、下载、试听地址、歌单解析）
│   │   ├── playlist_harvest.py 歌单链接快速抓取（网易云）
│   │   ├── tasks.py         下载任务线程池
│   │   └── batches.py       批量任务（歌单下载、文本导入）
│   └── integrations/
│       └── fnos.py          飞牛音乐库目录、歌单快照
├── frontend/                静态页面（直接是 web 根目录）
│   ├── index.html           搜索
│   ├── playlists.html       歌单
│   ├── downloads.html       下载队列与历史
│   ├── css/page.css
│   ├── js/{app,pl,dl,common}.js
│   └── design-system/       透镜玻璃设计系统（作者另一个项目 mcpanel 原样引入，见 NOTICE.md）
├── deploy/
│   ├── run.sh               MCSM 启动脚本
│   ├── serve.py             双栈 socket + uvicorn（IPv6/IPv4）
│   ├── restart.sh           按端口重启
│   ├── reload-cert.sh       换证书后校验并重启
│   ├── mcsm_ctl.py          MCSM daemon 控制（start/stop/restart/status）
│   └── fnos/                飞牛侧导出脚本与 cron
├── docs/
│   ├── API.md
│   └── DEPLOY.md
├── tools/
│   ├── check_pages.py       页面冒烟检查（playwright，可选）
│   ├── build_demo.py        生成 Pages 演示目录
│   └── publish_demo.sh      构建并推送 gh-pages
├── config.example.json      配置模板（复制成 config.json 再改）
├── requirements.txt
└── requirements-dev.txt
```

重新发布演示站点：`bash tools/publish_demo.sh`（构建 `build/demo` 并强推 `gh-pages`）。

改代码时注意：`api/` 只做协议转换，`core/` 不 import `api/`，`integrations/` 只跟外部系统打交道。
前端不引入框架和打包器，新增页面就是 `frontend/*.html` + `frontend/js/*.js`。

## 开始使用

**一键安装**（Debian / Ubuntu、RHEL 系、Arch 都可以）：

```bash
git clone https://github.com/Eternal-Us/musicdl-web.git
cd musicdl-web
bash deploy/install.sh
```

脚本分5步：安装目录、音乐库地址、选择端口、部署方式（systemd / MCSM / 只跑一次）、加密HTTPS。
装系统依赖、建虚拟环境、写 `config.json`、挂服务、健康检查都由它完成；已有 `config.json` 会先备份再合并，不会覆盖你改过的值。

```bash
bash deploy/install.sh --yes                    # 全部用默认值，不提问
bash deploy/install.sh --dry-run                # 只打印会做什么
bash deploy/install.sh --uninstall              # 停服务、删 unit，保留数据
bash deploy/install.sh --port 9000 --library /srv/music   # 常用参数
```

**Docker**（部署脚本之外的另一条路）：

```bash
cd deploy
mkdir -p data certs
sudo chown -R 1000:1001 data certs        # 容器里是 uid 1000，目录属主不对会写不进去
MUSIC_DIR=/srv/music docker compose up -d
```

镜像基于 `python:3.12-slim`，自带 ffmpeg，容器内以 uid 1000 运行；挂进来的音乐库目录属主也建议 `1000:1001`（NFS 的 `all_squash` 一般就是这个），证书文件要能被 uid 1000 读到。数据落在 `deploy/data`，证书放 `deploy/certs`（有 `fullchain.pem` + `privkey.pem` 就自动走 https）。国内构建慢的话加 `--build-arg APT_MIRROR=mirrors.aliyun.com --build-arg PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple`。

**手动安装**（想自己控制每一步）：

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt    # 慢就加 -i https://pypi.tuna.tsinghua.edu.cn/simple
cp config.example.json config.json           # 至少改 library
.venv/bin/python deploy/serve.py             # 看到 [serve] 监听 [::]:8778 就算起来了
```

浏览器打开 `http://<这台机器的IP>:8778`，搜一首歌试试。下完的文件按 `歌手/歌名.flac` 放进 `library`。
想常驻、开机自启、配 HTTPS，见 [docs/DEPLOY.md](docs/DEPLOY.md)。

## 配置

复制模板后按本机情况改，`config.json` 不纳入版本控制：

```bash
cp config.example.json config.json
```

取值优先级：`MUSICDL_*` 环境变量 > `config.json` > 代码默认值。

| 键 | 环境变量 | 默认 | 说明 |
| --- | --- | --- | --- |
| `bind` | `MUSICDL_HOST` | `::` | 监听地址，默认双栈 |
| `port` | `MUSICDL_PORT` | `8778` | 端口 |
| `library` | `MUSICDL_LIBRARY_DIR` | `<root>/music` | 音乐库目录，歌下完存这里 |
| `search_size` | `MUSICDL_SEARCH_SIZE` | `10` | 单源返回条数 |
| `source_timeout` | `MUSICDL_SOURCE_TIMEOUT` | `90` | 单源搜索超时 |
| `cache_ttl` | `MUSICDL_CACHE_TTL` | `1800` | 搜索缓存秒数 |
| `max_downloads` | `MUSICDL_MAX_DOWNLOADS` | `2` | 并发下载数 |
| `playlist_limit` | `MUSICDL_PLAYLIST_LIMIT` | `300` | 单歌单最多导入首数 |
| `tls_cert` | `MUSICDL_TLS_CERT` | `<root>/certs/fullchain.pem` | 证书链 |
| `tls_key` | `MUSICDL_TLS_KEY` | `<root>/certs/privkey.pem` | 私钥 |
| `data_dir` | `MUSICDL_DATA_DIR` | `<root>/data` | 缓存、任务库、临时文件 |
| `db` | `MUSICDL_DB` | `<data_dir>/musicdl.db` | SQLite 路径 |
| `frontend_dir` | `MUSICDL_FRONTEND_DIR` | `<root>/frontend` | 静态页面目录 |

其它：`MUSICDL_WEB_ROOT`（项目根，默认 `/opt/musicdl-web`）。

> `config.json`、`certs/`、`data/`、`logs/`、`.venv/` 都在 `.gitignore` 里，`git pull` 不会动它们。

## 接口

见 [docs/API.md](docs/API.md)。部署与证书见 [docs/DEPLOY.md](docs/DEPLOY.md)。

## 许可

PolyForm Noncommercial License 1.0.0，见 [LICENSE](LICENSE)。依赖的 musicdl 同样是该许可。

`frontend/design-system/` 的来源与归属见 [frontend/design-system/NOTICE.md](frontend/design-system/NOTICE.md)。
