// 下载页：进行中的队列 + 历史记录（分页 / 按状态筛选）。
import { $, $$, escapeHtml, toast, setupStage, fmtSize, fmtTime } from './common.js';

setupStage();

const state = {
  history: [],
  offset: 0,
  pageSize: 40,
  filter: 'all',      // all | done | error
  total: 0,
  timer: 0,
  loading: false,
};

const STATUS_TEXT = {
  queued: '排队中',
  downloading: '下载中',
  done: '完成',
  error: '失败',
};

/* ---------------- 进行中 ---------------- */
function renderQueue(tasks) {
  const box = $('#queue');
  $('#queueHead').textContent = tasks.length ? `进行中 · ${tasks.length}` : '进行中';
  if (!tasks.length) {
    box.innerHTML = '<div class="emptyTip">没有任务</div>';
    return;
  }
  box.innerHTML = tasks
    .map((t) => {
      const pct = Math.round((Number(t.progress) || 0) * 100);
      return `<div class="dlRow" data-id="${escapeHtml(t.id)}">
        <div class="dlName">${escapeHtml(t.title || '-')}</div>
        <div class="dlSub">${escapeHtml(t.artist || '')}${t.source ? ' · ' + escapeHtml(t.source) : ''}</div>
        <div class="dlState">${escapeHtml(STATUS_TEXT[t.status] || t.status)}</div>
        <div class="dlBar"><i style="width:${pct}%"></i></div>
        <div class="dlMsg">${escapeHtml((t.message || '').slice(0, 60))}</div>
      </div>`;
    })
    .join('');
}

async function loadQueue() {
  const [queued, downloading] = await Promise.all([
    fetch('/api/tasks?status=queued&limit=50').then((r) => r.json()).catch(() => ({ tasks: [] })),
    fetch('/api/tasks?status=downloading&limit=50').then((r) => r.json()).catch(() => ({ tasks: [] })),
  ]);
  const list = [...(downloading.tasks || []), ...(queued.tasks || [])];
  renderQueue(list);
  const active = list.length > 0;
  $('#queueBlock').dataset.active = active ? '1' : '0';
  if (active && !state.timer) {
    state.timer = setInterval(() => {
      loadQueue().catch(() => {});
      if (!$('#queueBlock').dataset.active || $('#queueBlock').dataset.active === '0') {
        clearInterval(state.timer);
        state.timer = 0;
        loadHistory(true);
      }
    }, 2000);
  } else if (!active && state.timer) {
    clearInterval(state.timer);
    state.timer = 0;
  }
}

/* ---------------- 历史 ---------------- */
function rowHtml(t) {
  const st = t.status === 'done' ? 'ok' : t.status === 'error' ? 'err' : 'run';
  const link =
    t.status === 'done' && t.file_path
      ? `<a class="dlLink" href="/api/tasks/${encodeURIComponent(t.id)}/file" title="${escapeHtml(t.file_path)}">保存文件</a>`
      : '';
  const err = t.status === 'error' ? `<div class="dlErr">${escapeHtml((t.error || t.message || '').slice(0, 120))}</div>` : '';
  return `<div class="dlRow hist">
    <div class="dlName">${escapeHtml(t.title || '-')}</div>
    <div class="dlSub">${escapeHtml(t.artist || '')}${t.source ? ' · ' + escapeHtml(t.source) : ''}${t.size_bytes ? ' · ' + fmtSize(t.size_bytes) : ''}</div>
    <div class="dlState ${st}">${escapeHtml(STATUS_TEXT[t.status] || t.status)}</div>
    <div class="dlTime">${fmtTime(t.created_at)}</div>
    ${link}
    ${err}
  </div>`;
}

async function loadHistory(reset = false) {
  if (state.loading) return;
  state.loading = true;
  if (reset) {
    state.history = [];
    state.offset = 0;
  }
  const q = new URLSearchParams({ limit: String(state.pageSize), offset: String(state.offset) });
  if (state.filter !== 'all') q.set('status', state.filter);
  try {
    const data = await fetch('/api/tasks?' + q.toString()).then((r) => r.json());
    state.total = data.total || 0;
    const rows = (data.tasks || []).filter((t) => !['queued', 'downloading'].includes(t.status));
    state.history.push(...rows);
    state.offset += state.pageSize;
    renderHistory();
  } catch (err) {
    toast('历史加载失败：' + (err.message || err));
  } finally {
    state.loading = false;
  }
}

function renderHistory() {
  const box = $('#history');
  $('#historyHead').textContent = `下载历史 · ${state.total}`;
  if (!state.history.length) {
    box.innerHTML = '<div class="emptyTip">没有记录</div>';
    $('#moreBtn').hidden = true;
    return;
  }
  box.innerHTML = state.history.map(rowHtml).join('');
  const shown = state.history.length;
  $('#moreBtn').hidden = shown >= state.total;
  $('#moreBtn').textContent = `加载更多（已显示 ${shown} / ${state.total}）`;
}

function setFilter(filter) {
  state.filter = filter;
  for (const b of $$('#histFilter .qChip')) b.setAttribute('aria-pressed', String(b.dataset.f === filter));
  loadHistory(true);
}

$('#histFilter').addEventListener('click', (ev) => {
  const chip = ev.target.closest('.qChip');
  if (chip) setFilter(chip.dataset.f);
});
$('#moreBtn').addEventListener('click', () => loadHistory(false));
$('#reloadBtn').addEventListener('click', () => {
  loadQueue().catch(() => {});
  loadHistory(true);
});

loadQueue().catch((err) => toast('队列加载失败：' + (err.message || err)));
loadHistory(true);
