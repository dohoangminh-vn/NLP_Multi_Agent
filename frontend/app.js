/* Giao diện giáo viên – Hệ thống đa tác tử soạn giáo án Tin học 10.
 *
 * Vanilla JS, không cần build. Hợp đồng API/SSE: README.md, mục "Hợp đồng API & SSE".
 * Nguyên tắc an toàn: mọi dữ liệu từ máy chủ đều được đưa vào DOM bằng
 * textContent / createTextNode (tuyệt đối không dùng innerHTML với dữ liệu).
 */
'use strict';

/* ------------------------------------------------------------------ *
 * Hằng số & dữ liệu dự phòng
 * ------------------------------------------------------------------ */

const API = {
  health: '/api/health',
  meta: '/api/meta',
  demoList: '/api/demo/list',
  start: '/api/lesson/start',
  resume: '/api/lesson/resume',
  profiles: '/api/profiles',
  profile: (id) => '/api/profiles/' + encodeURIComponent(id),
  materials: '/api/materials',
  materialUpload: '/api/materials/upload',
  material: (id) => '/api/materials/' + encodeURIComponent(id),
  demoStream: (scenario, speed) => {
    const qs = new URLSearchParams();
    qs.set('speed', String(speed || 1));
    if (scenario) qs.set('scenario', String(scenario));
    return '/api/demo/stream?' + qs.toString();
  },
  exportDocx: (threadId, fmt) => '/api/lesson/' + encodeURIComponent(threadId) + '/export' + (fmt ? '?format=' + encodeURIComponent(fmt) : ''),
};

const FALLBACK_LESSONS = [
  { bai: 16, title: 'Ngôn ngữ lập trình bậc cao và Python', sgk_pages: [86, 90] },
  { bai: 17, title: 'Biến và lệnh gán', sgk_pages: [91, 96] },
  { bai: 18, title: 'Các lệnh vào ra đơn giản', sgk_pages: [97, 100] },
  { bai: 19, title: 'Câu lệnh rẽ nhánh if', sgk_pages: [101, 104] },
  { bai: 20, title: 'Câu lệnh lặp for', sgk_pages: [105, 107] },
  { bai: 21, title: 'Câu lệnh lặp while', sgk_pages: [108, 110] },
  { bai: 22, title: 'Kiểu dữ liệu danh sách', sgk_pages: [111, 114] },
  { bai: 23, title: 'Một số lệnh làm việc với dữ liệu danh sách', sgk_pages: [115, 118] },
  { bai: 24, title: 'Xâu kí tự', sgk_pages: [119, 122] },
  { bai: 25, title: 'Một số lệnh làm việc với xâu kí tự', sgk_pages: [123, 126] },
  { bai: 26, title: 'Hàm trong Python', sgk_pages: [127, 130] },
  { bai: 27, title: 'Tham số của hàm', sgk_pages: [131, 135] },
  { bai: 28, title: 'Phạm vi của biến', sgk_pages: [136, 140] },
  { bai: 29, title: 'Nhận biết lỗi chương trình', sgk_pages: [141, 144] },
];

const FALLBACK_SCOPE_MODES = [
  { value: '45m_theory', label: '45p Lý thuyết', minutes: 45 },
  { value: '45m_practice', label: '45p Thực hành', minutes: 45 },
  { value: '90m_full', label: '90p Trọn bài', minutes: 90 },
];

const RATIO_PRESETS = [
  { id: 'balanced', label: 'Đại trà', tip: 'Đại trà · 30% / 50% / 20%', ratios: { basic: 30, standard: 50, advanced: 20 } },
  { id: 'support', label: 'Hỗ trợ', tip: 'Hỗ trợ cơ bản · 50% / 35% / 15%', ratios: { basic: 50, standard: 35, advanced: 15 } },
  { id: 'advanced', label: 'Mũi nhọn', tip: 'Mũi nhọn · 15% / 40% / 45%', ratios: { basic: 15, standard: 40, advanced: 45 } },
];

const RATIO_TIER_LABELS = {
  basic: 'Cơ bản',
  standard: 'Đạt chuẩn',
  advanced: 'Nâng cao',
};
let activeRatioHover = null;

const DEFAULT_DEMO_ITEMS = [
  {
    id: '',
    label: 'Bài 20 · Câu lệnh lặp for (Mock Đỏ → Xanh)',
    bai: 20,
    mock: true,
  },
];

const DEFAULT_LESSON = 20;
const RATIO_KEYS = ['basic', 'standard', 'advanced'];
const TIERS = ['Cơ bản', 'Đạt chuẩn', 'Nâng cao'];
const DEMO_MIN_GAP_MS = 450;

const NODE_META = {
  retriever: { title: 'Truy xuất học liệu (Multimodal RAG)', short: 'RAG' },
  profiler: { title: 'Phân tích hồ sơ lớp & Bloom', short: 'HS' },
  outline_planner: { title: 'Lập khung hoạt động', short: 'KH' },
  human_review: { title: 'Giáo viên duyệt khung (HITL)', short: 'GV' },
  detail_designer: { title: 'Thiết kế chi tiết & Phiếu học tập', short: 'TK' },
  classroom_simulator: { title: 'Mô phỏng 3 học sinh phản biện', short: 'MP' },
  critic: { title: 'Kiểm định Bloom + AST + Sandbox', short: 'KĐ' },
  export: { title: 'Đóng gói giáo án', short: 'XU' },
};

const BLOOM_LEVELS = ['Nhớ', 'Hiểu', 'Vận dụng', 'Phân tích', 'Đánh giá', 'Sáng tạo'];
const BLOOM_TO_GDPT = {
  'Nhớ': 'Nhận biết',
  'Hiểu': 'Thông hiểu',
  'Vận dụng': 'Vận dụng',
  'Phân tích': 'Vận dụng cao',
  'Đánh giá': 'Vận dụng cao',
  'Sáng tạo': 'Vận dụng cao',
};
const PERSONA_DIFF_LABEL = {
  too_easy: { text: 'Hơi dễ', kind: 'warn' },
  appropriate: { text: 'Vừa sức', kind: 'ok' },
  too_hard: { text: 'Hơi khó', kind: 'bad' },
};

const SCORE_LABELS = [
  ['faithfulness', 'Độ trung thành nguồn (Faithfulness)'],
  ['citation_precision', 'Độ chính xác trích dẫn'],
  ['yccd_coverage', 'Độ phủ YCCĐ'],
  ['differentiation', 'Mức phân hoá 3 phiếu'],
];

const STEP_LABELS = [
  ['step1_transfer', 'Bước 1. Chuyển giao nhiệm vụ'],
  ['step2_execute', 'Bước 2. Thực hiện nhiệm vụ'],
  ['step3_report', 'Bước 3. Báo cáo, thảo luận'],
  ['step4_conclude', 'Bước 4. Kết luận, nhận định'],
];

const STATUS_TEXT = {
  running: 'Đang chạy',
  done: 'Hoàn tất',
  waiting: 'Chờ giáo viên duyệt',
  red: 'KHÔNG ĐẠT',
  green: 'ĐẠT',
  error: 'Lỗi',
  stopped: 'Đã dừng',
};

const STATUS_PILL = {
  running: 'pill--running',
  done: 'pill--done',
  waiting: 'pill--waiting',
  red: 'pill--red',
  green: 'pill--green',
  error: 'pill--red',
  stopped: 'pill--muted',
};

/* ------------------------------------------------------------------ *
 * Tiện ích thuần (không phụ thuộc DOM – kiểm thử được bằng Node)
 * ------------------------------------------------------------------ */

/**
 * Bộ phân tích SSE tăng dần. Gọi push(text) với từng đoạn văn bản đã giải mã,
 * end() khi luồng đóng. onEvent nhận {event, data}.
 */
function createSSEParser(onEvent) {
  let buffer = '';
  let eventType = '';
  let dataLines = [];
  let sawFirstChunk = false;

  function dispatch() {
    if (dataLines.length === 0) {
      eventType = '';
      return;
    }
    const ev = { event: eventType || 'message', data: dataLines.join('\n') };
    eventType = '';
    dataLines = [];
    onEvent(ev);
  }

  function processLine(line) {
    if (line === '') {
      dispatch();
      return;
    }
    if (line.charAt(0) === ':') return;
    const idx = line.indexOf(':');
    let field;
    let value;
    if (idx === -1) {
      field = line;
      value = '';
    } else {
      field = line.slice(0, idx);
      value = line.slice(idx + 1);
      if (value.charAt(0) === ' ') value = value.slice(1);
    }
    if (field === 'event') eventType = value;
    else if (field === 'data') dataLines.push(value);
  }

  return {
    push(text) {
      if (!text) return;
      if (!sawFirstChunk) {
        sawFirstChunk = true;
        if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
      }
      buffer += text;
      let start = 0;
      for (let i = 0; i < buffer.length; i++) {
        const c = buffer.charAt(i);
        if (c !== '\n' && c !== '\r') continue;
        if (c === '\r' && i + 1 >= buffer.length) break;
        processLine(buffer.slice(start, i));
        if (c === '\r' && buffer.charAt(i + 1) === '\n') i++;
        start = i + 1;
      }
      buffer = buffer.slice(start);
    },
    end() {
      if (buffer.length) {
        processLine(buffer.replace(/\r$/, ''));
        buffer = '';
      }
      dispatch();
    },
  };
}

/**
 * Đọc một Response SSE (fetch) đến hết, gọi tuần tự `handler(ev)`.
 */
async function consumeSSE(response, handler) {
  if (!response.body || typeof response.body.getReader !== 'function') {
    throw new Error('Trình duyệt không hỗ trợ đọc luồng dữ liệu (ReadableStream).');
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  const queue = [];
  const parser = createSSEParser((ev) => queue.push(ev));
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      parser.push(decoder.decode(value, { stream: true }));
      while (queue.length) await handler(queue.shift());
    }
    parser.push(decoder.decode());
    parser.end();
    while (queue.length) await handler(queue.shift());
  } finally {
    try { reader.releaseLock(); } catch (_) { /* đã giải phóng */ }
  }
}

/** Đặt `key` = value, hai khoá còn lại chia phần còn lại theo tỉ lệ hiện có; tổng luôn = 100. */
function rebalanceRatios(ratios, key, value) {
  const v = Math.max(0, Math.min(100, Math.round(Number(value) || 0)));
  const others = RATIO_KEYS.filter((k) => k !== key);
  const a = others[0];
  const b = others[1];
  const remaining = 100 - v;
  const sumOthers = (ratios[a] || 0) + (ratios[b] || 0);
  let na;
  if (sumOthers <= 0) na = Math.floor(remaining / 2);
  else na = Math.round((remaining * (ratios[a] || 0)) / sumOthers);
  na = Math.max(0, Math.min(remaining, na));
  const out = {};
  out[key] = v;
  out[a] = na;
  out[b] = remaining - na;
  return out;
}

function sumRatios(r) {
  return RATIO_KEYS.reduce((s, k) => s + (Number(r[k]) || 0), 0);
}

function parseJSONSafe(text) {
  if (text == null || text === '') return {};
  try {
    return JSON.parse(text);
  } catch (_) {
    return { _raw: text };
  }
}

/**
 * Tách văn bản có chứa khối ```code``` thành mảng [{type: 'text'|'code', content, lang?}].
 * Giữ nguyên toàn bộ thụt lề Python bên trong khối code.
 */
