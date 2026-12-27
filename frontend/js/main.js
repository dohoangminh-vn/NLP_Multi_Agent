/* App Shell Router, Collapsible Sidebar, Settings Modal & Contextual Quick Help */
import { apiFetch, escapeHtml, openDrawer, openModal, showToast } from './api.js';
import { renderChat } from './chat.js';
import { renderDashboard } from './dashboard.js';
import { getQuickHelpHtml, renderGuide } from './guide.js';
import { renderHistory } from './history.js';
import { renderMaterials } from './materials.js';
import { renderPlanner } from './planner.js';
import { renderProfiles } from './profiles.js';

const ROUTES = {
  dashboard: { title: 'Tổng quan', crumb: 'Không gian giảng dạy · Tổng quan', render: renderDashboard },
  planner: { title: 'Soạn giáo án', crumb: 'Không gian giảng dạy · Thiết kế hoạt động phân hóa', render: renderPlanner },
  history: { title: 'Lịch sử giáo án', crumb: 'Không gian giảng dạy · Phiên bản & Lưu trữ', render: renderHistory },
  materials: { title: 'Kho học liệu PDF', crumb: 'Không gian giảng dạy · Xử lý PDF & SGK', render: renderMaterials },
  profiles: { title: 'Hồ sơ lớp học', crumb: 'Không gian giảng dạy · Cơ cấu phân hóa & Bloom', render: renderProfiles },
  chat: { title: 'Trợ lý AI', crumb: 'Không gian giảng dạy · Hỏi đáp & Tinh chỉnh', render: renderChat },
  guide: { title: 'Hướng dẫn sử dụng', crumb: 'Hỗ trợ · Trung tâm hướng dẫn', render: renderGuide },
};

let currentRoute = 'dashboard';
const ctx = {
  meta: null,
  async reloadMeta() {
    ctx.meta = await apiFetch('/api/meta');
    const badge = document.getElementById('llm-status-badge');
    if (badge) {
      if (ctx.meta.llm_mode === 'llm') {
        badge.className = 'badge badge--ok';
        badge.textContent = 'LLM Online';
        badge.title = `Mô hình đang dùng: ${ctx.meta.llm_model || ''}`;
      } else {
        badge.className = 'badge badge--warn';
        badge.textContent = 'Offline Mode';
        badge.title = 'Chưa cấu hình LLM_MODEL — chạy Offline (Deterministic, $0 API cost)';
      }
    }
  },
  async navigate(route, params = {}) {
    if (!ROUTES[route]) route = 'dashboard';
    currentRoute = route;
    const shell = document.getElementById('app-shell');
    shell?.classList.remove('is-mobile-open');

    document.querySelectorAll('.nav-item[data-route]').forEach((btn) => {
      btn.classList.toggle('is-active', btn.getAttribute('data-route') === route);
    });
    const def = ROUTES[route];
    document.getElementById('topbar-title').textContent = def.title;
    document.getElementById('topbar-crumb').textContent = def.crumb;
    window.location.hash = route;

    const view = document.getElementById('app-view');
    view.innerHTML = `<div class="card"><div class="skeleton" style="height:28px;width:40%;margin-bottom:12px"></div><div class="skeleton" style="height:120px"></div></div>`;
    try {
      await def.render(view, ctx, params);
    } catch (err) {
      view.innerHTML = `<div class="card empty-state"><p style="color:var(--danger)">Không hiển thị được trang: ${escapeHtml(err.message)}</p></div>`;
      showToast('error', 'Lỗi hiển thị trang', err.message);
    }
  },
};

function openSettingsModal() {
  const st = ctx.meta?.settings || {};
  openModal({
    title: 'Cài đặt thông tin giáo án (xuất Word)',
    bodyHtml: `
      <p class="t-caption" style="margin-bottom:12px">Thông tin này được tự động điền vào phần đầu hành chính khi xuất Kế hoạch bài dạy định dạng Word (.docx).</p>
      <div class="field"><label for="st-school">Tên trường</label><input class="input" id="st-school" value="${escapeHtml(st.school_name || '')}" placeholder="VD: Trường THPT …"></div>
      <div class="field"><label for="st-dept">Tổ chuyên môn</label><input class="input" id="st-dept" value="${escapeHtml(st.department_name || 'Tin học')}"></div>
      <div class="field"><label for="st-teacher">Họ và tên giáo viên</label><input class="input" id="st-teacher" value="${escapeHtml(st.teacher_name || '')}" placeholder="VD: Nguyễn Văn A"></div>
    `,
    actions: [
      { label: 'Hủy', cls: 'btn--secondary' },
      {
        label: 'Lưu cài đặt',
        cls: 'btn--primary',
        onClick: async (bd, close) => {
          try {
            const updated = await apiFetch('/api/settings', {
              method: 'PATCH',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                school_name: bd.querySelector('#st-school').value.trim(),
                department_name: bd.querySelector('#st-dept').value.trim() || 'Tin học',
                teacher_name: bd.querySelector('#st-teacher').value.trim(),
              }),
            });
            if (ctx.meta) ctx.meta.settings = updated;
            showToast('ok', 'Đã lưu cài đặt giáo án');
            close();
          } catch (err) {
            showToast('error', 'Lưu thất bại', err.message);
          }
          return false;
        },
      },
    ],
  });
}

async function boot() {
  const shell = document.getElementById('app-shell');
  document.getElementById('btn-toggle-sidebar').addEventListener('click', () => {
    if (window.innerWidth <= 768) {
      shell.classList.toggle('is-mobile-open');
    } else {
      shell.classList.toggle('is-collapsed');
    }
  });
  document.getElementById('mobile-overlay').addEventListener('click', () => shell.classList.remove('is-mobile-open'));
  document.querySelectorAll('[data-route]').forEach((el) => {
    el.addEventListener('click', (e) => {
      e.preventDefault();
      ctx.navigate(el.getAttribute('data-route'));
    });
  });
  document.getElementById('btn-open-settings').addEventListener('click', openSettingsModal);
  document.getElementById('btn-quick-help').addEventListener('click', () => {
    openDrawer({ title: 'Hướng dẫn nhanh', bodyHtml: getQuickHelpHtml(currentRoute) });
  });

  try {
    await ctx.reloadMeta();
  } catch (err) {
    const badge = document.getElementById('llm-status-badge');
    if (badge) { badge.className = 'badge badge--danger'; badge.textContent = 'Mất kết nối máy chủ'; }
    showToast('error', 'Không kết nối được backend', err.message);
  }

  const parseHash = () => window.location.hash.replace(/^#\/?/, '').trim();
  window.addEventListener('hashchange', () => {
    const r = parseHash();
    if (ROUTES[r] && r !== currentRoute) ctx.navigate(r);
  });
  const initialHash = parseHash();
  await ctx.navigate(ROUTES[initialHash] ? initialHash : 'dashboard');
}

boot();
