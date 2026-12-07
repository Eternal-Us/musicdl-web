import {createGlassSystem, createComponent} from '../design-system/index.js';

const $ = (s, r = document) => r.querySelector(s);
const enc = encodeURIComponent;

const state = {
  sources: [],
  picked: new Set(),
  songs: [],
  quality: 'all',
  selected: new Map(),
  history: [],
  keyword: '',
  playing: null,
  tasks: new Map(),
  taskHandles: new Map(),
};


/* ---------------- stage artwork (照搬 mcpanel 的画布背景，按场景换色) ---------------- */
function paintArtwork(ctx, { width, height, scene }) {
  const palette = {
    grid:   { bg: '#e6edef', blobs: [[.18,.06,.55,'rgba(150,214,214,.34)'],[.86,.10,.50,'rgba(196,178,222,.26)'],[.50,.92,.70,'rgba(226,209,160,.22)']], grid: 'rgba(24,58,70,.10)' },
    aurora: { bg: '#e7f1ee', blobs: [[.12,.10,.60,'rgba(126,205,190,.42)'],[.82,.18,.55,'rgba(150,186,238,.34)'],[.55,.95,.65,'rgba(232,214,166,.28)']], grid: 'rgba(26,70,74,.07)' },
    sunset: { bg: '#f3e7e2', blobs: [[.20,.08,.55,'rgba(240,176,138,.45)'],[.85,.16,.50,'rgba(228,140,160,.32)'],[.50,.95,.70,'rgba(246,214,168,.30)']], grid: 'rgba(84,44,44,.07)' },
    ocean:  { bg: '#173c55', blobs: [[.18,.08,.60,'rgba(72,148,178,.55)'],[.84,.14,.52,'rgba(58,96,142,.50)'],[.50,.94,.70,'rgba(96,170,180,.30)']], grid: 'rgba(210,238,248,.10)' },
  };
  const p = palette[scene] || palette.grid;
  ctx.fillStyle = p.bg;
  ctx.fillRect(0, 0, width, height);
  for (const [cx, cy, r, col] of p.blobs) {
    const g = ctx.createRadialGradient(width*cx, height*cy, 0, width*cx, height*cy, width*r);
    g.addColorStop(0, col); g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g; ctx.fillRect(0, 0, width, height);
  }
  ctx.strokeStyle = p.grid; ctx.lineWidth = 1;
  for (let x = 0; x < width; x += 34) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, height); ctx.stroke(); }
  for (let y = 0; y < height; y += 34) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke(); }
}

/* ---------------- ambient: the Lens stage itself ---------------- */
let sys = null;
try {
  sys = createGlassSystem(document.body, {
    material: { refraction: 0.65, blur: 0.12, dispersion: 1 },
    scene: 'grid',
    motion: true,
    elasticity: 0.51,
    artwork: paintArtwork,
  });
  window.__pageGlass = sys;
  const kick = () => { try { window.dispatchEvent(new Event('resize')); } catch (e) {} };
  setTimeout(kick, 200); setTimeout(kick, 900); setTimeout(kick, 2000);
} catch (err) {
  document.body.classList.add('lens-fallback');
  console.warn('Lens WebGL unavailable, CSS fallback:', err && err.message);
}

/* ---------------- scene tabs (照搬 lens showcase) ---------------- */
const SCENES = [
  { value: 'aurora', label: '流光' },
  { value: 'sunset', label: '日落' },
  { value: 'ocean', label: '深海' },
  { value: 'grid', label: '网格' },
];
let sceneTabs = null;
try {
  sceneTabs = createComponent('choices', {
    label: '背景场景',
    options: SCENES,
    value: 'grid',
    onChange: (value) => {
      document.body.dataset.scene = value;
      if (sys) { sys.setScene(value); sys.setScene(value); }
    },
  });
  $('#sceneTabs').append(sceneTabs.element);
} catch (err) { console.warn('scene tabs unavailable', err); }