function parseFencedBlocks(raw) {
  const str = String(raw == null ? '' : raw);
  if (str.trim() === '') return [];
  const lines = str.replace(/\r\n/g, '\n').split('\n');
  const blocks = [];
  let inCode = false;
  let lang = '';
  let buf = [];

  function flushText() {
    const txt = buf.join('\n').replace(/^\n+|\n+$/g, '');
    if (txt.trim() !== '') blocks.push({ type: 'text', content: txt });
    buf = [];
  }

  function flushCode() {
    blocks.push({ type: 'code', lang, content: buf.join('\n') });
    buf = [];
    lang = '';
  }

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const fence = /^\s*```([\w+-]*)\s*$/.exec(line);
    if (fence) {
      if (!inCode) {
        flushText();
        inCode = true;
        lang = fence[1] || '';
      } else {
        flushCode();
        inCode = false;
      }
    } else {
      buf.push(line);
    }
  }
  if (inCode) flushCode();
  else flushText();
  return blocks;
}

function asArray(x) {
  return Array.isArray(x) ? x : [];
}

function objs(x) {
  return asArray(x).filter((o) => o && typeof o === 'object');
}

function normalizeTier(s) {
  return String(s || '').normalize('NFC').trim().toLowerCase();
}

function formatPct(x) {
  const n = Number(x);
  if (x == null || !Number.isFinite(n)) return '—';
  return Math.round(n * 100) + '%';
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function makeAbortError() {
  const err = new Error('Đã dừng phiên.');
  err.name = 'AbortError';
  return err;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    createSSEParser,
    consumeSSE,
    rebalanceRatios,
    sumRatios,
    parseJSONSafe,
    parseFencedBlocks,
  };
}

/* ------------------------------------------------------------------ *
 * Tiện ích DOM (An toàn XSS)
 * ------------------------------------------------------------------ */

const $ = (id) => document.getElementById(id);

function h(tag, props) {
  const node = document.createElement(tag);
  if (props) {
    Object.keys(props).forEach((k) => {
      const v = props[k];
      if (v == null || v === false) return;
      if (k === 'class') node.className = v;
      else if (k === 'text') node.textContent = String(v);
      else if (k.slice(0, 2) === 'on' && typeof v === 'function') node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? '' : String(v));
    });
  }
  for (let i = 2; i < arguments.length; i++) appendChild(node, arguments[i]);
  return node;
}

function appendChild(node, child) {
  if (child == null || child === false) return;
  if (Array.isArray(child)) {
    child.forEach((c) => appendChild(node, c));
    return;
  }
  node.appendChild(child instanceof Node ? child : document.createTextNode(String(child)));
}

function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

/** Văn bản có đoạn `code` trong dấu backtick → các node text + <code>, vẫn an toàn XSS. */
function richText(str) {
  const parts = String(str == null ? '' : str).split(/`([^`]+)`/);
  return parts.map((p, i) => (i % 2 === 1 ? h('code', { class: 'inline-code' }, p) : p));
}

function textOrDash(s) {
  return s == null || String(s).trim() === '' ? '—' : String(s);
}

function badge(text, kind, title) {
  return h('span', { class: 'badge badge--' + (kind || 'muted'), title: title || null }, text);
}

async function copyToClipboard(text) {
  const content = String(text == null ? '' : text);
  if (typeof navigator !== 'undefined' && navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
    await navigator.clipboard.writeText(content);
    return;
  }
  const ta = h('textarea', { class: 'visually-hidden', readonly: true });
  ta.value = content;
  document.body.appendChild(ta);
  ta.select();
  document.execCommand('copy');
  ta.remove();
}

function codeBlock(code, emptyText) {
  const raw = String(code == null ? '' : code);
  if (raw.trim() === '') return h('p', { class: 'muted' }, emptyText || '(Không có)');
  let timer = null;
  const copyBtn = h('button', {
    type: 'button',
    class: 'code-copy',
    'aria-label': 'Sao chép mã nguồn',
    onclick: async () => {
      try {
        await copyToClipboard(raw);
        copyBtn.textContent = 'Đã chép';
        copyBtn.classList.add('is-copied');
        if (timer) clearTimeout(timer);
        timer = setTimeout(() => {
          copyBtn.textContent = 'Sao chép';
          copyBtn.classList.remove('is-copied');
        }, 1600);
      } catch (_) {
        copyBtn.textContent = 'Lỗi chép';
      }
    },
  }, 'Sao chép');
  return h('div', { class: 'code-wrap' }, h('pre', { class: 'code' }, h('code', null, raw)), copyBtn);
}

/** Hiển thị văn bản có cả đoạn thường (giữ xuống dòng + `inline code`) lẫn khối ```python ... ```. */
function renderFormattedText(value) {
  const blocks = parseFencedBlocks(value);
  if (!blocks.length) return h('span', { class: 'muted' }, '—');
  if (blocks.length === 1 && blocks[0].type === 'text') {
    return renderReadableText(blocks[0].content);
  }
  return h('div', { class: 'rich-blocks' }, blocks.map((b) => (
    b.type === 'code'
      ? codeBlock(b.content)
      : renderReadableText(b.content)
  )));
}

/** Render Markdown pipe tables as accessible HTML tables; all cell content stays text-only. */
function renderReadableText(value) {
  const lines = String(value == null ? '' : value).split('\n');
  const children = [];
  let prose = [];
  const flushProse = () => {
    if (prose.length) children.push(...renderProseLines(prose));
    prose = [];
  };
  const cells = (line) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((x) => x.trim());
  const isTableRule = (line) => /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$/.test(line.trim());

  for (let i = 0; i < lines.length; i++) {
    if (lines[i].includes('|') && i + 1 < lines.length && isTableRule(lines[i + 1])) {
      flushProse();
      const headers = cells(lines[i]);
      const rows = [];
      i += 2;
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        rows.push(cells(lines[i]));
        i++;
      }
      i--;
      children.push(h('div', { class: 'table-wrap markdown-table-wrap' },
        h('table', { class: 'table markdown-table' },
          h('thead', null, h('tr', null, headers.map((cell) => h('th', { scope: 'col' }, richText(cell))))),
          h('tbody', null, rows.map((row) => h('tr', null, headers.map((_, j) => h('td', null, richText(row[j] || '')))))))));
    } else {
      prose.push(lines[i]);
    }
  }
  flushProse();
  return h('div', { class: 'formatted-content' }, children);
}

function renderProseLines(lines) {
  const out = [];
  let plain = [];
  let i = 0;
  const flushPlain = () => {
    const text = plain.join('\n').trim();
    if (text) out.push(h('div', { class: 'prewrap' }, richText(text)));
    plain = [];
  };
  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) {
      if (plain.length && plain[plain.length - 1] !== '') plain.push('');
      i++;
      continue;
    }
    const task = line.match(/^(Nhiệm vụ\s*[\d.]+)\.?\s*(.*)$/i);
    const misconception = line.match(/^(Tình huống ngộ nhận\s*&\s*Phản ví dụ\s*[–-]?\s*)(.*)$/i);
    if (task || misconception) {
      flushPlain();
      const isTask = Boolean(task);
      const title = isTask ? [task[1], task[2]].filter(Boolean).join(' · ') : (misconception[2] || 'Tình huống ngộ nhận & Phản ví dụ');
      const body = [];
      i++;
      while (i < lines.length && lines[i].trim() && !/^(Nhiệm vụ\s*[\d.]+|Tình huống ngộ nhận\s*&\s*Phản ví dụ)/i.test(lines[i].trim())) {
        body.push(lines[i].trim());
        i++;
      }
      out.push(h('section', { class: isTask ? 'lesson-callout lesson-callout--task' : 'lesson-callout lesson-callout--misconception' },
        h('h5', { class: 'lesson-callout__title' },
          h('span', { class: 'lesson-callout__dot', 'aria-hidden': 'true' }),
          title),
        body.length ? h('div', { class: 'lesson-callout__body' }, body.map((item) => h('p', null, richText(item)))) : null));
      continue;
    }
    if (/^Ngữ liệu bảng SGK\s*:/i.test(line)) {
      flushPlain();
      out.push(h('div', { class: 'content-kicker' }, line.replace(/\s*:\s*$/, '')));
      i++;
      continue;
    }
    plain.push(lines[i]);
    i++;
  }
  flushPlain();
  return out;
}

/* ------------------------------------------------------------------ *
 * Trạng thái ứng dụng
 * ------------------------------------------------------------------ */

const state = {
  lessons: FALLBACK_LESSONS.slice(),
  scopeModes: FALLBACK_SCOPE_MODES.slice(),
  demoItems: DEFAULT_DEMO_ITEMS.slice(),
  lessonMode: 'programming',
  profiles: [],
  selectedProfileId: '',
  materials: [],
  selectedMaterialIds: new Set(),
  ratios: { basic: 30, standard: 50, advanced: 20 },
  busy: false,
  run: null,
};

function newRun(mode) {
  return {
    id: Date.now() + Math.random(),
    mode, // 'live' | 'demo'
    demoScenario: '',
    demoLabel: '',
    demoSpeed: 1,
    threadId: null,
    lessonBai: null,
    targetMinutes: 45,
    request: null,
    abort: new AbortController(),
    cancelled: false,
    failed: false,
    final: null,
    approvedOutline: null,
    hitlConfirmedAt: 0,
    paceMs: 0,
    lastDispatch: 0,
    cards: [],
    criticRounds: [],
    hitl: null,
  };
}

/* ------------------------------------------------------------------ *
 * Thông báo
 * ------------------------------------------------------------------ */

function showAlert(kind, title, message) {
  const box = h('div', { class: 'alert alert--' + kind, role: kind === 'error' ? 'alert' : 'status' },
    h('div', { class: 'alert__body' },
      h('strong', { class: 'alert__title' }, title),
      message ? h('span', { class: 'alert__msg' }, ' ' + message) : null),
    h('button', {
      type: 'button', class: 'alert__close', 'aria-label': 'Đóng thông báo',
      onclick: () => box.remove(),
    }, '×'));
  $('alerts').appendChild(box);
  box.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  return box;
}

function clearAlerts() {
  clear($('alerts'));
}

/* ------------------------------------------------------------------ *
 * Khởi tạo: health, meta, demo list, form cấu hình
 * ------------------------------------------------------------------ */

async function fetchJSON(url, timeoutMs) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs || 5000);
  try {
    const resp = await fetch(url, { signal: ctrl.signal, headers: { Accept: 'application/json' } });
    if (!resp.ok) throw new Error('HTTP ' + resp.status);
    return await resp.json();
  } finally {
    clearTimeout(timer);
  }
}

async function loadHealth() {
  const chip = $('health-chip');
  if (!chip) return;
  try {
    await fetchJSON(API.health, 4000);
    chip.hidden = true;
  } catch (_) {
    chip.className = 'chip chip--warn';
    chip.textContent = 'Mất kết nối máy chủ';
    chip.hidden = false;
  }
}

async function loadMeta() {
  const note = $('meta-note');
  try {
    const data = await fetchJSON(API.meta, 5000);
    const lessons = asArray(data && data.lessons).filter((l) => l && Number.isInteger(Number(l.bai)));
    const modes = asArray(data && data.scope_modes).filter((m) => m && m.value);
    if (!lessons.length) throw new Error('Danh sách bài trống');
    state.lessons = lessons.map((l) => ({ bai: Number(l.bai), title: l.title || '', sgk_pages: l.sgk_pages }));
    if (modes.length) {
      state.scopeModes = modes.map((m) => ({
        value: String(m.value),
        label: m.label || String(m.value),
        minutes: Number(m.minutes) || (String(m.value).indexOf('90') === 0 ? 90 : 45),
      }));
    }
    note.hidden = true;
  } catch (_) {
    state.lessons = FALLBACK_LESSONS.slice();
    state.scopeModes = FALLBACK_SCOPE_MODES.slice();
    note.textContent = 'Không tải được danh sách từ máy chủ (/api/meta) – đang dùng danh sách mặc định Bài 16–29.';
    note.hidden = false;
  }
  renderLessonOptions();
  renderScopeOptions();
}

async function loadDemoList() {
  try {
    const data = await fetchJSON(API.demoList, 4000);
    const items = objs(data && data.items);
    if (items.length) {
      state.demoItems = items.map((it) => ({
        id: it.id != null ? String(it.id) : '',
        label: it.label || (it.id ? String(it.id) : 'Mock Bài 20'),
        bai: it.bai ? Number(it.bai) : null,
        mock: !!it.mock,
      }));
    } else {
      const scenarios = asArray(data && data.scenarios).map((s) => String(s));
      state.demoItems = DEFAULT_DEMO_ITEMS.concat(scenarios.map((s) => ({ id: s, label: 'Cache · ' + s, mock: false })));
    }
  } catch (_) {
    state.demoItems = DEFAULT_DEMO_ITEMS.slice();
  }
  renderDemoOptions();
}

function renderDemoOptions() {
  const sel = $('demo-scenario');
  if (!sel) return;
  const prev = sel.value;
  clear(sel);
  state.demoItems.forEach((item) => {
    const opt = document.createElement('option');
    opt.value = item.id;
    opt.textContent = item.label;
    sel.appendChild(opt);
  });
  if (state.demoItems.some((it) => it.id === prev)) sel.value = prev;
}

function renderPresets() {
  const wrap = $('ratio-presets');
  if (!wrap) return;
  clear(wrap);
  RATIO_PRESETS.forEach((p) => {
    const active = RATIO_KEYS.every((k) => state.ratios[k] === p.ratios[k]);
    const btn = h('button', {
      type: 'button',
      class: 'ratio-seg__btn has-tip' + (active ? ' is-active' : ''),
      disabled: state.busy,
      'aria-pressed': active ? 'true' : 'false',
      'data-tip': p.tip || p.label,
      onclick: () => {
        if (state.busy) return;
        state.ratios = { ...p.ratios };
        renderRatios();
      },
    }, p.label);
    wrap.appendChild(btn);
  });
}

function lessonLabel(l) {
  let s = 'Bài ' + l.bai + (l.title ? ' – ' + l.title : '');
  const p = l.sgk_pages;
  if (Array.isArray(p) && p.length === 2) s += ' (tr. ' + p[0] + '–' + p[1] + ')';
  return s;
}

function findLesson(bai) {
  return state.lessons.find((l) => Number(l.bai) === Number(bai)) || null;
}

function renderLessonOptions() {
  const sel = $('lesson-select');
  const prev = Number(sel.value) || DEFAULT_LESSON;
  clear(sel);
  state.lessons
    .filter((l) => l.bai >= 16 && l.bai <= 29)
    .forEach((l) => {
      const opt = document.createElement('option');
      opt.value = String(l.bai);
      opt.textContent = lessonLabel(l);
      sel.appendChild(opt);
    });
  if (findLesson(prev)) sel.value = String(prev);
  updateStartButton();
}

function renderScopeOptions() {
  const sel = $('scope-select');
  const prev = sel.value || '45m_theory';
  clear(sel);
  state.scopeModes.forEach((m) => {
    const opt = document.createElement('option');
    opt.value = m.value;
    opt.textContent = m.label + ' (' + m.minutes + ' phút)';
    sel.appendChild(opt);
  });
  if (state.scopeModes.some((m) => m.value === prev)) sel.value = prev;
  updateTargetMinutes();
}

function currentScope() {
  const v = $('scope-select').value;
  return state.scopeModes.find((m) => m.value === v) || state.scopeModes[0] || FALLBACK_SCOPE_MODES[0];
}

function updateTargetMinutes() {
  $('target-minutes-label').textContent = currentScope().minutes + ' phút';
}

function updateDonutCenter() {
  const pctEl = $('ratio-donut-pct');
  const lblEl = $('ratio-donut-lbl');
  if (!pctEl || !lblEl) return;
  if (activeRatioHover && RATIO_KEYS.includes(activeRatioHover)) {
    pctEl.textContent = state.ratios[activeRatioHover] + '%';
    lblEl.textContent = RATIO_TIER_LABELS[activeRatioHover];
  } else {
    pctEl.textContent = sumRatios(state.ratios) + '%';
    lblEl.textContent = 'phân bổ';
  }
}

function setRatioHover(tier) {
  activeRatioHover = tier || null;
  const widget = $('ratio-widget');
  if (widget) {
    widget.setAttribute('data-hover-tier', activeRatioHover || '');
  }
  updateDonutCenter();
}

