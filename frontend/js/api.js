/* Shared API client, SSE parser, Toast/Modal/Drawer UI helpers, and safe rich-markdown renderer */

export function escapeHtml(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

export function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function resolveFigureUrl(path) {
  if (!path) return '';
  const norm = String(path).replaceAll('\\', '/');
  if (norm.includes('data/processed/figures/')) {
    return '/figures/' + norm.split('data/processed/figures/')[1];
  }
  if (norm.includes('data/uploads/figures/')) {
    return '/upload-figures/' + norm.split('data/uploads/figures/')[1];
  }
  return norm.startsWith('/') ? norm : '/' + norm;
}

export async function apiFetch(url, opts = {}) {
  const res = await fetch(url, opts);
  if (!res.ok) {
    let msg = `Lỗi HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || data.message || msg;
    } catch {
      const txt = await res.text().catch(() => '');
      if (txt) msg = txt.slice(0, 200);
    }
    throw new Error(msg);
  }
  const ct = res.headers.get('content-type') || '';
  return ct.includes('application/json') ? res.json() : res;
}

export async function streamSSE(url, opts, onEvent, signal) {
  const res = await fetch(url, { ...opts, signal });
  if (!res.ok) {
    let msg = `Lỗi HTTP ${res.status}`;
    try {
      const d = await res.json();
      msg = d.detail || d.message || msg;
    } catch {}
    throw new Error(msg);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buffer.indexOf('\n\n')) !== -1) {
      const raw = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      let event = 'message';
      const dataLines = [];
      for (const line of raw.split(/\r?\n/)) {
        if (line.startsWith('event:')) event = line.slice(6).trim();
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
      }
      if (dataLines.length) {
        try {
          onEvent(event, JSON.parse(dataLines.join('\n')));
        } catch {
          onEvent(event, { raw: dataLines.join('\n') });
        }
      }
    }
  }
}

export function showToast(kind, title, message = '', durationMs = 4200) {
  const stack = document.getElementById('toast-stack');
  if (!stack) return;
  const el = document.createElement('div');
  el.className = `toast toast--${kind}`;
  el.setAttribute('role', kind === 'error' ? 'alert' : 'status');
  el.innerHTML = `
    <div>
      <div class="toast__title">${escapeHtml(title)}</div>
      ${message ? `<div class="toast__msg">${escapeHtml(message)}</div>` : ''}
    </div>
    <button type="button" class="icon-btn" style="width:26px;height:26px;border:none" aria-label="Đóng thông báo">×</button>
  `;
  const close = () => el.remove();
  el.querySelector('button').addEventListener('click', close);
  stack.appendChild(el);
  if (durationMs > 0) setTimeout(close, durationMs);
}

export function openModal({ title, bodyHtml, actions = [] }) {
  const root = document.getElementById('modal-root');
  if (!root) return () => {};
  const backdrop = document.createElement('div');
  backdrop.className = 'modal-backdrop';
  backdrop.setAttribute('role', 'dialog');
  backdrop.setAttribute('aria-modal', 'true');
  const btnsHtml = actions
    .map((a, i) => `<button type="button" class="btn ${a.cls || 'btn--secondary'}" data-action="${i}">${escapeHtml(a.label)}</button>`)
    .join('');
  backdrop.innerHTML = `
    <div class="modal">
      <div class="modal__head">
        <h2 class="t-section">${escapeHtml(title)}</h2>
        <button type="button" class="icon-btn" data-close aria-label="Đóng">×</button>
      </div>
      <div class="modal__body">${bodyHtml}</div>
      ${actions.length ? `<div class="modal__foot">${btnsHtml}</div>` : ''}
    </div>
  `;
  const close = () => {
    backdrop.remove();
    document.removeEventListener('keydown', onKey);
  };
  const onKey = (e) => {
    if (e.key === 'Escape') close();
  };
  document.addEventListener('keydown', onKey);
  backdrop.addEventListener('click', (e) => {
    if (e.target === backdrop || e.target.closest('[data-close]')) close();
  });
  backdrop.querySelectorAll('[data-action]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const idx = Number(btn.getAttribute('data-action'));
      const res = actions[idx].onClick?.(backdrop, close);
      if (res !== false) close();
    });
  });
  root.innerHTML = '';
  root.appendChild(backdrop);
  return close;
}

export function confirmModal({ title, message, confirmLabel = 'Xác nhận', danger = false }) {
  return new Promise((resolve) => {
    let settled = false;
    const done = (val) => {
      if (!settled) {
        settled = true;
        resolve(val);
      }
    };
    const close = openModal({
      title,
      bodyHtml: `<p class="t-body" style="color:var(--text-2)">${escapeHtml(message)}</p>`,
      actions: [
        { label: 'Hủy', cls: 'btn--secondary', onClick: () => done(false) },
        { label: confirmLabel, cls: danger ? 'btn--danger' : 'btn--primary', onClick: () => done(true) },
      ],
    });
    const bd = document.querySelector('#modal-root .modal-backdrop');
    if (bd) {
      const orig = bd.querySelector('[data-close]');
      orig?.addEventListener('click', () => done(false));
      bd.addEventListener('click', (e) => { if (e.target === bd) done(false); });
    }
    void close;
  });
}

export function openDrawer({ title, bodyHtml }) {
  const root = document.getElementById('drawer-root');
  if (!root) return () => {};
  const bd = document.createElement('div');
  bd.className = 'drawer-backdrop';
  bd.innerHTML = `
    <div class="drawer" role="dialog" aria-modal="true">
      <div class="modal__head" style="margin-bottom:0">
        <h2 class="t-section">${escapeHtml(title)}</h2>
        <button type="button" class="icon-btn" data-close aria-label="Đóng">×</button>
      </div>
      <div>${bodyHtml}</div>
    </div>
  `;
  const close = () => bd.remove();
  bd.addEventListener('click', (e) => {
    if (e.target === bd || e.target.closest('[data-close]')) close();
  });
  root.innerHTML = '';
  root.appendChild(bd);
  return close;
}

function inlineMd(text) {
  return escapeHtml(text)
    .replace(/`([^`]+)`/g, '<code class="mono" style="background:var(--surface-muted);padding:1px 5px;border-radius:4px">$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em>$1</em>');
}

export function renderRichMarkdown(raw) {
  if (!raw) return '<span class="muted">—</span>';
  const lines = String(raw).replace(/\r\n/g, '\n').split('\n');
  const out = [];
  let inCode = false;
  let codeBuf = [];
  let tableBuf = [];
  let listBuf = [];

  const flushList = () => {
    if (listBuf.length) {
      out.push('<ul style="margin:6px 0 6px 18px;padding:0">' + listBuf.map((l) => `<li>${inlineMd(l)}</li>`).join('') + '</ul>');
      listBuf = [];
    }
  };
  const flushTable = () => {
    if (tableBuf.length >= 2) {
      const rows = tableBuf
        .filter((ln) => !/^\|[\s:|-]+\|$/.test(ln.trim()))
        .map((ln) => ln.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim()));
      if (rows.length) {
        const head = '<thead><tr>' + rows[0].map((c) => `<th>${inlineMd(c)}</th>`).join('') + '</tr></thead>';
        const body = '<tbody>' + rows.slice(1).map((r) => '<tr>' + r.map((c) => `<td>${inlineMd(c)}</td>`).join('') + '</tr>').join('') + '</tbody>';
        out.push(`<div style="overflow-x:auto;margin:8px 0"><table class="data-table">${head}${body}</table></div>`);
      }
    }
    tableBuf = [];
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith('```')) {
      flushList();
      flushTable();
      if (inCode) {
        out.push(`<pre class="code-pre">${escapeHtml(codeBuf.join('\n'))}</pre>`);
        codeBuf = [];
        inCode = false;
      } else {
        inCode = true;
      }
      continue;
    }
    if (inCode) {
      codeBuf.push(line);
      continue;
    }
    if (trimmed.startsWith(':::figure ')) {
      flushList();
      flushTable();
      const rest = trimmed.slice(10).trim();
      const [imgPath, ...capParts] = rest.split('|');
      const url = resolveFigureUrl(imgPath.trim());
      const cap = capParts.join('|').trim() || 'Hình minh họa SGK';
      out.push(`<figure class="fig-card" style="max-width:380px;margin:8px 0"><img src="${escapeHtml(url)}" alt="${escapeHtml(cap)}" loading="lazy"><figcaption>${escapeHtml(cap)}</figcaption></figure>`);
      continue;
    }
    if (trimmed.startsWith(':::board')) {
      flushList();
      flushTable();
      continue;
    }
    if (trimmed === ':::') continue;
    if (trimmed.startsWith('|') && trimmed.endsWith('|')) {
      flushList();
      tableBuf.push(line);
      continue;
    }
    flushTable();
    if (/^[-*]\s+/.test(trimmed)) {
      listBuf.push(trimmed.replace(/^[-*]\s+/, ''));
      continue;
    }
    flushList();
    if (!trimmed) continue;
    out.push(`<p style="margin:4px 0">${inlineMd(line)}</p>`);
  }
  if (inCode && codeBuf.length) out.push(`<pre class="code-pre">${escapeHtml(codeBuf.join('\n'))}</pre>`);
  flushList();
  flushTable();
  return out.join('');
}

export async function copyText(text, label = 'Đã sao chép') {
  try {
    await navigator.clipboard.writeText(text);
    showToast('ok', label);
  } catch {
    showToast('warn', 'Không sao chép tự động được', 'Vui lòng chọn và nhấn Ctrl+C.');
  }
}
