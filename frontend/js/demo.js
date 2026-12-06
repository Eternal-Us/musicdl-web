/*
 * 演示模式：只在 GitHub Pages（或本地直接打开 html）时启用。
 * 拦截 /api/* 与本页的 EventSource，用内存里的假数据让界面可以点击，
 * 不参与真实部署——真实环境这个文件不会被加载。
 */
(() => {
  const host = location.hostname;
  const isDemo = /\.github\.io$/i.test(host) || location.protocol === 'file:' || /[?&]demo=1\b/.test(location.search);
  if (!isDemo) return;

  const SOURCES = [
    { name: 'QQMusicClient', label: 'QQ音乐', group: '国内平台', default: true, ok: 42, fail: 0, avg_ms: 1200 },
    { name: 'MiguMusicClient', label: '咪咕音乐', group: '国内平台', default: true, ok: 38, fail: 1, avg_ms: 1500 },
    { name: 'NeteaseMusicClient', label: '网易云音乐', group: '国内平台', default: true, ok: 35, fail: 0, avg_ms: 2100 },
    { name: 'KuwoMusicClient', label: '酷我音乐', group: '国内平台', default: true, ok: 40, fail: 0, avg_ms: 900 },
    { name: 'KugouMusicClient', label: '酷狗音乐', group: '国内平台', default: false, ok: 30, fail: 2, avg_ms: 1800 },
    { name: 'QianqianMusicClient', label: '千千静听', group: '国内平台', default: false, ok: 21, fail: 0, avg_ms: 1300 },
    { name: 'SodaMusicClient', label: '汽水音乐', group: '国内平台', default: false, ok: 18, fail: 0, avg_ms: 2400 },
    { name: 'BodianMusicClient', label: '波点音乐', group: '国内平台', default: false, ok: 12, fail: 1, avg_ms: 2600 },
    { name: 'KugouMusicClient', label: '酷狗概念版', group: '国内平台', default: false, ok: 9, fail: 0, avg_ms: 2200 },
    { name: 'QingtingMusicClient', label: '蜻蜓FM', group: '电台音声', default: false, ok: 8, fail: 0, avg_ms: 1700 },
    { name: 'LizhiMusicClient', label: '荔枝FM', group: '电台音声', default: false, ok: 7, fail: 0, avg_ms: 1900 },
    { name: 'QobuzMusicClient', label: 'Qobuz', group: '海外平台', default: false, ok: 6, fail: 0, avg_ms: 4200 },
    { name: 'TIDALMusicClient', label: 'TIDAL', group: '海外平台', default: false, ok: 5, fail: 0, avg_ms: 4600 },
    { name: 'SpotifyMusicClient', label: 'Spotify', group: '海外平台', default: false, ok: 5, fail: 0, avg_ms: 3900 },
  ].filter((s, i, all) => all.findIndex((x) => x.name === s.name) === i);

  const RAW = [
    ['晴天', '周杰伦', '叶惠美', 'flac', 55234567, 269, 0, 44100, 1, 'QQMusicClient'],
    ['晴天 (Live)', '周杰伦', '地表最强世界巡回演唱会', 'flac', 61823456, 249, 0, 48000, 1, 'QQMusicClient'],
    ['稻香', '周杰伦', '魔杰座', 'flac', 51234567, 223, 0, 44100, 1, 'QQMusicClient'],
    ['青花瓷', '周杰伦', '我很忙', 'flac', 48923456, 239, 0, 44100, 1, 'QQMusicClient'],
    ['夜曲', '周杰伦', '十一月的萧邦', 'flac', 50123456, 227, 0, 44100, 1, 'QQMusicClient'],
    ['平凡之路', '朴树', '猎户星座', 'mp3', 11023456, 303, 320, 44100, 0, 'MiguMusicClient'],
    ['生如夏花', '朴树', '生如夏花', 'flac', 42123456, 259, 0, 44100, 1, 'NetEaseMusicClient'],
    ['海屿你', '马也_Crabbit, Fanko', '海屿你', 'mp3', 9845678, 214, 320, 44100, 1, 'KuwoMusicClient'],
    ['霸王别姬', '薛之谦, 张靓颖', '霸王别姬', 'flac', 46123456, 241, 0, 44100, 1, 'KuwoMusicClient'],
    ['一半', '薛之谦', '绅士', 'flac', 39823456, 231, 0, 44100, 1, 'KuwoMusicClient'],
    ['绅士', '薛之谦', '绅士', 'flac', 41234567, 247, 0, 44100, 1, 'KuwoMusicClient'],
    ['暧昧', '薛之谦', '暧昧', 'mp3', 10234567, 264, 320, 44100, 1, 'MiguMusicClient'],
    ['小半', '陈粒', '小梦大半', 'flac', 38765432, 259, 0, 48000, 1, 'NetEaseMusicClient'],
    ['奇妙能力歌', '陈粒', '如也', 'mp3', 9234567, 249, 256, 44100, 1, 'NetEaseMusicClient'],
    ['起风了', '买辣椒也用券', '起风了', 'flac', 42123456, 317, 0, 44100, 1, 'QQMusicClient'],
    ['过火', '张信哲', '宽容', 'flac', 40345678, 271, 0, 44100, 1, 'MiguMusicClient'],
    ['爱如潮水', '张信哲', '心事', 'flac', 39876543, 240, 0, 44100, 1, 'MiguMusicClient'],
    ['披星戴月地想你', '张三弥', '披星戴月地想你', 'mp3', 8765432, 236, 320, 44100, 1, 'KuwoMusicClient'],
    ['潮汐', '安苏羽', '潮汐', 'flac', 35654321, 228, 0, 44100, 1, 'NetEaseMusicClient'],
    ['雨爱', '杨丞琳', 'Rainie & Love', 'flac', 37654321, 262, 0, 44100, 1, 'QQMusicClient'],
  ];

  function human(n) {
    const u = ['B', 'KB', 'MB', 'GB'];
    let v = n, i = 0;
    while (v >= 1024 && i < u.length - 1) { v /= 1024; i += 1; }
    return `${v.toFixed(i > 1 ? 1 : 0)} ${u[i]}`;
  }
  function clock(sec) {
    const m = Math.floor(sec / 60);
    const s = String(Math.floor(sec % 60)).padStart(2, '0');
    return `${String(m).padStart(2, '0')}:${s}`;
  }

  const SONGS = RAW.map((r) => {
    const [name, singers, album, ext, size, dur, kbps, rate, lyric, source] = r;
    return {
      name, singers: singers.split(', '), album, ext,
      size: human(size), size_bytes: size,
      duration: clock(dur), duration_s: dur,
      bitrate: kbps || null,
      samplerate: rate, codec: ext === 'flac' ? 'FLAC' : 'MP3', channels: 2,
      has_lyric: !!lyric, source,
      key: `${source}|demo-${name}`,
      protocol: 'HTTP', url: '', cover: '', episodes: null,
    };
  });

  const now = Math.floor(Date.now() / 1000);
  const TASKS = [
    { id: 'demo-t3', title: '海屿你', artist: '马也_Crabbit', source: 'KuwoMusicClient', status: 'error', progress: 0, message: '服务重启，任务中断', error: '服务重启，任务中断', file_path: '', size_bytes: 0, created_at: now - 3600, updated_at: now - 3500 },
    { id: 'demo-t2', title: '平凡之路', artist: '朴树', source: 'MiguMusicClient', status: 'done', progress: 100, message: '已入库', file_path: '/srv/music/朴树/平凡之路.mp3', size_bytes: 11023456, created_at: now - 7200, updated_at: now - 7000 },
    { id: 'demo-t1', title: '晴天', artist: '周杰伦', source: 'QQMusicClient', status: 'done', progress: 100, message: '已入库', file_path: '/srv/music/周杰伦/晴天.flac', size_bytes: 55234567, created_at: now - 9000, updated_at: now - 8800 },
  ];
  let taskSeq = 100;

  const LISTS = [
    {
      id: 'demo-l1', name: '华语流行 · 演示', kind: 'text', created_at: now - 600,
      items: ['晴天 / 周杰伦', '稻香 / 周杰伦', '平凡之路 / 朴树', '小半 / 陈粒', '起风了', '过火 / 张信哲']
        .map((x, i) => {
          const [n, a] = x.split(' / ');
          return { idx: i, name: n, singers: a || '', status: i < 2 ? 'queued' : i === 3 ? 'failed' : 'new', task_id: i < 2 ? 'demo-x' : '', song_key: '' };
        }),
    },
  ];

  const FNOS = {
    exported_at: new Date().toISOString(),
    playlists: [
      { id: 1, name: '午后静流：深度专注的低干扰声场', created_at: now - 86400, count: 4, tracks: [
        { title: '潮汐', artists: '安苏羽', suffix: 'flac' }, { title: '披星戴月地想你', artists: '张三弥', suffix: 'mp3' },
        { title: '生如夏花', artists: '朴树', suffix: 'flac' }, { title: '雨爱', artists: '杨丞琳', suffix: 'flac' }] },
      { id: 2, name: '深夜 · 换一岸呼吸', created_at: now - 172800, count: 3, tracks: [
        { title: '一半', artists: '薛之谦', suffix: 'flac' }, { title: '绅士', artists: '薛之谦', suffix: 'flac' },
        { title: '暧昧', artists: '薛之谦', suffix: 'mp3' }] },
    ],
  };

  const BATCHES = [
    { id: 'demo-b1', kind: 'text', title: '文本导入 6 首', total: 6, done: 2, failed: 1, status: 'done', message: '完成：2 首已提交下载 / 1 首失败', created_at: now - 600 },
  ];

  /* ---------- 假 EventSource ---------- */
  class FakeEventSource extends EventTarget {
    constructor(url) {
      super();
      this.url = url;
      this.timers = [];
      this.onerror = null;
      const params = new URLSearchParams(String(url).split('?')[1] || '');
      const picked = (params.get('sources') || '').split(',').filter(Boolean);
      const pools = picked.map((s) => {
        const label = (SOURCES.find((x) => x.name === s) || {}).label || s;
        const own = SONGS.filter((g) => g.source === s).slice(0, 5);
        const extra = SONGS.filter((g) => g.source !== s).slice(0, 2).map((g) => ({ ...g, source: s, source_name: label }));
        return { source: s, songs: own.concat(extra) };
      });
      this.push(120, 'start', {});
      pools.forEach((p, i) => {
        this.push(420 + i * 520, 'source', { source: p.source, songs: p.songs, elapsed: 0.4 + i * 0.5, cached: false, error: null });
      });
      this.push(620 + pools.length * 520, 'done', {});
    }
    push(delay, type, data) {
      this.timers.push(setTimeout(() => {
        const ev = new Event(type);
        ev.data = JSON.stringify(data);
        this.dispatchEvent(ev);
      }, delay));
    }
    close() {
      this.timers.forEach(clearTimeout);
      this.timers = [];
    }
  }

  /* ---------- 假音频：3 秒静音 ---------- */
  function silentWav(sec) {
    const rate = 8000;
    const len = rate * sec;
    const buf = new ArrayBuffer(44 + len * 2);
    const v = new DataView(buf);
    const w = (o, s) => { for (let i = 0; i < s.length; i += 1) v.setUint8(o + i, s.charCodeAt(i)); };
    w(0, 'RIFF'); v.setUint32(4, 36 + len * 2, true); w(8, 'WAVE');
    w(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    w(36, 'data'); v.setUint32(40, len * 2, true);
    return URL.createObjectURL(new Blob([buf], { type: 'audio/wav' }));
  }
  const AUDIO_URL = silentWav(3);
  const mediaDesc = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'src');
  Object.defineProperty(HTMLMediaElement.prototype, 'src', {
    configurable: true,
    get() { return mediaDesc.get.call(this); },
    set(v) { mediaDesc.set.call(this, String(v).indexOf('/api/preview') === 0 ? AUDIO_URL : v); },
  });

  /* ---------- 路由 ---------- */
  const json = (body, status = 200) => new Response(JSON.stringify(body), {
    status, headers: { 'content-type': 'application/json; charset=utf-8' },
  });

  function pickSongs(q) {
    const key = String(q || '').trim().toLowerCase();
    if (!key) return SONGS;
    const hit = SONGS.filter((s) => (s.name + (s.singers || []).join('')).toLowerCase().includes(key));
    return hit.length ? hit : SONGS;
  }

  function tickTasks() {
    for (const t of TASKS) {
      if (t.status === 'queued') { t.status = 'downloading'; t.progress = 8; }
      else if (t.status === 'downloading') {
        t.progress = Math.min(96, t.progress + 17);
        if (t.progress >= 96) {
          t.status = 'done'; t.progress = 100; t.message = '已入库';
          t.file_path = `/srv/music/${t.artist}/${t.title}.flac`;
          t.size_bytes = 42000000 + Math.floor(Math.random() * 15000000);
        }
      }
    }
  }

  function handle(url, init) {
    const u = new URL(url, location.href);
    const p = u.pathname;
    const m = (init && init.method ? init.method : 'GET').toUpperCase();
    const body = (() => { try { return init && init.body ? JSON.parse(init.body) : {}; } catch (e) { return {}; } })();

    if (p === '/api/health') {
      return json({ ok: true, version: '0.1.0-demo', library: '/srv/music', library_writable: true, search_size: 10, host: 'demo' });
    }
    if (p === '/api/sources') return json({ sources: SOURCES });
    if (p === '/api/search') {
      return json({ keyword: u.searchParams.get('q') || '', sources: [], results: {}, total: 0 });
    }
    if (p === '/api/tasks' && m === 'POST') {
      tickTasks();
      const id = `demo-${taskSeq += 1}`;
      TASKS.unshift({ id, title: body.name || '未知曲目', artist: (body.singers || []).join(', '), source: body.source || 'QQMusicClient', status: 'queued', progress: 0, message: '排队中', file_path: '', size_bytes: 0, created_at: Math.floor(Date.now() / 1000), updated_at: Math.floor(Date.now() / 1000) });
      return json({ task_id: id });
    }
    if (p === '/api/tasks') {
      tickTasks();
      const st = u.searchParams.get('status');
      const list = st ? TASKS.filter((t) => t.status === st) : TASKS;
      return json({ tasks: list, total: list.length });
    }
    if (/^\/api\/tasks\/[^/]+\/file$/.test(p)) return json({ detail: '演示模式不提供文件下载' }, 404);
    if (p === '/api/lists' && m === 'POST') {
      const id = `demo-l${LISTS.length + 2}`;
      const raw = String(body.value || '').split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
      const items = raw.map((line, i) => {
        const [name, singers] = line.split(/\s+-\s+|\s+–\s+/);
        return { idx: i, name: (name || line).trim(), singers: (singers || '').trim(), status: 'new', task_id: '', song_key: '' };
      });
      const rec = { id, name: body.name || `歌单 ${LISTS.length + 1}`, kind: body.kind || 'text', created_at: Math.floor(Date.now() / 1000), items };
      LISTS.unshift(rec);
      return json({ list_id: id, name: rec.name, count: items.length });
    }
    if (p === '/api/lists') return json({ lists: LISTS.map((l) => ({ id: l.id, name: l.name, kind: l.kind, count: l.items.length, created_at: l.created_at })) });
    const lm = p.match(/^\/api\/lists\/([^/]+)(\/download)?$/);
    if (lm) {
      const rec = LISTS.find((l) => l.id === lm[1]);
      if (!rec) return json({ detail: '歌单不存在' }, 404);
      if (lm[2]) {
        tickTasks();
        const idx = Array.isArray(body.indexes) && body.indexes.length ? body.indexes : rec.items.map((x) => x.idx);
        idx.forEach((i) => { const it = rec.items.find((x) => x.idx === i); if (it) it.status = 'queued'; });
        return json({ batch_id: 'demo-b' + Date.now(), total: idx.length });
      }
      if (m === 'DELETE') { const at = LISTS.indexOf(rec); LISTS.splice(at, 1); return json({ ok: true }); }
      return json({ list: { id: rec.id, name: rec.name, kind: rec.kind, count: rec.items.length }, items: rec.items });
    }
    if (p === '/api/batches') return json({ batches: BATCHES });
    if (p === '/api/fnos/playlists') {
      const detail = u.searchParams.get('detail');
      const pls = FNOS.playlists.map((x) => (detail ? x : { id: x.id, name: x.name, count: x.count }));
      return json({ exported_at: FNOS.exported_at, playlists: pls });
    }
    if (p.startsWith('/api/preview')) return json({ detail: 'demo' }, 404);
    return json({ ok: true });
  }

  const realFetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const url = typeof input === 'string' ? input : input && input.url;
    if (url && String(url).indexOf('/api/') === 0) {
      return Promise.resolve(handle(String(url), init || {}));
    }
    return realFetch(input, init);
  };
  window.EventSource = FakeEventSource;

  /* ---------- 角标 ---------- */
  window.addEventListener('DOMContentLoaded', () => {
    const tag = document.createElement('div');
    tag.textContent = '演示数据 · 搜索与下载为模拟';
    tag.style.cssText = [
      'position:fixed', 'left:50%', 'bottom:14px', 'transform:translateX(-50%)',
      'padding:6px 14px', 'border-radius:999px', 'font-size:12px', 'letter-spacing:.02em',
      'color:#4a5560', 'background:rgba(255,255,255,.55)', 'backdrop-filter:blur(8px)',
      'box-shadow:inset 0 0 0 1px rgba(84,116,138,.18)', 'z-index:60', 'pointer-events:none',
    ].join(';');
    document.body.append(tag);
  });
})();