/* ---------------- search button ---------------- */
let searchBtn = null;
try {
  searchBtn = createComponent('button', {
    label: '搜索',
    variant: 'default',
    sound: 'success',
    onPress: () => runSearch(),
  });
  $('#searchBtnHost').append(searchBtn.element);
} catch (err) {
  const b = document.createElement('button');
  b.type = 'button'; b.textContent = '搜索'; b.className = 'srcChip';
  b.addEventListener('click', () => runSearch());
  $('#searchBtnHost').append(b);
}

/* ---------------- toast ---------------- */
let toastTimer = 0;
function toast(msg) {
  let el = $('#toast');
  if (!el) {
    el = document.createElement('div');
    el.id = 'toast';
    el.setAttribute('role', 'status');
    document.body.append(el);
  }
  el.textContent = msg;
  el.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('on'), 2600);
}

/* ---------------- sources / health ---------------- */
async function boot() {
  try {
    const [sRes, hRes] = await Promise.all([
      fetch('/api/sources').then((r) => r.json()),
      fetch('/api/health').then((r) => r.json()),
    ]);
    state.sources = sRes.sources || [];
    state.labelOf = {};
    for (const s of state.sources) { state.labelOf[s.name] = s.label || s.name; if (s.default) state.picked.add(s.name); }
    if (!state.picked.size && state.sources[0]) state.picked.add(state.sources[0].name);
    renderSources();

    const live = $('.live');
    live.dataset.ok = hRes.ok ? '1' : '0';
    $('#statusText').textContent = hRes.ok
      ? `就绪 · ${hRes.version} · ${hRes.library_writable ? '库可写' : '库只读'}`
      : '后端异常';
  } catch (err) {
    markOffline();
  }
}

function markOffline() {
  const live = $('.live');
  live.dataset.ok = '0';
  live.style.cursor = 'pointer';
  live.title = '点一下重新检测';
  live.onclick = () => { live.onclick = null; boot(); };
  $('#statusText').textContent = '无法连接后端';
  clearTimeout(markOffline._t);
  markOffline._t = setTimeout(async () => {
    try {
      const h = await fetch('/api/health', { cache: 'no-store' }).then((r) => r.json());
      $('.live').dataset.ok = h.ok ? '1' : '0';
      $('#statusText').textContent = h.ok
        ? `就绪 · ${h.version} · ${h.library_writable ? '库可写' : '库只读'}`
        : '后端异常';
      if (!state.sources.length) boot();
    } catch (err) {
      markOffline();
    }
  }, 5000);
}

function chipFor(s) {
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'srcChip';
  b.setAttribute('data-glass', 'chip');
  b.setAttribute('aria-pressed', state.picked.has(s.name) ? 'true' : 'false');
  b.dataset.id = s.name;
  b.innerHTML = `${escapeHtml(s.label || s.name)}${s.fail > 0 && !s.ok ? '<span class="h">近期失败</span>' : ''}`;
  b.addEventListener('click', () => {
    if (state.picked.has(s.name)) {
      if (state.picked.size === 1) return toast('至少保留一个音源');
      state.picked.delete(s.name);
    } else state.picked.add(s.name);
    b.setAttribute('aria-pressed', state.picked.has(s.name) ? 'true' : 'false');
    if (sys) { try { sys.mount(b); } catch (e) {} }
  });
  return b;
}

function renderSources() {
  const box = $('#sources');
  box.innerHTML = '';
  const primary = state.sources.filter((s) => s.default);
  const rest = state.sources.filter((s) => !s.default);

  const row = document.createElement('div');
  row.className = 'srcRow';
  for (const s of primary) row.append(chipFor(s));

  const moreRow = document.createElement('div');
  moreRow.className = 'srcRow moreRow';
  moreRow.hidden = true;
  for (const s of rest) moreRow.append(chipFor(s));

  let toggle = null;
  if (rest.length) {
    toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'srcChip srcToggle';
    toggle.setAttribute('data-glass', 'chip');
    toggle.textContent = `更多音源 +${rest.length}`;
    toggle.addEventListener('click', () => {
      moreRow.hidden = !moreRow.hidden;
      toggle.textContent = moreRow.hidden ? `更多音源 +${rest.length}` : '收起音源';
      for (const chip of moreRow.children) if (sys) { try { sys.mount(chip); } catch (e) {} }
    });
    row.append(toggle);
  }

  box.append(row, moreRow);
  for (const chip of box.querySelectorAll('.srcChip')) {
    if (sys) { try { sys.mount(chip); } catch (e) {} }
  }
}