function renderRatios() {
  const C = 2 * Math.PI * 44; // chu vi r=44 (~276.46)
  const nonZeroCount = RATIO_KEYS.filter((k) => Number(state.ratios[k]) > 0).length;
  const gap = nonZeroCount > 1 ? 3.2 : 0;
  let offset = 0;

  RATIO_KEYS.forEach((k) => {
    const v = Number(state.ratios[k]) || 0;
    const inp = $('ratio-' + k);
    if (inp && document.activeElement !== inp) {
      inp.value = String(v);
    }
    const arc = $('ratio-arc-' + k);
    if (arc) {
      const segLen = (v / 100) * C;
      const visibleLen = v > 0 ? Math.max(0.8, segLen - gap) : 0;
      arc.style.strokeDasharray = visibleLen.toFixed(2) + ' ' + C.toFixed(2);
      arc.style.strokeDashoffset = (-offset).toFixed(2);
      arc.style.opacity = v > 0 ? '' : '0';
      offset += segLen;
    }
  });

  const total = sumRatios(state.ratios);
  if ($('ratio-total')) $('ratio-total').textContent = total + '%';
  updateDonutCenter();

  document.querySelectorAll('.ratio-step').forEach((btn) => {
    const k = btn.getAttribute('data-tier');
    const delta = Number(btn.getAttribute('data-delta') || 0);
    const cur = Number(state.ratios[k] || 0);
    btn.disabled = state.busy || (delta < 0 && cur <= 0) || (delta > 0 && cur >= 100);
  });

  const err = $('ratio-error');
  if (err) {
    if (total !== 100) {
      err.textContent = 'Tổng tỉ lệ ba nhóm phải bằng 100% (hiện tại ' + total + '%).';
      err.hidden = false;
    } else {
      err.hidden = true;
    }
  }
  renderPresets();
  updateStartButton();
}

function validateConfig() {
  if (state.lessonMode === 'general') {
    const topic = ($('general-topic-input') && $('general-topic-input').value || '').trim();
    const bai = Number(($('general-bai-input') && $('general-bai-input').value) || 0);
    if (!topic && state.selectedMaterialIds.size === 0 && !(bai >= 1 && bai <= 34)) {
      return 'Chế độ PDF / Tổng quát cần nhập tên chủ đề hoặc chọn ít nhất 1 tài liệu PDF.';
    }
  } else {
    const bai = Number($('lesson-select').value);
    if (!Number.isInteger(bai) || bai < 16 || bai > 29) return 'Vui lòng chọn một bài từ 16 đến 29.';
  }
  const total = sumRatios(state.ratios);
  if (total !== 100) return 'Không thể bắt đầu: tổng tỉ lệ phân hoá đang là ' + total + '%, cần đúng 100%.';
  return null;
}

function updateStartButton() {
  const problem = validateConfig();
  const startBtn = $('start-btn');
  const errEl = $('start-error');
  startBtn.disabled = state.busy || !!problem;
  if (problem && !state.busy) {
    errEl.textContent = problem;
    errEl.hidden = false;
  } else {
    errEl.hidden = true;
  }
  $('demo-btn').disabled = state.busy;
  $('cancel-btn').hidden = !state.busy;
}

function setLessonMode(mode) {
  state.lessonMode = mode === 'general' ? 'general' : 'programming';
  document.querySelectorAll('#lesson-mode-group [data-lesson-mode]').forEach((btn) => {
    const active = btn.getAttribute('data-lesson-mode') === state.lessonMode;
    btn.classList.toggle('is-active', active);
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
  });
  if ($('programming-lesson-field')) $('programming-lesson-field').hidden = state.lessonMode !== 'programming';
  if ($('general-topic-field')) $('general-topic-field').hidden = state.lessonMode !== 'general';
  updateStartButton();
}

function buildLessonRequest() {
  const isGeneral = state.lessonMode === 'general';
  const bai = isGeneral
    ? Math.max(0, Math.min(34, Math.round(Number(($('general-bai-input') && $('general-bai-input').value) || 0))))
    : Number($('lesson-select').value);
  const lesson = !isGeneral ? findLesson(bai) : null;
  const generalTopic = ($('general-topic-input') && $('general-topic-input').value || '').trim();
  const scope = currentScope();
  const r = state.ratios;
  const selProf = state.profiles.find((p) => p.id === state.selectedProfileId);
  return {
    target_bai: bai,
    topic_name: isGeneral ? generalTopic : (lesson ? lesson.title : ''),
    scope_mode: scope.value,
    target_minutes: scope.minutes === 90 ? 90 : 45,
    basic_ratio: r.basic / 100,
    standard_ratio: r.standard / 100,
    advanced_ratio: r.advanced / 100,
    lab_constraints: $('lab-constraints').value.trim(),
    bypass_hitl: $('bypass-hitl').checked,
    lesson_mode: state.lessonMode,
    enable_simulation: $('enable-simulation') ? $('enable-simulation').checked : true,
    custom_material_ids: Array.from(state.selectedMaterialIds),
    class_profile_name: selProf ? selProf.name : '',
  };
}

async function loadProfiles() {
  try {
    const data = await fetchJSON(API.profiles, 5000);
    state.profiles = objs(data && data.items);
  } catch (_) {
    state.profiles = [];
  }
  renderProfileSelect();
}

function renderProfileSelect() {
  const sel = $('class-profile-select');
  const delBtn = $('profile-delete-btn');
  if (!sel) return;
  const prev = state.selectedProfileId;
  clear(sel);
  const optEmpty = document.createElement('option');
  optEmpty.value = '';
  optEmpty.textContent = '— Tuỳ chỉnh thủ công —';
  sel.appendChild(optEmpty);
  state.profiles.forEach((p) => {
    const opt = document.createElement('option');
    opt.value = p.id;
    const pct = Math.round((p.basic_ratio || 0) * 100) + '/' + Math.round((p.standard_ratio || 0) * 100) + '/' + Math.round((p.advanced_ratio || 0) * 100);
    opt.textContent = p.name + ' (' + pct + ')';
    sel.appendChild(opt);
  });
  if (prev && state.profiles.some((p) => p.id === prev)) {
    sel.value = prev;
  } else {
    state.selectedProfileId = '';
    sel.value = '';
  }
  if (delBtn) delBtn.hidden = !state.selectedProfileId;
}

function applySelectedProfile(profileId) {
  state.selectedProfileId = profileId || '';
  const delBtn = $('profile-delete-btn');
  if (delBtn) delBtn.hidden = !state.selectedProfileId;
  const p = state.profiles.find((it) => it.id === state.selectedProfileId);
  if (!p) return;
  const b = Math.round((p.basic_ratio || 0) * 100);
  const s = Math.round((p.standard_ratio || 0) * 100);
  const a = Math.max(0, 100 - b - s);
  state.ratios = { basic: b, standard: s, advanced: a };
  if ($('lab-constraints') && p.lab_constraints != null) {
    $('lab-constraints').value = p.lab_constraints;
  }
  renderRatios();
}

async function saveCurrentProfile() {
  const inp = $('profile-name-input');
  const name = (inp && inp.value || '').trim();
  if (!name) {
    showAlert('error', 'Thiếu tên hồ sơ lớp.', 'Vui lòng nhập tên hồ sơ trước khi lưu.');
    return;
  }
  const r = state.ratios;
  try {
    const resp = await fetch(API.profiles, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name,
        grade: '10',
        basic_ratio: r.basic / 100,
        standard_ratio: r.standard / 100,
        advanced_ratio: r.advanced / 100,
        lab_constraints: ($('lab-constraints') && $('lab-constraints').value || '').trim(),
      }),
    });
    if (!resp.ok) throw new Error(await describeHttpError(resp));
    const created = await resp.json();
    if (inp) inp.value = '';
    if ($('profile-save-row')) $('profile-save-row').hidden = true;
    state.selectedProfileId = created.id || '';
    await loadProfiles();
    showAlert('info', 'Đã lưu hồ sơ lớp.', 'Hồ sơ "' + name + '" đã sẵn sàng để tái sử dụng.');
  } catch (err) {
    showAlert('error', 'Không lưu được hồ sơ lớp.', err && err.message ? err.message : String(err));
  }
}

async function deleteSelectedProfile() {
  const pid = state.selectedProfileId;
  const prof = state.profiles.find((p) => p.id === pid);
  if (!pid || !prof) return;
  const ok = typeof window.confirmDeleteDialog === 'function'
    ? await window.confirmDeleteDialog('Bạn có chắc chắn muốn xoá hồ sơ lớp "' + prof.name + '" không?')
    : window.confirm('Xoá hồ sơ lớp "' + prof.name + '"?');
  if (!ok) return;
  try {
    const resp = await fetch(API.profile(pid), { method: 'DELETE' });
    if (!resp.ok) throw new Error(await describeHttpError(resp));
    state.selectedProfileId = '';
    await loadProfiles();
  } catch (err) {
    showAlert('error', 'Không xoá được hồ sơ lớp.', err && err.message ? err.message : String(err));
  }
}

async function loadMaterials() {
  try {
    const data = await fetchJSON(API.materials, 5000);
    state.materials = objs(data && data.items).filter((m) => m.source_type === 'upload');
  } catch (_) {
    state.materials = [];
  }
  const validIds = new Set(state.materials.map((m) => m.material_id));
  Array.from(state.selectedMaterialIds).forEach((id) => {
    if (!validIds.has(id)) state.selectedMaterialIds.delete(id);
  });
  renderMaterialsList();
  updateStartButton();
}

function renderMaterialsList() {
  const wrap = $('pdf-materials-list');
  if (!wrap) return;
  clear(wrap);
  if (!state.materials.length) {
    wrap.appendChild(h('p', { class: 'field__note' }, 'Chưa có tài liệu PDF tải lên. Bấm biểu tượng tải lên để trích xuất văn bản & hình ảnh.'));
    return;
  }
  state.materials.forEach((m) => {
    const checked = state.selectedMaterialIds.has(m.material_id);
    const cb = h('input', {
      type: 'checkbox',
      checked: checked || null,
      onchange: () => {
        if (cb.checked) state.selectedMaterialIds.add(m.material_id);
        else state.selectedMaterialIds.delete(m.material_id);
        updateStartButton();
      },
    });
    const delBtn = h('button', {
      type: 'button',
      class: 'ico-del-btn has-tip',
      'aria-label': 'Xoá tài liệu PDF',
      'data-tip': 'Xoá tài liệu PDF',
      onclick: async () => {
        const ok = typeof window.confirmDeleteDialog === 'function'
          ? await window.confirmDeleteDialog('Bạn có chắc chắn muốn xoá tài liệu PDF "' + m.title + '" không?')
          : window.confirm('Xoá tài liệu "' + m.title + '"?');
        if (!ok) return;
        try {
          const resp = await fetch(API.material(m.material_id), { method: 'DELETE' });
          if (!resp.ok) throw new Error(await describeHttpError(resp));
          state.selectedMaterialIds.delete(m.material_id);
          await loadMaterials();
        } catch (err) {
          showAlert('error', 'Không xoá được tài liệu PDF.', err && err.message ? err.message : String(err));
        }
      },
    });
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    const p1 = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p1.setAttribute('d', 'M18 6L6 18');
    const p2 = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p2.setAttribute('d', 'M6 6l12 12');
    svg.appendChild(p1);
    svg.appendChild(p2);
    delBtn.appendChild(svg);

    const meta = (m.page_count || 0) + ' tr · ' + (m.text_chunks_count || 0) + ' đoạn' +
      (m.figures_count ? ' · ' + m.figures_count + ' hình' : '') +
      (m.encoding_warning ? ' · Cảnh báo mã font' : '');
    wrap.appendChild(
      h('div', { class: 'pdf-mat-item' + (m.encoding_warning ? ' is-warn' : '') },
        h('label', { class: 'pdf-mat-item__check' },
          cb,
          h('span', { class: 'pdf-mat-item__info' },
            h('strong', { class: 'pdf-mat-item__title' }, textOrDash(m.title)),
            h('span', { class: 'pdf-mat-item__meta' }, meta))),
        delBtn)
    );
  });
}

async function handlePdfUpload(file) {
  if (!file) return;
  const st = $('pdf-upload-status');
  if (st) {
    st.textContent = 'Đang xử lý "' + file.name + '"…';
    st.hidden = false;
  }
  try {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('title', file.name.replace(/\.pdf$/i, ''));
    fd.append('lesson_mode', state.lessonMode);
    const resp = await fetch(API.materialUpload, { method: 'POST', body: fd });
    if (!resp.ok) throw new Error(await describeHttpError(resp));
    const summary = await resp.json();
    if (summary && summary.material_id) {
      state.selectedMaterialIds.add(summary.material_id);
      if (state.lessonMode === 'general' && $('general-topic-input') && !$('general-topic-input').value.trim()) {
        $('general-topic-input').value = summary.title || '';
      }
    }
    await loadMaterials();
    if (st) {
      st.textContent = 'Đã nạp "' + summary.title + '" (' + summary.text_chunks_count + ' đoạn, ' + summary.figures_count + ' hình).' +
        (summary.encoding_warning ? ' Lưu ý: phát hiện mã font bất thường.' : '');
    }
  } catch (err) {
    if (st) st.textContent = 'Lỗi tải PDF: ' + (err && err.message ? err.message : String(err));
  }
}

function setBusy(busy) {
  state.busy = busy;
  const form = $('config-form');
  Array.prototype.forEach.call(form.querySelectorAll('select, input, textarea'), (el) => {
    el.disabled = busy;
  });
  renderPresets();
  updateStartButton();
}

/* ------------------------------------------------------------------ *
 * Tiện ích hiển thị trích dẫn nguồn (dùng chung cho Live Trace & Giáo án)
 * ------------------------------------------------------------------ */

function sourceShort(docName, baiSo) {
  const d = String(docName || '');
  if (/SBT|bài tập/i.test(d)) return 'SBT';
  if (/Chương trình|Thông tư|CT ?2018/i.test(d)) return 'CT 2018';
  if (baiSo != null && Number(baiSo) === 0 && !/SGK|sách giáo khoa/i.test(d)) return 'PDF';
  return 'SGK';
}

function citationShort(c) {
  const bai = Number(c && c.bai_so) || 0;
  const page = textOrDash(c && c.page_number);
  const sec = String((c && c.section_title) || '').trim();
  if (bai <= 0) {
    if (c && c.image_path) return 'Hình tr.' + page;
    const isRedundantSec = !sec || sec.toLowerCase() === ('trang ' + page).toLowerCase() || sec.toLowerCase() === ('hình trang ' + page).toLowerCase();
    return sourceShort(c && c.doc_name, bai) + ' · tr.' + page + (isRedundantSec ? '' : ' · ' + sec);
  }
  return sourceShort(c && c.doc_name, bai) + ' · Bài ' + bai + ' · tr.' + page + (sec ? ' · ' + sec : '');
}

