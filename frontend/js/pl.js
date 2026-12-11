import {createGlassSystem, createComponent} from '../design-system/index.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

let toastEl = null;
function toast(text, ms = 2600) {
  if (!toastEl) {
    toastEl = document.createElement('div');
    toastEl.className = 'toast';
    document.body.append(toastEl);
  }
  toastEl.textContent = text;
  toastEl.dataset.on = '1';
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { toastEl.dataset.on = '0'; }, ms);
}

/* ---------------- stage artwork ---------------- */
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
}

const SCENES = [
  { value: 'aurora', label: '流光' },
  { value: 'sunset', label: '日落' },
  { value: 'ocean', label: '深海' },
  { value: 'grid', label: '网格' },
];
try {
  const sceneTabs = createComponent('choices', {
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

/* ---------------- state ---------------- */
const state = { kind: 'text', lists: [], expanded: new Set(), fnos: null, openFnos: new Set(), batchTimer: 0, sources: new Set(), allSources: [] };

/* ---------------- health ---------------- */
async function boot() {
  try {
    const h = await fetch('/api/health').then((r) => r.json());
    $('.live').dataset.ok = h.ok ? '1' : '0';
    $('#statusText').textContent = h.ok
      ? `就绪 · ${h.version} · ${h.library_writable ? '库可写' : '库只读'}`
      : '后端异常';
  } catch (err) {
    $('.live').dataset.ok = '0';
    $('#statusText').textContent = '无法连接后端';
  }
}

/* ---------------- 新建歌单（只保存）---------------- */
function setKind(kind) {
  state.kind = kind;
  for (const btn of $$('#kindPick .qChip')) btn.setAttribute('aria-pressed', String(btn.dataset.kind === kind));
  $('#plText').hidden = kind !== 'text';
  $('#plUrl').hidden = kind !== 'url';
}

async function saveList() {
  const btn = $('#saveBtn');
  const value = state.kind === 'url' ? ($('#plUrl').value || '').trim() : ($('#plText').value || '').trim();
  if (!value) return toast(state.kind === 'url' ? '先粘贴歌单链接' : '先把歌单贴进来');
  btn.disabled = true;
  btn.textContent = '保存中…';
  try {
    const res = await fetch('/api/lists', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ name: ($('#plName').value || '').trim(), kind: state.kind, value }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `保存失败 ${res.status}`);
    toast(`已保存「${data.name}」${data.count} 首`);
    if (state.kind === 'text') $('#plText').value = '';
    else $('#plUrl').value = '';
    $('#plName').value = '';
    await loadLists();
  } catch (err) {
    toast(String(err.message || err));
  } finally {
    btn.disabled = false;
    btn.textContent = '保存歌单';
  }
}

/* ---------------- 我的歌单 ---------------- */
async function loadLists() {
  const box = $('#lists');
  try {
    const res = await fetch('/api/lists');
    const data = await res.json();
    state.lists = data.lists || [];
    renderLists();
    $('#listsHint').textContent = state.lists.length ? `${state.lists.length} 个歌单` : '';
  } catch (err) {
    box.innerHTML = `<div class="hint">${escapeHtml(String(err.message || err))}</div>`;
  }
}

const STATUS_TEXT = { new: '未下载', searching: '搜索中', queued: '已提交', failed: '失败' };

function renderLists() {
  const box = $('#lists');
  box.innerHTML = '';
  if (!state.lists.length) { box.innerHTML = '<div class="hint">还没有歌单</div>'; return; }
  for (const rec of state.lists) {
    const card = document.createElement('article');
    card.className = 'plCard';
    card.innerHTML = `
      <div class="plHead">
        <span class="plName"></span>
        <span class="plMeta"></span>
        <span class="plActs">
          <button type="button" class="pillBtn plToggle">展开</button>
          <button type="button" class="bulkDl plDl">下载全部</button>
          <button type="button" class="pillBtn plDel">删除</button>
        </span>
      </div>
      <div class="plTracks" hidden></div>`;
    $('.plName', card).textContent = rec.name || '未命名歌单';
    $('.plMeta', card).textContent = `${rec.count} 首 · ${rec.kind === 'url' ? '链接导入' : '文本导入'}`;
    const tracksBox = $('.plTracks', card);
    const expanded = state.expanded.has(rec.id);

    const toggleBtn = $('.plToggle', card);
    toggleBtn.textContent = expanded ? '收起' : '展开';
    tracksBox.hidden = !expanded;

    toggleBtn.addEventListener('click', async () => {
      if (!tracksBox.hidden) {
        tracksBox.hidden = true;
        toggleBtn.textContent = '展开';
        state.expanded.delete(rec.id);
        return;
      }
      if (!tracksBox.dataset.loaded) await fillTracks(rec.id, tracksBox);
      tracksBox.hidden = false;
      toggleBtn.textContent = '收起';
      state.expanded.add(rec.id);
    });

    $('.plDl', card).addEventListener('click', async (ev) => {
      const dlBtn = ev.currentTarget;
      dlBtn.disabled = true;
      try {
        const res = await fetch(`/api/lists/${rec.id}/download`, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify(withSources({})),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || `提交失败 ${res.status}`);
        toast(`已开始下载 ${data.total} 首`);
        refreshBatches();
      } catch (err) {
        toast(String(err.message || err));
      } finally {
        dlBtn.disabled = false;
      }
    });

    $('.plDel', card).addEventListener('click', async () => {
      if (!confirm(`删除歌单「${rec.name}」？（已下载的文件不受影响）`)) return;
      try {
        const res = await fetch(`/api/lists/${rec.id}`, { method: 'DELETE' });
        if (!res.ok) throw new Error(`删除失败 ${res.status}`);
        state.expanded.delete(rec.id);
        await loadLists();
        toast('已删除');
      } catch (err) {
        toast(String(err.message || err));
      }
    });

    if (expanded) fillTracks(rec.id, tracksBox);
    box.append(card);
  }
}

const TRACK_PAGE = 40;

async function fillTracks(listId, box) {
  box.innerHTML = '<div class="hint">读取中…</div>';
  let items;
  try {
    const res = await fetch(`/api/lists/${listId}`);
    const data = await res.json();
    items = data.items || [];
  } catch (err) {
    box.innerHTML = `<div class="hint">${escapeHtml(String(err.message || err))}</div>`;
    return;
  }
  box.innerHTML = '';
  if (!items.length) { box.innerHTML = '<div class="hint">空歌单</div>'; return; }

  const head = document.createElement('div');
  head.className = 'plTrackHead';
  head.innerHTML = `
    <label class="pickAll"><input type="checkbox" class="pickAllBox"> 全选未下载</label>
    <button type="button" class="pillBtn pickDl" disabled>下载选中</button>`;
  box.append(head);
  const rows = [];
  const allBox = $('.pickAllBox', head);
  const dlBtn = $('.pickDl', head);
  const syncBtn = () => {
    const n = rows.filter((r) => $('.plPick', r).checked).length;
    dlBtn.disabled = n === 0;
    dlBtn.textContent = n ? `下载选中 ${n} 首` : '下载选中';
  };
  allBox.addEventListener('change', () => {
    for (const r of rows) {
      const cb = $('.plPick', r);
      if (allBox.checked) cb.checked = !['queued', 'searching'].includes($('.tf', r).dataset.s);
    }
    syncBtn();
  });
  dlBtn.addEventListener('click', async () => {
    const indexes = rows
      .filter((r) => $('.plPick', r).checked)
      .map((r) => Number($('.plPick', r).dataset.idx));
    if (!indexes.length) return;
    dlBtn.disabled = true;
    try {
      const res = await fetch(`/api/lists/${listId}/download`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(withSources({ indexes })),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `提交失败 ${res.status}`);
      toast(`已开始下载 ${data.total} 首`);
      refreshBatches();
      setTimeout(() => fillTracks(listId, box), 2500);
    } catch (err) {
      toast(String(err.message || err));
    } finally {
      dlBtn.disabled = false;
    }
  });

  // 200 首一次铺满会把这台 2G 的机器压死，分批渲染
  let cursor = 0;
  const more = document.createElement('button');
  more.type = 'button';
  more.className = 'pillBtn moreBtn';
  const renderMore = () => {
    const slice = items.slice(cursor, cursor + TRACK_PAGE);
    for (const it of slice) {
      const row = document.createElement('label');
      row.className = 'plTrack';
      row.innerHTML = `
        <input type="checkbox" class="plPick" data-idx="${it.idx}">
        <span class="tt"></span><span class="ta"></span><span class="tf"></span>`;
      $('.tt', row).textContent = it.name || '';
      $('.ta', row).textContent = it.singers || '';
      const tf = $('.tf', row);
      tf.textContent = STATUS_TEXT[it.status] || it.status || '';
      tf.dataset.s = it.status || 'new';
      $('.plPick', row).addEventListener('change', syncBtn);
      rows.push(row);
      box.insertBefore(row, more);
    }
    cursor += slice.length;
    const rest = items.length - cursor;
    more.hidden = rest <= 0;
    more.textContent = rest > 0 ? `再显示 ${Math.min(rest, TRACK_PAGE)} 首（还有 ${rest}）` : '';
  };
  more.className = 'pillBtn moreBtn';
  more.addEventListener('click', renderMore);
  box.append(more);
  renderMore();
  syncBtn();
  box.dataset.loaded = '1';
}

/* ---------------- 飞牛歌单（只读）---------------- */
async function loadFnos() {
  const box = $('#fnos');
  box.innerHTML = '<div class="hint">加载中…</div>';
  try {
    const res = await fetch('/api/fnos/playlists?detail=1');
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `读取失败 ${res.status}`);
    state.fnos = data;
    renderFnos();
    $('#fnosHint').textContent = data.exported_at ? `更新 ${String(data.exported_at).slice(11, 16)}` : '';
  } catch (err) {
    box.innerHTML = `<div class="hint">${escapeHtml(String(err.message || err))}</div>`;
  }
}

function renderFnos() {
  const box = $('#fnos');
  box.innerHTML = '';
  const lists = (state.fnos && state.fnos.playlists) || [];
  if (!lists.length) { box.innerHTML = '<div class="hint">飞牛库里还没有歌单</div>'; return; }
  for (const pl of lists) {
    const card = document.createElement('article');
    card.className = 'plCard';
    card.innerHTML = `
      <div class="plHead">
        <span class="plName"></span>
        <span class="plMeta"></span>
        <span class="plActs">
          <button type="button" class="pillBtn plToggle">展开</button>
          <button type="button" class="bulkDl plSave">存为我的歌单</button>
        </span>
      </div>
      <div class="plTracks" hidden></div>`;
    $('.plName', card).textContent = pl.name || '未命名歌单';
    $('.plMeta', card).textContent = `${pl.count} 首`;
    const tracksBox = $('.plTracks', card);
    const toggleBtn = $('.plToggle', card);
    const open = state.openFnos.has(pl.id);
    toggleBtn.textContent = open ? '收起' : '展开';
    if (open) fillFnosTracks(card, tracksBox, pl);

    toggleBtn.addEventListener('click', () => {
      if (!tracksBox.hidden) {
        tracksBox.hidden = true;
        toggleBtn.textContent = '展开';
        state.openFnos.delete(pl.id);
        return;
      }
      fillFnosTracks(card, tracksBox, pl);
      tracksBox.hidden = false;
      toggleBtn.textContent = '收起';
      state.openFnos.add(pl.id);
    });

    $('.plSave', card).addEventListener('click', async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      try {
        const tracks = pl.tracks || [];
        if (!tracks.length) throw new Error('歌单是空的');
        const text = tracks.map((t) => (t.artists ? `${t.title} - ${t.artists}` : t.title)).join('\n');
        const res = await fetch('/api/lists', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ name: `飞牛 · ${pl.name}`, kind: 'text', value: text }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || `保存失败 ${res.status}`);
        toast(`已存为「${data.name}」${data.count} 首`);
        await loadLists();
      } catch (err) {
        toast(String(err.message || err));
      } finally {
        btn.disabled = false;
      }
    });
    box.append(card);
  }
}