/* ---------------- search ---------------- */
let es = null;
function cardId(source, key) { return `${source}::${key}`; }

function songCard(song, keyword) {
  const el = document.createElement('article');
  el.className = 'song';
  el.setAttribute('data-glass', 'panel');
  const pickWrap = document.createElement('label');
  pickWrap.className = 'pickWrap';
  pickWrap.title = '选中后可批量下载';
  const pick = document.createElement('input');
  pick.type = 'checkbox';
  pick.className = 'pick';
  pick.checked = state.selected.has(song.key);
  const pickMark = document.createElement('span');
  pickMark.className = 'pickMark';
  pickMark.setAttribute('aria-hidden', 'true');
  pickWrap.append(pick, pickMark);
  pick.addEventListener('change', () => {
    if (pick.checked) state.selected.set(song.key, song);
    else state.selected.delete(song.key);
    el.classList.toggle('selected', pick.checked);
    renderPickBar();
  });
  const name = song.name || '未知曲目';
  const singers = (song.singers || []).join(' / ');
  const tags = [];
  if (song.ext) tags.push(String(song.ext).toUpperCase());
  if (song.size) tags.push(song.size);
  const tier = qualityOf(song);
  const br = estBitrate(song);
  if (tier !== 'lossless' && br) tags.push(`${br}kbps${song.bitrate ? '' : '≈'}`);
  if (tier === 'lossless' && song.samplerate) tags.push(`${song.samplerate}Hz`);
  if (song.duration) tags.push(song.duration);
  if (song.has_lyric) tags.push('有歌词');

  el.innerHTML = `
    <div class="meta"><span class="name"></span><span class="by"></span></div>
    <div class="album"></div>
    <div class="tags">
      <span class="tag src"></span>
      ${tags.map((t) => `<span class="tag">${escapeHtml(t)}</span>`).join('')}
    </div>
    <div class="acts">
      <button type="button" class="preview">试听</button>
      <button type="button" class="primary dl">下载</button>
      <span class="state"></span>
    </div>`;
  $('.name', el).textContent = name;
  $('.by', el).textContent = singers;
  const album = String(song.album || '').replace(/^null$|^none$|^nan$/i, '').trim();
  $('.album', el).textContent = album;
  $('.tag.src', el).textContent = song.source_name || song.source;
  $('.preview', el).addEventListener('click', () => playPreview(song, keyword));
  $('.dl', el).addEventListener('click', (ev) => queueDownload(song, keyword, ev.currentTarget, $('.state', el)));
  el.prepend(pickWrap);
  return el;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

/* ---------------- history ---------------- */
const HISTORY_KEY = 'musicdl.history';
const HISTORY_MAX = 10;

function loadHistory() {
  try { state.history = JSON.parse(localStorage.getItem(HISTORY_KEY) || '[]') || []; } catch (e) { state.history = []; }
  renderHistory();
}

function pushHistory(q) {
  state.history = [q, ...state.history.filter((x) => x !== q)].slice(0, HISTORY_MAX);
  try { localStorage.setItem(HISTORY_KEY, JSON.stringify(state.history)); } catch (e) { /* ignore */ }
  renderHistory();
}

function renderHistory() {
  const host = $('#histRow');
  if (!host) return;
  host.innerHTML = '';
  if (!state.history.length) { host.hidden = true; return; }
  host.hidden = false;
  for (const q of state.history) {
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'hChip';
    chip.textContent = q;
    chip.title = q;
    chip.addEventListener('click', () => { $('#q').value = q; runSearch(); });
    host.append(chip);
  }
  const clear = document.createElement('button');
  clear.type = 'button';
  clear.className = 'hChip hClear';
  clear.textContent = '清空';
  clear.addEventListener('click', () => { state.history = []; try { localStorage.removeItem(HISTORY_KEY); } catch (e) {} renderHistory(); });
  host.append(clear);
}

/* ---------------- multi select ---------------- */
function renderPickBar() {
  const bar = $('#pickBar');
  if (!bar) return;
  const n = state.selected.size;
  bar.hidden = !state.songs.length;
  $('#bulkDl').textContent = n ? `下载选中 ${n} 首` : '下载选中';
  $('#bulkDl').disabled = !n;
  const list = visibleSongs();
  const all = list.length > 0 && list.every((song) => state.selected.has(song.key));
  const some = list.some((song) => state.selected.has(song.key));
  const box = $('#pickAll');
  box.checked = all;
  box.indeterminate = !all && some;
}

function visibleSongs() {
  return state.songs.filter((song) => state.quality === 'all' || qualityOf(song) === state.quality);
}

async function submitTask(song, keyword) {
  const res = await fetch('/api/tasks', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      key: song.key,
      name: song.name,
      singers: Array.isArray(song.singers) ? song.singers : String(song.singers || ''),
      album: song.album,
      source: song.source,
      keyword,
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data && data.detail;
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail || res.status));
  }
  return data;
}