function resolveFigureUrl(imagePath) {
  if (!imagePath) return null;
  const norm = String(imagePath).replace(/\\/g, '/');
  const upMatch = /uploads\/figures\/(mat_[a-f0-9]+)\/([A-Za-z0-9._-]+\.png)$/i.exec(norm);
  if (upMatch) {
    return '/api/uploads/figures/' + encodeURIComponent(upMatch[1]) + '/' + encodeURIComponent(upMatch[2]);
  }
  const raw = norm.split('/').pop() || '';
  if (!/^[A-Za-z0-9._-]+\.(png|jpg|jpeg|webp|svg)$/i.test(raw)) return null;
  return '/api/figures/' + encodeURIComponent(raw);
}

function renderFigureCard(c) {
  const url = resolveFigureUrl(c && c.image_path);
  if (!url) return null;
  const caption = (c && c.figure_caption)
    ? String(c.figure_caption)
    : ('Hình minh hoạ SGK · Bài ' + textOrDash(c.bai_so) + ' (tr.' + textOrDash(c.page_number) + ')');
  const img = h('img', {
    class: 'sgk-figure-card__img',
    src: url,
    alt: caption,
    loading: 'lazy',
  });
  const fig = h('figure', { class: 'sgk-figure-card' },
    img,
    h('figcaption', { class: 'sgk-figure-card__cap' }, caption)
  );
  img.addEventListener('error', () => { fig.hidden = true; });
  return fig;
}

function makeDocMiniIcon() {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('class', 'citation-detail__ico');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const p1 = document.createElementNS(ns, 'path');
  p1.setAttribute('d', 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z');
  const p2 = document.createElementNS(ns, 'polyline');
  p2.setAttribute('points', '14 2 14 8 20 8');
  const p3 = document.createElementNS(ns, 'line');
  p3.setAttribute('x1', '8'); p3.setAttribute('y1', '13'); p3.setAttribute('x2', '16'); p3.setAttribute('y2', '13');
  const p4 = document.createElementNS(ns, 'line');
  p4.setAttribute('x1', '8'); p4.setAttribute('y1', '17'); p4.setAttribute('x2', '13'); p4.setAttribute('y2', '17');
  svg.appendChild(p1);
  svg.appendChild(p2);
  svg.appendChild(p3);
  svg.appendChild(p4);
  return svg;
}

function createInteractiveCitations(citations, showShortSection) {
  const cits = objs(citations);
  if (!cits.length) return null;
  const detail = h('div', { class: 'citation-detail', hidden: true });
  let openIdx = -1;
  const closeDetail = () => {
    buttons.forEach((b) => b.setAttribute('aria-expanded', 'false'));
    openIdx = -1;
    detail.hidden = true;
  };
  const buttons = cits.map((c, idx) => {
    const bai = Number(c && c.bai_so) || 0;
    const page = textOrDash(c && c.page_number);
    const label = showShortSection
      ? citationShort(c)
      : (bai > 0
          ? sourceShort(c.doc_name, bai) + ' · Bài ' + bai + ' · tr.' + page
          : sourceShort(c.doc_name, bai) + ' · tr.' + page);
    const btn = h('button', {
      type: 'button',
      class: 'citation-badge',
      'aria-expanded': 'false',
      title: 'Bấm để xem đoạn trích gốc trong tài liệu nguồn',
    }, label);
    btn.addEventListener('click', () => {
      if (openIdx === idx) {
        closeDetail();
        return;
      }
      buttons.forEach((b) => b.setAttribute('aria-expanded', 'false'));
      openIdx = idx;
      btn.setAttribute('aria-expanded', 'true');
      clear(detail);
      const figCard = renderFigureCard(c);
      const sec = String((c && c.section_title) || '').trim();
      const redundantSec = !sec || sec.toLowerCase() === ('trang ' + page).toLowerCase() || sec.toLowerCase() === ('hình trang ' + page).toLowerCase();
      const pageMeta = (bai > 0 ? 'Bài ' + bai + ' · ' : '') + 'Trang ' + page;
      appendChild(detail, [
        h('div', { class: 'citation-detail__head' },
          h('div', { class: 'citation-detail__source' },
            makeDocMiniIcon(),
            h('strong', null, textOrDash(c.doc_name)),
            !redundantSec ? h('span', { class: 'muted' }, ' · ' + sec) : null),
          h('div', { class: 'citation-detail__meta' },
            h('span', null, pageMeta),
            h('button', {
              type: 'button',
              class: 'citation-detail__close',
              'aria-label': 'Đóng trích dẫn',
              title: 'Đóng',
              onclick: closeDetail,
            }, '×'))),
        c.quoted_text ? h('blockquote', { class: 'citation-detail__quote prewrap' }, textOrDash(c.quoted_text)) : null,
        figCard,
      ]);
      detail.hidden = false;
    });
    return btn;
  });
  return { buttons, detail };
}

/* ------------------------------------------------------------------ *
 * Live Execution Trace
 * ------------------------------------------------------------------ */

function setRunStatus(status, text) {
  const el = $('run-status');
  el.className = 'pill ' + (STATUS_PILL[status] || 'pill--muted');
  el.textContent = text || STATUS_TEXT[status] || status;
}

function makeMarkerIcon(status) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.setAttribute('aria-hidden', 'true');
  if (status === 'done' || status === 'green') {
    const p = document.createElementNS(ns, 'path');
    p.setAttribute('d', 'M3.5 8.5L6.5 11.5L12.5 4.8');
    svg.appendChild(p);
  } else if (status === 'red' || status === 'error') {
    const p1 = document.createElementNS(ns, 'path');
    p1.setAttribute('d', 'M4.5 4.5L11.5 11.5');
    const p2 = document.createElementNS(ns, 'path');
    p2.setAttribute('d', 'M11.5 4.5L4.5 11.5');
    svg.appendChild(p1);
    svg.appendChild(p2);
  } else {
    const c = document.createElementNS(ns, 'circle');
    c.setAttribute('cx', '8');
    c.setAttribute('cy', '8');
    c.setAttribute('r', '2.5');
    c.setAttribute('fill', 'currentColor');
    c.setAttribute('stroke', 'none');
    svg.appendChild(c);
  }
  return svg;
}

function createCard(run, node, label) {
  const meta = NODE_META[node] || { title: node || 'Bước', short: '•' };
  const markerEl = h('div', { class: 'trace-card__marker', 'aria-hidden': 'true' });
  const statusEl = h('span', { class: 'pill' });
  const bodyEl = h('div', { class: 'trace-card__body' });
  const labelEl = h('span', { class: 'trace-card__label' }, label && label !== meta.title ? label : '');
  const el = h('li', { class: 'trace-card', 'data-node': node },
    markerEl,
    h('div', { class: 'trace-card__main' },
      h('div', { class: 'trace-card__head' },
        h('div', { class: 'trace-card__titles' },
          h('span', { class: 'trace-card__title' }, meta.title),
          labelEl),
        statusEl),
      bodyEl));
  $('trace-list').appendChild(el);
  const card = {
    node, el, markerEl, statusEl, bodyEl, labelEl,
    status: null, closed: false, verdict: null, hitlRound: false, startSeen: false, endSeen: false,
  };
  run.cards.push(card);
  setCardStatus(card, 'running');
  el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  return card;
}

function setCardStatus(card, status) {
  card.status = status;
  card.el.classList.remove('is-running', 'is-done', 'is-waiting', 'is-red', 'is-green', 'is-error', 'is-stopped');
  card.el.classList.add('is-' + status);
  if (card.markerEl) {
    clear(card.markerEl);
    card.markerEl.appendChild(makeMarkerIcon(status));
  }
  card.statusEl.className = 'pill ' + (STATUS_PILL[status] || 'pill--muted');
  clear(card.statusEl);
  if (status === 'running') card.statusEl.appendChild(h('span', { class: 'spinner', 'aria-hidden': 'true' }));
  card.statusEl.appendChild(document.createTextNode(STATUS_TEXT[status] || status));
}

function setCardLabel(card, label) {
  const meta = NODE_META[card.node];
  card.labelEl.textContent = label && (!meta || label !== meta.title) ? label : '';
}

function findOpenCard(run, node) {
  for (let i = run.cards.length - 1; i >= 0; i--) {
    const c = run.cards[i];
    if (c.node === node && !c.closed) return c;
  }
  return null;
}

function lastCard(run, node) {
  for (let i = run.cards.length - 1; i >= 0; i--) if (run.cards[i].node === node) return run.cards[i];
  return null;
}

function onNodeStart(run, data) {
  const node = data.node || 'unknown';
  if (node === 'human_review') {
    const c = lastCard(run, 'human_review');
    if (c && c.hitlRound && !c.startSeen) {
      c.startSeen = true;
      setCardLabel(c, data.label);
      return;
    }
  }
  const open = findOpenCard(run, node);
  if (open && (open.status === 'running' || open.status === 'waiting') && !open.verdict) {
    open.startSeen = true;
    setCardLabel(open, data.label);
    return;
  }
  if (open) open.closed = true;
  const card = createCard(run, node, data.label);
  card.startSeen = true;
}

function onNodeEnd(run, data) {
  const node = data.node || 'unknown';
  const summary = data.summary && typeof data.summary === 'object' ? data.summary : {};
  let card = findOpenCard(run, node);
  if (!card && node === 'human_review') {
    const c = lastCard(run, 'human_review');
    if (c && c.hitlRound && !c.endSeen) card = c;
  }
  if (!card) card = createCard(run, node, data.label);
  if (data.label) setCardLabel(card, data.label);
  card.endSeen = true;

  if (card.hitlRound) {
    if (summary.outline) {
      clear(card.bodyEl);
      appendChild(card.bodyEl, renderOutlineSummary(summary.outline));
    }
    if (card.status !== 'waiting') card.closed = true;
    return;
  }
  card.closed = true;

  if (node === 'critic') {
    if (!card.verdict && summary.status) renderCriticVerdict(run, card, summary);
    if (!card.verdict) setCardStatus(card, 'done');
    return;
  }
  clear(card.bodyEl);
  appendChild(card.bodyEl, renderNodeSummary(run, node, summary));
  setCardStatus(card, 'done');
}

function onCritic(run, data) {
  let card = findOpenCard(run, 'critic');
  if (card && card.verdict) {
    card.closed = true;
    card = null;
  }
  if (!card) card = createCard(run, 'critic', data.label || null);
  renderCriticVerdict(run, card, data);
}

/* ---------- Tóm tắt từng node ---------- */

function kv(label, value) {
  return h('div', { class: 'kv' }, h('span', { class: 'kv__k' }, label), h('span', { class: 'kv__v' }, value));
}

function renderNodeSummary(run, node, s) {
  switch (node) {
    case 'retriever': return renderRetrieverSummary(s);
    case 'profiler': return renderProfilerSummary(run, s);
    case 'outline_planner': return s.outline ? renderOutlineSummary(s.outline) : renderGenericSummary(s);
    case 'detail_designer': return renderDesignerSummary(s);
    case 'classroom_simulator': return renderSimulatorSummary(s);
    case 'export': return h('p', { class: 'trace-text' }, s.ready ? 'Đã sẵn sàng xuất file Word (.docx) chuẩn CV 5512.' : 'Đang chuẩn bị file xuất.');
    case 'human_review': return s.outline ? renderOutlineSummary(s.outline) : renderGenericSummary(s);
    default: return renderGenericSummary(s);
  }
}

function renderSimulatorSummary(s) {
  const personas = objs(s.personas);
  if (!personas.length) return h('p', { class: 'trace-text muted' }, 'Đã hoàn tất mô phỏng lớp học.');
  return h('div', { class: 'persona-mini-grid' }, personas.map((pf) => {
    const info = PERSONA_DIFF_LABEL[pf.perceived_difficulty] || { text: textOrDash(pf.perceived_difficulty), kind: 'muted' };
    return h('div', { class: 'persona-mini' },
      h('div', { class: 'persona-mini__head' },
        h('strong', null, 'HS ' + textOrDash(pf.tier)),
        badge(info.text, info.kind)),
      h('p', { class: 'persona-mini__note' }, pf.suggested_scaffolding || (asArray(pf.bottlenecks)[0] || pf.persona_summary || '')));
  }));
}

function renderRetrieverSummary(s) {
  const chunks = objs(s.chunks);
  const n = s.n_chunks != null ? s.n_chunks : chunks.length;
  const interactive = createInteractiveCitations(chunks, true);
  return [
    h('p', { class: 'trace-text' },
      'Tìm thấy ', h('strong', null, String(n)), ' đoạn trích học liệu',
      s.rewrites != null ? ' · ' + s.rewrites + ' lần viết lại truy vấn' : '',
      interactive ? ' (bấm vào nhãn để đọc đoạn gốc):' : ''),
    interactive ? h('div', { class: 'chip-list' }, interactive.buttons) : null,
    interactive ? interactive.detail : null,
  ];
}

function renderProfilerSummary(run, s) {
  const p = s.profile && typeof s.profile === 'object' ? s.profile : {};
  if (p.target_bai) run.lessonBai = Number(p.target_bai) || run.lessonBai;
  if (p.target_minutes) run.targetMinutes = Number(p.target_minutes) || run.targetMinutes;
  const tiers = objs(p.tiers);
  return [
    h('div', { class: 'kv-grid' },
      Number(p.target_bai) > 0 ? kv('Bài', String(p.target_bai)) : null,
      p.target_minutes != null ? kv('Thời lượng', p.target_minutes + ' phút') : null,
      p.emphasis ? kv('Định hướng', p.emphasis) : null),
    tiers.length ? h('div', { class: 'chip-list' },
      tiers.map((t) => h('span', { class: 'chip chip--tier' },
        textOrDash(t.tier) + (t.ratio != null ? ' ' + formatPct(t.ratio) : '') +
        (asArray(t.bloom).length ? ' · ' + asArray(t.bloom).join(', ') : '')))) : null,
    asArray(p.lab_notes).length ? h('ul', { class: 'plain-list' }, asArray(p.lab_notes).map((n) => h('li', null, String(n)))) : null,
  ];
}

