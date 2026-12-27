/* Class Differentiation Profiles (Memory for Class & Bloom Profiler) */
import { apiFetch, confirmModal, escapeHtml, openModal, showToast } from './api.js';
import { renderSingleBloomBarSVG } from './charts.js';

export async function renderProfiles(container, ctx) {
  container.innerHTML = `
    <div class="card__head" style="margin-bottom:0">
      <div>
        <h2 class="t-section">Hồ sơ lớp học phân hóa</h2>
        <p class="t-caption">Lưu sẵn cơ cấu trình độ 3 nhóm và điều kiện phòng máy để tái sử dụng nhanh; biểu đồ thể hiện phân bố Bloom mục tiêu của từng lớp.</p>
      </div>
      <div style="display:flex;gap:8px">
        <button type="button" class="btn btn--secondary btn--sm" id="prof-refresh">Làm mới</button>
        <button type="button" class="btn btn--primary btn--sm" id="prof-add">+ Thêm hồ sơ lớp</button>
      </div>
    </div>
    <div class="grid-3" id="prof-grid"><div class="skeleton" style="height:220px"></div></div>
  `;

  const grid = container.querySelector('#prof-grid');

  const openEditor = (existing = null) => {
    const b = Math.round((existing?.basic_ratio ?? 0.3) * 100);
    const s = Math.round((existing?.standard_ratio ?? 0.5) * 100);
    const a = 100 - b - s;
    openModal({
      title: existing ? 'Chỉnh sửa hồ sơ lớp' : 'Thêm hồ sơ lớp mới',
      bodyHtml: `
        <div class="field"><label>Tên lớp / Hồ sơ</label><input class="input" id="m-p-name" value="${escapeHtml(existing?.name || '')}" placeholder="VD: 10A2 — Khá giỏi"></div>
        <div class="grid-3">
          <div class="field"><label>Cơ bản (%)</label><input class="input" type="number" min="0" max="100" id="m-p-b" value="${b}"></div>
          <div class="field"><label>Đạt chuẩn (%)</label><input class="input" type="number" min="0" max="100" id="m-p-s" value="${s}"></div>
          <div class="field"><label>Nâng cao (%)</label><input class="input" type="number" min="0" max="100" id="m-p-a" value="${a}"></div>
        </div>
        <div class="field"><label>Điều kiện phòng máy / thiết bị</label><input class="input" id="m-p-lab" value="${escapeHtml(existing?.lab_constraints || 'Phòng máy 2 HS/1 máy, có máy chiếu')}"></div>
        <div class="field"><label>Ghi chú sư phạm</label><textarea class="textarea" id="m-p-notes" style="min-height:68px">${escapeHtml(existing?.notes || '')}</textarea></div>
        <label style="display:flex;align-items:center;gap:8px;font-size:13px"><input type="checkbox" id="m-p-def" ${existing?.is_default ? 'checked' : ''}> Đặt làm hồ sơ mặc định</label>
      `,
      actions: [
        { label: 'Hủy', cls: 'btn--secondary' },
        {
          label: existing ? 'Lưu thay đổi' : 'Tạo hồ sơ',
          cls: 'btn--primary',
          onClick: async (bd, close) => {
            const name = bd.querySelector('#m-p-name').value.trim();
            const bv = Number(bd.querySelector('#m-p-b').value);
            const sv = Number(bd.querySelector('#m-p-s').value);
            const av = Number(bd.querySelector('#m-p-a').value);
            if (!name) {
              showToast('warn', 'Vui lòng nhập tên lớp');
              return false;
            }
            if (Math.abs(bv + sv + av - 100) > 1) {
              showToast('warn', 'Tổng tỉ lệ phải bằng 100%', `Hiện tại: ${bv + sv + av}%`);
              return false;
            }
            const payload = {
              name,
              basic_ratio: bv / 100,
              standard_ratio: sv / 100,
              advanced_ratio: av / 100,
              lab_constraints: bd.querySelector('#m-p-lab').value.trim(),
              notes: bd.querySelector('#m-p-notes').value.trim(),
              is_default: bd.querySelector('#m-p-def').checked,
            };
            try {
              await apiFetch(existing ? `/api/profiles/${existing.id}` : '/api/profiles', {
                method: existing ? 'PATCH' : 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
              });
              showToast('ok', existing ? 'Đã cập nhật hồ sơ lớp' : 'Đã tạo hồ sơ lớp mới');
              close();
              await ctx.reloadMeta();
              load();
            } catch (err) {
              showToast('error', 'Không lưu được hồ sơ', err.message);
            }
            return false;
          },
        },
      ],
    });
  };

  const load = async (notify = false) => {
    try {
      const data = await apiFetch('/api/profiles');
      const items = data.items || [];
      if (!items.length) {
        grid.innerHTML = `<div class="card empty-state" style="grid-column:1/-1"><p>Chưa có hồ sơ lớp nào.</p></div>`;
      } else {
        grid.innerHTML = items.map((p) => `
          <article class="card" style="display:flex;flex-direction:column;gap:12px">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px">
              <div>
                <h3 class="t-card">${escapeHtml(p.name)}</h3>
                <div class="t-caption">Cơ bản ${Math.round(p.basic_ratio * 100)}% · Đạt chuẩn ${Math.round(p.standard_ratio * 100)}% · Nâng cao ${Math.round(p.advanced_ratio * 100)}%</div>
              </div>
              ${p.is_default ? '<span class="badge badge--primary">Mặc định</span>' : ''}
            </div>
            <div style="padding:10px 12px;background:var(--bg);border-radius:8px;border:1px solid var(--border)">
              <div class="t-caption" style="font-weight:600;margin-bottom:6px;color:var(--text-2)">Phân bố Bloom mục tiêu (6 bậc)</div>
              ${renderSingleBloomBarSVG(p.target_bloom_distribution)}
            </div>
            <div class="t-caption" style="color:var(--text-2)">
              <div><strong>Thiết bị:</strong> ${escapeHtml(p.lab_constraints || 'Chưa ghi')}</div>
              ${p.notes ? `<div style="margin-top:3px">${escapeHtml(p.notes)}</div>` : ''}
            </div>
            <div style="display:flex;gap:6px;margin-top:auto;flex-wrap:wrap">
              <button type="button" class="btn btn--primary btn--sm" data-use="${escapeHtml(p.id)}">Dùng soạn bài</button>
              <button type="button" class="btn btn--secondary btn--sm" data-edit="${escapeHtml(p.id)}">Sửa</button>
              <button type="button" class="btn btn--ghost btn--sm" style="color:var(--danger)" data-del="${escapeHtml(p.id)}" data-name="${escapeHtml(p.name)}">Xóa</button>
            </div>
          </article>
        `).join('');
        grid.querySelectorAll('[data-use]').forEach((b) => {
          b.addEventListener('click', () => ctx.navigate('planner', { profileId: b.getAttribute('data-use') }));
        });
        grid.querySelectorAll('[data-edit]').forEach((b) => {
          const found = items.find((x) => x.id === b.getAttribute('data-edit'));
          b.addEventListener('click', () => openEditor(found));
        });
        grid.querySelectorAll('[data-del]').forEach((b) => {
          b.addEventListener('click', async () => {
            const ok = await confirmModal({
              title: 'Xóa hồ sơ lớp?',
              message: `Xóa hồ sơ "${b.getAttribute('data-name')}"?`,
              confirmLabel: 'Xóa',
              danger: true,
            });
            if (!ok) return;
            await apiFetch(`/api/profiles/${encodeURIComponent(b.getAttribute('data-del'))}`, { method: 'DELETE' });
            showToast('ok', 'Đã xóa hồ sơ lớp');
            await ctx.reloadMeta();
            load();
          });
        });
      }
      if (notify) showToast('ok', 'Đã làm mới hồ sơ lớp học');
    } catch (err) {
      showToast('error', 'Không tải được hồ sơ lớp', err.message);
    }
  };

  container.querySelector('#prof-add').addEventListener('click', () => openEditor(null));
  container.querySelector('#prof-refresh').addEventListener('click', () => load(true));
  await load(false);
}