async function bulkDownload() {
  const list = [...state.selected.values()];
  if (!list.length) return;
  const btn = $('#bulkDl');
  const keyword = state.keyword || '';
  btn.disabled = true;
  let ok = 0, failed = 0;
  for (const song of list) {
    btn.textContent = `提交中 ${ok + failed + 1}/${list.length}`;
    try { await submitTask(song, keyword); ok += 1; } catch (e) { failed += 1; }
  }
  toast(failed ? `已提交 ${ok} 首，${failed} 首失败` : `已提交 ${ok} 首`);
  state.selected.clear();
  renderPickBar();
  renderSongs();
  $('#tasksBlock').hidden = false;
  startPolling();
  btn.textContent = '下载选中';
}

/* ---------------- quality filter ---------------- */
const QUALITY_TIERS = [
  { id: 'all', label: '全部' },
  { id: 'lossless', label: '无损' },
  { id: 'high', label: '高品质' },
  { id: 'standard', label: '标准' },
];
const LOSSLESS_EXT = new Set(['flac', 'wav', 'ape', 'alac', 'wv', 'tta', 'dsf', 'dff', 'aiff', 'dsd']);

function estBitrate(song) {
  const br = Number(song.bitrate) || 0;
  if (br) return Math.round(br);
  const bytes = Number(song.size_bytes) || 0;
  const secs = Number(song.duration_s) || 0;
  if (bytes && secs) return Math.round((bytes * 8) / secs / 1000);
  return 0;
}

function qualityOf(song) {
  const ext = String(song.ext || '').toLowerCase();
  if (LOSSLESS_EXT.has(ext)) return 'lossless';
  return estBitrate(song) >= 320 ? 'high' : 'standard';
}

function renderQuality() {
  const host = $('#qFilter');
  if (!host) return;
  const counts = { all: state.songs.length, lossless: 0, high: 0, standard: 0 };
  for (const song of state.songs) counts[qualityOf(song)] += 1;
  host.innerHTML = '';
  for (const tier of QUALITY_TIERS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'qChip';
    btn.dataset.q = tier.id;
    btn.setAttribute('aria-pressed', String(state.quality === tier.id));
    btn.innerHTML = `${tier.label}<b>${counts[tier.id]}</b>`;
    btn.addEventListener('click', () => {
      state.quality = tier.id;
      renderQuality();
      renderSongs();
    });
    host.append(btn);
  }
}

function renderSongs() {
  const grid = $('#songGrid');
  if (!grid) return;
  const q = state.keyword || '';
  const list = state.songs.filter((song) => state.quality === 'all' || qualityOf(song) === state.quality);
  grid.innerHTML = '';
  const frag = document.createDocumentFragment();
  for (const song of list) frag.append(songCard(song, q));
  grid.append(frag);
  const total = state.songs.length;
  const hint = $('#resultHint');
  if (hint && state.quality !== 'all') hint.textContent = `筛选「${QUALITY_TIERS.find((t) => t.id === state.quality).label}」· ${list.length}/${total} 首`;
  else if (hint && total) hint.textContent = `共 ${total} 首`;
  $('#emptyTip').hidden = list.length > 0 || !total;
  renderPickBar();
}

