/* Standalone Lesson History page with search, filter, versioning, open, DOCX export & delete confirmation */
import { apiFetch, confirmModal, escapeHtml, formatDate, showToast } from './api.js';

export async function renderHistory(container, ctx) {
  container.innerHTML = `
    <div class="card">
      <div class="card__head">
        <div>
          <h2 class="t-section">Lịch sử kế hoạch bài dạy</h2>
          <p class="t-caption">Tách biệt hoàn toàn khỏi cấu hình soạn thảo; theo dõi các phiên bản (v1, v2…) và xuất Word bất cứ lúc nào.</p>
        </div>
        <button type="button" class="btn btn--secondary btn--sm" id="hist-refresh">
          <svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 11-2.64-6.36L21 8"/><path d="M21 3v5h-5"/></svg>
          <span>Làm mới</span>
        </button>
      </div>

      <div class="grid-4" style="margin-bottom:16px">
        <input class="input" id="hist-search" placeholder="Tìm theo tên bài học hoặc lớp…">
        <select class="select" id="hist-bai">
          <option value="">Tất cả bài học</option>
          ${(ctx.meta?.lessons || []).map((l) => `<option value="${l.bai_so}">Bài ${l.bai_so}: ${escapeHtml(l.title)}</option>`).join('')}
          <option value="0">Tài liệu PDF tải lên</option>
        </select>
        <select class="select" id="hist-status">
          <option value="">Tất cả trạng thái</option>
          <option value="PASS">Đạt kiểm định</option>
          <option value="WARN">Có cảnh báo</option>
        </select>
        <input class="input" type="date" id="hist-date" aria-label="Lọc từ ngày">
      </div>

      <div id="hist-list"><div class="skeleton" style="height:64px"></div></div>
    </div>
  `;

  const listEl = container.querySelector('#hist-list');
  const refreshBtn = container.querySelector('#hist-refresh');

  const load = async (notify = false) => {
    refreshBtn.disabled = true;
    const orig = refreshBtn.innerHTML;
    refreshBtn.innerHTML = `<span class="spinner"></span><span>Đang tải…</span>`;
    listEl.innerHTML = `<div class="skeleton" style="height:56px;margin-bottom:10px"></div><div class="skeleton" style="height:56px"></div>`;
    try {
      const qs = new URLSearchParams();
      const s = container.querySelector('#hist-search').value.trim();
      const b = container.querySelector('#hist-bai').value;
      const st = container.querySelector('#hist-status').value;
      const df = container.querySelector('#hist-date').value;
      if (s) qs.set('search', s);
      if (b !== '') qs.set('bai', b);
      if (st) qs.set('status', st);
      if (df) qs.set('date_from', df);
      const data = await apiFetch(`/api/lessons?${qs.toString()}`);
      const items = data.items || [];
      const scopeLabel = (m) => ({ '45m_theory': '45p Lý thuyết', '45m_practice': '45p Thực hành', '90m_full': '90p Trọn bài' }[m] || m);
      if (!items.length) {
        listEl.innerHTML = `
          <div class="empty-state">
            <p class="t-card" style="color:var(--text-2)">Chưa có kế hoạch bài dạy nào phù hợp</p>
            <p class="t-caption">Thử đổi bộ lọc hoặc bắt đầu thiết kế bài dạy mới.</p>
            <button type="button" class="btn btn--primary btn--sm" id="hist-go-plan">Soạn giáo án mới</button>
          </div>
        `;
        listEl.querySelector('#hist-go-plan')?.addEventListener('click', () => ctx.navigate('planner'));
      } else {
        listEl.innerHTML = `
          <div style="overflow-x:auto">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Bài dạy &amp; Chủ đề</th>
                  <th>Hồ sơ lớp</th>
                  <th>Phiên bản</th>
                  <th>Bloom / YCCĐ</th>
                  <th>Trạng thái</th>
                  <th>Thời gian tạo</th>
                  <th style="min-width:240px;white-space:nowrap">Thao tác</th>
                </tr>
              </thead>
              <tbody>
                ${items.map((it) => `
                  <tr>
                    <td><strong>${it.bai_so ? `Bài ${it.bai_so}: ` : ''}${escapeHtml(it.lesson_title)}</strong><div class="t-caption">${escapeHtml(scopeLabel(it.scope_mode))}</div></td>
                    <td>${escapeHtml(it.class_profile_name || 'Tùy chỉnh')}</td>
                    <td><span class="badge badge--neutral">v${it.version}</span></td>
                    <td>
                      <span class="badge badge--ai">Bloom ${Math.round((it.bloom_alignment || 0) * 100)}%</span>
                      <span class="badge badge--primary" style="margin-left:4px">YCCĐ ${Math.round((it.yccd_coverage || 0) * 100)}%</span>
                    </td>
                    <td><span class="badge ${it.status === 'PASS' ? 'badge--ok' : 'badge--warn'}">${it.status === 'PASS' ? 'Đạt' : 'Cảnh báo'}</span></td>
                    <td class="t-caption">${formatDate(it.created_at)}</td>
                    <td style="white-space:nowrap">
                      <div style="display:flex;gap:6px;flex-wrap:nowrap">
                        <button type="button" class="btn btn--primary btn--sm" data-open="${escapeHtml(it.id)}">Mở xem</button>
                        <a class="btn btn--secondary btn--sm" href="/api/lesson/${encodeURIComponent(it.id)}/export?format=docx">DOCX</a>
                        <button type="button" class="btn btn--ghost btn--sm" style="color:var(--danger)" data-del="${escapeHtml(it.id)}" data-title="${escapeHtml(it.lesson_title)}">Xóa</button>
                      </div>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        `;
        listEl.querySelectorAll('[data-open]').forEach((btn) => {
          btn.addEventListener('click', () => ctx.navigate('planner', { openLessonId: btn.getAttribute('data-open') }));
        });
        listEl.querySelectorAll('[data-del]').forEach((btn) => {
          btn.addEventListener('click', async () => {
            const ok = await confirmModal({
              title: 'Xóa kế hoạch bài dạy?',
              message: `Bạn có chắc chắn muốn xóa vĩnh viễn "${btn.getAttribute('data-title')}" khỏi lịch sử không?`,
              confirmLabel: 'Xóa',
              danger: true,
            });
            if (!ok) return;
            try {
              await apiFetch(`/api/lessons/${encodeURIComponent(btn.getAttribute('data-del'))}`, { method: 'DELETE' });
              showToast('ok', 'Đã xóa kế hoạch bài dạy');
              load(false);
            } catch (err) {
              showToast('error', 'Xóa thất bại', err.message);
            }
          });
        });
      }
      if (notify) showToast('ok', 'Đã làm mới danh sách', `Hiện có ${items.length} bản ghi.`);
    } catch (err) {
      listEl.innerHTML = `<div class="empty-state"><p style="color:var(--danger)">Không tải được lịch sử: ${escapeHtml(err.message)}</p></div>`;
      showToast('error', 'Lỗi tải dữ liệu', err.message);
    } finally {
      refreshBtn.disabled = false;
      refreshBtn.innerHTML = orig;
    }
  };

  refreshBtn.addEventListener('click', () => load(true));
  ['#hist-search', '#hist-bai', '#hist-status', '#hist-date'].forEach((sel) => {
    container.querySelector(sel).addEventListener(sel === '#hist-search' ? 'input' : 'change', () => load(false));
  });
  await load(false);
}
