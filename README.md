# musicdl-web

一个自己部署的音乐下载器网页版：输入歌名或歌手，它同时去几十个音乐平台找，谁先回来谁先显示；
挑一个能下的版本试听，觉得对就下载，文件按 `歌手/歌名` 归档进你的音乐库。
如果你用飞牛 NAS，归档目录就是飞牛音乐库，下完直接出现在飞牛音乐里。

- **先看看效果**：<https://eternal-us.github.io/musicdl-web/>——静态演示，界面和交互是真的，搜索和下载是模拟数据
- **怎么部署**：[docs/DEPLOY.md](docs/DEPLOY.md)，三行命令起一个，也能挂到 systemd 或 MCSM

## 能做什么

- **几十个音源一起搜**：QQ、网易云、酷我、咪咕、酷狗、汽水、B 站、TIDAL、Spotify、Apple Music 等，谁先回谁先显示，不用一个个开网页找
- **按音质筛**：无损 / 高品质 / 标准，按钮上直接写有几首，不用点进去才知道格式
- **试听不下载**：后端转发音频流并透传 Range，可以拖进度条
- **下载**：单曲、勾选多首、整张歌单都行，队列和历史分开看
- **歌单先存后下**：粘歌单链接或「歌名 - 歌手」文本，先存成清单，想下的时候再点下载
- **自动归档**：`歌手/歌名.flac`，重名加序号，飞牛音乐会自动索引到音乐库
- **接管飞牛歌单**：只读显示飞牛里已有的歌单，可一键存成自己的清单

## 怎么实现

- 后端 FastAPI + uvicorn，单进程（musicdl 有全局状态，不开多 worker）
- 前端原生 HTML/CSS/ES module，无构建步骤，由后端直接托管
- 数据 SQLite（WAL）：搜索缓存、下载任务、歌单、批次
- 音源搜索、解析、下载都由 [musicdl](https://pypi.org/project/musicdl/) 完成，本项目只做并发调度、落库和界面

## 界面

页面用的是 **Lens 玻璃设计系统**：玻璃不是画出来的，是 WebGL 实时对身后的背景做折射采样——卡片边缘会把背后的网格和光斑推到一边，鼠标划过时高光跟着偏移，切换背景时玻璃里的颜色是"流"过去的，不是淡入淡出。

- **四套背景**：默认网格，加流光、日落、深海三套皮肤，右上角随时切换，程序生成而不是贴图。
- **深浅自适应**：深海是深色底，标题、按钮、筛选、标签整组换成浅色，不需要单独开暗色模式。
- **物理手感**：卡片和按钮带弹性阻尼，hover 有轻微位移回弹，点击有很轻的合成音效。
- **排布克制**：内容单列居中，最大宽度 1180px，留白靠间距而不是分割线；中文用系统字体，数字和格式标签用等宽体做对齐。
- **零构建**：原生 HTML / CSS / ES module，没有框架和打包器，改完刷新即生效；无 WebGL 的浏览器自动回落到 CSS 玻璃，布局不塌。

同一个页面的三套背景：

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

脚本会问 5 件事：装到哪个目录、音乐库放哪、用哪个端口、怎么常驻（systemd / MCSM / 只跑一次）、要不要 HTTPS。
装系统依赖、建虚拟环境、写 `config.json`、挂服务、健康检查都由它完成；已有 `config.json` 会先备份再合并，不会覆盖你改过的值。

```bash
bash deploy/install.sh --yes                    # 全部用默认值，不提问
bash deploy/install.sh --dry-run                # 只打印会做什么
bash deploy/install.sh --uninstall              # 停服务、删 unit，保留数据
bash deploy/install.sh --port 9000 --library /srv/music   # 常用参数
```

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
