# HTTP 接口

页面里用到的就是下面这些接口，没有别的隐藏接口。想写脚本批量下歌、或者做个自己的客户端，直接调它们就行。

接口没有鉴权——服务默认只在内网或反代后面跑，别直接暴露到公网。

基地址就是页面地址：

```bash
# 自建
curl 'http://192.168.1.10:8778/api/health'

# 开了 HTTPS 且用域名
curl 'https://music.example.com/api/health'
```

返回值都是 JSON；能流式的地方（搜索、试听）用 SSE 和 Range，下面各节有说明。

## 搜索

### `GET /api/sources`

音源目录 + 健康度。

```json
{"sources": [{"name": "NeteaseMusicClient", "label": "网易云音乐", "group": "国内平台", "default": true, "ok": 12, "fail": 0, "avg_ms": 2100}]}
```

### `GET /api/search?q=&sources=&cache=1`

一次性搜索，按源分组返回。`sources` 逗号分隔，留空用默认源；`cache=1` 允许命中 30 分钟缓存。

```json
{"keyword": "晴天 周杰伦", "sources": ["KuwoMusicClient"], "total": 10,
 "results": {"KuwoMusicClient": [{"name": "晴天", "singers": ["周杰伦"], "ext": "flac", "key": "KuwoMusicClient|228908"}]}}
```

### `GET /api/search/stream?q=&sources=`

SSE。事件顺序：`start` → 每个源一条 `source` → `done`。

```
event: source
data: {"source":"KuwoMusicClient","songs":[...],"elapsed":2.1,"cached":false,"error":null}
```

## 下载

### `POST /api/tasks`

```json
{"key": "KuwoMusicClient|228908", "name": "晴天", "singers": ["周杰伦"], "album": "叶惠美",
 "source": "KuwoMusicClient", "keyword": "晴天 周杰伦"}
```

`singers` 允许字符串（会按 ` / `、`/`、`、`、`,`、`&` 切开）。返回 `{"task_id": "..."}`。

### `GET /api/tasks?limit=50&offset=0&status=done`

`status` 可选 `queued|downloading|done|error`。返回 `{"tasks": [...], "total": N}`，
每条含 `title/artist/source/status/progress/message/file_path/size_bytes/error/created_at`。

### `GET /api/tasks/{id}` · `GET /api/tasks/{id}/file`

单条查询；后者把落库后的文件按附件下载。

### `GET /api/preview?key=&q=`

试听。透传 `Range`，返回 `206` 与上游 `Content-Type`。酷我、QQ 等需要在服务端补 `Referer`/`UA`，
`q` 是关键词（缓存命中时要用它重新取一次直链）。

## 歌单

### `POST /api/lists`

只解析保存，不下载。

```json
{"kind": "text", "value": "晴天 - 周杰伦\n平凡之路 - 朴树", "name": "通勤", "sources": ["KuwoMusicClient"]}
{"kind": "url", "value": "https://music.163.com/playlist?id=3778678", "name": "热歌榜"}
```

返回 `{"list_id": "...", "name": "...", "count": 200}`。文本按 `歌名 - 歌手` 切；
链接优先走网易云快通道（只取歌名/歌手，秒级），其它站点回退 musicdl 的 `parseplaylist`（慢，且有超时）。

### `GET /api/lists` · `GET /api/lists/{id}` · `DELETE /api/lists/{id}`

清单与条目；条目的 `status` 是 `new|searching|queued|failed`。

### `POST /api/lists/{id}/download`

`{"indexes": [0, 2]}` 只下选中；不传 `indexes` 下全部。返回 `{"batch_id": "...", "total": 2}`。

### `GET /api/batches?limit=&list_id=` · `GET /api/batches/{id}`

批量任务进度：`status`、`done/total`、`message`、逐条 `items[]`。

### `GET /api/fnos/playlists?detail=0|1`

飞牛音乐的歌单快照，来自 NFS 挂载点里的 `.fnos-playlists.json`（由
`deploy/fnos/fnos-playlists-export.py` 定时导出）。只读，不带下载动作。

## 健康检查

### `GET /api/health`

```json
{"ok": true, "version": "0.1.0", "library": "/srv/music", "library_writable": true,
 "search_size": 10, "host": "::", "port": 8778, "scheme": "https",
 "tls_cert": "/srv/musicdl-web/certs/fullchain.pem", "tls_ready": true}
```
