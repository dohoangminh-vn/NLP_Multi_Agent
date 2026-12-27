/* AI-First Overview Dashboard (inspired by hoctap.space/tong-quan & EduAssist mockup) */
import { apiFetch, escapeHtml, formatDate, showToast } from './api.js';

const STARTER_CHIPS = [
  'Soạn Bài 20 vòng lặp for 45p cho lớp 10A3 cần tăng hỗ trợ',
  'Thiết kế Bài 19 rẽ nhánh if 90p cho lớp 10A1 đại trà',
  'Soạn Bài 26 hàm trong Python 45p thực hành cho lớp 10Chuyên',
  'Tải tài liệu PDF để soạn kế hoạch bài dạy tổng quát',
];

function parseQuickPrompt(text, meta) {
  const lower = text.toLowerCase();
  if (lower.includes('pdf') && !/bài\s*\d+/.test(lower)) {
    return { route: 'materials' };
  }
  const baiMatch = text.match(/bài\s*(\d{1,2})/i);
  const target_bai = baiMatch ? Math.min(29, Math.max(16, Number(baiMatch[1]))) : 20;
  let scope_mode = '45m_theory';
  if (lower.includes('90') || lower.includes('2 tiết') || lower.includes('trọn bài')) scope_mode = '90m_full';
  else if (lower.includes('thực hành')) scope_mode = '45m_practice';

  const profiles = meta?.profiles || [];
  let profile = profiles.find((p) => lower.includes(p.name.split('—')[0].trim().toLowerCase()));
  if (!profile && (lower.includes('yếu') || lower.includes('hỗ trợ') || lower.includes('cơ bản'))) {
    profile = profiles.find((p) => p.basic_ratio >= 0.45);
  } else if (!profile && (lower.includes('chuyên') || lower.includes('nâng cao') || lower.includes('giỏi'))) {
    profile = profiles.find((p) => p.advanced_ratio >= 0.35);
  }
  return { route: 'planner', prefill: { target_bai, scope_mode, profileId: profile?.id || '' } };
}

