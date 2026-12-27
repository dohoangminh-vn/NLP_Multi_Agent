/* Scoped AI Pedagogical Copilot */
import { apiFetch, confirmModal, copyText, escapeHtml, renderRichMarkdown, showToast } from './api.js';

const QUICK_PROMPTS = [
  { label: 'Giải thích cấu trúc bài đang mở', msg: '/giaithich Nhận xét phân bổ thời lượng và mức độ phân hóa của bài đang mở.' },
  { label: 'Tăng Luyện tập lên 20 phút', msg: '/suagiaoan tăng Luyện tập lên 20 phút' },
  { label: 'Sinh 2 câu hỏi bậc Phân tích', msg: '/tracnghiem Sinh 2 câu hỏi kiểm tra nhanh mức Phân tích kèm rubric' },
  { label: 'Tra cứu range() trong SGK', msg: '/hoidap Lệnh range(n) trả về những giá trị nào?' },
];

export async function renderChat(container, ctx, params = {}) {
  const isOnline = ctx.meta?.llm_mode === 'llm';
  let activeLessonId = params.lessonId || '';
  let targetBai = params.target_bai || 20;
  let threadId = null;

  container.innerHTML = `
    <div class="chat-layout">
      <aside class="card" style="display:flex;flex-direction:column;gap:10px;padding:16px;overflow:hidden">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <strong class="t-card">Hội thoại</strong>
          <button type="button" class="btn btn--primary btn--sm" id="chat-new">+ Mới</button>
        </div>
        <div id="chat-threads" style="flex:1;overflow-y:auto"></div>
      </aside>

      <section class="card chat-pane">
        <div class="chat-pane__head">
          <div>
            <h2 class="t-card">Trợ lý AI Tin học 10</h2>
            <p class="t-caption">Hỏi đáp học liệu, tinh chỉnh thời lượng, sinh câu hỏi theo thang Bloom &amp; kiểm định đúng phạm vi bài học.</p>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <select class="select" id="chat-bai" style="width:180px;min-height:34px">
              ${(ctx.meta?.lessons || []).map((l) => `<option value="${l.bai_so}" ${l.bai_so === targetBai ? 'selected' : ''}>Bài ${l.bai_so}</option>`).join('')}
            </select>
            <label style="display:inline-flex;align-items:center;gap:5px;font-size:12.5px"><input type="checkbox" id="chat-scope-all"> Mở rộng Bài 16–29</label>
            <span class="badge ${isOnline ? 'badge--ok' : 'badge--warn'}">${isOnline ? 'LLM Online' : 'Offline tất định'}</span>
          </div>
        </div>

        <div class="chat-messages" id="chat-messages">
          <div class="empty-state">
            <p class="t-card" style="color:var(--text-2)">Bạn cần trợ giúp thiết kế gì hôm nay?</p>
            <div class="chip-row" style="justify-content:center;max-width:640px">
              ${QUICK_PROMPTS.map((q) => `<button type="button" class="chip" data-qmsg="${escapeHtml(q.msg)}">${escapeHtml(q.label)}</button>`).join('')}
            </div>
          </div>
        </div>

        <div class="chat-composer">
          <div class="chat-composer__row">
            <textarea class="textarea" id="chat-input" rows="1" placeholder="Nhập câu hỏi hoặc lệnh (/hoidap, /giaithich, /suagiaoan, /sinhbaitap, /tracnghiem)…"></textarea>
            <button type="button" class="btn btn--primary" id="chat-send">Gửi</button>
          </div>
          ${activeLessonId ? `<div class="t-caption">Đang gắn ngữ cảnh kế hoạch bài dạy: <code>${escapeHtml(activeLessonId)}</code></div>` : ''}
        </div>
      </section>
    </div>
  `;

  const msgBox = container.querySelector('#chat-messages');
  const threadList = container.querySelector('#chat-threads');

  const shortSource = (docName) => {
    const d = String(docName || '').toLowerCase();
    if (d.includes('sbt') || d.includes('bài tập')) return 'SBT';
    if (d.includes('chương trình') || d.includes('gdpt')) return 'CT 2018';
    return 'SGK';
  };

  const renderMsg = (m, msgIdx) => {
    const isUser = m.role === 'user';
    let extra = '';
    if (!isUser && m.citations?.length) {
      const seen = new Set();
      const chips = m.citations.filter((c) => {
        const k = `${shortSource(c.doc_name)}_${c.page_number}`;
        if (seen.has(k)) return false;
        seen.add(k);
        return true;
      });
      extra += `<div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:8px">${chips.map((c) => `<span class="badge badge--neutral">${shortSource(c.doc_name)} tr.${c.page_number}</span>`).join('')}</div>`;
    }
    if (!isUser && m.generated_quiz?.questions?.length) {
      const qText = m.generated_quiz.questions.map((q, i) => `${i + 1}. [${q.bloom_level}] ${q.question}\n   Rubric: ${q.rubric || ''}\n   Đáp án: ${q.answer}`).join('\n\n');
      extra += `
        <div class="diff-note" style="margin-top:10px" data-quiz-card="${msgIdx}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
            <strong>${escapeHtml(m.generated_quiz.title)}</strong>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn btn--secondary btn--sm" data-toggle-ans="${msgIdx}">Hiện đáp án &amp; rubric</button>
              <button type="button" class="btn btn--secondary btn--sm" data-copy="${escapeHtml(qText)}">Sao chép</button>
            </div>
          </div>
          ${m.generated_quiz.questions.map((q, i) => `
            <div style="font-size:13px;padding:8px 10px;background:var(--surface);border:1px solid var(--border);border-radius:8px;margin-bottom:8px">
              <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px">
                <strong>Câu ${i + 1}:</strong>
                <span class="badge badge--ai">${escapeHtml(q.bloom_level || '')}</span>
                ${q.points ? `<span class="badge badge--neutral">${q.points}đ</span>` : ''}
              </div>
              <div>${renderRichMarkdown(q.question)}</div>
              ${q.options?.length ? `<ul style="margin:6px 0 0 18px;padding:0">${q.options.map((o) => `<li>${renderRichMarkdown(o)}</li>`).join('')}</ul>` : ''}
              <div class="quiz-ans-${msgIdx}" hidden style="margin-top:8px;padding-top:8px;border-top:1px dashed var(--border);font-size:12.5px">
                ${q.answer ? `<div><strong>Đáp án gợi ý:</strong> ${renderRichMarkdown(q.answer)}</div>` : ''}
                ${q.rubric ? `<div style="margin-top:4px;color:var(--ok)"><strong>Rubric:</strong> ${renderRichMarkdown(q.rubric)}</div>` : ''}
                ${q.explanation ? `<div class="t-caption" style="margin-top:3px"><strong>Giải thích:</strong> ${renderRichMarkdown(String(q.explanation).replace(/\s+-\s+/g, '\n- '))}</div>` : ''}
              </div>
            </div>
          `).join('')}
        </div>
      `;
    }
    return `<div class="chat-bubble ${isUser ? 'chat-bubble--user' : 'chat-bubble--ai'}" style="max-width:90%">${isUser ? escapeHtml(m.content) : renderRichMarkdown(m.content)}${extra}</div>`;
  };

  const renderMessages = (msgs) => {
    if (!msgs?.length) {
      msgBox.innerHTML = `<div class="empty-state"><p>Bắt đầu cuộc hội thoại mới hoặc chọn gợi ý phía dưới.</p><div class="chip-row" style="justify-content:center">${QUICK_PROMPTS.map((q) => `<button type="button" class="chip" data-qmsg="${escapeHtml(q.msg)}">${escapeHtml(q.label)}</button>`).join('')}</div></div>`;
      bindQuickChips();
      return;
    }
    msgBox.innerHTML = msgs.map((m, i) => renderMsg(m, i)).join('');
    msgBox.querySelectorAll('[data-toggle-ans]').forEach((b) => {
      b.addEventListener('click', () => {
        const idx = b.getAttribute('data-toggle-ans');
        const els = msgBox.querySelectorAll(`.quiz-ans-${idx}`);
        const show = els[0]?.hidden;
        els.forEach((el) => { el.hidden = !show; });
        b.textContent = show ? 'Ẩn đáp án & rubric' : 'Hiện đáp án & rubric';
      });
    });
    msgBox.querySelectorAll('[data-copy]').forEach((b) => {
      b.addEventListener('click', () => copyText(b.getAttribute('data-copy'), 'Đã sao chép câu hỏi'));
    });
    msgBox.scrollTop = msgBox.scrollHeight;
  };

  const loadThreads = async () => {
    const data = await apiFetch('/api/chat/threads');
    const items = data.items || [];
    if (!items.length) {
      threadList.innerHTML = `<p class="t-caption muted" style="padding:8px">Chưa có lịch sử hội thoại.</p>`;
      return;
    }
    threadList.innerHTML = items.map((t) => `
      <div class="list-row list-row--clickable ${t.id === threadId ? 'is-active' : ''}" style="padding:9px 10px;border-color:${t.id === threadId ? 'var(--primary)' : 'var(--border)'}" data-tid="${escapeHtml(t.id)}">
        <div class="list-row__main">
          <div class="list-row__title" style="font-size:13px">${escapeHtml(t.title)}</div>
          <div class="t-caption">Bài ${t.target_bai} · ${t.message_count} tin</div>
        </div>
        <button type="button" class="icon-btn" style="width:26px;height:26px;border:none;color:var(--text-3)" data-del-tid="${escapeHtml(t.id)}" aria-label="Xóa">×</button>
      </div>
    `).join('');
    threadList.querySelectorAll('[data-tid]').forEach((row) => {
      row.addEventListener('click', async (e) => {
        if (e.target.closest('[data-del-tid]')) return;
        threadId = row.getAttribute('data-tid');
        const detail = await apiFetch(`/api/chat/threads/${threadId}`);
        renderMessages(detail.messages);
        loadThreads();
      });
    });
    threadList.querySelectorAll('[data-del-tid]').forEach((btn) => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const ok = await confirmModal({ title: 'Xóa hội thoại?', message: 'Xóa lịch sử trò chuyện này?', confirmLabel: 'Xóa', danger: true });
        if (!ok) return;
        const id = btn.getAttribute('data-del-tid');
        await apiFetch(`/api/chat/threads/${id}`, { method: 'DELETE' });
        if (threadId === id) { threadId = null; renderMessages([]); }
        loadThreads();
      });
    });
  };

  const send = async (overrideMsg = null) => {
    const inp = container.querySelector('#chat-input');
    const message = (overrideMsg ?? inp.value).trim();
    if (!message) return;
    inp.value = '';
    const sendBtn = container.querySelector('#chat-send');
    sendBtn.disabled = true;
    sendBtn.innerHTML = '<span class="spinner"></span>';
    try {
      const res = await apiFetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message,
          chat_thread_id: threadId,
          target_bai: Number(container.querySelector('#chat-bai').value),
          lesson_id: activeLessonId || null,
          scope_all: container.querySelector('#chat-scope-all').checked,
        }),
      });
      threadId = res.chat_thread_id;
      const detail = await apiFetch(`/api/chat/threads/${threadId}`);
      renderMessages(detail.messages);
      await loadThreads();
      if (res.intent === 'edit' && res.ok) showToast('ok', 'Đã cập nhật kế hoạch bài dạy', 'Mở lại Lịch sử hoặc Soạn giáo án để xem.');
    } catch (err) {
      showToast('error', 'Gửi tin nhắn thất bại', err.message);
    } finally {
      sendBtn.disabled = false;
      sendBtn.textContent = 'Gửi';
    }
  };

  const bindQuickChips = () => {
    msgBox.querySelectorAll('[data-qmsg]').forEach((c) => {
      c.addEventListener('click', () => send(c.getAttribute('data-qmsg')));
    });
  };

  bindQuickChips();
  container.querySelector('#chat-send').addEventListener('click', () => send());
  container.querySelector('#chat-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
  });
  container.querySelector('#chat-new').addEventListener('click', () => {
    threadId = null;
    renderMessages([]);
    loadThreads();
  });

  await loadThreads();
}
