/**
 * Trợ lý chat của giao diện giáo viên – gửi tới POST /api/chat.
 * - Hỏi đáp kiến thức SGK/SBT/CT 2018 (chỉ các bài ≤ bài đang chọn), kèm badge trích dẫn.
 * - Khi phiên đã có giáo án hoàn chỉnh: yêu cầu sửa (vd "tăng Luyện tập lên 25 phút"); bản sửa qua
 *   kiểm định sẽ được vẽ lại ở khung Giáo án và áp dụng cho file Word.
 * Dùng lại các hàm của app.js ($, h, badge, richText, sourceShort, renderPlan, setRunStatus, state…).
 * Mọi dữ liệu từ máy chủ hiển thị bằng textContent (không thực thi HTML).
 */
(function () {
  'use strict';
  if (typeof document === 'undefined') return;

  const CHAT_API = '/api/chat';
  const MAX_HISTORY = 8;
  const chat = { history: [], busy: false, lastCtxKey: '' };

  /* ---------------- ngữ cảnh: bài đang chọn + phiên hiện tại ---------------- */

  function context() {
    const run = state.run;
    const selected = Number($('lesson-select').value) || DEFAULT_LESSON;
    const bai = (run && run.lessonBai) || selected;
    const threadId = run && run.threadId ? run.threadId : null;
    const hasPlan = !!(run && run.final && threadId && run.mode === 'live');
    const isDemo = !!(run && run.mode === 'demo');
    return { run, bai, threadId, hasPlan, isDemo, minutes: (run && run.targetMinutes) || 45 };
  }

  function suggestions(ctx) {
    const lesson = findLesson(ctx.bai);
    const items = [
      'Tóm tắt kiến thức trọng tâm của Bài ' + ctx.bai + (lesson && lesson.title ? ' (' + lesson.title + ')' : ''),
      'Học sinh hay mắc lỗi gì ở bài này?',
      'Cho một ví dụ code ngắn, chỉ dùng kiến thức đã học',
    ];
    if (ctx.hasPlan) {
      items.push(ctx.minutes >= 90 ? 'Tăng Luyện tập lên 40 phút' : 'Tăng Luyện tập lên 25 phút');
      items.push('Giảm Khởi động 2 phút');
      items.push('Làm phiếu Nâng cao khó hơn');
    }
    return items;
  }

  function renderContext(force) {
    const ctx = context();
    const key = [ctx.bai, ctx.threadId, ctx.hasPlan, ctx.isDemo].join('|');
    if (!force && key === chat.lastCtxKey) return;
    chat.lastCtxKey = key;
    const lesson = findLesson(ctx.bai);
    let text = 'Hỏi kiến thức đến Bài ' + ctx.bai + (lesson && lesson.title ? ' – ' + lesson.title : '') + '.';
    if (ctx.hasPlan) text += ' Có thể yêu cầu sửa giáo án của phiên ' + ctx.threadId + '.';
    else if (ctx.isDemo) text += ' Phiên demo chỉ hỏi đáp, không sửa được giáo án.';
    else text += ' Soạn xong giáo án thì có thể yêu cầu sửa ngay tại đây.';
    $('chat-context').textContent = text;
    const box = $('chat-suggestions');
    clear(box);
    suggestions(ctx).forEach((s) => {
      box.appendChild(h('button', { type: 'button', onclick: () => send(s) }, s));
    });
  }

  async function loadMode() {
    const chip = $('chat-mode');
    try {
      const data = await fetchJSON(API.health, 4000);
      const offline = !data || !data.llm || data.llm === 'offline';
      chip.className = 'chip ' + (offline ? 'chip--warn' : 'chip--info');
      chip.textContent = offline ? 'Offline: trả về đoạn trích, chỉ sửa được số phút' : 'LLM: ' + data.llm;
    } catch (e) {
      chip.className = 'chip chip--muted';
      chip.textContent = 'Chưa kết nối máy chủ';
    }
  }

  /* ---------------- hiển thị tin nhắn ---------------- */

  function scrollToEnd() {
    const log = $('chat-log');
    log.scrollTop = log.scrollHeight;
  }

  function addMessage(role, text, extraClass) {
    const empty = $('chat-empty');
    if (empty) empty.remove();
    const msg = h('div', { class: 'msg msg--' + role + (extraClass ? ' ' + extraClass : '') },
      h('div', { class: 'msg__text' }, richText(text)));
    $('chat-log').appendChild(msg);
    scrollToEnd();
    return msg;
  }

  function citationBadges(cits) {
    const wrap = h('div', { class: 'msg__meta' });
    const quote = h('blockquote', { class: 'chat-quote', hidden: true });
    let open = -1;
    cits.forEach((c, i) => {
      const label = '📖 ' + sourceShort(c.doc_name) + ', Bài ' + textOrDash(c.bai_so) + ', tr.' + textOrDash(c.page_number);
      const btn = h('button', {
        type: 'button', class: 'citation-badge chat-cite', 'aria-expanded': 'false',
        title: textOrDash(c.section_title),
      }, label);
      btn.addEventListener('click', () => {
        wrap.querySelectorAll('.chat-cite').forEach((b) => b.setAttribute('aria-expanded', 'false'));
        if (open === i) {
          quote.hidden = true;
          open = -1;
          return;
        }
        open = i;
        btn.setAttribute('aria-expanded', 'true');
        quote.textContent = textOrDash(c.section_title) + '\n' + textOrDash(c.quoted_text);
        quote.hidden = false;
      });
      wrap.appendChild(btn);
    });
    return [wrap, quote];
  }

  function applyPlan(ctx, reply) {
    const run = ctx.run;
    if (!run || !reply.plan) return;
    run.final = Object.assign({}, run.final || {}, {
      thread_id: ctx.threadId,
      plan: reply.plan,
      critic_report: reply.critic_report,
      verification: reply.verification || [],
    });
    renderPlan(run, run.final);
    setRunStatus('green', 'Hoàn tất · đã sửa qua chat');
  }

  function renderReply(pending, ctx, r) {
    pending.remove();
    const kind = r.intent === 'edit' ? (r.ok ? 'msg--ok' : 'msg--warn') : (r.ok === false ? 'msg--warn' : '');
    const msg = addMessage('bot', r.answer || '(không có nội dung)', kind);
    const meta = h('div', { class: 'msg__meta' },
      badge(r.intent === 'edit' ? 'Sửa giáo án' : 'Hỏi đáp', r.intent === 'edit' ? 'info' : 'muted'),
      r.mode === 'offline' ? badge('offline', 'warn', 'Chưa cấu hình LLM') : null,
      r.plan ? badge('Đã cập nhật giáo án', 'ok') : null);
    msg.insertBefore(meta, msg.firstChild);
    const cits = objs(r.citations);
    if (cits.length) citationBadges(cits).forEach((n) => msg.appendChild(n));
    if (r.plan) applyPlan(ctx, r);
    scrollToEnd();
  }

  /* ---------------- gửi ---------------- */

  async function send(text) {
    const message = String(text || '').trim();
    if (!message || chat.busy) return;
    const ctx = context();
    chat.busy = true;
    $('chat-send').disabled = true;
    addMessage('user', message);
    const pending = addMessage('bot', 'Đang trả lời…', 'msg--pending');
    const body = {
      message,
      target_bai: ctx.bai,
      thread_id: ctx.threadId || undefined,
      history: chat.history.slice(-MAX_HISTORY),
    };
    try {
      const resp = await fetch(CHAT_API, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const raw = await resp.text();
      const data = parseJSONSafe(raw);
      if (!resp.ok) {
        const detail = data && data.detail ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)) : raw;
        throw new Error('Máy chủ báo lỗi ' + resp.status + ': ' + detail);
      }
      renderReply(pending, ctx, data || {});
      chat.history.push({ role: 'user', content: message });
      chat.history.push({ role: 'assistant', content: String((data && data.answer) || '').slice(0, 2000) });
      chat.history = chat.history.slice(-MAX_HISTORY * 2);
    } catch (err) {
      pending.remove();
      addMessage('bot', 'Không gửi được tin nhắn. ' + (err && err.message ? err.message : ''), 'msg--warn');
    } finally {
      chat.busy = false;
      $('chat-send').disabled = false;
      renderContext(true);
    }
  }

  function init() {
    if (!$('chat-section')) return;
    $('chat-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const input = $('chat-input');
      const text = input.value;
      input.value = '';
      send(text);
    });
    $('chat-input').addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        $('chat-form').requestSubmit();
      }
    });
    $('lesson-select').addEventListener('change', () => renderContext(true));
    // Phiên soạn (live/demo) thay đổi ngoài chat.js → cập nhật ngữ cảnh định kỳ, rẻ vì chỉ so khoá.
    setInterval(() => renderContext(false), 1000);
    renderContext(true);
    loadMode();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