function renderOutlineSummary(o) {
  const titles = asArray(o.activity_titles);
  const mins = asArray(o.activity_minutes);
  const total = mins.reduce((a, b) => a + (Number(b) || 0), 0);
  return [
    o.objective_summary ? h('p', { class: 'trace-text' }, o.objective_summary) : null,
    titles.length ? h('ol', { class: 'outline-list' },
      titles.map((t, i) => h('li', null, h('span', null, String(t)), h('span', { class: 'outline-list__min' }, textOrDash(mins[i]) + ' phút')))) : null,
    titles.length ? h('p', { class: 'trace-text muted' }, 'Tổng: ' + total + ' phút') : null,
  ];
}

function renderDesignerSummary(s) {
  return h('div', { class: 'trace-row' },
    s.revision ? badge('Revision Mode', 'warn', 'Designer sửa bản nháp theo phản hồi của Critic') : badge('Bản nháp đầu', 'info'),
    h('span', { class: 'trace-text' },
      'Vòng ' + textOrDash(s.iteration) + ' · ' + textOrDash(s.n_activities) + ' hoạt động · ' + textOrDash(s.n_worksheets) + ' phiếu học tập'));
}

function renderGenericSummary(s) {
  const keys = Object.keys(s || {}).filter((k) => s[k] == null || typeof s[k] !== 'object');
  if (!keys.length) return null;
  return h('div', { class: 'kv-grid' }, keys.map((k) => kv(k, textOrDash(s[k]))));
}

/* ---------- Thẻ Critic đỏ / xanh ---------- */

function issueList(title, items, kind) {
  const arr = asArray(items);
  if (!arr.length) return null;
  return h('div', { class: 'issues issues--' + kind },
    h('div', { class: 'issues__title' }, title + ' (' + arr.length + ')'),
    h('ul', { class: 'issues__list' }, arr.map((x) => h('li', null, richText(x)))));
}

function scoreGrid(scores, targetMinutes) {
  const sc = scores && typeof scores === 'object' ? scores : {};
  const rows = SCORE_LABELS.map(([k, label]) => {
    const v = Number(sc[k]);
    const ok = Number.isFinite(v);
    const width = ok ? Math.max(0, Math.min(100, v * 100)) : 0;
    return h('div', { class: 'score' },
      h('div', { class: 'score__top' }, h('span', { class: 'score__label' }, label), h('span', { class: 'score__val' }, formatPct(sc[k]))),
      h('div', { class: 'meter' }, h('span', { class: 'meter__fill', style: 'width:' + width + '%' })));
  });
  if (sc.total_minutes != null) {
    const tm = Number(sc.total_minutes);
    const ok = !targetMinutes || tm === Number(targetMinutes);
    rows.push(h('div', { class: 'score' },
      h('div', { class: 'score__top' },
        h('span', { class: 'score__label' }, 'Tổng thời lượng'),
        h('span', { class: 'score__val ' + (ok ? 'text-ok' : 'text-bad') },
          tm + (targetMinutes ? ' / ' + targetMinutes : '') + ' phút'))));
  }
  return h('div', { class: 'scores' }, rows);
}

function renderCriticVerdict(run, card, d) {
  const green = String(d.status || '').toLowerCase() === 'green';
  const iteration = d.iteration != null ? d.iteration : run.criticRounds.length + 1;
  card.verdict = green ? 'green' : 'red';
  setCardStatus(card, card.verdict);
  card.statusEl.textContent = 'Vòng ' + iteration + ' · ' + (green ? 'ĐẠT' : 'KHÔNG ĐẠT');

  const prevRed = run.criticRounds.some((r) => r.status === 'red');
  run.criticRounds.push({ iteration, status: card.verdict });
  renderCriticProgress(run);

  const checks = h('div', { class: 'trace-row' },
    badge(d.ast_pass ? 'AST PASS' : 'AST FAIL', d.ast_pass ? 'ok' : 'bad'),
    badge(d.sandbox_pass ? 'Sandbox PASS' : 'Sandbox FAIL', d.sandbox_pass ? 'ok' : 'bad'));

  clear(card.bodyEl);
  if (green) {
    appendChild(card.bodyEl, [
      h('p', { class: 'verdict verdict--green' },
        prevRed
          ? 'Designer đã tự sửa thành công – mọi kiểm định đều đạt ở vòng ' + iteration + '.'
          : 'Mọi kiểm định đều đạt ngay ở vòng ' + iteration + '.'),
      checks,
      issueList('Lưu ý', d.warnings, 'warn'),
      scoreGrid(d.scores, run.targetMinutes),
    ]);
  } else {
    appendChild(card.bodyEl, [
      h('p', { class: 'verdict verdict--red' }, 'Vòng ' + iteration + ': phát hiện lỗi – chuyển Designer sang Revision Mode để tự sửa.'),
      checks,
      issueList('Cổng kiểm định không đạt', d.gate_failures, 'bad'),
      issueList('AST Guard – vượt phạm vi chương trình', d.ast_violations, 'bad'),
      issueList('Sandbox – test case lỗi', d.sandbox_failures, 'bad'),
      issueList('Lưu ý', d.warnings, 'warn'),
      scoreGrid(d.scores, run.targetMinutes),
    ]);
  }
}

function renderCriticProgress(run) {
  const wrap = $('critic-progress');
  const items = $('critic-progress-items');
  clear(items);
  run.criticRounds.forEach((r, i) => {
    if (i > 0) items.appendChild(h('span', { class: 'progress-strip__arrow', 'aria-hidden': 'true' }, '→'));
    items.appendChild(h('span', { class: 'round round--' + r.status },
      'Vòng ' + r.iteration + ' · ' + (r.status === 'green' ? 'Xanh' : 'Đỏ')));
  });
  wrap.hidden = run.criticRounds.length === 0;
}

function closeRunningCards(run, status) {
  run.cards.forEach((c) => {
    if (c.status === 'running' || c.status === 'waiting') {
      setCardStatus(c, status);
      c.closed = true;
    }
  });
}

/* ------------------------------------------------------------------ *
 * Duyệt khung hoạt động trước khi sinh chi tiết
 * ------------------------------------------------------------------ */

function onHitlRequired(run, data) {
  if (data.thread_id) run.threadId = data.thread_id;
  if (data.target_minutes) run.targetMinutes = Number(data.target_minutes) || run.targetMinutes;
  if (data.profile && data.profile.target_bai) run.lessonBai = Number(data.profile.target_bai) || run.lessonBai;
  updateSessionInfo(run);

  let card = findOpenCard(run, 'human_review');
  if (!card) card = createCard(run, 'human_review', null);
  card.hitlRound = true;
  setCardStatus(card, 'waiting');
  clear(card.bodyEl);
  card.bodyEl.appendChild(h('p', { class: 'trace-text' }, 'Hệ thống tạm dừng. Thầy/cô duyệt khung hoạt động ở khung bên dưới.'));
  setRunStatus('waiting');

  const outline = data.outline && typeof data.outline === 'object' ? data.outline : {};
  return new Promise((resolve, reject) => {
    const onAbort = () => {
      hitlFinish(run, false);
      reject(makeAbortError());
    };
    if (run.abort.signal.aborted) {
      onAbort();
      return;
    }
    run.abort.signal.addEventListener('abort', onAbort, { once: true });
    run.hitl = {
      original: outline,
      target: run.targetMinutes,
      card,
      confirm: (edited) => {
        run.abort.signal.removeEventListener('abort', onAbort);
        run.approvedOutline = edited;
        run.hitlConfirmedAt = Date.now();
        card.closed = true;
        clear(card.bodyEl);
        appendChild(card.bodyEl, renderOutlineSummary(edited));
        setCardStatus(card, 'done');
        card.statusEl.textContent = 'Đã duyệt';
        setRunStatus('running');
        hitlFinish(run, true);
        if (run.mode === 'demo') run.paceMs = DEMO_MIN_GAP_MS;
        resolve();
      },
    };
    renderHitlForm(run, outline);
  });
}

function renderHitlForm(run, outline) {
  const section = $('hitl-section');
  section.hidden = false;
  section.classList.remove('is-confirmed');
  $('hitl-state').className = 'pill pill--waiting';
  $('hitl-state').textContent = 'Chờ duyệt';
  $('hitl-demo-note').hidden = run.mode !== 'demo';
  $('hitl-objective').value = outline.objective_summary || '';
  $('hitl-objective').disabled = false;

  const titles = asArray(outline.activity_titles);
  const mins = asArray(outline.activity_minutes);
  const nRows = Math.max(titles.length, mins.length, 4);
  const actWrap = $('hitl-activities');
  clear(actWrap);
  for (let i = 0; i < nRows; i++) {
    const titleInput = h('input', {
      type: 'text', class: 'input', 'data-role': 'title', 'aria-label': 'Tên hoạt động ' + (i + 1),
    });
    titleInput.value = titles[i] != null ? String(titles[i]) : '';
    const minInput = h('input', {
      type: 'number', class: 'input input--num', min: '1', max: '90', step: '1', inputmode: 'numeric',
      'data-role': 'minutes', 'aria-label': 'Số phút hoạt động ' + (i + 1),
    });
    minInput.value = mins[i] != null ? String(mins[i]) : '';
    titleInput.addEventListener('input', updateHitlValidation);
    minInput.addEventListener('input', updateHitlValidation);
    actWrap.appendChild(h('div', { class: 'hitl-table__row', role: 'row' },
      h('span', { class: 'hitl-table__idx' }, String(i + 1)), titleInput, minInput));
  }

  const goals = asArray(outline.worksheet_goals);
  const goalsWrap = $('hitl-goals');
  clear(goalsWrap);
  const nGoals = Math.max(goals.length, 3);
  for (let i = 0; i < nGoals; i++) {
    const ta = h('textarea', { class: 'input textarea', rows: '2', 'data-role': 'goal', 'aria-label': 'Mục tiêu phiếu ' + (i + 1) });
    ta.value = goals[i] != null ? String(goals[i]) : '';
    goalsWrap.appendChild(h('div', { class: 'hitl-goal' },
      h('span', { class: 'hitl-goal__tier tier-' + i }, TIERS[i] || 'Phiếu ' + (i + 1)), ta));
  }

  $('hitl-confirm').disabled = false;
  $('hitl-reset').disabled = false;
  updateHitlValidation();
  section.scrollIntoView({ block: 'start', behavior: 'smooth' });
}

function readHitlForm() {
  const rows = Array.prototype.slice.call($('hitl-activities').querySelectorAll('.hitl-table__row'));
  const titles = [];
  const minutes = [];
  const activeInputs = [];
  let invalid = null;
  rows.forEach((row, i) => {
    const titleEl = row.querySelector('[data-role="title"]');
    const minEl = row.querySelector('[data-role="minutes"]');
    const t = titleEl.value.trim();
    const raw = minEl.value.trim();
    const m = Number(raw);
    if (!t && !raw) return;
    if (!t) invalid = invalid || 'Hoạt động ' + (i + 1) + ' chưa có tên.';
    if (!raw || !Number.isInteger(m) || m <= 0) invalid = invalid || 'Thời lượng hoạt động ' + (i + 1) + ' phải là số nguyên dương.';
    titles.push(t);
    minutes.push(Number.isFinite(m) ? Math.round(m) : 0);
    activeInputs.push(minEl);
  });
  if (!titles.length) invalid = invalid || 'Khung bài cần ít nhất một hoạt động.';
  const goals = Array.prototype.map.call($('hitl-goals').querySelectorAll('[data-role="goal"]'), (ta) => ta.value.trim())
    .filter((g) => g !== '');
  return {
    outline: {
      objective_summary: $('hitl-objective').value.trim(),
      activity_titles: titles,
      activity_minutes: minutes,
      worksheet_goals: goals,
      is_approved: true,
    },
    total: minutes.reduce((a, b) => a + b, 0),
    activeInputs,
    invalid,
  };
}

function updateHitlValidation() {
  const run = state.run;
  if (!run || !run.hitl) return;
  const { outline, total, activeInputs, invalid } = readHitlForm();
  const target = Number(run.hitl.target) || 45;
  const totalEl = $('hitl-total');
  totalEl.textContent = total + ' / ' + target + ' phút';
  const mismatch = total !== target;
  totalEl.className = 'hitl-total ' + (mismatch ? 'text-bad' : 'text-ok');

  const balanceBtn = $('hitl-balance-btn');
  if (balanceBtn) {
    const lastInput = activeInputs[activeInputs.length - 1];
    const lastVal = lastInput ? Number(lastInput.value) || 0 : 0;
    const adjustedLast = lastVal + (target - total);
    balanceBtn.hidden = !mismatch || !lastInput || adjustedLast < 1;
  }

  const warn = $('hitl-warning');
  let msg = invalid;
  if (!msg && mismatch) {
    const diff = total - target;
    msg = 'Tổng thời lượng ' + total + ' phút ' + (diff > 0 ? 'vượt ' + diff : 'thiếu ' + (-diff)) +
      ' phút so với chuẩn ' + target + ' phút. Vui lòng cân đối lại trước khi xác nhận.';
  }
  warn.textContent = msg || '';
  warn.hidden = !msg;

  const pedNote = $('hitl-pedagogy-note');
  if (pedNote) {
    if (!msg && outline.activity_titles.length > 0 && outline.activity_titles.length !== 4) {
      pedNote.textContent = 'Lưu ý: Công văn 5512 khuyến nghị đủ 4 hoạt động (Khởi động, Hình thành kiến thức, Luyện tập, Vận dụng); hiện có ' +
        outline.activity_titles.length + ' hoạt động.';
      pedNote.hidden = false;
    } else {
      pedNote.hidden = true;
    }
  }

  $('hitl-confirm').disabled = !!msg;
}

function onHitlAutoBalance() {
  const run = state.run;
  if (!run || !run.hitl) return;
  const { total, activeInputs } = readHitlForm();
  const target = Number(run.hitl.target) || 45;
  const lastInput = activeInputs[activeInputs.length - 1];
  if (!lastInput) return;
  const nextVal = (Number(lastInput.value) || 0) + (target - total);
  if (nextVal >= 1) {
    lastInput.value = String(nextVal);
    updateHitlValidation();
  }
}