function runSearch() {
  document.body.dataset.empty = '0';
  const q = ($('#q').value || '').trim();
  if (!q) { $('#q').focus(); return; }
  if (!state.picked.size) return toast('先选一个音源');
  state.keyword = q;
  pushHistory(q);
  state.songs = [];
  state.selected.clear();
  if (es) { es.close(); es = null; }

  $('#songGrid').innerHTML = '';
  $('#resultsBlock').hidden = false;
  $('#emptyTip').hidden = true;
  $('#resultHint').textContent = '搜索中…';
  renderQuality();

  const picked = [...state.picked];
  let arrived = 0;
  const t0 = performance.now();
  const url = `/api/search/stream?q=${enc(q)}&sources=${enc(picked.join(','))}&_=${Date.now()}`;

  es = new EventSource(url);
  es.addEventListener('start', () => { $('#resultHint').textContent = `正在向 ${picked.length} 个音源发请求…`; });
  es.addEventListener('source', (ev) => {
    arrived += 1;
    let payload;
    try { payload = JSON.parse(ev.data); } catch (e) { return; }
    const list = payload.songs || [];
    if (payload.error) {
      toast(`${state.labelOf[payload.source] || payload.source} 失败`);
    } else {
      for (const song of list) song.source_name = state.labelOf[song.source] || song.source;
      state.songs.push(...list);
    }
    renderQuality();
    renderSongs();
    $('#resultHint').textContent = `${arrived}/${picked.length} 个源已回 · 共 ${state.songs.length} 首`;
  });
  es.addEventListener('done', () => {
    es.close(); es = null;
    renderQuality();
    renderSongs();
    const secs = Math.round(performance.now() - t0) / 1000;
    if (!state.songs.length) { $('#emptyTip').hidden = false; $('#resultHint').textContent = `完成 · 没有结果 · 用时 ${secs}s`; }
    else $('#resultHint').textContent = `完成 · ${state.songs.length} 首 · 用时 ${secs}s`;
  });
  es.onerror = () => {
    if (es) { es.close(); es = null; }
    $('#resultHint').textContent = '搜索连接中断';
    if (!state.songs.length) $('#emptyTip').hidden = false;
  };
}

/* ---------------- preview ---------------- */
function playPreview(song, keyword) {
  const audio = $('#audio');
  const player = $('#player');
  player.hidden = false;
  state.playing = song;
  $('#pTitle').textContent = song.name || '—';
  $('#pMeta').textContent = [(song.singers || []).join(' / '), song.album, song.ext].filter(Boolean).join(' · ');
  $('#pBadge').textContent = '试听';
  audio.src = `/api/preview?key=${enc(song.key)}&q=${enc(keyword)}`;
  audio.play().catch(() => toast('浏览器拦截了播放，请再点一次'));
  syncPlayBtn();
}

let playBtn = null;
function syncPlayBtn() {
  const audio = $('#audio');
  const playing = !audio.paused;
  if (playBtn && playBtn.setLabel) playBtn.setLabel(playing ? '暂停' : '播放');
  else if (playBtn) $('button', playBtn.element).textContent = playing ? '暂停' : '播放';
}
try {
  playBtn = createComponent('button', {
    label: '播放',
    sound: 'select',
    onPress: () => {
      const audio = $('#audio');
      if (!audio.src) return;
      if (audio.paused) audio.play().catch(() => {}); else audio.pause();
    },
  });
  $('#pBtnHost').append(playBtn.element);
  // handle has no setLabel in every build; fall back to textContent
  const btn = playBtn.element;
  const patch = () => {
    const audio = $('#audio');
    const label = audio.paused ? '播放' : '暂停';
    if (btn.textContent !== label) btn.textContent = label;
  };
  ['play', 'pause', 'ended', 'emptied'].forEach((e) => $('#audio').addEventListener(e, patch));
  patch();
} catch (err) { console.warn('play button unavailable', err); }

