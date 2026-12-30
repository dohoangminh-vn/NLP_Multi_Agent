/**
 * Trợ lý AI Tin học 10 Toàn năng (Chatbot v2 — Streaming SSE, PDF RAG, Tóm tắt, Đặt lịch HITL).
 * - Lưu nhiều đoạn hội thoại bền vững qua SQLite (`/api/chat/threads`) kèm danh sách PDF đính kèm & chế độ nguồn.
 * - Hỗ trợ 8 lệnh nhanh `/`:
 *   /tomtat, /datlich, /tracnghiem, /sinhbaitap, /phantichlop, /giaithich, /suagiaoan, /hoidap.
 * - Phát phản hồi theo thời gian thực qua SSE (`/api/chat/stream`) kèm nút Dừng phản hồi.
 * - Trích dẫn nguồn đồng bộ Mẫu B (Editorial Footnote Strip — không sọc trái).
 * - Hiển thị hoàn toàn bằng DOM API (không dùng innerHTML với dữ liệu từ máy chủ).
 */
(function () {
  'use strict';

  /* ---------------- hàm thuần xử lý Markdown hội thoại (test được trên Node) ---------------- */

  function normalizeChatMarkdown(raw) {
    const str = String(raw == null ? '' : raw).replace(/\r\n/g, '\n');
    const lines = str.split('\n');
    const out = [];
    let inFence = false;

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (/^\s*```/.test(line)) {
        inFence = !inFence;
        out.push(line);
        continue;
      }
      if (inFence) {
        out.push(line);
        continue;
      }
      const expanded = line
        .replace(/([:.!?])\s+(\d+\.\s+(?:\*\*|[A-ZÀ-ỸĐ]))/g, '$1\n$2')
        .replace(/([:.!?])\s+(-\s+(?:\*\*|[A-ZÀ-ỸĐ`]))/g, '$1\n$2');
      out.push(expanded);
    }
    return out.join('\n');
  }

  function tokenizeInline(text) {
    const src = String(text == null ? '' : text);
    if (!src) return [];
    const tokens = [];
    const pattern = /`([^`\n]+)`|\*\*([^*\n]+)\*\*|\$([^$\n]{1,40})\$|\[(\d{1,2})\]/g;
    let last = 0;
    let m;
    while ((m = pattern.exec(src)) !== null) {
      if (m.index > last) tokens.push({ type: 'text', value: src.slice(last, m.index) });
      if (m[1] !== undefined) tokens.push({ type: 'code', value: m[1] });
      else if (m[2] !== undefined) tokens.push({ type: 'bold', children: tokenizeInline(m[2]) });
      else if (m[3] !== undefined) tokens.push({ type: 'math', value: m[3] });
      else if (m[4] !== undefined) tokens.push({ type: 'cite', index: Number(m[4]), raw: m[0] });
      last = pattern.lastIndex;
    }
    if (last < src.length) tokens.push({ type: 'text', value: src.slice(last) });
    return tokens;
  }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { normalizeChatMarkdown, tokenizeInline };
  }

  if (typeof document === 'undefined') return;

  /* ---------------- hằng số & hàm dự phòng tương thích app.js ---------------- */

  const CHAT_API = '/api/chat';
  const CHAT_STREAM_API = '/api/chat/stream';
  const THREADS_API = '/api/chat/threads';
  const MATERIALS_API = '/api/materials';
  const CLASSES_API = '/api/classes';
  const SCHEDULE_API = '/api/schedule/events';
  const MAX_HISTORY = 10;
  const SUGGEST_PREF_KEY = 'chat_suggest_hidden_v1';
  const SHOW_MODEL_PREF_KEY = 'chat_show_model_v1';

  const SLASH_LIST = [
    { cmd: '/tomtat', desc: 'Tóm tắt cấu trúc, ý chính & khái niệm cốt lõi từ tài liệu PDF đính kèm', template: '/tomtat Tóm tắt các ý chính và khái niệm quan trọng trong tài liệu PDF' },
    { cmd: '/datlich', desc: 'Đặt lịch giảng dạy / kiểm tra / hạn nộp (xem thẻ xác nhận trước khi lưu)', template: '/datlich Sáng thứ 5 tuần này 7h30 dạy Bài 20 lớp 10A1' },
    { cmd: '/tracnghiem', desc: 'Sinh câu hỏi trắc nghiệm / điền khuyết từ PDF đính kèm hoặc SGK', template: '/tracnghiem Tạo 4 câu trắc nghiệm kèm đáp án và giải thích' },
    { cmd: '/sinhbaitap', desc: 'Sinh bài tập Python (kiểm định AST + Sandbox) để giao lớp', template: '/sinhbaitap Tạo 2 bài mức Đạt chuẩn và Nâng cao' },
    { cmd: '/phantichlop', desc: 'Phân tích điểm & lỗi sai phổ biến của đợt bài tập đang xem', template: '/phantichlop Phân tích lỗi sai phổ biến và cách chữa bài' },
    { cmd: '/giaithich', desc: 'Giải thích giáo án, thang Bloom & phản hồi 3 học sinh mô phỏng', template: '/giaithich Nhận xét thang Bloom, 3 học sinh mô phỏng và điểm cần lưu ý của giáo án này' },
    { cmd: '/suagiaoan', desc: 'Chỉnh sửa số phút, hoạt động hoặc phiếu trong giáo án đang mở', template: '/suagiaoan Tăng Luyện tập lên 25 phút' },
    { cmd: '/hoidap', desc: 'Hỏi đáp kiến thức từ PDF đính kèm / SGK / SBT', template: '/hoidap ' },
  ];

  const INTENT_LABELS = {
    general: ['Trò chuyện', 'muted'],
    qa: ['Hỏi đáp học liệu', 'muted'],
    summarize_pdf: ['Tóm tắt PDF', 'info'],
    schedule_event: ['Đặt lịch giảng dạy', 'ok'],
    plan_qa: ['Giải thích giáo án', 'info'],
    edit: ['Sửa giáo án', 'info'],
    generate_coding: ['Sinh bài tập lập trình', 'ok'],
    generate_quiz: ['Trắc nghiệm / Điền khuyết', 'info'],
    classroom_analytics: ['Phân tích lớp học', 'info'],
  };

  const EVENT_TYPE_OPTIONS = [
    { value: 'teaching', label: 'Giảng dạy' },
    { value: 'exam', label: 'Kiểm tra / Thi' },
    { value: 'deadline', label: 'Hạn nộp bài' },
    { value: 'meeting', label: 'Họp / Sinh hoạt' },
    { value: 'other', label: 'Sự kiện khác' },
  ];

  const getSourceShort = typeof sourceShort === 'function'
    ? sourceShort
    : function (docName) {
        const d = String(docName || '');
        if (/SBT|bài tập/i.test(d)) return 'SBT';
        if (/Chương trình|Thông tư|CT ?2018/i.test(d)) return 'CT 2018';
        return 'SGK';
      };

  const safeTextOrDash = typeof textOrDash === 'function'
    ? textOrDash
    : function (s) { return s == null || String(s).trim() === '' ? '—' : String(s); };

  const safeObjs = typeof objs === 'function'
    ? objs
    : function (x) { return Array.isArray(x) ? x.filter((o) => o && typeof o === 'object') : []; };

  const safeAsArray = typeof asArray === 'function'
    ? asArray
    : function (x) { return Array.isArray(x) ? x : []; };

  const safeParseFenced = typeof parseFencedBlocks === 'function'
    ? parseFencedBlocks
    : function (raw) {
        const s = String(raw == null ? '' : raw).trim();
        return s ? [{ type: 'text', content: s }] : [];
      };

  function nowTimeLabel(iso) {
    try {
      const d = iso ? new Date(iso) : new Date();
      return d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
    } catch (_) {
      return '';
    }
  }

  async function chatFetch(url, options) {
    const opts = Object.assign({}, options || {});
    const isForm = typeof FormData !== 'undefined' && opts.body instanceof FormData;
    const headers = Object.assign({ Accept: 'application/json' }, opts.headers || {});
    if (!isForm && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json';
    }
    opts.headers = headers;
    const resp = await fetch(url, opts);
    const raw = await resp.text();
    const data = parseJSONSafe(raw);
    if (!resp.ok) {
      const detail = data && data.detail
        ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail))
        : (raw || ('HTTP ' + resp.status));
      throw new Error(detail);
    }
    return data;
  }

  const chat = {
    open: false,
    wide: false,
    threads: [],
    activeThreadId: null,
    history: [],
    busy: false,
    lastCtxKey: '',
    hasUserTurns: false,
    welcomeEl: null,
    slashMatches: [],
    slashActiveIdx: 0,
    materialIds: [],
    sourceMode: 'hybrid',
    availableMaterials: [],
    teacherClasses: [],
    threadSearch: '',
    abortCtrl: null,
    attachOpen: false,
    suggestHidden: false,
    showModel: false,
  };

  function loadShowModelPref() {
    try {
      return localStorage.getItem(SHOW_MODEL_PREF_KEY) === '1';
    } catch (_) {
      return false;
    }
  }

  function applyModelVisibility(visible) {
    chat.showModel = !!visible;
    try {
      localStorage.setItem(SHOW_MODEL_PREF_KEY, chat.showModel ? '1' : '0');
    } catch (_) { /* bỏ qua */ }
    const chip = $('chat-mode');
    if (chip) chip.hidden = !chat.showModel;
    const btn = $('chat-model-toggle');
    if (btn) {
      btn.classList.toggle('is-active', chat.showModel);
      btn.setAttribute('aria-pressed', chat.showModel ? 'true' : 'false');
      btn.setAttribute('data-tip', chat.showModel ? 'Ẩn tên mô hình AI' : 'Hiện tên mô hình AI');
    }
  }

  function loadSuggestPref() {
    try {
      return localStorage.getItem(SUGGEST_PREF_KEY) === '1';
    } catch (_) {
      return false;
    }
  }

  function applySuggestVisibility(hidden) {
    chat.suggestHidden = !!hidden;
    try {
      localStorage.setItem(SUGGEST_PREF_KEY, chat.suggestHidden ? '1' : '0');
    } catch (_) { /* bỏ qua */ }
    const wrap = $('chat-suggest-wrap');
    if (wrap) wrap.hidden = chat.suggestHidden;
    const toggleBtn = $('chat-suggest-toggle');
    if (toggleBtn) {
      toggleBtn.classList.toggle('is-active', !chat.suggestHidden);
      toggleBtn.setAttribute('aria-pressed', chat.suggestHidden ? 'false' : 'true');
      toggleBtn.title = chat.suggestHidden ? 'Hiện gợi ý nhanh' : 'Ẩn gợi ý nhanh';
    }
  }

  /* ---------------- Tiện ích SVG ---------------- */

  function makeSvgIcon(pathDList, clsName) {
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', clsName || 'chat-double-tick');
    svg.setAttribute('aria-hidden', 'true');
    pathDList.forEach((d) => {
      const p = document.createElementNS(NS, 'path');
      p.setAttribute('d', d);
      svg.appendChild(p);
    });
    return svg;
  }

  function makeDocSvg(clsName) {
    return makeSvgIcon([
      'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z',
      'M14 2v6h6',
      'M16 13H8',
      'M16 17H8',
    ], clsName || 'citation-detail__ico');
  }

  /* ---------------- Ngữ cảnh liên phân hệ ---------------- */

  function activeClassroomAssignment() {
    if (typeof window.getActiveClassroomAssignment === 'function') {
      return window.getActiveClassroomAssignment();
    }
    return null;
  }

  function context() {
    const run = state.run;
    const sel = $('lesson-select');
    const selected = (sel && Number(sel.value)) || DEFAULT_LESSON;
    const assignment = activeClassroomAssignment();
    const runBai = run && run.lessonBai != null ? Number(run.lessonBai) : null;
    const bai = (assignment && assignment.target_bai) || (runBai != null ? runBai : selected);
    const threadId = run && run.threadId ? run.threadId : null;
    const hasPlan = !!(run && run.final && threadId);
    const canEditPlan = !!(hasPlan && run.mode === 'live');
    const scopeAll = !!($('chat-scope-all') && $('chat-scope-all').checked);
    const effectiveMats = chat.materialIds.slice();
    return {
      run,
      bai,
      threadId,
      hasPlan,
      canEditPlan,
      assignment,
      assignmentId: assignment ? assignment.id : null,
      scopeAll,
      minutes: (run && run.targetMinutes) || 45,
      materialIds: effectiveMats,
      sourceMode: chat.sourceMode,
      hasPdf: effectiveMats.length > 0 && chat.sourceMode !== 'sgk_only',
    };
  }

  function suggestions(ctx) {
    const items = [];
    if (ctx.hasPdf) {
      items.push({ kind: 'qa', text: '/tomtat Tóm tắt cấu trúc và các ý chính trong tài liệu PDF đang đính kèm' });
      items.push({ kind: 'qa', text: '/tracnghiem Tạo 4 câu trắc nghiệm kèm đáp án từ tài liệu PDF này' });
    }
    if (ctx.assignment) {
      items.push({ kind: 'edit', text: '/phantichlop Phân tích lỗi sai phổ biến và cách chữa bài lớp ' + (ctx.assignment.class_name || ctx.assignment.code) });
    }
    if (!ctx.hasPdf && ctx.bai >= 16 && ctx.bai <= 29) {
      items.push({ kind: 'qa', text: '/sinhbaitap Tạo 2 bài tập lập trình (Đạt chuẩn & Nâng cao) cho Bài ' + ctx.bai });
      items.push({ kind: 'qa', text: '/tracnghiem Tạo 4 câu trắc nghiệm nhanh Bài ' + ctx.bai });
    }
    if (ctx.hasPlan) {
      items.push({ kind: 'qa', text: '/giaithich Nhận xét thang Bloom và góp ý từ 3 học sinh mô phỏng cho giáo án đang mở' });
    }
    if (ctx.canEditPlan) {
      items.push({ kind: 'edit', text: ctx.minutes >= 90 ? '/suagiaoan Tăng Luyện tập lên 40 phút' : '/suagiaoan Tăng Luyện tập lên 25 phút' });
    }
    items.push({ kind: 'edit', text: '/datlich Sáng thứ 5 tuần này 7h30 dạy Bài ' + (ctx.bai || 20) });
    if (!ctx.hasPdf && ctx.bai >= 16 && ctx.bai <= 29) {
      items.push({ kind: 'qa', text: 'Học sinh hay mắc lỗi gì ở Bài ' + ctx.bai + '?' });
    }
    return items.slice(0, 5);
  }

  /* ---------------- Tài liệu PDF đính kèm & Danh sách lớp ---------------- */

  function matIdOf(m) {
    return (m && (m.material_id || m.id)) || '';
  }

  function findMaterialMeta(materialId) {
    return chat.availableMaterials.find((m) => matIdOf(m) === materialId) || null;
  }

  async function loadAvailableMaterials() {
    try {
      const data = await chatFetch(MATERIALS_API);
      chat.availableMaterials = safeObjs(data && data.items).filter((m) => m.source_type !== 'builtin');
      renderAttachedBar();
      renderAttachPopover();
      renderContext(true);
    } catch (_) { /* giữ nguyên nếu chưa đăng nhập hoặc offline */ }
  }

  async function loadTeacherClasses() {
    try {
      const data = await chatFetch(CLASSES_API);
      chat.teacherClasses = safeObjs(data && (data.items || data.classes || data));
    } catch (_) { /* bỏ qua */ }
  }

  async function syncThreadSettings() {
    if (!chat.activeThreadId) return;
    try {
      await chatFetch(THREADS_API + '/' + encodeURIComponent(chat.activeThreadId), {
        method: 'PATCH',
        body: JSON.stringify({
          material_ids: chat.materialIds,
          source_mode: chat.sourceMode,
        }),
      });
      refreshThreadsList(false);
    } catch (_) { /* bỏ qua */ }
  }

  function toggleMaterialAttachment(materialId) {
    const idx = chat.materialIds.indexOf(materialId);
    if (idx >= 0) {
      chat.materialIds.splice(idx, 1);
    } else {
      chat.materialIds.push(materialId);
      if (chat.sourceMode === 'sgk_only') {
        chat.sourceMode = 'hybrid';
        const sel = $('chat-source-mode');
        if (sel) sel.value = 'hybrid';
      }
    }
    renderAttachedBar();
    renderAttachPopover();
    renderContext(true);
    syncThreadSettings();
  }

  function renderAttachedBar() {
    const bar = $('chat-attached-bar');
    const attachBtn = $('chat-attach-btn');
    const countBadge = $('chat-attach-count');
    const count = chat.materialIds.length;

    if (attachBtn) attachBtn.classList.toggle('has-files', count > 0);
    if (countBadge) {
      countBadge.textContent = String(count);
      countBadge.hidden = count === 0;
    }
    if (!bar) return;

    clear(bar);
    if (!count) {
      bar.hidden = true;
      return;
    }
    bar.hidden = false;
    chat.materialIds.forEach((mid) => {
      const meta = findMaterialMeta(mid);
      const label = meta ? (meta.title || meta.filename || mid) : mid;
      const pages = meta && meta.page_count ? (' · ' + meta.page_count + ' tr.') : '';
      const chip = h('span', { class: 'chat-attached-chip', title: label + pages },
        makeDocSvg('chat-attached-chip__ico'),
        h('span', { class: 'chat-attached-chip__name' }, label + pages),
        h('button', {
          type: 'button',
          class: 'chat-attached-chip__rm',
          'aria-label': 'Gỡ tài liệu ' + label,
          title: 'Gỡ tài liệu khỏi cuộc hội thoại',
          onclick: () => toggleMaterialAttachment(mid),
        }, '×')
      );
      bar.appendChild(chip);
    });
  }

  function setAttachStatus(msg, isErr) {
    const st = $('chat-attach-status');
    if (!st) return;
    if (!msg) {
      st.textContent = '';
      st.hidden = true;
      st.classList.remove('is-err');
      return;
    }
    st.textContent = msg;
    st.hidden = false;
    st.classList.toggle('is-err', !!isErr);
  }

  function renderAttachPopover() {
    const list = $('chat-pdf-picker-list');
    if (!list) return;
    clear(list);

    if (!chat.availableMaterials.length) {
      list.appendChild(h('div', { class: 'chat-pdf-pick-empty' },
        'Chưa có tài liệu PDF nào. Bấm "Tải PDF mới" ở góc trên để thêm tài liệu vào trợ lý.'
      ));
      return;
    }

    chat.availableMaterials.forEach((m) => {
      const mid = matIdOf(m);
      if (!mid) return;
      const checked = chat.materialIds.indexOf(mid) >= 0;
      const cb = h('input', {
        type: 'checkbox',
        checked: checked,
        onchange: () => toggleMaterialAttachment(mid),
      });
      const row = h('label', { class: 'chat-pdf-pick-row' + (checked ? ' is-checked' : '') },
        cb,
        h('span', { class: 'chat-attached-chip__name', title: m.title || m.filename }, m.title || m.filename || mid),
        h('span', { class: 'chat-pdf-pick-row__meta' }, (m.page_count || 0) + ' trang')
      );
      list.appendChild(row);
    });
  }

  function toggleAttachPopover(forceOpen) {
    const pop = $('chat-attach-popover');
    if (!pop) return;
    const next = typeof forceOpen === 'boolean' ? forceOpen : pop.hidden;
    pop.hidden = !next;
    chat.attachOpen = next;
    if (next) {
      hideSlashMenu();
      setAttachStatus('', false);
      loadAvailableMaterials();
    }
  }

  async function handleChatPdfUpload(file) {
    if (!file) return;
    setAttachStatus('Đang tải lên và trích xuất nội dung "' + file.name + '"…', false);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('title', file.name.replace(/\.pdf$/i, ''));
      fd.append('category', 'Tài liệu hội thoại');
      fd.append('lesson_mode', 'general');
      const created = await chatFetch(MATERIALS_API + '/upload', { method: 'POST', body: fd });
      await loadAvailableMaterials();
      const newMid = matIdOf(created);
      if (newMid && chat.materialIds.indexOf(newMid) === -1) {
        chat.materialIds.push(newMid);
        if (chat.sourceMode === 'sgk_only') {
          chat.sourceMode = 'hybrid';
          const sel = $('chat-source-mode');
          if (sel) sel.value = 'hybrid';
        }
      }
      renderAttachedBar();
      renderAttachPopover();
      renderContext(true);
      syncThreadSettings();
      setAttachStatus('Đã tải lên và đính kèm "' + (created.title || file.name) + '" (' + (created.page_count || 0) + ' trang).', false);
    } catch (err) {
      setAttachStatus('Không tải được PDF: ' + (err && err.message ? err.message : 'Lỗi không xác định'), true);
    }
  }

  /* ---------------- Chuyển tới màn hình Trợ lý AI toàn khung ---------------- */

  function onTeacherChatShown() {
    chat.open = true;
    renderContext(true);
    refreshThreadsList(false);
    loadAvailableMaterials();
    loadTeacherClasses();
    const input = $('chat-input');
    if (input) setTimeout(() => input.focus(), 100);
  }
  window.onTeacherChatShown = onTeacherChatShown;

  function formatShortThreadTime(iso) {
    if (!iso) return '';
    try {
      const d = new Date(iso);
      const now = new Date();
      if (d.toDateString() === now.toDateString()) return nowTimeLabel(iso);
      const y = new Date(now.getTime() - 86400000);
      if (d.toDateString() === y.toDateString()) return 'Hôm qua';
      const dd = d.getDate() < 10 ? '0' + d.getDate() : d.getDate();
      const mm = (d.getMonth() + 1) < 10 ? '0' + (d.getMonth() + 1) : (d.getMonth() + 1);
      return dd + '/' + mm;
    } catch (_) {
      return '';
    }
  }

  window.openTeacherChat = function (opts) {
    if (typeof window.switchMainView === 'function') {
      window.switchMainView('chat');
    } else {
      onTeacherChatShown();
    }
    const o = opts || {};
    if (Array.isArray(o.materialIds) && o.materialIds.length) {
      chat.materialIds = o.materialIds.slice();
      renderAttachedBar();
      renderContext(true);
    }
    if (o.presetMessage) {
      const input = $('chat-input');
      if (input) {
        input.value = o.presetMessage;
        autoResizeInput();
      }
      if (o.autoSend) {
        send(o.presetMessage);
        if (input) {
          input.value = '';
          autoResizeInput();
        }
      }
    }
  };

  /* ---------------- Dựng DOM Markdown & Trích dẫn an toàn XSS ---------------- */

  function renderTokensDOM(tokens, citeCtrl) {
    return tokens.map((tok) => {
      if (tok.type === 'code') return h('code', { class: 'inline-code' }, tok.value);
      if (tok.type === 'math') return h('span', { class: 'chat-math' }, tok.value);
      if (tok.type === 'bold') return h('strong', null, renderTokensDOM(tok.children, citeCtrl));
      if (tok.type === 'cite') {
        const idx = tok.index - 1;
        if (citeCtrl && idx >= 0 && idx < citeCtrl.count) {
          return h('button', {
            type: 'button',
            class: 'cite-ref',
            title: 'Xem trích dẫn nguồn [' + tok.index + ']',
            onclick: () => citeCtrl.toggle(idx, true),
          }, '[' + tok.index + ']');
        }
        return h('span', { class: 'cite-ref cite-ref--plain' }, tok.raw);
      }
      return tok.value;
    });
  }

  function renderInline(text, citeCtrl) {
    return renderTokensDOM(tokenizeInline(text), citeCtrl);
  }

  function renderProseBlock(text, citeCtrl) {
    const lines = String(text || '').split('\n');
    const nodes = [];
    let paraBuf = [];
    let listType = null;
    let listItems = [];

    function flushPara() {
      if (!paraBuf.length) return;
      const joined = paraBuf.join(' ').trim();
      if (joined) nodes.push(h('p', { class: 'chat-md__p' }, renderInline(joined, citeCtrl)));
      paraBuf = [];
    }
    function flushList() {
      if (!listItems.length) return;
      nodes.push(h(listType === 'ol' ? 'ol' : 'ul', { class: 'chat-md__list' + (listType === 'ol' ? ' chat-md__list--ol' : '') }, listItems));
      listItems = [];
      listType = null;
    }

    for (let i = 0; i < lines.length; i++) {
      const trimmed = lines[i].trim();
      if (!trimmed) { flushPara(); flushList(); continue; }
      const hm = /^(#{1,4})\s+(.+)$/.exec(trimmed);
      if (hm) { flushPara(); flushList(); nodes.push(h('h4', { class: 'chat-md__h' }, renderInline(hm[2], citeCtrl))); continue; }
      const qm = /^>\s*(.+)$/.exec(trimmed);
      if (qm) { flushPara(); flushList(); nodes.push(h('blockquote', { class: 'chat-md__quote' }, renderInline(qm[1], citeCtrl))); continue; }
      const om = /^(\d+)[.)]\s+(.+)$/.exec(trimmed);
      if (om) { flushPara(); if (listType && listType !== 'ol') flushList(); listType = 'ol'; listItems.push(h('li', { value: om[1] }, renderInline(om[2], citeCtrl))); continue; }
      const um = /^[-*•]\s+(.+)$/.exec(trimmed);
      if (um) { flushPara(); if (listType && listType !== 'ul') flushList(); listType = 'ul'; listItems.push(h('li', null, renderInline(um[1], citeCtrl))); continue; }
      if (listType) flushList();
      paraBuf.push(trimmed);
    }
    flushPara();
    flushList();
    return nodes;
  }

  function renderChatMarkdown(rawText, citeCtrl) {
    const blocks = safeParseFenced(normalizeChatMarkdown(rawText));
    if (!blocks.length) return h('div', { class: 'chat-md' }, h('p', { class: 'chat-md__p muted' }, '(không có nội dung)'));
    const children = [];
    blocks.forEach((b) => {
      if (b.type === 'code') {
        children.push(typeof codeBlock === 'function' ? codeBlock(b.content) : h('pre', { class: 'code' }, h('code', null, b.content)));
      } else {
        renderProseBlock(b.content, citeCtrl).forEach((n) => children.push(n));
      }
    });
    return h('div', { class: 'chat-md' }, children);
  }

  /* ---------------- Thẻ tương tác: Bài tập, Trắc nghiệm, Thống kê, Đặt lịch, Trích dẫn Mẫu B ---------------- */

  function createGeneratedCodingCards(items, targetBai) {
    const list = safeObjs(items);
    if (!list.length) return null;

    const pack = h('div', { class: 'chat-gen-pack' });
    const rawWorksheets = list.map((it) => it.worksheet).filter(Boolean);

    list.forEach((it, idx) => {
      const ws = it.worksheet || {};
      const astOk = !!it.ast_pass;
      const sbOk = !!it.sandbox_pass;
      const card = h('div', { class: 'chat-gen-card' },
        h('div', { class: 'chat-gen-card__head' },
          h('strong', null, 'Bài #' + (idx + 1) + ' · Phiếu ' + safeTextOrDash(ws.tier)),
          h('div', { style: 'display:flex;gap:5px;flex-wrap:wrap' },
            ws.bloom_level ? badge(ws.bloom_level, 'muted') : null,
            badge(astOk ? 'AST PASS' : 'AST lỗi', astOk ? 'ok' : 'bad'),
            badge('Sandbox ' + (it.n_passed || 0) + '/' + (it.total || 0), sbOk ? 'ok' : 'warn')
          )
        ),
        h('div', { class: 'chat-gen-card__prompt' }, renderInline(ws.prompt_text || '', null)),
        h('details', { class: 'st-scope-details' },
          h('summary', null, 'Xem code khung, lời giải & ' + safeAsArray(ws.test_cases).length + ' test case'),
          h('div', { style: 'display:flex;flex-direction:column;gap:8px;margin-top:8px' },
            ws.starter_code ? h('div', null, h('div', { class: 'sub-title' }, 'Starter code'), codeBlock(ws.starter_code)) : null,
            ws.solution_code ? h('div', null, h('div', { class: 'sub-title' }, 'Lời giải mẫu'), codeBlock(ws.solution_code)) : null
          )
        ),
        h('div', { class: 'chat-gen-actions' },
          h('button', {
            type: 'button',
            class: 'btn btn--ghost btn--sm',
            onclick: () => openAssignFromChat([ws], targetBai, 'Bài tập ' + safeTextOrDash(ws.tier) + ' – Bài ' + targetBai),
          }, 'Giao riêng bài này cho lớp')
        )
      );
      pack.appendChild(card);
    });

    if (rawWorksheets.length > 0) {
      pack.appendChild(h('div', { class: 'chat-gen-actions' },
        h('button', {
          type: 'button',
          class: 'btn btn--primary btn--sm',
          onclick: () => openAssignFromChat(rawWorksheets, targetBai, 'Bộ ' + rawWorksheets.length + ' bài tập Bài ' + targetBai),
        }, 'Giao trọn bộ ' + rawWorksheets.length + ' bài cho lớp')
      ));
    }
    return pack;
  }

  function openAssignFromChat(worksheets, targetBai, suggestedTitle) {
    if (typeof window.openAssignModalWithWorksheets === 'function') {
      window.openAssignModalWithWorksheets(worksheets, targetBai, suggestedTitle);
    }
  }

  function formatQuizPlainText(quiz, includeAnswers) {
    const lines = [quiz.title || 'Bộ câu hỏi kiểm tra'];
    lines.push('');
    safeObjs(quiz.questions).forEach((q, idx) => {
      lines.push('Câu ' + (idx + 1) + ': ' + q.question);
      safeAsArray(q.options).forEach((opt) => lines.push('  ' + opt));
      if (includeAnswers) {
        lines.push('  => Đáp án: ' + safeTextOrDash(q.answer) + (q.explanation ? ' (' + q.explanation + ')' : ''));
      }
      lines.push('');
    });
    return lines.join('\n').trim();
  }

  function createQuizCard(quiz) {
    if (!quiz || !safeObjs(quiz.questions).length) return null;
    const qs = safeObjs(quiz.questions);
    const box = h('div', { class: 'chat-quiz-box' });

    const copyNoAns = h('button', {
      type: 'button',
      class: 'btn btn--ghost btn--sm',
      onclick: async () => {
        await copyToClipboard(formatQuizPlainText(quiz, false));
        copyNoAns.textContent = 'Đã chép đề';
        setTimeout(() => { copyNoAns.textContent = 'Sao chép đề (ẩn đáp án)'; }, 1500);
      },
    }, 'Sao chép đề (ẩn đáp án)');

    const copyWithAns = h('button', {
      type: 'button',
      class: 'btn btn--primary btn--sm',
      onclick: async () => {
        await copyToClipboard(formatQuizPlainText(quiz, true));
        copyWithAns.textContent = 'Đã chép kèm đáp án';
        setTimeout(() => { copyWithAns.textContent = 'Sao chép kèm đáp án'; }, 1500);
      },
    }, 'Sao chép kèm đáp án');

    box.appendChild(h('div', { class: 'chat-quiz-head' },
      h('strong', null, quiz.title || 'Bộ câu hỏi kiểm tra'),
      h('div', { style: 'display:flex;gap:6px;flex-wrap:wrap' }, copyNoAns, copyWithAns)
    ));

    qs.forEach((q, idx) => {
      const opts = safeAsArray(q.options);
      const item = h('div', { class: 'chat-quiz-item' },
        h('div', null,
          h('strong', null, 'Câu ' + (idx + 1) + ': '),
          renderInline(q.question || '', null)
        ),
        opts.length ? h('div', { class: 'chat-quiz-opts' }, opts.map((o) => h('div', null, renderInline(o, null)))) : null,
        h('div', { class: 'chat-quiz-ans' },
          h('strong', null, 'Đáp án: '),
          safeTextOrDash(q.answer),
          q.explanation ? (' — ' + q.explanation) : ''
        )
      );
      box.appendChild(item);
    });
    return box;
  }

  function createAnalyticsCard(analytics) {
    if (!analytics || !analytics.stats) return null;
    const st = analytics.stats;
    return h('div', { class: 'stats', style: 'margin:4px 0' },
      statTile('Đợt bài', analytics.assignment_code || '—'),
      statTile('SV đã nộp', (st.n_submitted_students || 0) + '/' + (st.n_active_students || 0), 'ok'),
      statTile('Lượt nộp', String(st.n_submissions || 0)),
      statTile('Thắc mắc mở', String(st.n_open_questions || 0), st.n_open_questions > 0 ? 'bad' : 'ok')
    );
  }

  function createScheduleDraftCard(draft) {
    if (!draft || typeof draft !== 'object') return null;

    const titleIn = h('input', { type: 'text', value: draft.title || '', maxlength: '160', placeholder: 'Tiêu đề sự kiện' });
    const dateIn = h('input', { type: 'date', value: draft.event_date || '' });
    const startIn = h('input', { type: 'time', value: draft.start_time || '' });
    const endIn = h('input', { type: 'time', value: draft.end_time || '' });
    const typeSel = h('select', null,
      EVENT_TYPE_OPTIONS.map((opt) => h('option', { value: opt.value, selected: opt.value === (draft.event_type || 'teaching') }, opt.label))
    );

    const classSel = h('select', null,
      [h('option', { value: '' }, '— Không gắn lớp —')].concat(
        chat.teacherClasses.map((c) => h('option', {
          value: String(c.id),
          selected: draft.class_id != null && Number(draft.class_id) === Number(c.id),
        }, c.name || ('Lớp #' + c.id)))
      )
    );
    const classNameIn = h('input', { type: 'text', value: draft.class_name || '', maxlength: '80', placeholder: 'VD: 10A1' });
    classSel.addEventListener('change', () => {
      const picked = chat.teacherClasses.find((c) => String(c.id) === classSel.value);
      if (picked) classNameIn.value = picked.name || '';
    });

    const baiIn = h('input', {
      type: 'number',
      min: '16',
      max: '29',
      value: draft.target_bai ? String(draft.target_bai) : '',
      placeholder: '16–29 (tuỳ chọn)',
    });
    const locIn = h('input', { type: 'text', value: draft.location || '', maxlength: '120', placeholder: 'Phòng máy / địa điểm' });
    const hlIn = h('input', { type: 'checkbox', checked: !!draft.is_highlighted });

    const statusBadge = badge('Chờ xác nhận', 'warn');
    const msgEl = h('p', { class: 'chat-schedule-msg', hidden: true });
    const openCalBtn = h('button', {
      type: 'button',
      class: 'btn btn--ghost btn--sm',
      hidden: true,
      onclick: () => {
        if (typeof window.switchMainView === 'function') window.switchMainView('schedule');
        if (typeof window.refreshTeacherCalendar === 'function') window.refreshTeacherCalendar();
      },
    }, 'Mở Lịch giảng dạy');

    const confirmBtn = h('button', {
      type: 'button',
      class: 'btn btn--primary btn--sm',
      onclick: async () => {
        const title = titleIn.value.trim();
        const eventDate = dateIn.value.trim();
        if (!title || !eventDate) {
          msgEl.textContent = 'Cần nhập đầy đủ tiêu đề và ngày diễn ra.';
          msgEl.className = 'chat-schedule-msg is-err';
          msgEl.hidden = false;
          return;
        }
        confirmBtn.disabled = true;
        confirmBtn.textContent = 'Đang lưu…';
        msgEl.hidden = true;
        try {
          const cid = classSel.value ? Number(classSel.value) : null;
          const tb = baiIn.value ? Number(baiIn.value) : null;
          await chatFetch(SCHEDULE_API, {
            method: 'POST',
            body: JSON.stringify({
              title,
              event_date: eventDate,
              start_time: startIn.value || '',
              end_time: endIn.value || '',
              event_type: typeSel.value || 'teaching',
              class_id: cid,
              class_name: classNameIn.value.trim(),
              target_bai: tb && tb >= 16 && tb <= 29 ? tb : null,
              location: locIn.value.trim(),
              notes: draft.notes || '',
              is_highlighted: hlIn.checked,
              repeat_weeks: 1,
            }),
          });
          [titleIn, dateIn, startIn, endIn, typeSel, classSel, classNameIn, baiIn, locIn, hlIn].forEach((el) => {
            el.disabled = true;
          });
          statusBadge.className = 'chip chip--ok';
          statusBadge.textContent = 'Đã thêm vào lịch';
          confirmBtn.textContent = 'Đã xác nhận';
          msgEl.textContent = 'Đã lưu sự kiện vào Lịch giảng dạy của bạn.';
          msgEl.className = 'chat-schedule-msg is-ok';
          msgEl.hidden = false;
          openCalBtn.hidden = false;
          if (typeof window.refreshTeacherCalendar === 'function') {
            window.refreshTeacherCalendar();
          }
        } catch (err) {
          confirmBtn.disabled = false;
          confirmBtn.textContent = 'Xác nhận thêm vào lịch';
          msgEl.textContent = 'Không lưu được sự kiện: ' + (err && err.message ? err.message : 'Lỗi không xác định');
          msgEl.className = 'chat-schedule-msg is-err';
          msgEl.hidden = false;
        }
      },
    }, 'Xác nhận thêm vào lịch');

    return h('div', { class: 'chat-schedule-card' },
      h('div', { class: 'chat-schedule-card__head' },
        h('span', { class: 'chat-schedule-card__title' }, 'Xem trước sự kiện lịch giảng dạy'),
        statusBadge
      ),
      h('div', { class: 'chat-schedule-grid' },
        h('div', { class: 'chat-schedule-field chat-schedule-field--full' }, h('label', null, 'Tiêu đề sự kiện'), titleIn),
        h('div', { class: 'chat-schedule-field' }, h('label', null, 'Ngày'), dateIn),
        h('div', { class: 'chat-schedule-field' }, h('label', null, 'Loại sự kiện'), typeSel),
        h('div', { class: 'chat-schedule-field' }, h('label', null, 'Giờ bắt đầu'), startIn),
        h('div', { class: 'chat-schedule-field' }, h('label', null, 'Giờ kết thúc'), endIn),
        chat.teacherClasses.length
          ? h('div', { class: 'chat-schedule-field' }, h('label', null, 'Chọn lớp'), classSel)
          : h('div', { class: 'chat-schedule-field' }, h('label', null, 'Tên lớp'), classNameIn),
        h('div', { class: 'chat-schedule-field' }, h('label', null, 'Bài học (SGK 16–29)'), baiIn),
        h('div', { class: 'chat-schedule-field chat-schedule-field--full' }, h('label', null, 'Phòng học / Địa điểm'), locIn)
      ),
      h('div', { class: 'chat-schedule-card__foot' },
        h('label', { class: 'chat-schedule-check' }, hlIn, 'Đánh dấu nổi bật trên lịch'),
        h('div', { style: 'display:flex;gap:6px;flex-wrap:wrap;align-items:center' }, openCalBtn, confirmBtn)
      ),
      msgEl
    );
  }

  function isPdfCitation(c) {
    if (!c) return false;
    const baiNum = Number(c.bai_so);
    return baiNum === 0 || c.source_type === 'custom_pdf' || /\.pdf$/i.test(String(c.doc_name || ''));
  }

  function formatCitationChipLabel(c, idx) {
    const prefix = '[' + (idx + 1) + '] ';
    if (isPdfCitation(c)) {
      return prefix + 'PDF · tr.' + safeTextOrDash(c.page_number);
    }
    return prefix + getSourceShort(c.doc_name) + ' · Bài ' + safeTextOrDash(c.bai_so) + ' · tr.' + safeTextOrDash(c.page_number);
  }

  function createCitationShelf(cits) {
    const shelf = h('div', { class: 'chat-sources' });
    const row = h('div', { class: 'chat-sources__list' });
    const quoteBox = h('div', { class: 'chat-quote', hidden: true });
    const quoteHead = h('div', { class: 'chat-quote__head' });
    const quoteBody = h('blockquote', { class: 'chat-quote__body' });
    quoteBox.appendChild(quoteHead);
    quoteBox.appendChild(quoteBody);

    let openIdx = -1;
    const buttons = [];

    function closeBox() {
      buttons.forEach((b) => b.setAttribute('aria-expanded', 'false'));
      quoteBox.hidden = true;
      openIdx = -1;
    }

    function toggle(i, scrollIfOpened) {
      if (i < 0 || i >= cits.length) return;
      buttons.forEach((b) => b.setAttribute('aria-expanded', 'false'));
      if (openIdx === i && !scrollIfOpened) { quoteBox.hidden = true; openIdx = -1; return; }
      openIdx = i;
      const c = cits[i];
      buttons[i].setAttribute('aria-expanded', 'true');
      clear(quoteHead);

      const isPdf = isPdfCitation(c);
      const docLabel = isPdf
        ? safeTextOrDash(c.doc_name)
        : (getSourceShort(c.doc_name) + ' · Bài ' + safeTextOrDash(c.bai_so));
      const secText = String(c.section_title || '').trim();
      const redundantSec = secText && secText.toLowerCase() === ('trang ' + String(c.page_number || '')).toLowerCase();

      quoteHead.appendChild(h('span', { class: 'chat-quote__source' },
        makeDocSvg('citation-detail__ico'),
        h('strong', null, '[' + (i + 1) + '] ' + docLabel),
        secText && !redundantSec ? h('span', { class: 'chat-quote__sec' }, '· ' + secText) : null
      ));
      quoteHead.appendChild(h('span', { class: 'chat-quote__meta' },
        h('span', null, 'Trang ' + safeTextOrDash(c.page_number)),
        h('button', {
          type: 'button',
          class: 'citation-detail__close',
          'aria-label': 'Đóng trích dẫn',
          title: 'Đóng',
          onclick: closeBox,
        }, '×')
      ));
      quoteBody.textContent = safeTextOrDash(c.quoted_text);
      quoteBox.hidden = false;
      if (scrollIfOpened) quoteBox.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }

    cits.forEach((c, i) => {
      const btn = h('button', {
        type: 'button',
        class: 'citation-badge chat-cite',
        'aria-expanded': 'false',
        title: safeTextOrDash(c.doc_name) + (c.section_title ? ' — ' + c.section_title : ''),
        onclick: () => toggle(i, false),
      }, formatCitationChipLabel(c, i));
      buttons.push(btn);
      row.appendChild(btn);
    });

    shelf.appendChild(h('div', { class: 'chat-sources__label' }, 'Nguồn đối chiếu (' + cits.length + '):'));
    shelf.appendChild(row);
    shelf.appendChild(quoteBox);
    return { element: shelf, controller: { count: cits.length, toggle } };
  }

  function createChangesCard(changes, updatedPlan) {
    const items = safeAsArray(changes).map((s) => String(s || '').trim()).filter(Boolean);
    if (!items.length && !updatedPlan) return null;
    const card = h('div', { class: 'chat-changes' });
    if (items.length) {
      card.appendChild(h('div', { class: 'chat-changes__title' }, 'Thay đổi đã áp dụng vào giáo án:'));
      card.appendChild(h('ul', { class: 'chat-changes__list' }, items.map((c) => h('li', null, renderInline(c, null)))));
    }
    if (updatedPlan) {
      card.appendChild(h('button', {
        type: 'button',
        class: 'chat-jump-btn',
        onclick: () => {
          if (typeof window.switchMainView === 'function') window.switchMainView('planner');
          const planSec = $('plan-section');
          if (planSec && !planSec.hidden) {
            planSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
            planSec.classList.remove('is-highlighted');
            void planSec.offsetWidth;
            planSec.classList.add('is-highlighted');
          }
        },
      }, 'Xem giáo án vừa cập nhật'));
    }
    return card;
  }

  /* ---------------- Luồng tin nhắn & Lượt chào mở đầu ---------------- */

  function scrollToEnd() {
    const log = $('chat-log');
    if (log) log.scrollTop = log.scrollHeight;
  }

  function ensureWelcomeTurn() {
    const log = $('chat-log');
    if (!log) return;
    const ctx = context();
    const lesson = findLesson(ctx.bai);
    const lessonText = ctx.bai >= 16 && ctx.bai <= 29
      ? ('Bài ' + ctx.bai + (lesson && lesson.title ? ' – ' + lesson.title : ''))
      : 'Tài liệu PDF tổng quát';

    const content = h('div', { class: 'chat-welcome' },
      h('p', { class: 'chat-md__p' },
        'Xin chào thầy/cô! Trợ lý đang kết nối với ', h('strong', null, lessonText),
        ctx.materialIds.length ? (' cùng ' + ctx.materialIds.length + ' tài liệu PDF đính kèm') : '',
        ctx.assignment ? (' và đợt bài tập ' + ctx.assignment.code) : '',
        '. Bấm kẹp giấy để đính kèm PDF hoặc gõ ', h('code', { class: 'inline-code' }, '/'), ' để chọn lệnh nhanh:'
      ),
      h('div', { class: 'chat-capabilities' },
        h('div', { class: 'chat-cap' },
          h('div', null, h('strong', null, 'Hỏi đáp & Tóm tắt PDF / SGK'), h('p', null, 'Đính kèm tài liệu PDF ngay trong khung chat, trích dẫn số trang và dùng /tomtat để nắm nhanh ý chính.'))),
        h('div', { class: 'chat-cap' },
          h('div', null, h('strong', null, 'Trắc nghiệm, Bài tập & Giáo án'), h('p', null, 'Dùng /tracnghiem trên PDF/SGK, /sinhbaitap (AST + Sandbox) và /giaithich thang Bloom + 3 học sinh mô phỏng.'))),
        h('div', { class: 'chat-cap' },
          h('div', null, h('strong', null, 'Phân tích lớp & Đặt lịch nhanh'), h('p', null, 'Gom lỗi bài nộp sinh viên (/phantichlop) hoặc gõ /datlich để tạo thẻ xác nhận thêm vào Lịch giảng dạy.')))
      )
    );

    if (chat.welcomeEl && chat.welcomeEl.parentNode === log) {
      const bubble = chat.welcomeEl.querySelector('.chat-bubble');
      if (bubble) { clear(bubble); bubble.appendChild(content); }
      return;
    }
    if (!log.querySelector('.chat-day-divider')) {
      log.appendChild(h('div', { class: 'chat-day-divider' }, 'Hôm nay'));
    }
    const turn = h('article', { class: 'chat-turn chat-turn--bot chat-turn--welcome' },
      h('div', { class: 'chat-avatar chat-avatar--bot', 'aria-hidden': 'true' }, 'AI'),
      h('div', { class: 'chat-turn__main' },
        h('div', { class: 'chat-bubble chat-bubble--bot' }, content),
        h('div', { class: 'chat-turn__meta-below' }, 'Trợ lý AI Tin học 10 · Hỗ trợ PDF, SGK, Giáo án & Lịch dạy')
      )
    );
    chat.welcomeEl = turn;
    const divider = log.querySelector('.chat-day-divider');
    if (divider && divider.nextSibling) log.insertBefore(turn, divider.nextSibling);
    else log.appendChild(turn);
  }

  function addUserTurn(message, createdIso) {
    chat.hasUserTurns = true;
    const tickIcon = makeSvgIcon(['M18 6L7 17l-5-5', 'M22 10l-7.5 7.5L13 16'], 'chat-double-tick');
    const turn = h('article', { class: 'chat-turn chat-turn--user' },
      h('div', { class: 'chat-turn__main' },
        h('div', { class: 'chat-bubble chat-bubble--user' }, h('div', { class: 'chat-user-text' }, message)),
        h('div', { class: 'chat-turn__meta-below chat-turn__meta-below--user' },
          h('span', { class: 'chat-turn__time' }, nowTimeLabel(createdIso)),
          tickIcon
        )
      )
    );
    $('chat-log').appendChild(turn);
    scrollToEnd();
    return turn;
  }

  function addTypingTurn(statusText) {
    const turn = h('article', { class: 'chat-turn chat-turn--bot chat-turn--pending' },
      h('div', { class: 'chat-avatar chat-avatar--bot', 'aria-hidden': 'true' }, 'AI'),
      h('div', { class: 'chat-turn__main' },
        h('div', { class: 'chat-bubble chat-bubble--bot chat-bubble--pending' },
          h('div', { class: 'typing-indicator' },
            h('span', { class: 'typing-dots', 'aria-hidden': 'true' }, h('span', null), h('span', null), h('span', null)),
            h('span', { class: 'typing-label' }, statusText)
          )
        )
      )
    );
    $('chat-log').appendChild(turn);
    scrollToEnd();
    return turn;
  }

  function createStreamingTurn(intent) {
    const meta = INTENT_LABELS[intent] || ['Trợ lý', 'muted'];
    const mdSlot = h('div', { class: 'chat-stream-body' });
    const statusRow = h('div', { class: 'chat-stream-status' },
      h('span', { class: 'chat-stream-dot', 'aria-hidden': 'true' }),
      h('span', null, 'Đang phản hồi…')
    );
    const bubble = h('div', { class: 'chat-bubble chat-bubble--bot' }, mdSlot, statusRow);
    const metaBelow = h('div', { class: 'chat-turn__meta-below' },
      h('span', { class: 'chat-turn__time' }, nowTimeLabel()),
      badge(meta[0], meta[1])
    );
    const turn = h('article', { class: 'chat-turn chat-turn--bot' },
      h('div', { class: 'chat-avatar chat-avatar--bot', 'aria-hidden': 'true' }, 'AI'),
      h('div', { class: 'chat-turn__main' }, bubble, metaBelow)
    );
    $('chat-log').appendChild(turn);
    scrollToEnd();
    return { turn, mdSlot, statusRow, metaBelow };
  }

  function createCopyReplyButton(rawAnswer) {
    if (!rawAnswer) return null;
    const btn = h('button', {
      type: 'button',
      class: 'chat-action-btn',
      onclick: async () => {
        try {
          await copyToClipboard(rawAnswer);
          btn.textContent = 'Đã chép';
          setTimeout(() => { btn.textContent = 'Sao chép'; }, 1500);
        } catch (_) { btn.textContent = 'Lỗi chép'; }
      },
    }, 'Sao chép');
    return btn;
  }

  function buildBotTurnNode(ctx, r, createdIso) {
    const intent = r.intent || 'qa';
    const cits = safeObjs(r.citations);
    const meta = (intent === 'qa' && !cits.length)
      ? ['Trò chuyện', 'muted']
      : (INTENT_LABELS[intent] || ['Trợ lý', 'muted']);
    const isWarn = r.ok === false;
    const isUpdated = !!(intent === 'edit' && r.ok && (r.plan || r.plan_updated));
    const bubbleMod = isUpdated ? ' chat-bubble--ok' : (isWarn ? ' chat-bubble--warn' : '');
    const rawAnswer = String(r.answer || '(không có nội dung)');

    const shelf = cits.length ? createCitationShelf(cits) : null;

    const bubble = h('div', { class: 'chat-bubble chat-bubble--bot' + bubbleMod },
      createAnalyticsCard(r.analytics),
      renderChatMarkdown(rawAnswer, shelf ? shelf.controller : null),
      createScheduleDraftCard(r.schedule_draft),
      createGeneratedCodingCards(r.generated_worksheets, ctx.bai || 20),
      createQuizCard(r.generated_quiz),
      createChangesCard(r.changes, isUpdated),
      shelf ? shelf.element : null,
      h('div', { class: 'chat-bubble__foot' }, createCopyReplyButton(rawAnswer))
    );

    const metaBelow = h('div', { class: 'chat-turn__meta-below' },
      h('span', { class: 'chat-turn__time' }, nowTimeLabel(createdIso)),
      badge(meta[0], meta[1]),
      r.mode === 'offline' ? badge('Offline', 'warn') : null,
      isUpdated ? badge('Đã cập nhật giáo án', 'ok') : null
    );

    return h('article', { class: 'chat-turn chat-turn--bot' },
      h('div', { class: 'chat-avatar chat-avatar--bot', 'aria-hidden': 'true' }, 'AI'),
      h('div', { class: 'chat-turn__main' }, bubble, metaBelow)
    );
  }

  function renderBotTurn(ctx, r, createdIso, skipApplyPlan, replaceNode) {
    const turn = buildBotTurnNode(ctx, r, createdIso);
    const log = $('chat-log');
    if (replaceNode && replaceNode.parentNode === log) {
      log.replaceChild(turn, replaceNode);
    } else if (log) {
      log.appendChild(turn);
    }

    if (!skipApplyPlan && r.plan && ctx.run) {
      ctx.run.final = Object.assign({}, ctx.run.final || {}, {
        thread_id: ctx.threadId,
        plan: r.plan,
        critic_report: r.critic_report,
        verification: r.verification || [],
      });
      renderPlan(ctx.run, ctx.run.final);
      setRunStatus('green', 'Hoàn tất · đã sửa qua chat');
    }
    scrollToEnd();
    return turn;
  }

  /* ---------------- Lưu, Tìm kiếm, Đổi tên & Chuyển đổi hội thoại SQLite ---------------- */

  function activeThreadObj() {
    return chat.threads.find((t) => t.id === chat.activeThreadId) || null;
  }

  function openInlineRename() {
    const active = activeThreadObj();
    if (!active) return;
    const titleEl = $('chat-title');
    const formEl = $('chat-rename-form');
    const inputEl = $('chat-rename-input');
    if (!titleEl || !formEl || !inputEl) return;
    titleEl.hidden = true;
    formEl.hidden = false;
    inputEl.value = active.title || 'Hội thoại mới';
    inputEl.focus();
    inputEl.select();
  }

  function cancelInlineRename() {
    const titleEl = $('chat-title');
    const formEl = $('chat-rename-form');
    if (titleEl) titleEl.hidden = false;
    if (formEl) formEl.hidden = true;
  }

  async function submitInlineRename(e) {
    if (e) e.preventDefault();
    const inputEl = $('chat-rename-input');
    const newTitle = (inputEl && inputEl.value || '').trim();
    if (!newTitle || !chat.activeThreadId) {
      cancelInlineRename();
      return;
    }
    try {
      const updated = await chatFetch(THREADS_API + '/' + encodeURIComponent(chat.activeThreadId), {
        method: 'PATCH',
        body: JSON.stringify({ title: newTitle }),
      });
      const titleEl = $('chat-title');
      if (titleEl) titleEl.textContent = updated.title || newTitle;
      cancelInlineRename();
      refreshThreadsList(false);
    } catch (_) {
      cancelInlineRename();
    }
  }

  function renderThreadsSelect() {
    const delBtn = $('chat-delete-thread');
    if (delBtn) delBtn.disabled = !chat.activeThreadId;
    const renBtn = $('chat-rename-thread');
    if (renBtn) renBtn.disabled = !chat.activeThreadId;

    const listEl = $('chat-thread-list');
    if (!listEl) return;
    clear(listEl);

    const q = (chat.threadSearch || '').trim().toLowerCase();
    const filtered = q
      ? chat.threads.filter((t) => {
          const title = String(t.title || '').toLowerCase();
          const bai = 'bài ' + (t.target_bai || '');
          return title.indexOf(q) >= 0 || bai.indexOf(q) >= 0;
        })
      : chat.threads;

    if (!filtered.length) {
      listEl.appendChild(h('div', { class: 'chats-thread-empty' },
        q
          ? 'Không tìm thấy cuộc hội thoại phù hợp với từ khoá.'
          : 'Chưa có cuộc hội thoại nào. Hãy gửi tin nhắn đầu tiên để tự động lưu lịch sử.'
      ));
      return;
    }

    filtered.forEach((t) => {
      const active = t.id === chat.activeThreadId;
      const nMsg = Number(t.n_messages || 0);
      const mats = Array.isArray(t.material_ids) ? t.material_ids : [];
      const isPdfOnly = Number(t.target_bai) === 0 || (mats.length > 0 && t.source_mode === 'pdf_only');
      const avatarText = isPdfOnly ? 'PDF' : ('B' + (t.target_bai || '?'));
      const previewParts = [];
      if (Number(t.target_bai) >= 16 && Number(t.target_bai) <= 29) previewParts.push('Bài ' + t.target_bai);
      if (mats.length) previewParts.push(mats.length + ' PDF');
      if (t.assignment_id) previewParts.push('Đợt lớp');
      if (!previewParts.length) previewParts.push('Trợ lý AI');

      const card = h('button', {
        type: 'button',
        class: 'thread-card' + (active ? ' is-active' : ''),
        role: 'listitem',
        onclick: () => loadThreadMessages(t.id),
      },
        h('div', { class: 'thread-card__avatar', 'aria-hidden': 'true' }, avatarText),
        h('div', { class: 'thread-card__body' },
          h('div', { class: 'thread-card__top' },
            h('span', { class: 'thread-card__title' }, t.title || 'Hội thoại mới'),
            h('span', { class: 'thread-card__time' }, formatShortThreadTime(t.updated_at || t.created_at))
          ),
          h('div', { class: 'thread-card__bottom' },
            h('span', { class: 'thread-card__preview' }, previewParts.join(' · ')),
            nMsg > 0 ? h('span', { class: 'thread-card__badge' }, String(nMsg)) : null
          )
        )
      );
      listEl.appendChild(card);
    });
  }

  async function refreshThreadsList(autoLoadFirst) {
    try {
      const data = await chatFetch(THREADS_API);
      chat.threads = safeObjs(data && data.items);
      if (autoLoadFirst && !chat.activeThreadId && chat.threads.length) {
        chat.activeThreadId = chat.threads[0].id;
        renderThreadsSelect();
        await loadThreadMessages(chat.activeThreadId);
        return;
      }
      renderThreadsSelect();
    } catch (_) { /* giữ nguyên nếu offline/khởi động */ }
  }

  async function loadThreadMessages(threadId) {
    cancelInlineRename();
    if (!threadId) {
      chat.activeThreadId = null;
      chat.history = [];
      chat.hasUserTurns = false;
      chat.welcomeEl = null;
      const titleEl = $('chat-title');
      if (titleEl) titleEl.textContent = 'Trợ lý AI Tin học 10';
      clear($('chat-log'));
      ensureWelcomeTurn();
      renderThreadsSelect();
      return;
    }
    try {
      const thread = await chatFetch(THREADS_API + '/' + encodeURIComponent(threadId));
      chat.activeThreadId = thread.id;
      chat.materialIds = Array.isArray(thread.material_ids) ? thread.material_ids.slice() : [];
      chat.sourceMode = thread.source_mode || 'hybrid';
      const selMode = $('chat-source-mode');
      if (selMode) selMode.value = chat.sourceMode;
      const titleEl = $('chat-title');
      if (titleEl) titleEl.textContent = thread.title || 'Trợ lý AI Tin học 10';

      renderAttachedBar();
      renderAttachPopover();
      renderContext(true);

      chat.history = [];
      chat.hasUserTurns = false;
      chat.welcomeEl = null;
      clear($('chat-log'));
      ensureWelcomeTurn();

      const ctx = context();
      safeObjs(thread.messages).forEach((m) => {
        chat.history.push({ role: m.role, content: m.content });
        if (m.role === 'user') {
          addUserTurn(m.content, m.created_at);
        } else {
          const p = m.payload || {};
          renderBotTurn(ctx, {
            intent: m.intent || 'qa',
            answer: m.content,
            mode: p.mode || 'llm',
            ok: p.ok !== false,
            citations: p.citations || [],
            changes: p.changes || [],
            plan_updated: !!p.plan_updated,
            generated_worksheets: p.generated_worksheets || [],
            generated_quiz: p.generated_quiz || null,
            analytics: p.analytics || null,
            schedule_draft: p.schedule_draft || null,
            scope_bai: p.scope_bai,
          }, m.created_at, true);
        }
      });
      renderThreadsSelect();
    } catch (_) {
      ensureWelcomeTurn();
    }
  }

  async function createNewThread() {
    if (chat.busy) return;
    const ctx = context();
    try {
      const created = await chatFetch(THREADS_API, {
        method: 'POST',
        body: JSON.stringify({
          title: 'Hội thoại mới',
          target_bai: ctx.bai,
          scope_all: ctx.scopeAll,
          lesson_thread_id: ctx.threadId,
          assignment_id: ctx.assignmentId,
          material_ids: chat.materialIds,
          source_mode: chat.sourceMode,
        }),
      });
      chat.activeThreadId = created.id;
      await refreshThreadsList(false);
      await loadThreadMessages(created.id);
      const input = $('chat-input');
      if (input) input.focus();
    } catch (_) {
      chat.activeThreadId = null;
      await loadThreadMessages(null);
    }
  }

  async function deleteActiveThread() {
    if (chat.busy || !chat.activeThreadId) return;
    const tid = chat.activeThreadId;
    const ok = typeof window.confirmDeleteDialog === 'function'
      ? await window.confirmDeleteDialog('Bạn có chắc chắn muốn xoá đoạn hội thoại này không?', 'Xoá hội thoại?')
      : window.confirm('Bạn có chắc chắn muốn xoá đoạn hội thoại này không?');
    if (!ok) return;
    try {
      await chatFetch(THREADS_API + '/' + encodeURIComponent(tid), { method: 'DELETE' });
      chat.activeThreadId = null;
      await refreshThreadsList(true);
      if (!chat.activeThreadId) await loadThreadMessages(null);
    } catch (_) { /* bỏ qua */ }
  }

  /* ---------------- Menu lệnh nhanh `/` ---------------- */

  function hideSlashMenu() {
    const menu = $('chat-slash-menu');
    if (menu) menu.hidden = true;
    chat.slashMatches = [];
  }

  function updateSlashMenu() {
    const input = $('chat-input');
    const menu = $('chat-slash-menu');
    if (!input || !menu) return;
    const val = input.value;
    if (!val.startsWith('/') || val.indexOf(' ') !== -1 || val.indexOf('\n') !== -1) {
      hideSlashMenu();
      return;
    }
    const q = val.toLowerCase();
    const matches = SLASH_LIST.filter((it) => it.cmd.startsWith(q));
    if (!matches.length) {
      hideSlashMenu();
      return;
    }
    chat.slashMatches = matches;
    if (chat.slashActiveIdx >= matches.length) chat.slashActiveIdx = 0;

    clear(menu);
    matches.forEach((it, i) => {
      menu.appendChild(h('button', {
        type: 'button',
        role: 'option',
        class: 'chat-slash-item' + (i === chat.slashActiveIdx ? ' is-active' : ''),
        onclick: () => applySlashItem(it),
      },
        h('span', { class: 'chat-slash-item__cmd' }, it.cmd),
        h('span', { class: 'chat-slash-item__desc' }, it.desc)
      ));
    });
    menu.hidden = false;
  }

  function applySlashItem(it) {
    const input = $('chat-input');
    if (!input) return;
    input.value = it.template;
    hideSlashMenu();
    autoResizeInput();
    input.focus();
  }

  /* ---------------- Ngữ cảnh, Gợi ý & Chế độ LLM ---------------- */

  function renderContext(force) {
    const ctx = context();
    const key = [
      ctx.bai, ctx.threadId, ctx.hasPlan, ctx.canEditPlan, ctx.assignmentId,
      ctx.scopeAll, ctx.minutes, ctx.sourceMode, ctx.materialIds.join(','),
    ].join('|');
    if (!force && key === chat.lastCtxKey) return;
    chat.lastCtxKey = key;

    const lesson = findLesson(ctx.bai);
    const ctxEl = $('chat-context');
    if (ctxEl) {
      if (ctx.materialIds.length && ctx.sourceMode === 'pdf_only') {
        ctxEl.textContent = 'Đang tập trung vào ' + ctx.materialIds.length + ' tài liệu PDF đính kèm';
      } else if (ctx.bai >= 16 && ctx.bai <= 29) {
        ctxEl.textContent = 'Bài ' + ctx.bai + (lesson && lesson.title ? ' – ' + lesson.title : '') +
          (ctx.materialIds.length ? (' · +' + ctx.materialIds.length + ' PDF') : '');
      } else {
        ctxEl.textContent = ctx.materialIds.length
          ? ('Tài liệu PDF (' + ctx.materialIds.length + ' tệp)')
          : 'Sẵn sàng hỗ trợ giảng viên.';
      }
    }

    const scopeLabel = $('chat-scope-label');
    if (scopeLabel) {
      scopeLabel.textContent = ctx.scopeAll ? 'Mở rộng: Bài 16–29' : ('Khóa ≤ Bài ' + (ctx.bai || 20));
    }

    const chips = $('chat-ctx-chips');
    if (chips) {
      clear(chips);
      if (ctx.materialIds.length && ctx.sourceMode !== 'sgk_only') {
        chips.appendChild(badge('PDF: ' + ctx.materialIds.length + ' tài liệu', 'ok'));
      }
      if (ctx.sourceMode !== 'pdf_only' && ctx.bai >= 16 && ctx.bai <= 29) {
        chips.appendChild(badge('SGK · Bài ' + ctx.bai, 'info'));
      }
      if (ctx.hasPlan) chips.appendChild(badge(ctx.canEditPlan ? 'Giáo án (sửa được)' : 'Giáo án (chỉ đọc)', ctx.canEditPlan ? 'ok' : 'muted'));
      if (ctx.assignment) chips.appendChild(badge('Đợt ' + ctx.assignment.code, 'ok'));
    }

    const box = $('chat-suggestions');
    if (box) {
      clear(box);
      suggestions(ctx).forEach((item) => {
        const cls = 'chat-suggest__chip' + (item.kind === 'edit' ? ' chat-suggest__chip--edit' : '');
        box.appendChild(h('button', {
          type: 'button',
          class: cls,
          disabled: chat.busy,
          onclick: () => send(item.text),
        }, item.text));
      });
    }

    if (!chat.hasUserTurns) ensureWelcomeTurn();
  }

  async function loadMode() {
    const chip = $('chat-mode');
    const onlineEl = $('chat-online-status');
    try {
      const data = await fetchJSON(API.health, 4000);
      const offline = !data || !data.llm || data.llm === 'offline';
      if (chip) {
        chip.className = 'chip ' + (offline ? 'chip--warn' : 'chip--info');
        chip.textContent = offline ? 'Offline' : data.llm;
      }
      if (onlineEl) {
        onlineEl.className = 'chats-online-text' + (offline ? ' is-offline' : '');
        onlineEl.textContent = offline ? 'Offline' : 'Online';
      }
    } catch (_) {
      if (chip) {
        chip.className = 'chip chip--muted';
        chip.textContent = 'Mất kết nối';
      }
      if (onlineEl) {
        onlineEl.className = 'chats-online-text is-offline';
        onlineEl.textContent = 'Mất kết nối';
      }
    }
  }

  function autoResizeInput() {
    const input = $('chat-input');
    if (!input) return;
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 130) + 'px';
  }

  /* ---------------- Gửi tin nhắn (Streaming SSE + Nút Dừng) ---------------- */

  function setBusyUI(busy) {
    chat.busy = busy;
    const sendBtn = $('chat-send');
    const stopBtn = $('chat-stop');
    if (sendBtn) sendBtn.disabled = busy;
    if (stopBtn) stopBtn.hidden = !busy;
  }

  async function send(text) {
    const message = String(text || '').trim();
    if (!message || chat.busy) return;
    hideSlashMenu();
    toggleAttachPopover(false);
    const ctx = context();

    setBusyUI(true);

    if (!chat.activeThreadId) {
      try {
        const created = await chatFetch(THREADS_API, {
          method: 'POST',
          body: JSON.stringify({
            title: message.slice(0, 60),
            target_bai: ctx.bai,
            scope_all: ctx.scopeAll,
            lesson_thread_id: ctx.threadId,
            assignment_id: ctx.assignmentId,
            material_ids: ctx.materialIds,
            source_mode: ctx.sourceMode,
          }),
        });
        chat.activeThreadId = created.id;
        const titleEl = $('chat-title');
        if (titleEl) titleEl.textContent = created.title || message.slice(0, 60);
      } catch (_) { /* tiếp tục gửi không lưu nếu API chưa tạo được */ }
    }

    addUserTurn(message);
    let statusLabel = ctx.hasPdf
      ? 'Đang tra cứu tài liệu PDF & soạn câu trả lời…'
      : 'Đang tra cứu học liệu & soạn câu trả lời…';
    if (message.startsWith('/tomtat')) statusLabel = 'Đang đọc tổng thể tài liệu PDF để tóm tắt…';
    else if (message.startsWith('/datlich')) statusLabel = 'Đang phân tích thời gian & tạo thẻ xác nhận lịch dạy…';
    else if (message.startsWith('/sinhbaitap')) statusLabel = 'Đang sinh bài tập & kiểm định AST + Sandbox…';
    else if (message.startsWith('/tracnghiem')) statusLabel = 'Đang sinh bộ câu hỏi trắc nghiệm…';
    else if (message.startsWith('/phantichlop')) statusLabel = 'Đang tổng hợp dữ liệu bài nộp & phân tích lỗi lớp…';
    else if (message.startsWith('/suagiaoan')) statusLabel = 'Đang chỉnh sửa giáo án & chạy kiểm định…';

    const pending = addTypingTurn(statusLabel);
    const payloadBody = {
      message,
      target_bai: ctx.bai,
      thread_id: ctx.threadId || undefined,
      chat_thread_id: chat.activeThreadId || undefined,
      assignment_id: ctx.assignmentId || undefined,
      scope_all: ctx.scopeAll,
      material_ids: ctx.materialIds,
      source_mode: ctx.sourceMode,
      history: chat.history.slice(-MAX_HISTORY),
    };

    const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    chat.abortCtrl = ctrl;

    let liveTurn = null;
    let streamBuf = '';
    let finalData = null;
    let renderTimer = null;

    function flushStreamMarkdown() {
      renderTimer = null;
      if (!liveTurn) return;
      clear(liveTurn.mdSlot);
      liveTurn.mdSlot.appendChild(renderChatMarkdown(streamBuf, null));
      scrollToEnd();
    }

    try {
      if (typeof consumeSSE === 'function') {
        const resp = await fetch(CHAT_STREAM_API, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
          body: JSON.stringify(payloadBody),
          signal: ctrl ? ctrl.signal : undefined,
        });
        if (!resp.ok) {
          const errRaw = await resp.text();
          const errJson = parseJSONSafe(errRaw);
          throw new Error((errJson && errJson.detail) || errRaw || ('HTTP ' + resp.status));
        }

        await consumeSSE(resp, async (ev) => {
          const evType = ev.event || 'message';
          const parsed = typeof ev.data === 'string' ? parseJSONSafe(ev.data) : ev.data;
          const d = (parsed && typeof parsed === 'object') ? parsed : {};
          if (evType === 'meta') {
            if (d.chat_thread_id) chat.activeThreadId = d.chat_thread_id;
            if (pending.parentNode) pending.remove();
            if (!liveTurn) liveTurn = createStreamingTurn(d.intent || 'qa');
          } else if (evType === 'delta') {
            if (pending.parentNode) pending.remove();
            if (!liveTurn) liveTurn = createStreamingTurn('qa');
            streamBuf += String(d.text || '');
            if (!renderTimer) {
              renderTimer = setTimeout(flushStreamMarkdown, 45);
            }
          } else if (evType === 'final') {
            if (renderTimer) {
              clearTimeout(renderTimer);
              renderTimer = null;
            }
            finalData = d;
          } else if (evType === 'error') {
            throw new Error(d.message || 'Lỗi luồng phản hồi.');
          }
        });
      } else {
        finalData = await chatFetch(CHAT_API, {
          method: 'POST',
          body: JSON.stringify(payloadBody),
          signal: ctrl ? ctrl.signal : undefined,
        });
      }

      if (renderTimer) {
        clearTimeout(renderTimer);
        renderTimer = null;
      }
      if (pending.parentNode) pending.remove();
      if (finalData) {
        if (finalData.chat_thread_id) chat.activeThreadId = finalData.chat_thread_id;
        renderBotTurn(ctx, finalData, null, false, liveTurn ? liveTurn.turn : null);
        chat.history.push({ role: 'user', content: message });
        chat.history.push({ role: 'assistant', content: String(finalData.answer || '').slice(0, 2000) });
        chat.history = chat.history.slice(-MAX_HISTORY * 2);
        refreshThreadsList(false);
      } else if (liveTurn) {
        flushStreamMarkdown();
        liveTurn.statusRow.remove();
      }
    } catch (err) {
      if (pending.parentNode) pending.remove();
      const isAbort = err && (err.name === 'AbortError' || /aborted/i.test(String(err.message || '')));
      if (isAbort) {
        if (liveTurn) {
          flushStreamMarkdown();
          liveTurn.statusRow.remove();
          liveTurn.metaBelow.appendChild(badge('Đã dừng phản hồi', 'warn'));
        } else {
          renderBotTurn(ctx, { intent: 'qa', answer: 'Đã dừng phản hồi theo yêu cầu.', ok: true, mode: 'llm' }, null, true);
        }
      } else {
        const errTurn = liveTurn ? liveTurn.turn : null;
        renderBotTurn(
          ctx,
          { intent: 'qa', answer: 'Không gửi được tin nhắn. ' + (err && err.message ? err.message : ''), ok: false, mode: 'llm' },
          null,
          true,
          errTurn
        );
      }
    } finally {
      chat.abortCtrl = null;
      setBusyUI(false);
      renderContext(true);
    }
  }

  /* ---------------- Khởi tạo ---------------- */

  function init() {
    if (!$('chat-section')) return;
    const form = $('chat-form');
    const input = $('chat-input');

    const slashBtn = $('chat-slash-btn');
    if (slashBtn) {
      slashBtn.addEventListener('click', () => {
        toggleAttachPopover(false);
        if (chat.slashMatches.length) {
          hideSlashMenu();
        } else {
          input.value = '/';
          autoResizeInput();
          updateSlashMenu();
          input.focus();
        }
      });
    }

    const attachBtn = $('chat-attach-btn');
    if (attachBtn) {
      attachBtn.addEventListener('click', () => toggleAttachPopover());
    }
    const attachClose = $('chat-attach-close');
    if (attachClose) {
      attachClose.addEventListener('click', () => toggleAttachPopover(false));
    }
    const pdfUploadIn = $('chat-pdf-upload-input');
    if (pdfUploadIn) {
      pdfUploadIn.addEventListener('change', (e) => {
        const f = e.target.files && e.target.files[0];
        e.target.value = '';
        if (f) handleChatPdfUpload(f);
      });
    }

    const stopBtn = $('chat-stop');
    if (stopBtn) {
      stopBtn.addEventListener('click', () => {
        if (chat.abortCtrl) chat.abortCtrl.abort();
      });
    }

    const suggestToggle = $('chat-suggest-toggle');
    if (suggestToggle) {
      suggestToggle.addEventListener('click', () => applySuggestVisibility(!chat.suggestHidden));
    }
    const suggestClose = $('chat-suggest-close');
    if (suggestClose) {
      suggestClose.addEventListener('click', () => applySuggestVisibility(true));
    }
    applySuggestVisibility(loadSuggestPref());

    const modelToggle = $('chat-model-toggle');
    if (modelToggle) {
      modelToggle.addEventListener('click', () => applyModelVisibility(!chat.showModel));
    }
    applyModelVisibility(loadShowModelPref());

    const sourceSel = $('chat-source-mode');
    if (sourceSel) {
      sourceSel.addEventListener('change', () => {
        chat.sourceMode = sourceSel.value || 'hybrid';
        renderContext(true);
        syncThreadSettings();
      });
    }

    const searchIn = $('chat-thread-search');
    if (searchIn) {
      searchIn.addEventListener('input', () => {
        chat.threadSearch = searchIn.value || '';
        renderThreadsSelect();
      });
    }

    const renameBtn = $('chat-rename-thread');
    if (renameBtn) renameBtn.addEventListener('click', openInlineRename);
    const renameCancel = $('chat-rename-cancel');
    if (renameCancel) renameCancel.addEventListener('click', cancelInlineRename);
    const renameForm = $('chat-rename-form');
    if (renameForm) renameForm.addEventListener('submit', submitInlineRename);
    const renameIn = $('chat-rename-input');
    if (renameIn) {
      renameIn.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') { e.preventDefault(); cancelInlineRename(); }
      });
    }

    document.addEventListener('click', (e) => {
      if (!chat.attachOpen) return;
      const pop = $('chat-attach-popover');
      const btn = $('chat-attach-btn');
      if (pop && !pop.contains(e.target) && btn && !btn.contains(e.target)) {
        toggleAttachPopover(false);
      }
    });

    $('chat-new-thread').addEventListener('click', createNewThread);
    $('chat-delete-thread').addEventListener('click', deleteActiveThread);
    $('chat-scope-all').addEventListener('change', () => renderContext(true));

    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const text = input.value;
      input.value = '';
      autoResizeInput();
      send(text);
    });

    input.addEventListener('input', () => {
      autoResizeInput();
      updateSlashMenu();
    });

    input.addEventListener('keydown', (e) => {
      if (chat.slashMatches.length) {
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          chat.slashActiveIdx = (chat.slashActiveIdx + 1) % chat.slashMatches.length;
          updateSlashMenu();
          return;
        }
        if (e.key === 'ArrowUp') {
          e.preventDefault();
          chat.slashActiveIdx = (chat.slashActiveIdx - 1 + chat.slashMatches.length) % chat.slashMatches.length;
          updateSlashMenu();
          return;
        }
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          applySlashItem(chat.slashMatches[chat.slashActiveIdx]);
          return;
        }
        if (e.key === 'Escape') {
          e.preventDefault();
          hideSlashMenu();
          return;
        }
      }
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        form.requestSubmit();
      }
    });

    $('lesson-select').addEventListener('change', () => renderContext(true));
    setInterval(() => renderContext(false), 1000);
    ensureWelcomeTurn();
    renderAttachedBar();
    renderContext(true);
    loadMode();
    refreshThreadsList(true);
    loadAvailableMaterials();
    loadTeacherClasses();

    window.addEventListener('teacher-auth-changed', (ev) => {
      const detail = (ev && ev.detail) || {};
      chat.threads = [];
      chat.activeThreadId = null;
      chat.history = [];
      chat.materialIds = [];
      chat.availableMaterials = [];
      chat.teacherClasses = [];
      chat.hasUserTurns = false;
      chat.welcomeEl = null;
      clear($('chat-log'));
      ensureWelcomeTurn();
      renderAttachedBar();
      renderThreadsSelect();
      if (detail.teacher || !detail.authRequired) {
        refreshThreadsList(true);
        loadAvailableMaterials();
        loadTeacherClasses();
      }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