function hitlFinish(run, confirmed) {
  const section = $('hitl-section');
  Array.prototype.forEach.call(section.querySelectorAll('input, textarea, button'), (el) => {
    el.disabled = true;
  });
  const balanceBtn = $('hitl-balance-btn');
  if (balanceBtn) balanceBtn.hidden = true;
  section.classList.add('is-confirmed');
  const st = $('hitl-state');
  st.className = 'pill ' + (confirmed ? 'pill--done' : 'pill--muted');
  st.textContent = confirmed ? 'Đã xác nhận' : 'Đã huỷ';
  if (!confirmed && run.hitl && run.hitl.card) {
    setCardStatus(run.hitl.card, 'stopped');
    run.hitl.card.closed = true;
  }
  run.hitl = null;
}

function onHitlConfirm() {
  const run = state.run;
  if (!run || !run.hitl) return;
  const { outline, invalid, total } = readHitlForm();
  const target = Number(run.hitl.target) || 45;
  if (invalid || total !== target) {
    updateHitlValidation();
    return;
  }
  run.hitl.confirm(outline);
}

function onHitlReset() {
  const run = state.run;
  if (!run || !run.hitl) return;
  renderHitlForm(run, run.hitl.original);
}

/* ------------------------------------------------------------------ *
 * Trình xem giáo án & phiếu học tập
 * ------------------------------------------------------------------ */

function updateAiSummaryBar(run, data, hasTraceCards) {
  const bar = $('ai-summary-bar');
  const txt = $('ai-summary-text');
  const toggleBtn = $('toggle-trace-btn');
  if (!bar || !txt) return;

  const plan = (data && data.plan) || {};
  const report = (data && data.critic_report) || null;
  const totalMin = objs(plan.activities).reduce((s, a) => s + (Number(a.duration_minutes) || 0), 0) || 45;
  let nCits = 0;
  objs(plan.activities).forEach((a) => { nCits += objs(a.citations).length; });

  const passed = !report || report.is_passed !== false;
  if (passed) {
    bar.className = 'ai-summary-bar';
    txt.textContent = 'Giáo án đã kiểm định đạt chuẩn · ' + totalMin + ' phút · 0 lỗi AST/Sandbox · ' + nCits + ' trích dẫn SGK';
  } else {
    bar.className = 'ai-summary-bar ai-summary-bar--warn';
    const issues = [].concat(asArray(report.sandbox_failures), asArray(report.ast_violations));
    const firstIssue = issues.length ? String(issues[0]) : 'kiểm tra lại chi tiết ở khung bên dưới';
    txt.textContent = 'Giáo án đã sẵn sàng (' + totalMin + ' phút) · Cần xem lại ' + (issues.length || 1) + ' mục: ' + firstIssue;
  }

  if (toggleBtn) {
    toggleBtn.hidden = !hasTraceCards;
    toggleBtn.textContent = $('trace-section').hidden ? 'Xem quá trình AI' : 'Ẩn quá trình AI';
  }
  bar.hidden = false;
}

function onFinal(run, data) {
  run.final = data;
  if (data.thread_id) run.threadId = data.thread_id;
  closeRunningCards(run, 'done');
  updateSessionInfo(run);
  const passed = data.critic_report && data.critic_report.is_passed;
  setRunStatus(passed === false ? 'red' : 'green', passed === false ? 'Cần xem lại' : 'Đạt chuẩn');
  // Tự động thu gọn Live Trace để đưa Giáo án lên thẳng đầu màn hình
  $('trace-section').hidden = true;
  updateAiSummaryBar(run, data, run.cards && run.cards.length > 0);
  renderPlan(run, data);
  if (run.mode === 'live' && typeof window !== 'undefined' && typeof window.refreshTeacherLessonHistory === 'function') {
    window.refreshTeacherLessonHistory();
  }
}

function loadSavedLessonPlan(saved) {
  if (!saved || !saved.plan) return;
  if (typeof window !== 'undefined' && typeof window.switchMainView === 'function') {
    window.switchMainView('planner');
  }
  if (state.run) state.run.abort.abort();
  const run = newRun('live');
  run.threadId = saved.thread_id || null;
  run.request = saved.request || null;
  run.lessonBai = Number(saved.target_bai || (saved.request && saved.request.target_bai)) || null;
  run.targetMinutes = Number(saved.target_minutes || (saved.request && saved.request.target_minutes)) || 45;
  run.final = {
    thread_id: run.threadId,
    plan: saved.plan,
    critic_report: saved.critic_report || null,
    verification: asArray(saved.verification),
    iterations: Number(saved.iterations || 1),
  };
  state.run = run;
  clearAlerts();
  $('empty-state').hidden = true;
  $('trace-section').hidden = true;
  $('hitl-section').hidden = true;
  if (run.lessonBai && $('lesson-select')) {
    $('lesson-select').value = String(run.lessonBai);
  }
  updateAiSummaryBar(run, run.final, false);
  renderPlan(run, run.final);
  $('plan-section').scrollIntoView({ block: 'start', behavior: 'smooth' });
}

function resetTeacherWorkspaceView() {
  if (state.run) state.run.abort.abort();
  state.run = null;
  clearAlerts();
  $('empty-state').hidden = false;
  if ($('ai-summary-bar')) $('ai-summary-bar').hidden = true;
  $('trace-section').hidden = true;
  $('hitl-section').hidden = true;
  $('plan-section').hidden = true;
  clear($('trace-list'));
  clear($('plan-tabs'));
  clear($('plan-panels'));
  clear($('plan-stats'));
}

function inferLessonBai(run, plan) {
  if (run.lessonBai) return run.lessonBai;
  if (run.request) return run.request.target_bai;
  for (const a of objs(plan.activities)) {
    for (const c of objs(a.citations)) if (c && c.bai_so) return Number(c.bai_so);
  }
  return null;
}

function renderPlan(run, data) {
  const plan = data.plan && typeof data.plan === 'object' ? data.plan : {};
  const report = data.critic_report && typeof data.critic_report === 'object' ? data.critic_report : null;
  const verification = objs(data.verification);
  const bai = inferLessonBai(run, plan);
  const lesson = bai ? findLesson(bai) : null;

  const reqTopic = (run.request && run.request.topic_name) || '';
  const isGeneral = run.request && run.request.lesson_mode === 'general';
  $('plan-section').hidden = false;
  $('plan-title').textContent = bai
    ? ('Giáo án Bài ' + bai + ((lesson && lesson.title) ? ' – ' + lesson.title : (reqTopic ? ' – ' + reqTopic : '')))
    : ('Giáo án: ' + (reqTopic || 'Tài liệu PDF'));
  const totalMin = objs(plan.activities).reduce((s, a) => s + (Number(a.duration_minutes) || 0), 0);
  $('plan-subtitle').textContent = (isGeneral ? 'Chế độ PDF / Tổng quát' : 'SGK Tin học 10 – Kết nối tri thức') +
    ' · ' + totalMin + ' phút · Mã phiên: ' + textOrDash(run.threadId);
  $('download-btn').disabled = !run.threadId;
  closeDownloadMenu();

  const stats = $('plan-stats');
  clear(stats);
  const nPassWs = verification.filter((v) => v.ast_pass && v.sandbox_pass).length;
  const bm = report && report.bloom_metrics && typeof report.bloom_metrics === 'object' ? report.bloom_metrics : null;
  const minutesVal = (report && report.total_minutes_checked ? report.total_minutes_checked : totalMin) + ' phút';
  const kpiItems = [
    planKpiItem(
      'Kiểm định',
      report ? (report.is_passed ? 'Đạt chuẩn' : 'Cần xem lại') : '—',
      report ? (report.is_passed ? 'ok' : 'bad') : null,
      true
    ),
    verification.length
      ? planKpiItem('AST + Sandbox', nPassWs + '/' + verification.length, nPassWs === verification.length ? 'ok' : 'bad', false)
      : planKpiItem('Khớp Bloom', bm ? formatPct(bm.bloom_alignment) : '—', bm && bm.bloom_alignment >= 0.7 ? 'ok' : null, false),
    bm
      ? planKpiItem('Tăng tiến Bloom', formatPct(bm.bloom_progression), bm.bloom_progression >= 0.75 ? 'ok' : 'bad', false)
      : planKpiItem('Trích dẫn', report ? formatPct(report.citation_precision) : '—', null, false),
    planKpiItem('Thời lượng', minutesVal, null, false),
    planKpiItem('Rà soát AI', textOrDash(data.iterations) + ' lượt', null, false),
  ];
  stats.appendChild(h('div', { class: 'plan-kpi-strip__row' }, kpiItems));
  if (report && report.revision_instructions && !report.is_passed) {
    stats.appendChild(h('p', { class: 'note note--warn plan-kpi-strip__note' }, 'Hướng dẫn sửa còn lại: ', report.revision_instructions));
  }

  const tabs = [{ id: 'plan', label: 'Giáo án 5512', render: () => renderPlanTab(plan) }];
  if (bm || (report && objs(report.persona_feedback).length)) {
    tabs.push({
      id: 'bloom',
      label: 'Bloom & Mô phỏng',
      render: () => renderBloomAndPersonasTab(report),
    });
  }
  const worksheets = objs(plan.worksheets);
  const used = new Set();
  TIERS.forEach((tier, i) => {
    let idx = worksheets.findIndex((w, j) => !used.has(j) && normalizeTier(w.tier) === normalizeTier(tier));
    if (idx === -1 && worksheets[i] && !used.has(i) && TIERS.every((t) => normalizeTier(t) !== normalizeTier(worksheets[i].tier))) idx = i;
    if (idx !== -1) used.add(idx);
    const ws = idx !== -1 ? worksheets[idx] : null;
    tabs.push({
      id: 'ws' + i,
      label: 'Phiếu ' + tier,
      tierClass: 'tier-' + i,
      render: () => renderWorksheetTab(ws, ws ? findVerification(verification, ws, idx) : null, tier),
    });
  });
  worksheets.forEach((ws, j) => {
    if (used.has(j)) return;
    tabs.push({ id: 'wsx' + j, label: 'Phiếu ' + textOrDash(ws.tier), render: () => renderWorksheetTab(ws, findVerification(verification, ws, j), ws.tier) });
  });
  renderTabs(tabs);
  $('plan-section').scrollIntoView({ block: 'start', behavior: 'smooth' });
}

function findVerification(list, ws, index) {
  const byTier = list.find((v) => normalizeTier(v.tier) === normalizeTier(ws.tier));
  return byTier || list[index] || null;
}

function statTile(label, value, kind) {
  return h('div', { class: 'stat' + (kind ? ' stat--' + kind : '') },
    h('span', { class: 'stat__label' }, label), h('span', { class: 'stat__value' }, value));
}

function planKpiItem(label, value, kind, withDot) {
  const valCls = 'plan-kpi__value' + (kind ? ' plan-kpi__value--' + kind : '');
  return h('div', { class: 'plan-kpi' },
    h('span', { class: 'plan-kpi__label' }, label),
    h('span', { class: valCls },
      withDot && kind ? h('span', { class: 'plan-kpi__dot plan-kpi__dot--' + kind, 'aria-hidden': 'true' }) : null,
      value
    )
  );
}

function closeDownloadMenu() {
  const menu = $('download-menu');
  const btn = $('download-btn');
  if (menu) menu.hidden = true;
  if (btn) btn.setAttribute('aria-expanded', 'false');
}

function toggleDownloadMenu() {
  const menu = $('download-menu');
  const btn = $('download-btn');
  if (!menu || !btn || btn.disabled) return;
  const open = menu.hidden;
  menu.hidden = !open;
  btn.setAttribute('aria-expanded', open ? 'true' : 'false');
}

function renderTabs(tabs) {
  const tablist = $('plan-tabs');
  const panels = $('plan-panels');
  clear(tablist);
  clear(panels);
  const buttons = [];
  const panelEls = [];
  tabs.forEach((t, i) => {
    const btn = h('button', {
      type: 'button', role: 'tab', class: 'tab' + (t.tierClass ? ' tab--' + t.tierClass : ''),
      id: 'tab-' + t.id, 'aria-controls': 'panel-' + t.id, 'aria-selected': i === 0 ? 'true' : 'false',
      tabindex: i === 0 ? '0' : '-1',
    }, t.label);
    const panel = h('div', { role: 'tabpanel', class: 'tabpanel', id: 'panel-' + t.id, 'aria-labelledby': 'tab-' + t.id });
    panel.hidden = i !== 0;
    appendChild(panel, t.render());
    btn.addEventListener('click', () => select(i));
    btn.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault();
        const n = (i + (e.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
        select(n);
        buttons[n].focus();
      }
    });
    buttons.push(btn);
    panelEls.push(panel);
    tablist.appendChild(btn);
    panels.appendChild(panel);
  });
  function select(n) {
    buttons.forEach((b, j) => {
      b.setAttribute('aria-selected', j === n ? 'true' : 'false');
      b.tabIndex = j === n ? 0 : -1;
      panelEls[j].hidden = j !== n;
    });
  }
}

function section(title, ...children) {
  return h('section', { class: 'doc-section' }, h('h3', { class: 'doc-section__title' }, title), children);
}

function docField(label, value, variant) {
  return h('div', { class: 'doc-field' },
    h('div', { class: 'doc-field__label' }, label),
    h('div', { class: 'doc-field__value' }, variant === 'product' ? renderProductText(value) : renderFormattedText(value)));
}