const audio = $('#audio');
audio.addEventListener('timeupdate', () => {
  const d = audio.duration || 0;
  if (!d) return;
  $('#pRange').value = String(Math.round((audio.currentTime / d) * 1000));
  $('#pCur').textContent = fmt(audio.currentTime);
  $('#pDur').textContent = fmt(d);
});
audio.addEventListener('ended', () => { $('#pRange').value = '0'; $('#pCur').textContent = '0:00'; });
$('#pRange').addEventListener('input', (e) => {
  const d = audio.duration || 0;
  if (d) audio.currentTime = (Number(e.target.value) / 1000) * d;
});
$('#pClose').addEventListener('click', () => {
  audio.pause();
  audio.removeAttribute('src');
  audio.load();
  $('#player').hidden = true;
  state.playing = null;
});
function fmt(sec) {
  if (!Number.isFinite(sec)) return '0:00';
  const m = Math.floor(sec / 60), s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

/* ---------------- download ---------------- */
async function queueDownload(song, keyword, btn, stateEl) {
  btn.disabled = true;
  stateEl.className = 'state';
  stateEl.textContent = '提交中…';
  try {
    await submitTask(song, keyword);
    stateEl.textContent = '已加入队列';
    toast(`已提交：${song.name}`);
    $('#tasksBlock').hidden = false;
    startPolling();
  } catch (err) {
    stateEl.className = 'state err';
    stateEl.textContent = '失败';
    toast(String(err.message || err));
  } finally {
    btn.disabled = false;
  }
}

let pollTimer = 0;
function startPolling() {
  if (pollTimer) return;
  pollTimer = setInterval(pollTasks, 1500);
  pollTasks();
}

async function pollTasks() {
  let list;
  try { list = await fetch('/api/tasks?limit=40').then((r) => r.json()); }
  catch (e) { return; }
  const items = list.tasks || [];
  const box = $('#taskList');
  const active = items.some((t) => t.status === 'queued' || t.status === 'downloading');
  $('#taskHint').textContent = active ? '进行中…' : '已全部结束';

  for (const t of items) {
    let row = state.tasks.get(t.id);
    if (!row) {
      row = document.createElement('div');
      row.className = 'task';
      row.setAttribute('data-glass', 'panel');
      row.innerHTML = `
        <div class="tName"></div>
        <div class="tSub"></div>
        <div class="tState"></div>
        <div class="tBar"><i></i></div>`;
      box.append(row);
      state.tasks.set(t.id, row);
      if (sys) { try { sys.mount(row); } catch (e) {} }
    }
    $('.tName', row).textContent = `${t.title || '任务'} · ${t.source_name || t.source || ''}`;
    const sub = $('.tSub', row);
    const pct = Number(t.progress || 0);
    sub.textContent = t.status === 'done'
      ? (t.file_path || '已入库')
      : (t.message || (t.status === 'downloading' ? `下载中 ${pct}%` : '排队中'));
    const st = $('.tState', row);
    st.className = 'tState' + (t.status === 'error' ? ' err' : '');
    st.textContent = t.status === 'done' ? '完成' : t.status === 'error' ? '失败' : (t.status === 'queued' ? '排队' : `${pct}%`);
    $('.tBar i', row).style.width = `${Math.max(pct, t.status === 'done' ? 100 : 2)}%`;
  }
  if (!active && items.length) {
    clearInterval(pollTimer); pollTimer = 0;
  }
}


/* ---------------- wires ---------------- */
loadHistory();
$('#searchForm').addEventListener('submit', (e) => { e.preventDefault(); runSearch(); });
$('#pickAll').addEventListener('change', (e) => {
  const list = visibleSongs();
  if (e.currentTarget.checked) for (const song of list) state.selected.set(song.key, song);
  else for (const song of list) state.selected.delete(song.key);
  renderPickBar();
  renderSongs();
});
$('#bulkDl').addEventListener('click', (e) => { e.preventDefault(); bulkDownload(); });
$('#q').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); runSearch(); } });
document.body.dataset.empty = '1';
boot().then(() => {
  const auto = new URLSearchParams(location.search).get('q');
  if (auto) { $('#q').value = auto; runSearch(); }
});
