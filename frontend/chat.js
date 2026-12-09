/**
 * Trợ lý chat hội thoại của giao diện giáo viên – gửi tới POST /api/chat.
 * - Giao diện hội thoại 2 chiều (Giáo viên ↔ Trợ lý AI) có avatar, bong bóng chat, thời gian,
 *   trạng thái đang suy nghĩ, nút tạo đoạn hội thoại mới và sao chép câu trả lời.
 * - Định dạng Markdown an toàn XSS (tiêu đề, danh sách đánh số/gạch đầu dòng, in đậm, `code`,
 *   khối ```python```, biến toán $n$ và tham chiếu nguồn [1] bấm được) hoàn toàn bằng DOM API.
 * - Khi sửa giáo án: hiển thị danh sách thay đổi đã áp dụng + nút cuộn lên xem giáo án vừa cập nhật.
 */
(function () {
  'use strict';

  /* ---------------- hàm thuần xử lý Markdown hội thoại (test được trên Node) ---------------- */

  /**
   * Chuẩn hoá văn bản Markdown từ LLM (đặc biệt khi model viết danh sách `1. **...**` hoặc `- ...`
   * nối tiếp trên cùng một dòng sau dấu hai chấm / dấu chấm).
   */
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
      // Tách danh sách bị gộp trên một dòng: "... gồm có: 1. **Ý nghĩa**: ... 2. **Chức năng**: - Ý a - Ý b"
      let expanded = line
        .replace(/([:.!?])\s+(\d+\.\s+(?:\*\*|[A-ZÀ-ỸĐ]))/g, '$1\n$2')
        .replace(/([:.!?])\s+(-\s+(?:\*\*|[A-ZÀ-ỸĐ`]))/g, '$1\n$2');
      out.push(expanded);
    }
    return out.join('\n');
  }

  /**
   * Tách chuỗi inline thành mảng token an toàn: text | code | bold | math | cite.
   */
  function tokenizeInline(text) {
    const src = String(text == null ? '' : text);
    if (!src) return [];
    const tokens = [];
    const pattern = /`([^`\n]+)`|\*\*([^*\n]+)\*\*|\$([^$\n]{1,40})\$|\[(\d{1,2})\]/g;
    let last = 0;
    let m;
    while ((m = pattern.exec(src)) !== null) {
      if (m.index > last) {
        tokens.push({ type: 'text', value: src.slice(last, m.index) });
      }
      if (m[1] !== undefined) {
        tokens.push({ type: 'code', value: m[1] });
      } else if (m[2] !== undefined) {
        tokens.push({ type: 'bold', children: tokenizeInline(m[2]) });
      } else if (m[3] !== undefined) {
        tokens.push({ type: 'math', value: m[3] });
      } else if (m[4] !== undefined) {
        tokens.push({ type: 'cite', index: Number(m[4]), raw: m[0] });
      }
      last = pattern.lastIndex;
    }
    if (last < src.length) {
      tokens.push({ type: 'text', value: src.slice(last) });
    }
    return tokens;
  }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { normalizeChatMarkdown, tokenizeInline };
  }

  if (typeof document === 'undefined') return;

  /* ---------------- tiện ích tương thích an toàn với app.js ---------------- */

  const CHAT_API = '/api/chat';
  const MAX_HISTORY = 8;
  const EDIT_HINT_RE = /^(sua|doi|tang|giam|them|bot|thay|chinh|rut|keo|xoa|lam|bo sung)\b/i;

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

  function stripVN(str) {
    return String(str || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D');
  }

  function nowTimeLabel() {
    try {
      return new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
    } catch (_) {
      const d = new Date();
      return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
    }
  }

  const chat = {
    history: [],
    busy: false,
    lastCtxKey: '',
    hasUserTurns: false,
    welcomeEl: null,
  };

  /* ---------------- ngữ cảnh: bài đang chọn + phiên hiện tại ---------------- */

  function context() {
    const run = state.run;
    const sel = $('lesson-select');
    const selected = (sel && Number(sel.value)) || DEFAULT_LESSON;
    const bai = (run && run.lessonBai) || selected;
    const threadId = run && run.threadId ? run.threadId : null;
    const hasPlan = !!(run && run.final && threadId && run.mode === 'live');
    const isDemo = !!(run && run.mode === 'demo');
    return { run, bai, threadId, hasPlan, isDemo, minutes: (run && run.targetMinutes) || 45 };
  }

  function suggestions(ctx) {
    const lesson = findLesson(ctx.bai);
    const shortTitle = lesson && lesson.title ? ' (' + lesson.title + ')' : '';
    const items = [];
    if (ctx.hasPlan) {
      items.push({
        kind: 'edit',
        text: ctx.minutes >= 90 ? 'Tăng Luyện tập lên 40 phút' : 'Tăng Luyện tập lên 25 phút',
      });
      items.push({ kind: 'edit', text: 'Giảm Khởi động 2 phút' });
      items.push({ kind: 'edit', text: 'Làm phiếu Nâng cao khó hơn' });
    }
    items.push({ kind: 'qa', text: 'Tóm tắt kiến thức trọng tâm của Bài ' + ctx.bai + shortTitle });
    items.push({ kind: 'qa', text: 'Học sinh hay mắc lỗi gì ở bài này?' });
    items.push({ kind: 'qa', text: 'Cho một ví dụ code ngắn, chỉ dùng kiến thức đã học' });
    return items;
  }

  /* ---------------- dựng DOM Markdown & trích dẫn an toàn XSS ---------------- */

  function renderTokensDOM(tokens, citeCtrl) {
    return tokens.map((tok) => {
      if (tok.type === 'code') {
        return h('code', { class: 'inline-code' }, tok.value);
      }
      if (tok.type === 'math') {
        return h('span', { class: 'chat-math' }, tok.value);
      }
      if (tok.type === 'bold') {
        return h('strong', null, renderTokensDOM(tok.children, citeCtrl));
      }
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
    let listType = null; // 'ul' | 'ol'
    let listItems = [];

    function flushPara() {
      if (!paraBuf.length) return;
      const joined = paraBuf.join(' ').trim();
      if (joined) nodes.push(h('p', { class: 'chat-md__p' }, renderInline(joined, citeCtrl)));
      paraBuf = [];
    }

    function flushList() {
      if (!listItems.length) return;
      const tag = listType === 'ol' ? 'ol' : 'ul';
      const cls = 'chat-md__list' + (listType === 'ol' ? ' chat-md__list--ol' : '');
      nodes.push(h(tag, { class: cls }, listItems));
      listItems = [];
      listType = null;
    }

    for (let i = 0; i < lines.length; i++) {
      const rawLine = lines[i];
      const trimmed = rawLine.trim();
      if (!trimmed) {
        flushPara();
        flushList();
        continue;
      }

      const headingMatch = /^(#{1,4})\s+(.+)$/.exec(trimmed);
      if (headingMatch) {
        flushPara();
        flushList();
        nodes.push(h('h4', { class: 'chat-md__h' }, renderInline(headingMatch[2], citeCtrl)));
        continue;
      }

      const quoteMatch = /^>\s*(.+)$/.exec(trimmed);
      if (quoteMatch) {
        flushPara();
        flushList();
        nodes.push(h('blockquote', { class: 'chat-md__quote' }, renderInline(quoteMatch[1], citeCtrl)));
        continue;
      }

      const olMatch = /^(\d+)[.)]\s+(.+)$/.exec(trimmed);
      if (olMatch) {
        flushPara();
        if (listType && listType !== 'ol') flushList();
        listType = 'ol';
        listItems.push(h('li', { value: olMatch[1] }, renderInline(olMatch[2], citeCtrl)));
        continue;
      }

      const ulMatch = /^[-*•]\s+(.+)$/.exec(trimmed);
      if (ulMatch) {
        flushPara();
        if (listType && listType !== 'ul') flushList();
        listType = 'ul';
        listItems.push(h('li', null, renderInline(ulMatch[1], citeCtrl)));
        continue;
      }

      if (listType) flushList();
      paraBuf.push(trimmed);
    }

    flushPara();
    flushList();
    return nodes;
  }

  function renderChatMarkdown(rawText, citeCtrl) {
    const normalized = normalizeChatMarkdown(rawText);
    const blocks = safeParseFenced(normalized);
    if (!blocks.length) return h('div', { class: 'chat-md' }, h('p', { class: 'chat-md__p muted' }, '(không có nội dung)'));
    const children = [];
    blocks.forEach((b) => {
      if (b.type === 'code') {
        children.push(typeof codeBlock === 'function'
          ? codeBlock(b.content)
          : h('pre', { class: 'code' }, h('code', null, b.content)));
      } else {
        renderProseBlock(b.content, citeCtrl).forEach((n) => children.push(n));
      }
    });
    return h('div', { class: 'chat-md' }, children);
  }

  /* ---------------- kệ trích dẫn nguồn tương tác ---------------- */

  function createCitationShelf(cits) {
    const shelf = h('div', { class: 'chat-sources' });
    const header = h('div', { class: 'chat-sources__label' }, 'Nguồn học liệu đối chiếu (' + cits.length + '):');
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
      if (openIdx === i && !scrollIfOpened) {
        quoteBox.hidden = true;
        openIdx = -1;
        return;
      }
      openIdx = i;
      const c = cits[i];
      const srcName = getSourceShort(c.doc_name);
      buttons[i].setAttribute('aria-expanded', 'true');
      clear(quoteHead);
      quoteHead.appendChild(h('strong', null, '[' + (i + 1) + '] ' + srcName + ' · Bài ' + safeTextOrDash(c.bai_so) + ' · tr.' + safeTextOrDash(c.page_number)));
      if (c.section_title) {
        quoteHead.appendChild(h('span', { class: 'chat-quote__sec' }, ' — ' + c.section_title));
      }
      quoteBody.textContent = safeTextOrDash(c.quoted_text);
      quoteBox.hidden = false;
      if (scrollIfOpened) {
        quoteBox.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
    }

    cits.forEach((c, i) => {
      const label = '[' + (i + 1) + '] 📖 ' + getSourceShort(c.doc_name) + ' · Bài ' + safeTextOrDash(c.bai_so) + ' · tr.' + safeTextOrDash(c.page_number);
      const btn = h('button', {
        type: 'button',
        class: 'citation-badge chat-cite',
        'aria-expanded': 'false',
        title: safeTextOrDash(c.section_title),
        onclick: () => toggle(i, false),
      }, label);
      buttons.push(btn);
      row.appendChild(btn);
    });

    shelf.appendChild(header);
    shelf.appendChild(row);
    shelf.appendChild(quoteBox);

    return {
      element: shelf,
      controller: { count: cits.length, toggle },
    };
  }

  /* ---------------- luồng hội thoại (bong bóng & lượt lời) ---------------- */

  function scrollToEnd() {
    const log = $('chat-log');
    if (log) log.scrollTop = log.scrollHeight;
  }

  function buildWelcomeContent(ctx) {
    const lesson = findLesson(ctx.bai);
    const lessonText = 'Bài ' + ctx.bai + (lesson && lesson.title ? ' – ' + lesson.title : '');
    const statusDesc = ctx.hasPlan
      ? 'Giáo án phiên ' + ctx.threadId + ' đã sẵn sàng! Thầy/cô có thể yêu cầu chỉnh sửa trực tiếp thời lượng hoặc nội dung phiếu ngay tại đây.'
      : (ctx.isDemo
          ? 'Đang mở phiên Demo (chỉ hỏi đáp học liệu; muốn sửa giáo án qua chat hãy chạy một phiên soạn thật).'
          : 'Sau khi bấm “Bắt đầu soạn giáo án” và hoàn tất, thầy/cô còn có thể ra lệnh sửa giáo án trực tiếp trong khung chat này.');

    return h('div', { class: 'chat-welcome' },
      h('p', { class: 'chat-md__p' },
        'Xin chào thầy/cô! Tôi là trợ lý đồng hành cho ',
        h('strong', null, lessonText),
        '. Tôi có thể hỗ trợ hai việc:'
      ),
      h('div', { class: 'chat-capabilities' },
        h('div', { class: 'chat-cap' },
          h('span', { class: 'chat-cap__icon', 'aria-hidden': 'true' }, '📖'),
          h('div', null,
            h('strong', null, 'Hỏi đáp học liệu chuẩn phạm vi'),
            h('p', null, 'Tra cứu SGK, SBT & CT 2018 từ Bài 16 đến Bài ' + ctx.bai + ' (không lộ kiến thức bài chưa học), kèm trích dẫn trang sách.')
          )
        ),
        h('div', { class: 'chat-cap' },
          h('span', { class: 'chat-cap__icon', 'aria-hidden': 'true' }, '✏️'),
          h('div', null,
            h('strong', null, 'Chỉnh sửa giáo án có kiểm định'),
            h('p', null, 'Đổi phút hoạt động hoặc sửa phiếu học tập; tự động chạy lại AST Guard + Sandbox trước khi cập nhật file Word.')
          )
        )
      ),
      h('p', { class: 'chat-welcome__status' }, statusDesc)
    );
  }

  function ensureWelcomeTurn() {
    const log = $('chat-log');
    if (!log) return;
    const ctx = context();
    if (chat.welcomeEl && chat.welcomeEl.parentNode === log) {
      const bubble = chat.welcomeEl.querySelector('.chat-bubble');
      if (bubble) {
        clear(bubble);
        bubble.appendChild(buildWelcomeContent(ctx));
      }
      return;
    }
    const turn = h('article', { class: 'chat-turn chat-turn--bot chat-turn--welcome' },
      h('div', { class: 'chat-avatar chat-avatar--bot', 'aria-hidden': 'true' }, 'AI'),
      h('div', { class: 'chat-turn__main' },
        h('div', { class: 'chat-turn__head' },
          h('span', { class: 'chat-turn__author' }, 'Trợ lý Tin học 10'),
          badge('Sẵn sàng', 'info')
        ),
        h('div', { class: 'chat-bubble chat-bubble--bot' }, buildWelcomeContent(ctx))
      )
    );
    chat.welcomeEl = turn;
    log.insertBefore(turn, log.firstChild);
  }

  function addUserTurn(message) {
    chat.hasUserTurns = true;
    const clearBtn = $('chat-clear');
    if (clearBtn) clearBtn.hidden = false;

    const turn = h('article', { class: 'chat-turn chat-turn--user' },
      h('div', { class: 'chat-turn__main' },
        h('div', { class: 'chat-turn__head chat-turn__head--user' },
          h('span', { class: 'chat-turn__time' }, nowTimeLabel()),
          h('span', { class: 'chat-turn__author' }, 'Bạn')
        ),
        h('div', { class: 'chat-bubble chat-bubble--user' },
          h('div', { class: 'chat-user-text' }, message)
        )
      ),
      h('div', { class: 'chat-avatar chat-avatar--user', 'aria-hidden': 'true' }, 'GV')
    );
    $('chat-log').appendChild(turn);
    scrollToEnd();
    return turn;
  }

  function addTypingTurn(isLikelyEdit) {
    const statusText = isLikelyEdit
      ? 'Đang chỉnh sửa giáo án & chạy kiểm định AST/Sandbox…'
      : 'Đang tra cứu học liệu & soạn câu trả lời…';

    const turn = h('article', { class: 'chat-turn chat-turn--bot chat-turn--pending', 'aria-label': statusText },
      h('div', { class: 'chat-avatar chat-avatar--bot', 'aria-hidden': 'true' }, 'AI'),
      h('div', { class: 'chat-turn__main' },
        h('div', { class: 'chat-turn__head' },
          h('span', { class: 'chat-turn__author' }, 'Trợ lý Tin học 10')
        ),
        h('div', { class: 'chat-bubble chat-bubble--bot chat-bubble--pending' },
          h('div', { class: 'typing-indicator' },
            h('span', { class: 'typing-dots', 'aria-hidden': 'true' },
              h('span', null), h('span', null), h('span', null)
            ),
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
    let timer = null;
    const btn = h('button', {
      type: 'button',
      class: 'chat-action-btn',
      title: 'Sao chép nội dung trả lời',
      onclick: async () => {
        try {
          if (typeof copyToClipboard === 'function') await copyToClipboard(rawAnswer);
          else if (navigator.clipboard) await navigator.clipboard.writeText(rawAnswer);
          btn.textContent = '✓ Đã chép';
          if (timer) clearTimeout(timer);
          timer = setTimeout(() => { btn.textContent = 'Sao chép'; }, 1500);
        } catch (_) {
          btn.textContent = 'Không chép được';
        }
      },
    }, 'Sao chép');
    return btn;
  }

  function createChangesCard(changes, updatedPlan) {
    const items = safeAsArray(changes).map((s) => String(s || '').trim()).filter(Boolean);
    if (!items.length && !updatedPlan) return null;

    const card = h('div', { class: 'chat-changes' });
    if (items.length) {
      card.appendChild(h('div', { class: 'chat-changes__title' }, '✓ Thay đổi đã áp dụng vào giáo án:'));
      card.appendChild(h('ul', { class: 'chat-changes__list' }, items.map((c) => h('li', null, renderInline(c, null)))));
    }
    if (updatedPlan) {
      const jumpBtn = h('button', {
        type: 'button',
        class: 'chat-jump-btn',
        onclick: () => {
          const planSec = $('plan-section');
          if (planSec && !planSec.hidden) {
            planSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
            planSec.classList.remove('is-highlighted');
            void planSec.offsetWidth;
            planSec.classList.add('is-highlighted');
          }
        },
      }, '↑ Xem giáo án vừa cập nhật');
      card.appendChild(jumpBtn);
    }
    return card;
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

  function renderBotTurn(ctx, r) {
    const isEdit = r.intent === 'edit';
    const isWarn = r.ok === false;
    const isUpdated = !!(isEdit && r.ok && r.plan);
    const bubbleMod = isUpdated ? ' chat-bubble--ok' : (isWarn ? ' chat-bubble--warn' : '');
    const rawAnswer = String(r.answer || '(không có nội dung)');

    const cits = safeObjs(r.citations);
    const shelf = cits.length ? createCitationShelf(cits) : null;

    const head = h('div', { class: 'chat-turn__head' },
      h('span', { class: 'chat-turn__author' }, 'Trợ lý Tin học 10'),
      badge(isEdit ? 'Sửa giáo án' : 'Hỏi đáp', isEdit ? 'info' : 'muted'),
      r.mode === 'offline' ? badge('Offline', 'warn', 'Chưa cấu hình LLM') : null,
      isUpdated ? badge('✓ Đã cập nhật giáo án', 'ok') : null,
      h('span', { class: 'chat-turn__time' }, nowTimeLabel())
    );

    const bubble = h('div', { class: 'chat-bubble chat-bubble--bot' + bubbleMod },
      renderChatMarkdown(rawAnswer, shelf ? shelf.controller : null),
      createChangesCard(r.changes, isUpdated),
      shelf ? shelf.element : null,
      h('div', { class: 'chat-bubble__foot' }, createCopyReplyButton(rawAnswer))
    );

    const turn = h('article', { class: 'chat-turn chat-turn--bot' },
      h('div', { class: 'chat-avatar chat-avatar--bot', 'aria-hidden': 'true' }, 'AI'),
      h('div', { class: 'chat-turn__main' }, head, bubble)
    );

    $('chat-log').appendChild(turn);
    if (r.plan) applyPlan(ctx, r);
    scrollToEnd();
    return turn;
  }

  function renderErrorTurn(errMsg) {
    const turn = h('article', { class: 'chat-turn chat-turn--bot' },
      h('div', { class: 'chat-avatar chat-avatar--bot', 'aria-hidden': 'true' }, 'AI'),
      h('div', { class: 'chat-turn__main' },
        h('div', { class: 'chat-turn__head' },
          h('span', { class: 'chat-turn__author' }, 'Trợ lý Tin học 10'),
          badge('Lỗi kết nối', 'bad'),
          h('span', { class: 'chat-turn__time' }, nowTimeLabel())
        ),
        h('div', { class: 'chat-bubble chat-bubble--bot chat-bubble--warn' },
          h('p', { class: 'chat-md__p' }, 'Không gửi được tin nhắn. ' + (errMsg || 'Vui lòng thử lại.'))
        )
      )
    );
    $('chat-log').appendChild(turn);
    scrollToEnd();
  }

  /* ---------------- cập nhật ngữ cảnh & gợi ý ---------------- */

  function renderContext(force) {
    const ctx = context();
    const key = [ctx.bai, ctx.threadId, ctx.hasPlan, ctx.isDemo, ctx.minutes].join('|');
    if (!force && key === chat.lastCtxKey) return;
    chat.lastCtxKey = key;

    const lesson = findLesson(ctx.bai);
    let text = 'Phạm vi học liệu: Bài 16 → Bài ' + ctx.bai + (lesson && lesson.title ? ' (' + lesson.title + ')' : '');
    if (ctx.hasPlan) text += ' · Đang kết nối giáo án #' + ctx.threadId + ' (có thể sửa trực tiếp)';
    else if (ctx.isDemo) text += ' · Phiên Demo (chỉ hỏi đáp)';
    else text += ' · Chế độ hỏi đáp kiến thức';
    $('chat-context').textContent = text;

    const box = $('chat-suggestions');
    clear(box);
    suggestions(ctx).forEach((item) => {
      const icon = item.kind === 'edit' ? '✏️ ' : '💬 ';
      const cls = 'chat-suggest__chip' + (item.kind === 'edit' ? ' chat-suggest__chip--edit' : '');
      box.appendChild(h('button', {
        type: 'button',
        class: cls,
        disabled: chat.busy,
        onclick: () => send(item.text),
      }, icon + item.text));
    });

    if (!chat.hasUserTurns) {
      ensureWelcomeTurn();
    }
  }

  async function loadMode() {
    const chip = $('chat-mode');
    const dot = $('chat-status-dot');
    try {
      const data = await fetchJSON(API.health, 4000);
      const offline = !data || !data.llm || data.llm === 'offline';
      chip.className = 'chip ' + (offline ? 'chip--warn' : 'chip--info');
      chip.textContent = offline ? 'Offline · trích dẫn & đổi phút' : 'LLM: ' + data.llm;
      if (dot) dot.className = 'chat-status-dot ' + (offline ? 'is-offline' : 'is-online');
    } catch (_) {
      chip.className = 'chip chip--muted';
      chip.textContent = 'Chưa kết nối máy chủ';
      if (dot) dot.className = 'chat-status-dot';
    }
  }

  function autoResizeInput() {
    const input = $('chat-input');
    if (!input) return;
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 140) + 'px';
  }

  function resetConversation() {
    if (chat.busy) return;
    chat.history = [];
    chat.hasUserTurns = false;
    chat.welcomeEl = null;
    clear($('chat-log'));
    const clearBtn = $('chat-clear');
    if (clearBtn) clearBtn.hidden = true;
    ensureWelcomeTurn();
    const input = $('chat-input');
    if (input) input.focus();
  }

  /* ---------------- gửi tin nhắn ---------------- */

  async function send(text) {
    const message = String(text || '').trim();
    if (!message || chat.busy) return;
    const ctx = context();
    const firstWord = stripVN(message).trim().split(/\s+/)[0] || '';
    const isLikelyEdit = ctx.hasPlan && EDIT_HINT_RE.test(firstWord) && message.indexOf('?') === -1;

    chat.busy = true;
    $('chat-send').disabled = true;
    renderContext(true);

    addUserTurn(message);
    const pending = addTypingTurn(isLikelyEdit);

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
        const detail = data && data.detail
          ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail))
          : raw;
        throw new Error('Máy chủ báo lỗi ' + resp.status + ': ' + detail);
      }
      pending.remove();
      renderBotTurn(ctx, data || {});
      chat.history.push({ role: 'user', content: message });
      chat.history.push({ role: 'assistant', content: String((data && data.answer) || '').slice(0, 2000) });
      chat.history = chat.history.slice(-MAX_HISTORY * 2);
    } catch (err) {
      pending.remove();
      renderErrorTurn(err && err.message ? err.message : '');
    } finally {
      chat.busy = false;
      $('chat-send').disabled = false;
      renderContext(true);
    }
  }

  function init() {
    if (!$('chat-section')) return;
    const form = $('chat-form');
    const input = $('chat-input');
    const clearBtn = $('chat-clear');

    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const text = input.value;
      input.value = '';
      autoResizeInput();
      send(text);
    });

    input.addEventListener('input', autoResizeInput);
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        form.requestSubmit();
      }
    });

    if (clearBtn) {
      clearBtn.addEventListener('click', resetConversation);
    }

    $('lesson-select').addEventListener('change', () => renderContext(true));
    setInterval(() => renderContext(false), 1000);
    ensureWelcomeTurn();
    renderContext(true);
    loadMode();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