function renderProductText(value) {
  const raw = String(value == null ? '' : value).trim();
  if (!raw || raw.includes('```') || /^\s*\|.*\|\s*$/m.test(raw)) return renderFormattedText(raw);
  const lines = raw.split('\n');
  const groups = [];
  let current = null;
  const flush = () => { if (current) groups.push(current); current = null; };
  lines.forEach((line) => {
    const match = line.trim().match(/^Đáp án\s+(Nhiệm vụ\s*[\d.]+)\s*:?\s*(.*)$/i);
    if (match) {
      flush();
      current = { title: match[1], lines: match[2] ? [match[2]] : [] };
    } else if (current) {
      if (line.trim()) current.lines.push(line.trim().replace(/^[-•]\s*/, ''));
    }
  });
  flush();
  if (!groups.length) return renderFormattedText(raw);
  return h('div', { class: 'table-wrap product-answer-table-wrap' },
    h('table', { class: 'table product-answer-table' },
      h('thead', null, h('tr', null,
        h('th', { scope: 'col' }, 'Nhiệm vụ'),
        h('th', { scope: 'col' }, 'Sản phẩm học tập'))),
      h('tbody', null, groups.map((group, index) =>
        h('tr', null,
          h('th', { scope: 'row', class: 'product-answer__task' },
            h('span', { class: 'product-answer__index' }, String(index + 1).padStart(2, '0')),
            h('span', null, group.title)),
          h('td', { class: 'product-answer__result' },
            h('ul', null, group.lines.map((line) => h('li', null, richText(line))))))))));
}

function renderPlanTab(plan) {
  const acts = objs(plan.activities);
  return h('div', { class: 'doc' },
    section('I. Mục tiêu',
      docField('1. Về kiến thức', plan.knowledge_goals),
      docField('2. Về năng lực chung', plan.general_competencies),
      docField('3. Về năng lực Tin học', plan.cs_competencies),
      docField('4. Về phẩm chất', plan.qualities)),
    section('II. Thiết bị dạy học và học liệu',
      h('div', { class: 'doc-field__value' }, renderFormattedText(plan.teaching_materials))),
    section('III. Tiến trình dạy học',
      acts.length ? acts.map((a, i) => renderActivity(a, i)) : h('p', { class: 'muted' }, 'Chưa có hoạt động.')));
}

function renderActivityFigures(citations) {
  const seen = new Set();
  const cards = [];
  objs(citations).forEach((c) => {
    if (!c || !c.image_path) return;
    const key = String(c.image_path);
    if (seen.has(key)) return;
    seen.add(key);
    const card = renderFigureCard(c);
    if (card) cards.push(card);
  });
  return cards.length ? h('div', { class: 'sgk-figure-grid' }, cards) : null;
}

function renderBloomAndPersonasTab(report) {
  const bm = report && report.bloom_metrics && typeof report.bloom_metrics === 'object' ? report.bloom_metrics : null;
  const personas = report ? objs(report.persona_feedback) : [];
  const oracleWarns = report ? asArray(report.oracle_warnings) : [];
  const blocks = [];

  if (bm) {
    const kpiRow = h('div', { class: 'bloom-kpi-grid' },
      statTile('Độ khớp Bloom (Alignment)', formatPct(bm.bloom_alignment), bm.bloom_alignment >= 0.7 ? 'ok' : null),
      statTile('Độ phủ YCCĐ Bloom', formatPct(bm.bloom_coverage), bm.bloom_coverage >= 0.75 ? 'ok' : null),
      statTile('Độ tăng tiến (Progression)', formatPct(bm.bloom_progression), bm.bloom_progression >= 0.75 ? 'ok' : 'bad'),
      statTile('Nhất quán động từ', formatPct(bm.bloom_verb_consistency), bm.bloom_verb_consistency >= 0.8 ? 'ok' : 'warn'));

    const target = bm.target_distribution || {};
    const actual = bm.actual_distribution || {};
    const rows = BLOOM_LEVELS.map((lvl) => {
      const tVal = Math.max(0, Math.min(1, Number(target[lvl]) || 0));
      const aVal = Math.max(0, Math.min(1, Number(actual[lvl]) || 0));
      return h('div', { class: 'bloom-bar-row' },
        h('div', { class: 'bloom-bar-row__lbl' },
          h('strong', null, lvl),
          h('span', { class: 'bloom-bar-row__gdpt' }, BLOOM_TO_GDPT[lvl] || '')),
        h('div', { class: 'bloom-bar-row__tracks' },
          h('div', { class: 'bloom-track' },
            h('div', { class: 'bloom-track__fill bloom-track__fill--target', style: 'width:' + (tVal * 100).toFixed(1) + '%' }),
            h('span', { class: 'bloom-track__val' }, 'Mục tiêu ' + Math.round(tVal * 100) + '%')),
          h('div', { class: 'bloom-track' },
            h('div', { class: 'bloom-track__fill bloom-track__fill--actual', style: 'width:' + (aVal * 100).toFixed(1) + '%' }),
            h('span', { class: 'bloom-track__val' }, 'Thực tế ' + Math.round(aVal * 100) + '%'))));
    });

    blocks.push(section('Phân tích định lượng thang tư duy Bloom (6 bậc)',
      kpiRow,
      h('div', { class: 'bloom-legend' },
        h('span', { class: 'bloom-legend__item' }, h('i', { class: 'bloom-dot bloom-dot--target' }), 'Mục tiêu theo hồ sơ lớp'),
        h('span', { class: 'bloom-legend__item' }, h('i', { class: 'bloom-dot bloom-dot--actual' }), 'Thực tế giáo án')),
      h('div', { class: 'bloom-chart' }, rows),
      asArray(bm.issues).length ? issueList('Lưu ý động từ & tiến trình Bloom', bm.issues, 'warn') : null));
  }

  if (personas.length) {
    blocks.push(section('Phản hồi từ mô phỏng 3 nhóm học sinh (Classroom Persona Simulator)',
      h('div', { class: 'persona-grid' }, personas.map((pf) => {
        const diff = PERSONA_DIFF_LABEL[pf.perceived_difficulty] || { text: textOrDash(pf.perceived_difficulty), kind: 'muted' };
        const bns = asArray(pf.bottlenecks);
        return h('article', { class: 'persona-card' },
          h('header', { class: 'persona-card__head' },
            h('h4', { class: 'persona-card__title' }, 'Học sinh nhóm ' + textOrDash(pf.tier)),
            badge(diff.text, diff.kind)),
          pf.persona_summary ? h('p', { class: 'persona-card__summary' }, pf.persona_summary) : null,
          bns.length ? h('ul', { class: 'persona-card__list' }, bns.map((b) => h('li', null, String(b)))) : null,
          pf.suggested_scaffolding ? h('p', { class: 'persona-card__hint' }, h('strong', null, 'Gợi ý hỗ trợ: '), pf.suggested_scaffolding) : null);
      }))));
  }

  if (oracleWarns.length) {
    blocks.push(issueList('Cảnh báo kiểm chứng chéo Test Oracle', oracleWarns, 'warn'));
  }

  return h('div', { class: 'doc' }, blocks.length ? blocks : [h('p', { class: 'muted' }, 'Chưa có dữ liệu phân tích Bloom / Mô phỏng.')]);
}

function renderActivity(a, i) {
  const interactive = createInteractiveCitations(a.citations, false);
  const figureGrid = renderActivityFigures(a.citations);
  const stepRows = STEP_LABELS.map(([k, label]) =>
    h('tr', null, h('th', { scope: 'row' }, label), h('td', null, renderFormattedText(a[k]))));
  const bloomLvls = asArray(a.bloom_levels);

  return h('article', { class: 'activity' },
    h('header', { class: 'activity__head' },
      h('h4', { class: 'activity__title' }, 'Hoạt động ' + (i + 1) + ': ' + textOrDash(a.activity_name)),
      h('div', { class: 'activity__tags' },
        bloomLvls.length ? h('span', { class: 'badge badge--muted' }, 'Bloom: ' + bloomLvls.join(', ')) : null,
        h('span', { class: 'badge badge--info' }, textOrDash(a.duration_minutes) + ' phút'))),
    interactive
      ? h('div', { class: 'citation-row' }, h('span', { class: 'citation-row__label' }, 'Nguồn:'), interactive.buttons)
      : h('div', { class: 'citation-row' }, badge('Chưa có trích dẫn nguồn', 'warn')),
    interactive ? interactive.detail : null,
    figureGrid,
    docField('a) Mục tiêu', a.goal),
    docField('b) Nội dung', a.content),
    docField('c) Sản phẩm', a.expected_product, 'product'),
    a.differentiation_notes ? docField('Điều chỉnh phân hoá tại lớp', a.differentiation_notes) : null,
    h('div', { class: 'doc-field' },
      h('div', { class: 'doc-field__label' }, 'd) Tổ chức thực hiện'),
      h('div', { class: 'table-wrap' }, h('table', { class: 'table table--steps' }, h('tbody', null, stepRows)))));
}

function renderWorksheetTab(ws, ver, tier) {
  if (!ws) return h('p', { class: 'muted' }, 'Giáo án không có phiếu học tập mức ' + tier + '.');
  const tests = objs(ws.test_cases);
  const hints = asArray(ws.hints);
  const rubric = asArray(ws.rubric);

  const badges = h('div', { class: 'trace-row' });
  if (ws.bloom_level) badges.appendChild(badge('Bloom: ' + ws.bloom_level, 'info'));
  if (Number(ws.points) > 0) badges.appendChild(badge(ws.points + ' điểm', 'muted'));
  if (ver) {
    badges.appendChild(badge(ver.ast_pass ? 'AST PASS' : 'AST FAIL', ver.ast_pass ? 'ok' : 'bad', 'Kiểm tra phạm vi cú pháp theo SGK'));
    const n = Number(ver.n_passed) || 0;
    const total = Number(ver.total) || 0;
    const ok = ver.sandbox_pass && n === total;
    badges.appendChild(badge('Sandbox ' + n + '/' + total, ok ? 'ok' : 'bad', 'Số test case chạy đúng trong sandbox'));
  }

  const solutionWrap = h('div', { class: 'solution', hidden: true },
    ws.solution_code && ws.solution_code.trim() ? h('h4', { class: 'sub-title' }, 'Đáp án (solution_code)') : null,
    ws.solution_code && ws.solution_code.trim() ? codeBlock(ws.solution_code, '(Chưa có đáp án)') : null,
    rubric.length ? h('h4', { class: 'sub-title' }, 'Tiêu chí chấm điểm (Rubric)') : null,
    rubric.length ? h('ul', { class: 'plain-list' }, rubric.map((r) => h('li', null, String(r)))) : null,
    ver ? h('h4', { class: 'sub-title' }, 'Kết quả chạy Sandbox') : null,
    ver ? renderCaseResults(ver) : null);
  const toggle = h('button', { type: 'button', class: 'btn btn--ghost', 'aria-expanded': 'false' }, 'Hiện đáp án, Rubric & Sandbox');
  toggle.addEventListener('click', () => {
    const show = solutionWrap.hidden;
    solutionWrap.hidden = !show;
    toggle.setAttribute('aria-expanded', show ? 'true' : 'false');
    toggle.textContent = show ? 'Ẩn đáp án & Rubric' : 'Hiện đáp án, Rubric & Sandbox';
  });

  return h('div', { class: 'worksheet' },
    h('div', { class: 'worksheet__head' },
      h('h3', { class: 'worksheet__title' }, 'Phiếu học tập – ' + textOrDash(ws.tier)),
      badges),
    ver ? issueList('AST Guard', ver.ast_messages, 'bad') : null,
    ver ? issueList('Cảnh báo AST', ver.ast_warnings, 'warn') : null,
    h('h4', { class: 'sub-title' }, 'Đề bài'),
    h('div', { class: 'worksheet__prompt' }, renderFormattedText(ws.prompt_text)),
    hints.length ? h('h4', { class: 'sub-title' }, 'Gợi ý từng bước') : null,
    hints.length ? h('ul', { class: 'plain-list' }, hints.map((ht) => h('li', null, String(ht)))) : null,
    ws.starter_code && ws.starter_code.trim() ? h('h4', { class: 'sub-title' }, 'Code khởi đầu (starter_code)') : null,
    ws.starter_code && ws.starter_code.trim() ? codeBlock(ws.starter_code) : null,
    tests.length ? h('h4', { class: 'sub-title' }, 'Bộ test (' + tests.length + ')') : null,
    tests.length ? h('div', { class: 'table-wrap' }, h('table', { class: 'table' },
      h('thead', null, h('tr', null, h('th', null, '#'), h('th', null, 'Đầu vào (stdin)'), h('th', null, 'Kết quả mong đợi'), h('th', null, 'Loại'))),
      h('tbody', null, tests.map((t, i) => h('tr', null,
        h('td', null, String(i + 1)),
        h('td', null, h('pre', { class: 'cell-code' }, String(t.stdin_data == null ? '' : t.stdin_data))),
        h('td', null, h('pre', { class: 'cell-code' }, String(t.expected_stdout == null ? '' : t.expected_stdout))),
        h('td', null, t.is_edge_case ? badge('Biên', 'warn') : badge('Thường', 'muted'))))))) : null,
    h('div', { class: 'actions-row actions-row--start' }, toggle),
    solutionWrap);
}

function renderCaseResults(ver) {
  const cases = ver ? objs(ver.cases) : [];
  if (!cases.length) return h('p', { class: 'muted' }, 'Chưa có kết quả chạy từng test case.');
  return h('div', { class: 'table-wrap' }, h('table', { class: 'table' },
    h('thead', null, h('tr', null,
      h('th', null, '#'), h('th', null, 'Đầu vào'), h('th', null, 'Mong đợi'), h('th', null, 'Thực tế'), h('th', null, 'Trạng thái'))),
    h('tbody', null, cases.map((c, i) => {
      const pass = String(c.status || '').toUpperCase() === 'PASS';
      const idx = c.index != null ? Number(c.index) + 1 : i + 1;
      return h('tr', { class: pass ? '' : 'row-bad' },
        h('td', null, String(idx), c.is_edge_case ? h('span', { class: 'muted' }, ' (biên)') : null),
        h('td', null, h('pre', { class: 'cell-code' }, String(c.stdin == null ? '' : c.stdin))),
        h('td', null, h('pre', { class: 'cell-code' }, String(c.expected == null ? '' : c.expected))),
        h('td', null, h('pre', { class: 'cell-code' }, String(c.actual == null ? '' : c.actual))),
        h('td', null, badge(textOrDash(c.status), pass ? 'ok' : 'bad')));
    }))));
}

/* ------------------------------------------------------------------ *
 * Tải xuống giáo án (PDF / DOCX / MD / JSON)
 * ------------------------------------------------------------------ */