function fillFnosTracks(card, box, pl) {
  const tracks = pl.tracks || [];
  box.innerHTML = '';
  if (!tracks.length) { box.innerHTML = '<div class="hint">空歌单</div>'; return; }
  for (const t of tracks) {
    const row = document.createElement('div');
    row.className = 'plTrack';
    row.innerHTML = '<span class="tt"></span><span class="ta"></span><span class="tf"></span>';
    $('.tt', row).textContent = t.title || '';
    $('.ta', row).textContent = t.artists || '';
    $('.tf', row).textContent = t.suffix || '';
    box.append(row);
  }
}

/* ---------------- 音源选择 ---------------- */
function withSources(payload) {
  const picked = [...state.sources];
  const thr = Number($('#thrPick')?.value || 3);
  const body = { ...payload, workers: thr };
  return picked.length ? { ...body, sources: picked } : body;
}

async function loadSources() {
  const box = $('#srcPick');
  try {
    const res = await fetch('/api/sources');
    const data = await res.json();
    state.allSources = data.sources || [];
    const defaults = data.defaults || [];
    state.sources = new Set(defaults);
    box.innerHTML = '<span class="srcPickLabel">下载音源</span>';
    const extra = [];
    for (const item of state.allSources) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'qChip' + (state.sources.has(item.name) ? ' on' : '');
      b.textContent = (state.sources.has(item.name) ? '✓ ' : '') + (item.label || item.name);
      b.title = item.name;
      b.addEventListener('click', () => {
        if (state.sources.has(item.name)) {
          if (state.sources.size <= 1) { toast('至少留一个音源'); return; }
          state.sources.delete(item.name);
        } else {
          state.sources.add(item.name);
        }
        b.className = 'qChip' + (state.sources.has(item.name) ? ' on' : '');
        b.textContent = (state.sources.has(item.name) ? '✓ ' : '') + (item.label || item.name);
      });
      box.append(b);
      if (!state.sources.has(item.name)) { b.hidden = true; extra.push(b); }
    }
    if (extra.length) {
      const more = document.createElement('button');
      more.type = 'button';
      more.className = 'qChip more';
      more.textContent = `更多音源 +${extra.length}`;
      more.addEventListener('click', () => {
        const show = extra[0].hidden;
        for (const b of extra) b.hidden = !show;
        more.textContent = show ? '收起音源' : `更多音源 +${extra.length}`;
      });
      box.append(more);
    }
  } catch (err) {
    box.innerHTML = '<span class="srcPickLabel">下载音源</span><span class="hint">音源加载失败</span>';
  }
}

