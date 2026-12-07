// 多个页面共用的少量工具：DOM、toast、背景绘制、透镜舞台初始化。
import {createGlassSystem, createComponent} from '../design-system/index.js';

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];

export function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

let toastEl = null;
export function toast(text, ms = 2600) {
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

const PALETTE = {
  grid:   { bg: '#e6edef', blobs: [[.18,.06,.55,'rgba(150,214,214,.34)'],[.86,.10,.50,'rgba(196,178,222,.26)'],[.50,.92,.70,'rgba(226,209,160,.22)']], grid: 'rgba(24,58,70,.10)' },
  aurora: { bg: '#e7f1ee', blobs: [[.12,.10,.60,'rgba(126,205,190,.42)'],[.82,.18,.55,'rgba(150,186,238,.34)'],[.55,.95,.65,'rgba(232,214,166,.28)']], grid: 'rgba(26,70,74,.07)' },
  sunset: { bg: '#f3e7e2', blobs: [[.20,.08,.55,'rgba(240,176,138,.45)'],[.85,.16,.50,'rgba(228,140,160,.32)'],[.50,.95,.70,'rgba(246,214,168,.30)']], grid: 'rgba(84,44,44,.07)' },
  ocean:  { bg: '#173c55', blobs: [[.18,.08,.60,'rgba(72,148,178,.55)'],[.84,.14,.52,'rgba(58,96,142,.50)'],[.50,.94,.70,'rgba(96,170,180,.30)']], grid: 'rgba(210,238,248,.10)' },
};

export function paintArtwork(ctx, { width, height, scene }) {
  const p = PALETTE[scene] || PALETTE.grid;
  ctx.fillStyle = p.bg;
  ctx.fillRect(0, 0, width, height);
  for (const [cx, cy, r, col] of p.blobs) {
    const g = ctx.createRadialGradient(width * cx, height * cy, 0, width * cx, height * cy, width * r);
    g.addColorStop(0, col);
    g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, width, height);
  }
  ctx.strokeStyle = p.grid;
  ctx.lineWidth = 1;
  for (let x = 0; x < width; x += 34) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, height); ctx.stroke(); }
  for (let y = 0; y < height; y += 34) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(width, y); ctx.stroke(); }
}

export const SCENES = [
  { value: 'aurora', label: '流光' },
  { value: 'sunset', label: '日落' },
  { value: 'ocean', label: '深海' },
  { value: 'grid', label: '网格' },
];

/** 初始化玻璃背景 + 场景切换 + 健康状态，返回 sys（可能为 null） */
export function setupStage() {
  let sys = null;
  try {
    sys = createGlassSystem(document.body, {
      material: { refraction: 0.65, blur: 0.12, dispersion: 1 },
      scene: 'grid',
      motion: true,
      elasticity: 0.51,
      artwork: paintArtwork,
    });
    const kick = () => { try { window.dispatchEvent(new Event('resize')); } catch (e) {} };
    setTimeout(kick, 200); setTimeout(kick, 900); setTimeout(kick, 2000);
  } catch (err) {
    document.body.classList.add('lens-fallback');
  }

  try {
    const sceneTabs = createComponent('choices', {
      label: '背景场景',
      options: SCENES,
      value: 'grid',
      onChange: (value) => {
        document.body.dataset.scene = value;
        if (sys) sys.setScene(value);
      },
    });
    $('#sceneTabs')?.append(sceneTabs.element);
  } catch (err) { console.warn('scene tabs unavailable', err); }

  function checkHealth() {
    return fetch('/api/health', { cache: 'no-store' })
      .then((r) => r.json())
      .then((h) => {
        const live = $('.live');
        if (live) { live.dataset.ok = h.ok ? '1' : '0'; live.style.cursor = ''; live.title = ''; live.onclick = null; }
        const t = $('#statusText');
        if (t) t.textContent = h.ok ? `就绪 · ${h.version} · ${h.library_writable ? '库可写' : '库只读'}` : '后端异常';
        clearTimeout(checkHealth._t);
        checkHealth._t = setTimeout(checkHealth, 30000);
      })
      .catch(() => {
        const live = $('.live');
        if (live) {
          live.dataset.ok = '0';
          live.style.cursor = 'pointer';
          live.title = '点一下重新检测';
          live.onclick = () => { live.onclick = null; checkHealth(); };
        }
        const t = $('#statusText');
        if (t) t.textContent = '无法连接后端';
        clearTimeout(checkHealth._t);
        checkHealth._t = setTimeout(checkHealth, 5000);
      });
  }
  checkHealth();

  return sys;
}

export function fmtSize(bytes) {
  const n = Number(bytes || 0);
  if (!n) return '';
  if (n > 1073741824) return `${(n / 1073741824).toFixed(2)} GB`;
  if (n > 1048576) return `${(n / 1048576).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(n / 1024))} KB`;
}

export function fmtTime(ts) {
  const d = new Date(Number(ts || 0) * 1000);
  const p = (x) => String(x).padStart(2, '0');
  return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