function filenameFromDisposition(header) {
  if (!header) return null;
  const star = /filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)/.exec(header);
  if (star) {
    try { return decodeURIComponent(star[1].trim().replace(/^"|"$/g, '')); } catch (_) { /* tiếp tục */ }
  }
  const plain = /filename\s*=\s*"?([^";]+)"?/.exec(header);
  return plain ? plain[1].trim() : null;
}

async function onDownload(fmt) {
  const allowed = { docx: '.docx', pdf: '.pdf', md: '.md', json: '.json' };
  const format = allowed[fmt] ? fmt : 'docx';
  closeDownloadMenu();
  const run = state.run;
  const exportId = run && (run.threadId || run.demoScenario);
  if (!exportId) {
    showAlert('error', 'Chưa có giáo án để tải.', 'Vui lòng chạy một phiên soạn giáo án trước.');
    return;
  }
  const btn = $('download-btn');
  const lbl = $('download-btn-label');
  const oldLabel = lbl ? lbl.textContent : 'Tải xuống';
  if (btn) btn.disabled = true;
  if (lbl) lbl.textContent = 'Đang xuất ' + format.toUpperCase() + '…';
  try {
    const resp = await fetch(API.exportDocx(exportId, format));
    if (!resp.ok) throw new Error(await describeHttpError(resp));
    const blob = await resp.blob();
    const ext = allowed[format];
    const name = filenameFromDisposition(resp.headers.get('Content-Disposition')) ||
      'giao_an_' + (run.lessonBai ? 'bai' + run.lessonBai : exportId) + ext;
    const url = URL.createObjectURL(blob);
    const a = h('a', { href: url, download: name, class: 'visually-hidden' });
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  } catch (err) {
    showAlert('error', 'Không tải được file giáo án.', err && err.message ? err.message : String(err));
  } finally {
    if (btn) btn.disabled = false;
    if (lbl) lbl.textContent = oldLabel;
  }
}

/* ------------------------------------------------------------------ *
 * Điều phối phiên: start / demo → (HITL) → resume → final
 * ------------------------------------------------------------------ */

async function describeHttpError(resp) {
  let detail = '';
  try {
    const text = await resp.text();
    const j = parseJSONSafe(text);
    if (j && j.detail != null) {
      if (Array.isArray(j.detail)) {
        detail = j.detail.map((d) => (d && d.msg ? (asArray(d.loc).slice(-1)[0] || '') + ': ' + d.msg : JSON.stringify(d))).join('; ');
      } else {
        detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail);
      }
    } else if (j && j.message) {
      detail = String(j.message);
    } else if (text) {
      detail = text.slice(0, 300);
    }
  } catch (_) { /* bỏ qua */ }
  return 'HTTP ' + resp.status + (resp.statusText ? ' ' + resp.statusText : '') + (detail ? ' – ' + detail : '');
}

async function openStream(url, init) {
  const resp = await fetch(url, init);
  if (!resp.ok) throw new Error(await describeHttpError(resp));
  return resp;
}

function updateSessionInfo(run) {
  const modeEl = $('session-mode');
  modeEl.className = 'chip ' + (run.mode === 'demo' ? 'chip--warn' : 'chip--info');
  if (run.mode === 'demo') {
    modeEl.textContent = run.demoScenario ? 'Demo cache · ' + run.demoScenario : 'Demo offline (mock)';
  } else {
    modeEl.textContent = 'Phiên trực tiếp';
  }
  $('session-thread').textContent = run.threadId ? 'Mã phiên: ' + run.threadId : '';
}

function resetRunUI(run) {
  clearAlerts();
  $('empty-state').hidden = true;
  if ($('ai-summary-bar')) $('ai-summary-bar').hidden = true;
  $('trace-section').hidden = false;
  clear($('trace-list'));
  clear($('critic-progress-items'));
  $('critic-progress').hidden = true;
  $('hitl-section').hidden = true;
  $('plan-section').hidden = true;
  clear($('plan-tabs'));
  clear($('plan-panels'));
  clear($('plan-stats'));
  updateSessionInfo(run);
  setRunStatus('running');
}

async function handleSSEEvent(run, ev) {
  if (state.run !== run) return;
  if (run.paceMs) {
    const wait = run.paceMs - (Date.now() - run.lastDispatch);
    if (wait > 0) await sleep(wait);
    if (run.abort.signal.aborted) throw makeAbortError();
  }
  run.lastDispatch = Date.now();
  const parsed = parseJSONSafe(ev.data);
  const data = parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : { _raw: ev.data };
  try {
    switch (ev.event) {
      case 'session':
        if (data.thread_id) run.threadId = data.thread_id;
        updateSessionInfo(run);
        break;
      case 'node_start':
        onNodeStart(run, data);
        break;
      case 'node_end':
        onNodeEnd(run, data);
        break;
      case 'critic':
        onCritic(run, data);
        break;
      case 'hitl_required':
        await onHitlRequired(run, data);
        break;
      case 'final':
        onFinal(run, data);
        break;
      case 'error':
        run.failed = true;
        closeRunningCards(run, 'error');
        setRunStatus('error');
        showAlert('error', 'Máy chủ báo lỗi:', data.message || data._raw || 'Lỗi không xác định.');
        break;
      case 'done':
        if (run.final) closeRunningCards(run, 'done');
        break;
      case '_resume_marker':
        break;
      default:
        if (typeof console !== 'undefined') console.debug('Sự kiện SSE không xác định:', ev.event, data);
    }
  } catch (err) {
    if (err && err.name === 'AbortError') throw err;
    if (typeof console !== 'undefined') console.error('Lỗi xử lý sự kiện', ev.event, err);
    showAlert('error', 'Không hiển thị được sự kiện "' + ev.event + '":', err && err.message ? err.message : String(err));
  }
}

async function runSession(mode) {
  if (state.busy) return;
  const run = newRun(mode);
  if (mode === 'live') {
    const problem = validateConfig();
    if (problem) {
      updateStartButton();
      return;
    }
    run.request = buildLessonRequest();
    run.lessonBai = run.request.target_bai;
    run.targetMinutes = run.request.target_minutes;
  } else {
    const scenEl = $('demo-scenario');
    const speedEl = $('demo-speed');
    run.demoScenario = scenEl ? scenEl.value : '';
    run.demoSpeed = speedEl ? Number(speedEl.value) || 1 : 1;
    const found = state.demoItems.find((it) => it.id === run.demoScenario);
    if (found && found.bai) run.lessonBai = found.bai;
  }

  if (state.run) state.run.abort.abort();
  state.run = run;
  resetRunUI(run);
  setBusy(true);

  const handler = (ev) => handleSSEEvent(run, ev);
  const signal = run.abort.signal;
  try {
    let resp;
    if (mode === 'demo') {
      const demoUrl = API.demoStream(run.demoScenario, run.demoSpeed);
      resp = await openStream(demoUrl, { headers: { Accept: 'text/event-stream' }, signal, cache: 'no-store' });
    } else {
      resp = await openStream(API.start, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify(run.request),
        signal,
        cache: 'no-store',
      });
    }
    await consumeSSE(resp, handler);

    let guard = 0;
    while (run.approvedOutline && !run.final && !run.failed && guard < 5) {
      guard++;
      const outline = run.approvedOutline;
      run.approvedOutline = null;
      run.paceMs = 0;
      if (!run.threadId) throw new Error('Thiếu thread_id để tiếp tục phiên sau khi duyệt.');
      resp = await openStream(API.resume, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify({ thread_id: run.threadId, outline }),
        signal,
        cache: 'no-store',
      });
      await consumeSSE(resp, handler);
    }

    if (!run.final && !run.failed && state.run === run) {
      closeRunningCards(run, 'stopped');
      setRunStatus('error', 'Kết thúc bất thường');
      showAlert('error', 'Luồng dữ liệu kết thúc trước khi có giáo án hoàn chỉnh.', 'Vui lòng thử lại.');
    }
  } catch (err) {
    if (state.run === run) {
      if (err && err.name === 'AbortError') {
        run.cancelled = true;
        closeRunningCards(run, 'stopped');
        setRunStatus('stopped');
        showAlert('info', 'Đã dừng phiên.', 'Có thể cấu hình lại và bắt đầu phiên mới.');
      } else {
        run.failed = true;
        closeRunningCards(run, 'error');
        setRunStatus('error');
        const msg = err && err.message ? err.message : String(err);
        const network = !!err && err.name === 'TypeError';
        showAlert('error', network ? 'Lỗi kết nối tới máy chủ:' : 'Lỗi:', msg);
      }
    }
  } finally {
    if (run.hitl) hitlFinish(run, false);
    if (state.run === run) setBusy(false);
  }
}

function onCancel() {
  if (state.run) state.run.abort.abort();
}

/* ------------------------------------------------------------------ *
 * Khởi động
 * ------------------------------------------------------------------ */

function init() {
  RATIO_KEYS.forEach((k) => {
    const inp = $('ratio-' + k);
    if (!inp) return;
    const applyVal = () => {
      if (inp.value === '') return;
      state.ratios = rebalanceRatios(state.ratios, k, inp.value);
      renderRatios();
    };
    inp.addEventListener('input', applyVal);
    inp.addEventListener('blur', () => {
      state.ratios = rebalanceRatios(state.ratios, k, inp.value === '' ? state.ratios[k] : inp.value);
      inp.value = String(state.ratios[k]);
      renderRatios();
    });
    inp.addEventListener('focus', () => setRatioHover(k));
    inp.addEventListener('blur', () => setRatioHover(null));
  });

  document.querySelectorAll('.ratio-step').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (state.busy) return;
      const k = btn.getAttribute('data-tier');
      const delta = Number(btn.getAttribute('data-delta') || 0);
      const next = Math.max(0, Math.min(100, Number(state.ratios[k] || 0) + delta));
      state.ratios = rebalanceRatios(state.ratios, k, next);
      renderRatios();
    });
  });

  document.querySelectorAll('#ratio-widget [data-tier]').forEach((el) => {
    if (el.classList.contains('ratio-step')) return;
    const tier = el.getAttribute('data-tier');
    el.addEventListener('mouseenter', () => setRatioHover(tier));
    el.addEventListener('mouseleave', () => setRatioHover(null));
  });
  $('scope-select').addEventListener('change', updateTargetMinutes);
  $('lesson-select').addEventListener('change', updateStartButton);
  $('config-form').addEventListener('submit', (e) => {
    e.preventDefault();
    runSession('live');
  });
  $('demo-btn').addEventListener('click', () => runSession('demo'));
  $('cancel-btn').addEventListener('click', onCancel);
  $('hitl-confirm').addEventListener('click', onHitlConfirm);
  $('hitl-reset').addEventListener('click', onHitlReset);
  const balanceBtn = $('hitl-balance-btn');
  if (balanceBtn) balanceBtn.addEventListener('click', onHitlAutoBalance);
  $('download-btn').addEventListener('click', (e) => {
    e.stopPropagation();
    toggleDownloadMenu();
  });
  document.querySelectorAll('#download-menu [data-export-fmt]').forEach((item) => {
    item.addEventListener('click', () => {
      const fmt = item.getAttribute('data-export-fmt') || 'docx';
      onDownload(fmt);
    });
  });
  document.addEventListener('click', (e) => {
    const wrap = $('download-menu-wrap');
    if (wrap && !wrap.contains(e.target)) closeDownloadMenu();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeDownloadMenu();
  });

  document.querySelectorAll('#lesson-mode-group [data-lesson-mode]').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (state.busy) return;
      setLessonMode(btn.getAttribute('data-lesson-mode'));
    });
  });
  if ($('general-topic-input')) $('general-topic-input').addEventListener('input', updateStartButton);
  if ($('general-bai-input')) $('general-bai-input').addEventListener('input', updateStartButton);

  if ($('class-profile-select')) {
    $('class-profile-select').addEventListener('change', (e) => applySelectedProfile(e.target.value));
  }
  if ($('profile-save-open-btn')) {
    $('profile-save-open-btn').addEventListener('click', () => {
      const row = $('profile-save-row');
      if (!row) return;
      row.hidden = !row.hidden;
      if (!row.hidden && $('profile-name-input')) $('profile-name-input').focus();
    });
  }
  if ($('profile-save-cancel')) {
    $('profile-save-cancel').addEventListener('click', () => {
      if ($('profile-save-row')) $('profile-save-row').hidden = true;
    });
  }
  if ($('profile-save-confirm')) $('profile-save-confirm').addEventListener('click', saveCurrentProfile);
  if ($('profile-delete-btn')) $('profile-delete-btn').addEventListener('click', deleteSelectedProfile);
  if ($('pdf-upload-input')) {
    $('pdf-upload-input').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (f) handlePdfUpload(f);
      e.target.value = '';
    });
  }

  function showCalendarHome() {
    if (typeof window !== 'undefined' && typeof window.switchMainView === 'function') {
      window.switchMainView('schedule');
    }
  }
  if ($('back-to-calendar-btn')) $('back-to-calendar-btn').addEventListener('click', showCalendarHome);
  if ($('trace-back-calendar-btn')) $('trace-back-calendar-btn').addEventListener('click', showCalendarHome);
  if ($('toggle-trace-btn')) {
    $('toggle-trace-btn').addEventListener('click', () => {
      const tr = $('trace-section');
      tr.hidden = !tr.hidden;
      $('toggle-trace-btn').textContent = tr.hidden ? 'Xem quá trình AI' : 'Ẩn quá trình AI';
    });
  }

  renderLessonOptions();
  renderScopeOptions();
  renderRatios();
  renderDemoOptions();
  loadMeta();
  loadDemoList();
  loadHealth();
  loadProfiles();
  loadMaterials();

  if (typeof window !== 'undefined') {
    window.loadSavedLessonPlan = loadSavedLessonPlan;
    window.addEventListener('teacher-auth-changed', (ev) => {
      const detail = (ev && ev.detail) || {};
      if (!detail.teacher && detail.authRequired) {
        resetTeacherWorkspaceView();
      } else if (detail.teacher) {
        loadProfiles();
        loadMaterials();
      }
    });
  }
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
}