export async function renderDashboard(container, ctx) {
  container.innerHTML = `
    <div class="hero-header">
      <h2 class="t-page">Xin chào, thầy/cô!</h2>
      <p class="t-body" style="color:var(--text-2)">Không gian Multi-Agent hỗ trợ thiết kế kế hoạch bài dạy bám sát giáo trình, Chương trình GDPT 2018 và tối ưu theo trình độ phân hóa lớp học.</p>
    </div>

    <section class="card card--ai">
      <div class="ai-hero-box">
        <div class="ai-hero-box__head">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3l1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2z"/></svg>
          <span>Trợ lý thiết kế hoạt động giảng dạy AI</span>
        </div>
        <div class="ai-hero-composer">
          <textarea id="dash-ai-input" rows="2" placeholder="Ví dụ: Soạn Bài 20 vòng lặp for 45 phút cho lớp 10A3 cần tăng hỗ trợ…"></textarea>
          <button type="button" class="btn btn--ai" id="dash-ai-submit">
            <span>Bắt đầu</span>
            <svg viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg>
          </button>
        </div>
        <div class="chip-row">
          ${STARTER_CHIPS.map((c) => `<button type="button" class="chip" data-chip="${escapeHtml(c)}">${escapeHtml(c)}</button>`).join('')}
        </div>
      </div>
    </section>

    <section class="grid-4" id="dash-kpi-grid">
      <div class="card kpi-card"><div class="skeleton" style="width:60%"></div><div class="skeleton" style="height:32px;width:40%"></div></div>
      <div class="card kpi-card"><div class="skeleton" style="width:60%"></div><div class="skeleton" style="height:32px;width:40%"></div></div>
      <div class="card kpi-card"><div class="skeleton" style="width:60%"></div><div class="skeleton" style="height:32px;width:40%"></div></div>
      <div class="card kpi-card"><div class="skeleton" style="width:60%"></div><div class="skeleton" style="height:32px;width:40%"></div></div>
    </section>

    <section class="grid-4">
      <button type="button" class="card list-row--clickable" style="text-align:left;cursor:pointer" data-go="planner">
        <div class="kpi-card__icon" style="background:var(--primary-soft);color:var(--primary);margin-bottom:10px">
          <svg viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/></svg>
        </div>
        <div class="t-card">Soạn giáo án</div>
        <div class="t-caption" style="margin-top:3px">Thiết kế 4 hoạt động &amp; 3 phiếu phân hóa</div>
      </button>
      <button type="button" class="card list-row--clickable" style="text-align:left;cursor:pointer" data-go="materials">
        <div class="kpi-card__icon" style="background:var(--warn-soft);color:var(--warn);margin-bottom:10px">
          <svg viewBox="0 0 24 24"><path d="M4 19.5A2.5 2.5 0 016.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 014 19.5v-15A2.5 2.5 0 016.5 2z"/></svg>
        </div>
        <div class="t-card">Kho học liệu PDF</div>
        <div class="t-caption" style="margin-top:3px">Kiểm tra SGK, hình ảnh &amp; nạp PDF mới</div>
      </button>
      <button type="button" class="card list-row--clickable" style="text-align:left;cursor:pointer" data-go="profiles">
        <div class="kpi-card__icon" style="background:var(--ok-soft);color:var(--ok);margin-bottom:10px">
          <svg viewBox="0 0 24 24"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0113 0"/></svg>
        </div>
        <div class="t-card">Hồ sơ lớp học</div>
        <div class="t-caption" style="margin-top:3px">Cấu hình tỉ lệ 3 nhóm &amp; mục tiêu Bloom</div>
      </button>
      <button type="button" class="card list-row--clickable" style="text-align:left;cursor:pointer" data-go="history">
        <div class="kpi-card__icon" style="background:var(--ai-soft);color:var(--ai);margin-bottom:10px">
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>
        </div>
        <div class="t-card">Lịch sử giáo án</div>
        <div class="t-caption" style="margin-top:3px">Tra cứu, so sánh phiên bản &amp; xuất Word</div>
      </button>
    </section>

    <section class="grid-2-asym">
      <div class="card">
        <div class="card__head">
          <h3 class="t-section">Kế hoạch bài dạy gần đây</h3>
          <button type="button" class="btn btn--ghost btn--sm" data-go="history">Xem tất cả</button>
        </div>
        <div id="dash-recent-lessons"><div class="skeleton"></div></div>
      </div>

      <div class="card">
        <div class="card__head">
          <h3 class="t-section">Tác vụ AI gần đây</h3>
          <span class="badge badge--neutral">Nhật ký thực thi</span>
        </div>
        <div id="dash-recent-logs"><div class="skeleton"></div></div>
      </div>
    </section>
  `;

  container.querySelectorAll('[data-go]').forEach((el) => {
    el.addEventListener('click', () => ctx.navigate(el.getAttribute('data-go')));
  });
  const submit = () => {
    const val = container.querySelector('#dash-ai-input').value.trim();
    if (!val) {
      showToast('warn', 'Chưa nhập yêu cầu', 'Chọn nhanh một gợi ý hoặc gõ tên bài học.');
      return;
    }
    const parsed = parseQuickPrompt(val, ctx.meta);
    ctx.navigate(parsed.route, parsed.prefill);
  };
  container.querySelector('#dash-ai-submit').addEventListener('click', submit);
  container.querySelector('#dash-ai-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  });
  container.querySelectorAll('[data-chip]').forEach((chip) => {
    chip.addEventListener('click', () => {
      container.querySelector('#dash-ai-input').value = chip.getAttribute('data-chip');
      submit();
    });
  });

  try {
    const data = await apiFetch('/api/dashboard/summary');
    const passRate = data.total_lessons ? Math.round((data.passed_lessons / data.total_lessons) * 100) : 0;
    const bloomPct = data.total_lessons ? Math.round(data.avg_bloom_alignment * 100) : 0;
    container.querySelector('#dash-kpi-grid').innerHTML = `
      <div class="card kpi-card">
        <div class="kpi-card__top"><span class="t-label">Kế hoạch bài dạy</span><span class="badge badge--primary">Đã lưu</span></div>
        <div class="kpi-card__val">${data.total_lessons}</div>
        <div class="t-caption">${data.passed_lessons} bản đạt toàn bộ kiểm định</div>
      </div>
      <div class="card kpi-card">
        <div class="kpi-card__top"><span class="t-label">Bloom Alignment TB</span><span class="badge badge--ai">6 bậc</span></div>
        <div class="kpi-card__val">${data.total_lessons ? bloomPct + '%' : '—'}</div>
        <div class="t-caption">Độ khớp phân bố Bloom với hồ sơ lớp</div>
      </div>
      <div class="card kpi-card">
        <div class="kpi-card__top"><span class="t-label">Tỉ lệ đạt kiểm định</span><span class="badge badge--ok">AST + Sandbox</span></div>
        <div class="kpi-card__val">${data.total_lessons ? passRate + '%' : '—'}</div>
        <div class="t-caption">Số liệu tính từ lịch sử thực thi thật</div>
      </div>
      <div class="card kpi-card">
        <div class="kpi-card__top"><span class="t-label">Học liệu PDF</span><span class="badge badge--warn">Đa phương thức</span></div>
        <div class="kpi-card__val">${data.materials_count}</div>
        <div class="t-caption">${data.total_profiles} hồ sơ lớp học sẵn sàng</div>
      </div>
    `;

    const lessonsBox = container.querySelector('#dash-recent-lessons');
    if (!data.recent_lessons?.length) {
      lessonsBox.innerHTML = `<div class="empty-state"><p>Chưa có kế hoạch bài dạy nào được lưu.</p><button type="button" class="btn btn--primary btn--sm" id="dash-empty-cta">Soạn bài đầu tiên</button></div>`;
      lessonsBox.querySelector('#dash-empty-cta')?.addEventListener('click', () => ctx.navigate('planner'));
    } else {
      lessonsBox.innerHTML = data.recent_lessons
        .map((l) => `
          <div class="list-row list-row--clickable" data-open-lesson="${escapeHtml(l.id)}">
            <div class="list-row__main">
              <div class="list-row__title">${l.bai_so ? `Bài ${l.bai_so}: ` : ''}${escapeHtml(l.lesson_title)}</div>
              <div class="list-row__meta">
                <span>${escapeHtml(l.class_profile_name || 'Tùy chỉnh')}</span>
                <span>·</span>
                <span>v${l.version}</span>
                <span>·</span>
                <span>${formatDate(l.created_at)}</span>
              </div>
            </div>
            <div style="display:flex;align-items:center;gap:6px">
              <span class="badge badge--ai">Bloom ${Math.round((l.bloom_alignment || 0) * 100)}%</span>
              <span class="badge ${l.status === 'PASS' ? 'badge--ok' : 'badge--warn'}">${l.status === 'PASS' ? 'Đạt' : 'Cảnh báo'}</span>
            </div>
          </div>
        `)
        .join('');
      lessonsBox.querySelectorAll('[data-open-lesson]').forEach((row) => {
        row.addEventListener('click', () => ctx.navigate('planner', { openLessonId: row.getAttribute('data-open-lesson') }));
      });
    }

    const logsBox = container.querySelector('#dash-recent-logs');
    if (!data.recent_ai_tasks?.length) {
      logsBox.innerHTML = `<div class="empty-state" style="padding:24px"><p class="t-caption">Chưa có tác vụ AI nào được ghi nhận.</p></div>`;
    } else {
      const typeLabel = { lesson_plan: 'Soạn giáo án', pdf_ingest: 'Xử lý PDF', ai_chat: 'Trợ lý AI' };
      logsBox.innerHTML = data.recent_ai_tasks
        .map((log) => `
          <div class="list-row">
            <div class="list-row__main">
              <div class="list-row__meta" style="margin-bottom:2px">
                <span class="badge badge--primary">${escapeHtml(typeLabel[log.task_type] || log.task_type)}</span>
                <span>${formatDate(log.created_at)}</span>
              </div>
              <div class="t-body" style="font-size:13px;word-break:break-word">${escapeHtml(log.summary)}</div>
            </div>
          </div>
        `)
        .join('');
    }
  } catch (err) {
    showToast('error', 'Không tải được tổng quan', err.message);
  }
}