/* ---------------- 下载进度 ---------------- */
async function refreshBatches() {
  let data;
  try {
    const res = await fetch('/api/batches?limit=10');
    if (!res.ok) return;
    data = await res.json();
  } catch (err) { return; }
  const list = data.batches || [];
  const box = $('#batchList');
  if (!list.length) { box.innerHTML = '<div class="hint">还没有下载任务</div>'; return; }
  box.innerHTML = '';
  let running = false;
  for (const b of list) {
    if (b.status === 'running') running = true;
    const row = document.createElement('div');
    row.className = 'task';
    row.innerHTML = '<div class="tName"></div><div class="tSub"></div><div class="tState"></div><div class="tBar"><i></i></div>';
    $('.tName', row).textContent = b.title || '批次';
    $('.tSub', row).textContent = b.message || '';
    const st = $('.tState', row);
    const done = b.done || 0;
    const failed = b.failed || 0;
    const finished = done + failed;
    st.innerHTML = `<em class="ok">${done}</em> 成功<i>·</i><em class="bad">${failed}</em> 失败<i>·</i>${finished}/${b.total}`;
    if (failed) st.classList.add('err');
    else st.classList.remove('err');
    $('.tBar i', row).style.width = `${Math.round((finished / Math.max(1, b.total)) * 100)}%`;
    const ctlRow = document.createElement('div');
    ctlRow.className = 'tCtlRow';
    if (b.status === 'running' || b.status === 'paused') {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'pillBtn';
      btn.textContent = b.status === 'paused' ? '继续' : '暂停';
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        try {
          const act = b.status === 'paused' ? 'resume' : 'pause';
          const r = await fetch(`/api/batches/${b.id}/${act}`, { method: 'POST' });
          const d = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(d.detail || `失败 ${r.status}`);
          toast(act === 'pause' ? '已暂停' : '继续下载');
          refreshBatches();
        } catch (err) {
          toast(String(err.message || err));
        } finally {
          btn.disabled = false;
        }
      });
      ctlRow.append(btn);
    }
    const del = document.createElement('button');
    del.type = 'button';
    del.className = 'pillBtn ghost sm';
    del.textContent = '删除';
    del.addEventListener('click', async () => {
      del.disabled = true;
      try {
        const r = await fetch(`/api/batches/${b.id}`, { method: 'DELETE' });
        const d = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(d.detail || `失败 ${r.status}`);
        refreshBatches();
      } catch (err) {
        toast(String(err.message || err));
        del.disabled = false;
      }
    });
    ctlRow.append(del);
    row.append(ctlRow);
    box.append(row);
  }
  $('#batchHint').textContent = running ? '进行中…' : '';
  clearTimeout(state.batchTimer);
  if (running) state.batchTimer = setTimeout(refreshBatches, 4000);
}

/* ---------------- wires ---------------- */
$('#kindPick').addEventListener('click', (e) => {
  const btn = e.target.closest('.qChip[data-kind]');
  if (btn) setKind(btn.dataset.kind);
});
$('#saveBtn').addEventListener('click', (e) => { e.preventDefault(); saveList(); });
$('#fnosReload').addEventListener('click', () => loadFnos());

boot();
loadSources();
loadLists();
loadFnos();
refreshBatches();
