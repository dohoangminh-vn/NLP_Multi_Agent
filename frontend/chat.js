/**
 * Trợ lý AI Tin học 10 Toàn năng (Ngăn kéo Side Drawer dùng chung cả 2 phân hệ).
 * - Lưu nhiều đoạn hội thoại bền vững qua SQLite (`/api/chat/threads`).
 * - Hỗ trợ 6 năng lực + menu lệnh nhanh `/`:
 *   /hoidap, /giaithich, /suagiaoan, /sinhbaitap, /tracnghiem, /phantichlop.
 * - Tự động nhận ngữ cảnh: Bài đang chọn, Giáo án đang mở, Đợt bài tập Classroom đang xem,
 *   và công tắc phạm vi `≤ Bài đang chọn` ↔ `Toàn bộ Bài 16–29`.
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
  const THREADS_API = '/api/chat/threads';
  const MAX_HISTORY = 10;

  const SLASH_LIST = [
    { cmd: '/sinhbaitap', desc: 'Sinh bài tập Python (kiểm định AST + Sandbox) để giao lớp', template: '/sinhbaitap Tạo 2 bài mức Đạt chuẩn và Nâng cao' },
    { cmd: '/tracnghiem', desc: 'Sinh câu hỏi trắc nghiệm / điền khuyết đúng phạm vi bài', template: '/tracnghiem Tạo 4 câu trắc nghiệm kiểm tra nhanh' },
    { cmd: '/phantichlop', desc: 'Phân tích điểm & lỗi sai phổ biến của đợt bài tập đang xem', template: '/phantichlop Phân tích lỗi sai phổ biến và cách chữa bài' },
    { cmd: '/giaithich', desc: 'Giải thích / nhận xét giáo án đang mở', template: '/giaithich Nhận xét điểm mạnh và điểm cần lưu ý của giáo án này' },
    { cmd: '/suagiaoan', desc: 'Chỉnh sửa số phút hoặc phiếu trong giáo án đang mở', template: '/suagiaoan Tăng Luyện tập lên 25 phút' },
    { cmd: '/hoidap', desc: 'Hỏi đáp kiến thức SGK / SBT / CT 2018', template: '/hoidap ' },
  ];

  const INTENT_LABELS = {
    general: ['Trò chuyện', 'muted'],
    qa: ['Hỏi đáp SGK', 'muted'],
    plan_qa: ['Giải thích giáo án', 'info'],
    edit: ['Sửa giáo án', 'info'],
    generate_coding: ['Sinh bài tập lập trình', 'ok'],
    generate_quiz: ['Trắc nghiệm / Điền khuyết', 'info'],
    classroom_analytics: ['Phân tích lớp học', 'info'],
  };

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
    const resp = await fetch(url, Object.assign({
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    }, options || {}));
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
  };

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
    const bai = (assignment && assignment.target_bai) || (run && run.lessonBai) || selected;
    const threadId = run && run.threadId ? run.threadId : null;
    const hasPlan = !!(run && run.final && threadId);
    const canEditPlan = !!(hasPlan && run.mode === 'live');
    const scopeAll = !!($('chat-scope-all') && $('chat-scope-all').checked);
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
    };
  }

  function suggestions(ctx) {
    const items = [];
    if (ctx.assignment) {
      items.push({ kind: 'edit', text: '/phantichlop Phân tích lỗi sai phổ biến và cách chữa bài lớp ' + (ctx.assignment.class_name || ctx.assignment.code) });
    }
    items.push({ kind: 'qa', text: '/sinhbaitap Tạo 2 bài tập lập trình (Đạt chuẩn & Nâng cao) cho Bài ' + ctx.bai });
    items.push({ kind: 'qa', text: '/tracnghiem Tạo 4 câu trắc nghiệm nhanh Bài ' + ctx.bai });
    if (ctx.hasPlan) {
      items.push({ kind: 'qa', text: '/giaithich Tóm tắt và nhận xét điểm mạnh/yếu của giáo án đang mở' });
    }
    if (ctx.canEditPlan) {
      items.push({ kind: 'edit', text: ctx.minutes >= 90 ? '/suagiaoan Tăng Luyện tập lên 40 phút' : '/suagiaoan Tăng Luyện tập lên 25 phút' });
    }
    items.push({ kind: 'qa', text: 'Học sinh hay mắc lỗi gì ở Bài ' + ctx.bai + '?' });
    return items.slice(0, 5);
  }

  /* ---------------- Chuyển tới màn hình Trợ lý AI toàn khung ---------------- */

  function onTeacherChatShown() {
    chat.open = true;
    renderContext(true);
    refreshThreadsList(false);
    const input = $('chat-input');
    if (input) setTimeout(() => input.focus(), 100);
  }
  window.onTeacherChatShown = onTeacherChatShown;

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

  /* ---------------- Thẻ tương tác: Bài tập lập trình, Trắc nghiệm, Thống kê, Trích dẫn ---------------- */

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
      // Modal giao bài là lớp phủ toàn trang nên mở được ngay trên màn hình Trợ lý AI.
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

    function toggle(i, scrollIfOpened) {
      if (i < 0 || i >= cits.length) return;
      buttons.forEach((b) => b.setAttribute('aria-expanded', 'false'));
      if (openIdx === i && !scrollIfOpened) { quoteBox.hidden = true; openIdx = -1; return; }
      openIdx = i;
      const c = cits[i];
      buttons[i].setAttribute('aria-expanded', 'true');
      clear(quoteHead);
      quoteHead.appendChild(h('strong', null, '[' + (i + 1) + '] ' + getSourceShort(c.doc_name) + ' · Bài ' + safeTextOrDash(c.bai_so) + ' · tr.' + safeTextOrDash(c.page_number)));
      if (c.section_title) quoteHead.appendChild(h('span', { class: 'chat-quote__sec' }, ' — ' + c.section_title));
      quoteBody.textContent = safeTextOrDash(c.quoted_text);
      quoteBox.hidden = false;
      if (scrollIfOpened) quoteBox.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }

    cits.forEach((c, i) => {
      const btn = h('button', {
        type: 'button',
        class: 'citation-badge chat-cite',
        'aria-expanded': 'false',
        title: safeTextOrDash(c.section_title),
        onclick: () => toggle(i, false),
      }, '[' + (i + 1) + '] ' + getSourceShort(c.doc_name) + ' · Bài ' + safeTextOrDash(c.bai_so) + ' · tr.' + safeTextOrDash(c.page_number));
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
          // Trợ lý AI là một màn hình riêng → chuyển sang màn hình Soạn giáo án trước khi cuộn tới giáo án.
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
    const lessonText = 'Bài ' + ctx.bai + (lesson && lesson.title ? ' – ' + lesson.title : '');

    const content = h('div', { class: 'chat-welcome' },
      h('p', { class: 'chat-md__p' },
        'Xin chào thầy/cô! Trợ lý đang kết nối với ', h('strong', null, lessonText),
        ctx.assignment ? (' và đợt bài tập ' + ctx.assignment.code) : '',
        '. Gõ ', h('code', { class: 'inline-code' }, '/'), ' để chọn nhanh 6 năng lực:'
      ),
      h('div', { class: 'chat-capabilities' },
        h('div', { class: 'chat-cap' },
          h('div', null, h('strong', null, 'Hỏi đáp & Giải thích giáo án'), h('p', null, 'Tra cứu SGK/SBT (linh hoạt ≤ Bài ' + ctx.bai + ' hoặc 16–29) và phân tích giáo án đang mở.'))),
        h('div', { class: 'chat-cap' },
          h('div', null, h('strong', null, 'Sinh bài tập & Trắc nghiệm'), h('p', null, 'Tự kiểm định AST + Sandbox, bấm 1 nút để giao thẳng cho lớp.'))),
        h('div', { class: 'chat-cap' },
          h('div', null, h('strong', null, 'Phân tích 60+ bài nộp SV'), h('p', null, 'Gom lỗi sai phổ biến, nhận xét từng sinh viên & gợi ý chữa bài.')))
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
        h('div', { class: 'chat-turn__meta-below' }, 'Trợ lý Tin học 10 · 6 năng lực')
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

  function renderBotTurn(ctx, r, createdIso, skipApplyPlan) {
    const intent = r.intent || 'qa';
    const meta = INTENT_LABELS[intent] || ['Trợ lý', 'muted'];
    const isWarn = r.ok === false;
    const isUpdated = !!(intent === 'edit' && r.ok && (r.plan || r.plan_updated));
    const bubbleMod = isUpdated ? ' chat-bubble--ok' : (isWarn ? ' chat-bubble--warn' : '');
    const rawAnswer = String(r.answer || '(không có nội dung)');

    const cits = safeObjs(r.citations);
    const shelf = cits.length ? createCitationShelf(cits) : null;
    const targetBai = r.scope_bai && r.scope_bai <= 29 ? Math.min(ctx.bai, r.scope_bai) : ctx.bai;

    const bubble = h('div', { class: 'chat-bubble chat-bubble--bot' + bubbleMod },
      createAnalyticsCard(r.analytics),
      renderChatMarkdown(rawAnswer, shelf ? shelf.controller : null),
      createGeneratedCodingCards(r.generated_worksheets, ctx.bai),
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

    const turn = h('article', { class: 'chat-turn chat-turn--bot' },
      h('div', { class: 'chat-avatar chat-avatar--bot', 'aria-hidden': 'true' }, 'AI'),
      h('div', { class: 'chat-turn__main' }, bubble, metaBelow)
    );
    $('chat-log').appendChild(turn);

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

  /* ---------------- Lưu & Chuyển đổi nhiều đoạn hội thoại SQLite ---------------- */

  function renderThreadsSelect() {
    const delBtn = $('chat-delete-thread');
    if (delBtn) delBtn.disabled = !chat.activeThreadId;

    const listEl = $('chat-thread-list');
    if (!listEl) return;
    clear(listEl);

    if (!chat.threads.length) {
      listEl.appendChild(h('div', { class: 'chats-thread-empty' },
        'Chưa có cuộc hội thoại nào. Hãy gửi tin nhắn đầu tiên để tự động lưu lịch sử.'
      ));
      return;
    }

    chat.threads.forEach((t) => {
      const active = t.id === chat.activeThreadId;
      const nMsg = Number(t.n_messages || 0);
      const card = h('button', {
        type: 'button',
        class: 'thread-card' + (active ? ' is-active' : ''),
        role: 'listitem',
        onclick: () => loadThreadMessages(t.id),
      },
        h('div', { class: 'thread-card__avatar', 'aria-hidden': 'true' }, 'B' + (t.target_bai || '?')),
        h('div', { class: 'thread-card__body' },
          h('div', { class: 'thread-card__top' },
            h('span', { class: 'thread-card__title' }, t.title || 'Hội thoại mới'),
            h('span', { class: 'thread-card__time' }, formatShortThreadTime(t.updated_at || t.created_at))
          ),
          h('div', { class: 'thread-card__bottom' },
            h('span', { class: 'thread-card__preview' }, 'Bài ' + (t.target_bai || 20) + (t.assignment_id ? ' · Đợt lớp' : ' · Trợ lý AI')),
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
    if (!threadId) {
      chat.activeThreadId = null;
      chat.history = [];
      chat.hasUserTurns = false;
      chat.welcomeEl = null;
      clear($('chat-log'));
      ensureWelcomeTurn();
      return;
    }
    try {
      const thread = await chatFetch(THREADS_API + '/' + encodeURIComponent(threadId));
      chat.activeThreadId = thread.id;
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
    const key = [ctx.bai, ctx.threadId, ctx.hasPlan, ctx.canEditPlan, ctx.assignmentId, ctx.scopeAll, ctx.minutes].join('|');
    if (!force && key === chat.lastCtxKey) return;
    chat.lastCtxKey = key;

    const lesson = findLesson(ctx.bai);
    $('chat-context').textContent = 'Bài ' + ctx.bai + (lesson && lesson.title ? ' – ' + lesson.title : '');
    const scopeLabel = $('chat-scope-label');
    if (scopeLabel) scopeLabel.textContent = ctx.scopeAll ? 'Mở rộng: Bài 16–29' : ('Khóa ≤ Bài ' + ctx.bai);

    const chips = $('chat-ctx-chips');
    if (chips) {
      clear(chips);
      chips.appendChild(badge('Bài ' + ctx.bai, 'info'));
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

  /* ---------------- Gửi tin nhắn ---------------- */

  async function send(text) {
    const message = String(text || '').trim();
    if (!message || chat.busy) return;
    hideSlashMenu();
    const ctx = context();

    chat.busy = true;
    $('chat-send').disabled = true;

    // Đảm bảo có chat_thread_id bền vững trong SQLite trước khi gửi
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
          }),
        });
        chat.activeThreadId = created.id;
      } catch (_) { /* tiếp tục gửi không lưu nếu API chưa tạo được */ }
    }

    addUserTurn(message);
    let statusLabel = 'Đang tra cứu học liệu & soạn câu trả lời…';
    if (message.startsWith('/sinhbaitap')) statusLabel = 'Đang sinh bài tập & kiểm định AST + Sandbox…';
    else if (message.startsWith('/tracnghiem')) statusLabel = 'Đang sinh bộ câu hỏi trắc nghiệm chuẩn phạm vi…';
    else if (message.startsWith('/phantichlop')) statusLabel = 'Đang tổng hợp dữ liệu bài nộp & phân tích lỗi lớp…';
    else if (message.startsWith('/suagiaoan')) statusLabel = 'Đang chỉnh sửa giáo án & chạy kiểm định AST/Sandbox…';

    const pending = addTypingTurn(statusLabel);

    try {
      const data = await chatFetch(CHAT_API, {
        method: 'POST',
        body: JSON.stringify({
          message,
          target_bai: ctx.bai,
          thread_id: ctx.threadId || undefined,
          chat_thread_id: chat.activeThreadId || undefined,
          assignment_id: ctx.assignmentId || undefined,
          scope_all: ctx.scopeAll,
          history: chat.history.slice(-MAX_HISTORY),
        }),
      });
      pending.remove();
      if (data && data.chat_thread_id) chat.activeThreadId = data.chat_thread_id;
      renderBotTurn(ctx, data || {}, null, false);
      chat.history.push({ role: 'user', content: message });
      chat.history.push({ role: 'assistant', content: String((data && data.answer) || '').slice(0, 2000) });
      chat.history = chat.history.slice(-MAX_HISTORY * 2);
      refreshThreadsList(false);
    } catch (err) {
      pending.remove();
      renderBotTurn(ctx, { intent: 'qa', answer: 'Không gửi được tin nhắn. ' + (err && err.message ? err.message : ''), ok: false, mode: 'llm' }, null, true);
    } finally {
      chat.busy = false;
      $('chat-send').disabled = false;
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
    renderContext(true);
    loadMode();
    refreshThreadsList(true);

    window.addEventListener('teacher-auth-changed', (ev) => {
      const detail = (ev && ev.detail) || {};
      chat.threads = [];
      chat.activeThreadId = null;
      chat.history = [];
      chat.hasUserTurns = false;
      chat.welcomeEl = null;
      clear($('chat-log'));
      ensureWelcomeTurn();
      renderThreadsSelect();
      if (detail.teacher || !detail.authRequired) {
        refreshThreadsList(true);
      }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
