/* Core Multi-Agent Differentiated Lesson & Activity Designer Workspace */
import {
  apiFetch, confirmModal, escapeHtml, openModal, renderRichMarkdown,
  resolveFigureUrl, showToast, streamSSE,
} from './api.js';
import { renderBloomGroupedBarSVG, renderDonutSVG } from './charts.js';

const BLOOM_LEVELS = ['Nhớ', 'Hiểu', 'Vận dụng', 'Phân tích', 'Đánh giá', 'Sáng tạo'];
const NODE_LABELS = {
  retriever: 'Multimodal Retriever',
  profiler: 'Class & Bloom Profiler',
  outline_planner: 'Outline Planner',
  human_review: 'HITL – Duyệt khung',
  detail_designer: 'Detail & Activity Designer',
  classroom_simulator: 'Classroom Persona Simulator',
  critic: 'Bloom + AST + Sandbox Critic',
  export: 'Export & Lưu lịch sử',
};

function rebalanceRatios(b, s, a, changed) {
  let nb = b, ns = s, na = a;
  if (changed === 'b') {
    const rest = Math.max(0, 100 - nb);
    const oldRest = s + a || 1;
    ns = Math.round((s / oldRest) * rest);
    na = rest - ns;
  } else if (changed === 's') {
    const rest = Math.max(0, 100 - ns);
    const oldRest = b + a || 1;
    nb = Math.round((b / oldRest) * rest);
    na = rest - nb;
  } else {
    const rest = Math.max(0, 100 - na);
    const oldRest = b + s || 1;
    nb = Math.round((b / oldRest) * rest);
    ns = rest - nb;
  }
  return { b: nb, s: ns, a: na };
}

export async function renderPlanner(container, ctx, params = {}) {
  const lessons = ctx.meta?.lessons || [];
  const profiles = ctx.meta?.profiles || [];
  let uploadedMats = [];
  try {
    const mRes = await apiFetch('/api/materials');
    uploadedMats = (mRes.items || []).filter((m) => m.source_type === 'upload');
  } catch {}

  const initProfile =
    profiles.find((p) => p.id === params.profileId) ||
    profiles.find((p) => p.is_default) ||
    profiles[0] ||
    null;

  let state = {
    sourceType: params.customMaterialId ? 'pdf' : 'sgk',
    target_bai: params.target_bai || 20,
    customMaterialId: params.customMaterialId || (uploadedMats[0]?.material_id || ''),
    lesson_mode: params.lesson_mode || (params.customMaterialId ? 'general' : 'programming'),
    scope_mode: params.scope_mode || '45m_theory',
    profileId: initProfile?.id || '',
    profileName: initProfile?.name || '',
    b: Math.round((initProfile?.basic_ratio ?? 0.3) * 100),
    s: Math.round((initProfile?.standard_ratio ?? 0.5) * 100),
    a: 100 - Math.round((initProfile?.basic_ratio ?? 0.3) * 100) - Math.round((initProfile?.standard_ratio ?? 0.5) * 100),
    lab: initProfile?.lab_constraints || 'Phòng máy 2 HS/1 máy, có máy chiếu',
    hitl: true,
    simulate: true,
    busy: false,
    abortCtrl: null,
    trace: [],
    hitlPayload: null,
    result: null,
    activeTab: 'plan',
    wsPreviewMode: 'teacher',
  };

  container.innerHTML = `
    <div class="planner-layout">
      <!-- Left Config Panel -->
      <section class="card" style="position:sticky;top:84px">
        <div class="card__head" style="margin-bottom:10px">
          <h2 class="t-section">Cấu hình bài dạy</h2>
          <span class="badge badge--ai">Multi-Agent</span>
        </div>

        <div class="field">
          <label>Nguồn học liệu</label>
          <div class="segmented" style="width:100%">
            <button type="button" style="flex:1" class="${state.sourceType === 'sgk' ? 'is-active' : ''}" data-src="sgk">SGK Tin học 10</button>
            <button type="button" style="flex:1" class="${state.sourceType === 'pdf' ? 'is-active' : ''}" data-src="pdf">PDF tải lên</button>
          </div>
        </div>

        <div class="field" id="cfg-sgk-wrap" ${state.sourceType === 'pdf' ? 'hidden' : ''}>
          <label for="cfg-bai">Chọn bài học (Chủ đề F: Lập trình Python)</label>
          <select class="select" id="cfg-bai">
            ${lessons.map((l) => `<option value="${l.bai_so}" ${l.bai_so === state.target_bai ? 'selected' : ''}>Bài ${l.bai_so}: ${escapeHtml(l.title)}</option>`).join('')}
          </select>
        </div>

        <div class="field" id="cfg-pdf-wrap" ${state.sourceType === 'sgk' ? 'hidden' : ''}>
          <label for="cfg-pdf">Chọn tài liệu PDF đã xử lý</label>
          ${uploadedMats.length
            ? `<select class="select" id="cfg-pdf">${uploadedMats.map((m) => `<option value="${escapeHtml(m.material_id)}" ${m.material_id === state.customMaterialId ? 'selected' : ''}>${escapeHtml(m.title)}</option>`).join('')}</select>`
            : `<div class="t-caption" style="color:var(--warn)">Chưa có PDF tải lên. <a href="#materials" id="cfg-go-mat">Tải PDF tại Kho học liệu</a>.</div>`}
        </div>

        <div class="field">
          <label for="cfg-scope">Thời lượng &amp; hình thức tiết dạy</label>
          <select class="select" id="cfg-scope">
            <option value="45m_theory" ${state.scope_mode === '45m_theory' ? 'selected' : ''}>45 phút – Lý thuyết</option>
            <option value="45m_practice" ${state.scope_mode === '45m_practice' ? 'selected' : ''}>45 phút – Thực hành</option>
            <option value="90m_full" ${state.scope_mode === '90m_full' ? 'selected' : ''}>90 phút – Trọn bài (2 tiết)</option>
          </select>
        </div>

        <div class="field">
          <label for="cfg-profile">Hồ sơ lớp học (tải nhanh tỉ lệ phân hóa)</label>
          <select class="select" id="cfg-profile">
            <option value="">Tùy chỉnh thủ công</option>
            ${profiles.map((p) => `<option value="${escapeHtml(p.id)}" ${p.id === state.profileId ? 'selected' : ''}>${escapeHtml(p.name)} (${Math.round(p.basic_ratio * 100)}/${Math.round(p.standard_ratio * 100)}/${Math.round(p.advanced_ratio * 100)})</option>`).join('')}
          </select>
        </div>

        <div class="ratio-box">
          <div id="cfg-donut">${renderDonutSVG(state.b, state.s, state.a)}</div>
          <div>
            <div class="slider-row">
              <div class="slider-row__head"><span><span class="dot" style="background:var(--tier-basic)"></span>Cơ bản</span><span id="lbl-b">${state.b}%</span></div>
              <input type="range" id="rng-b" min="0" max="100" step="5" value="${state.b}">
            </div>
            <div class="slider-row">
              <div class="slider-row__head"><span><span class="dot" style="background:var(--tier-standard)"></span>Đạt chuẩn</span><span id="lbl-s">${state.s}%</span></div>
              <input type="range" id="rng-s" min="0" max="100" step="5" value="${state.s}">
            </div>
            <div class="slider-row">
              <div class="slider-row__head"><span><span class="dot" style="background:var(--tier-advanced)"></span>Nâng cao</span><span id="lbl-a">${state.a}%</span></div>
              <input type="range" id="rng-a" min="0" max="100" step="5" value="${state.a}">
            </div>
          </div>
        </div>

        <div class="field">
          <label for="cfg-lab">Điều kiện thiết bị / phòng máy</label>
          <input class="input" id="cfg-lab" value="${escapeHtml(state.lab)}">
        </div>

        <div style="display:flex;flex-direction:column;gap:8px;margin-bottom:16px;font-size:13px">
          <label style="display:flex;align-items:center;gap:8px;cursor:pointer">
            <input type="checkbox" id="cfg-hitl" ${state.hitl ? 'checked' : ''}>
            <span>Dừng duyệt khung hoạt động (HITL)</span>
          </label>
          <label style="display:flex;align-items:center;gap:8px;cursor:pointer">
            <input type="checkbox" id="cfg-sim" ${state.simulate ? 'checked' : ''}>
            <span>Mô phỏng 3 chân dung học sinh</span>
          </label>
        </div>

        <div style="display:flex;flex-direction:column;gap:8px">
          <button type="button" class="btn btn--primary" id="btn-start-plan">
            <svg viewBox="0 0 24 24"><path d="M5 3l14 9-14 9V3z"/></svg>
            <span>Bắt đầu thiết kế</span>
          </button>
          <button type="button" class="btn btn--secondary btn--sm" id="btn-demo-play">Chạy demo nhanh (Cache)</button>
        </div>
      </section>

      <!-- Right Workspace -->
      <section style="display:flex;flex-direction:column;gap:18px;min-width:0">
        <div class="card" id="planner-trace-card" hidden>
          <div class="card__head" style="margin-bottom:10px">
            <h3 class="t-card" id="trace-title">Tiến trình Multi-Agent trực tiếp</h3>
            <button type="button" class="btn btn--ghost btn--sm" id="btn-toggle-trace">Thu gọn</button>
          </div>
          <div class="trace-list" id="planner-trace-list"></div>
        </div>

        <div class="card" id="planner-hitl-card" style="border-color:var(--primary);border-width:2px" hidden></div>

        <div class="card" id="planner-result-card">
          <div class="empty-state" style="padding:56px 20px">
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="var(--primary)" stroke-width="1.5"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h5"/></svg>
            <h3 class="t-section" style="color:var(--text)">Sẵn sàng thiết kế hoạt động giảng dạy phân hóa</h3>
            <p class="t-body" style="max-width:480px">Chọn bài học hoặc tài liệu PDF, điều chỉnh tỉ lệ phân hóa lớp ở cột trái rồi nhấn <strong>Bắt đầu thiết kế</strong> để xem 7 tác tử AI phối hợp, duyệt khung (HITL), phân tích chỉ số Bloom và xuất Word.</p>
          </div>
        </div>
      </section>
    </div>
  `;

  const syncRatiosUI = () => {
    container.querySelector('#rng-b').value = state.b;
    container.querySelector('#rng-s').value = state.s;
    container.querySelector('#rng-a').value = state.a;
    container.querySelector('#lbl-b').textContent = state.b + '%';
    container.querySelector('#lbl-s').textContent = state.s + '%';
    container.querySelector('#lbl-a').textContent = state.a + '%';
    container.querySelector('#cfg-donut').innerHTML = renderDonutSVG(state.b, state.s, state.a);
  };

  container.querySelectorAll('[data-src]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.sourceType = btn.getAttribute('data-src');
      container.querySelectorAll('[data-src]').forEach((b) => b.classList.remove('is-active'));
      btn.classList.add('is-active');
      container.querySelector('#cfg-sgk-wrap').hidden = state.sourceType !== 'sgk';
      container.querySelector('#cfg-pdf-wrap').hidden = state.sourceType !== 'pdf';
      if (state.sourceType === 'pdf') state.lesson_mode = 'general';
      else state.lesson_mode = 'programming';
    });
  });

  container.querySelector('#cfg-go-mat')?.addEventListener('click', (e) => {
    e.preventDefault();
    ctx.navigate('materials');
  });
  container.querySelector('#cfg-bai').addEventListener('change', (e) => { state.target_bai = Number(e.target.value); });
  container.querySelector('#cfg-pdf')?.addEventListener('change', (e) => {
    state.customMaterialId = e.target.value;
    const mat = uploadedMats.find((m) => m.material_id === state.customMaterialId);
    state.lesson_mode = mat?.lesson_mode || 'general';
  });
  container.querySelector('#cfg-scope').addEventListener('change', (e) => { state.scope_mode = e.target.value; });
  container.querySelector('#cfg-lab').addEventListener('input', (e) => { state.lab = e.target.value; });
  container.querySelector('#cfg-hitl').addEventListener('change', (e) => { state.hitl = e.target.checked; });
  container.querySelector('#cfg-sim').addEventListener('change', (e) => { state.simulate = e.target.checked; });
  container.querySelector('#cfg-profile').addEventListener('change', (e) => {
    const pid = e.target.value;
    const p = profiles.find((x) => x.id === pid);
    state.profileId = pid;
    state.profileName = p?.name || '';
    if (p) {
      state.b = Math.round(p.basic_ratio * 100);
      state.s = Math.round(p.standard_ratio * 100);
      state.a = 100 - state.b - state.s;
      state.lab = p.lab_constraints || state.lab;
      container.querySelector('#cfg-lab').value = state.lab;
      syncRatiosUI();
    }
  });

  ['b', 's', 'a'].forEach((k) => {
    container.querySelector(`#rng-${k}`).addEventListener('input', (e) => {
      const val = Number(e.target.value);
      const next = rebalanceRatios(k === 'b' ? val : state.b, k === 's' ? val : state.s, k === 'a' ? val : state.a, k);
      state.b = next.b; state.s = next.s; state.a = next.a;
      state.profileId = '';
      state.profileName = '';
      container.querySelector('#cfg-profile').value = '';
      syncRatiosUI();
    });
  });

  // Trace UI helpers
  const traceCard = container.querySelector('#planner-trace-card');
  const traceList = container.querySelector('#planner-trace-list');
  const toggleTraceBtn = container.querySelector('#btn-toggle-trace');
  toggleTraceBtn.addEventListener('click', () => {
    const hidden = traceList.hidden;
    traceList.hidden = !hidden;
    toggleTraceBtn.textContent = hidden ? 'Thu gọn' : 'Mở rộng';
  });

  const renderTrace = () => {
    traceCard.hidden = false;
    traceList.innerHTML = state.trace.map((t) => {
      const badgeCls = t.status === 'done' ? 'badge--ok' : t.status === 'warn' ? 'badge--warn' : t.status === 'error' ? 'badge--danger' : 'badge--primary';
      const statusTxt = t.status === 'done' ? 'Hoàn tất' : t.status === 'warn' ? 'Cần lưu ý' : t.status === 'error' ? 'Lỗi' : 'Đang chạy…';
      return `
        <div class="trace-item is-${t.status}">
          <div>
            <strong>${escapeHtml(t.label)}</strong>
            ${t.detail ? `<span class="t-caption" style="margin-left:8px">${escapeHtml(t.detail)}</span>` : ''}
          </div>
          <span class="badge ${badgeCls}">${t.status === 'running' ? '<span class="spinner" style="width:12px;height:12px"></span>' : ''}${statusTxt}</span>
        </div>
      `;
    }).join('');
  };

  const upsertTrace = (node, label, status, detail = '') => {
    const existing = state.trace.find((x) => x.node === node && x.status === 'running');
    if (existing) {
      existing.status = status;
      existing.label = label || existing.label;
      if (detail) existing.detail = detail;
    } else {
      state.trace.push({ node, label: label || NODE_LABELS[node] || node, status, detail });
    }
    renderTrace();
  };

  const renderHitl = (payload) => {
    state.hitlPayload = payload;
    container.querySelector('#planner-result-card').hidden = true;
    const card = container.querySelector('#planner-hitl-card');
    card.hidden = false;
    const ol = payload.outline || {};
    const titles = ol.activity_titles || [];
    const mins = ol.activity_minutes || [];
    const blooms = ol.activity_bloom_levels || titles.map(() => ['Hiểu', 'Vận dụng']);
    const target = payload.target_minutes || 45;

    card.innerHTML = `
      <div class="card__head">
        <div>
          <h3 class="t-section" style="color:var(--primary)">Duyệt khung hoạt động (HITL)</h3>
          <p class="t-caption">Chỉnh sửa tên hoạt động, thời lượng (tổng đúng ${target} phút) và bậc tư duy Bloom trước khi hệ thống thiết kế chi tiết.</p>
        </div>
        <button type="button" class="btn btn--secondary btn--sm" id="hitl-balance">Tự cân bằng phút</button>
      </div>
      <div id="hitl-rows">
        ${titles.map((t, i) => `
          <div style="border:1px solid var(--border);border-radius:10px;padding:12px;margin-bottom:10px;background:var(--bg)">
            <div style="display:grid;grid-template-columns:1fr 100px;gap:10px;margin-bottom:8px">
              <input class="input" data-htitle="${i}" value="${escapeHtml(t)}">
              <input class="input" type="number" min="3" max="${target}" data-hmin="${i}" value="${mins[i] || 10}" aria-label="Số phút">
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;font-size:12px">
              <span class="t-caption" style="font-weight:600">Bloom:</span>
              ${BLOOM_LEVELS.map((bl) => `
                <label style="display:inline-flex;align-items:center;gap:4px;cursor:pointer">
                  <input type="checkbox" data-hbloom="${i}" value="${bl}" ${(blooms[i] || []).includes(bl) ? 'checked' : ''}>
                  <span>${bl}</span>
                </label>
              `).join('')}
            </div>
          </div>
        `).join('')}
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-top:12px">
        <span id="hitl-sum-badge" class="badge badge--ok">Tổng: ${mins.reduce((x, y) => x + Number(y || 0), 0)}/${target} phút</span>
        <button type="button" class="btn btn--primary" id="hitl-confirm">Xác nhận &amp; Soạn chi tiết</button>
      </div>
    `;

    const updateSum = () => {
      const vals = [...card.querySelectorAll('[data-hmin]')].map((el) => Number(el.value || 0));
      const sum = vals.reduce((x, y) => x + y, 0);
      const b = card.querySelector('#hitl-sum-badge');
      b.textContent = `Tổng: ${sum}/${target} phút`;
      b.className = `badge ${sum === target ? 'badge--ok' : 'badge--danger'}`;
      card.querySelector('#hitl-confirm').disabled = sum !== target;
    };
    card.querySelectorAll('[data-hmin]').forEach((el) => el.addEventListener('input', updateSum));
    card.querySelector('#hitl-balance').addEventListener('click', () => {
      const els = [...card.querySelectorAll('[data-hmin]')];
      const vals = els.map((el) => Math.max(3, Number(el.value || 3)));
      let diff = target - vals.reduce((x, y) => x + y, 0);
      let idx = 1;
      while (diff !== 0) {
        const step = diff > 0 ? 1 : -1;
        if (vals[idx] + step >= 3) { vals[idx] += step; diff -= step; }
        idx = (idx + 1) % vals.length;
      }
      els.forEach((el, i) => { el.value = vals[i]; });
      updateSum();
    });

    card.querySelector('#hitl-confirm').addEventListener('click', async () => {
      const updated = {
        ...ol,
        activity_titles: [...card.querySelectorAll('[data-htitle]')].map((el) => el.value.trim()),
        activity_minutes: [...card.querySelectorAll('[data-hmin]')].map((el) => Number(el.value)),
        activity_bloom_levels: titles.map((_, i) => [...card.querySelectorAll(`[data-hbloom="${i}"]:checked`)].map((cb) => cb.value)),
        is_approved: true,
      };
      card.hidden = true;
      await consumeStream('/api/lesson/resume', { thread_id: payload.thread_id, outline: updated });
    });
  };

  const shortSource = (docName) => {
    const d = String(docName || '').toLowerCase();
    if (d.includes('sbt') || d.includes('bài tập')) return 'SBT';
    if (d.includes('chương trình') || d.includes('gdpt') || d.includes('thông tư')) return 'CT 2018';
    if (d.includes('sgk') || d.includes('giáo khoa')) return 'SGK';
    return (docName || 'PDF').slice(0, 14);
  };

  const renderResult = () => {
    const card = container.querySelector('#planner-result-card');
    card.hidden = false;
    if (!state.result?.plan) return;
    const { plan, critic_report: rep, request: req, verification = [], thread_id, saved_lesson_id, version } = state.result;
    const exportId = saved_lesson_id || thread_id;
    const bm = rep?.bloom_metrics || null;
    const personas = rep?.persona_feedback || state.result.persona_feedback || [];
    const passed = Boolean(rep?.is_passed);
    const worksheets = plan.worksheets || [];

    const tabs = [
      { id: 'plan', label: 'Kế hoạch bài dạy' },
      { id: 'bloom', label: 'Phân tích Bloom & YCCĐ' },
      ...worksheets.map((ws, i) => ({ id: `ws_${i}`, label: `Phiếu ${ws.tier || i + 1}` })),
    ];

    let tabBody = '';
    if (state.activeTab === 'plan') {
      tabBody = `
        <div class="activity-meta" style="padding:14px;border-radius:10px;background:var(--bg);border:1px solid var(--border)">
          <h4 class="t-card">I. Mục tiêu</h4>
          <div><strong>Kiến thức:</strong> ${escapeHtml(plan.knowledge_goals)}</div>
          <div><strong>Năng lực chung:</strong> ${escapeHtml(plan.general_competencies)}</div>
          <div><strong>Năng lực Tin học:</strong> ${escapeHtml(plan.cs_competencies)}</div>
          <div><strong>Phẩm chất:</strong> ${escapeHtml(plan.qualities)}</div>
          <h4 class="t-card" style="margin-top:8px">II. Thiết bị &amp; Học liệu</h4>
          <div>${renderRichMarkdown(plan.teaching_materials)}</div>
        </div>
        <h4 class="t-card" style="margin:16px 0 10px">III. Tiến trình dạy học (4 hoạt động · 4 bước)</h4>
        ${(plan.activities || []).map((a, idx) => {
          const contentLower = String(a.content || '').toLowerCase();
          const seenFigs = new Set();
          const figCits = (a.citations || []).filter((c) => {
            if (!c.image_path) return false;
            const normImg = String(c.image_path).replaceAll('\\', '/').toLowerCase();
            if (seenFigs.has(normImg) || contentLower.includes(normImg)) return false;
            seenFigs.add(normImg);
            return true;
          });
          const seenCits = new Set();
          const uniqueCits = (a.citations || []).map((c, ci) => ({ c, ci })).filter(({ c }) => {
            const key = `${shortSource(c.doc_name)}_${c.page_number}`;
            if (seenCits.has(key)) return false;
            seenCits.add(key);
            return true;
          });
          return `
            <div class="activity-card">
              <div class="activity-card__head">
                <div>
                  <strong style="font-size:15px">Hoạt động ${idx + 1}: ${escapeHtml(a.activity_name)}</strong>
                  <span class="badge badge--neutral" style="margin-left:8px">${a.duration_minutes} phút</span>
                </div>
                <div style="display:flex;gap:5px;flex-wrap:wrap">
                  ${(a.bloom_levels || []).map((b) => `<span class="badge badge--ai">${escapeHtml(b)}</span>`).join('')}
                </div>
              </div>
              <div class="activity-meta">
                <div><strong>a) Mục tiêu:</strong> ${escapeHtml(a.goal)}</div>
                <div><strong>b) Nội dung:</strong> ${renderRichMarkdown(a.content)}</div>
                <div><strong>c) Sản phẩm dự kiến:</strong> ${renderRichMarkdown(a.expected_product)}</div>
              </div>
              ${a.differentiation_notes ? `<div class="diff-note"><strong>Phân hóa tại lớp:</strong> ${renderRichMarkdown(a.differentiation_notes)}</div>` : ''}
              <table class="data-table">
                <thead><tr><th style="width:170px">Bước tổ chức</th><th>Mô tả hoạt động GV – HS</th></tr></thead>
                <tbody>
                  <tr><th>B1. Chuyển giao</th><td>${renderRichMarkdown(a.step1_transfer)}</td></tr>
                  <tr><th>B2. Thực hiện</th><td>${renderRichMarkdown(a.step2_execute)}</td></tr>
                  <tr><th>B3. Báo cáo, thảo luận</th><td>${renderRichMarkdown(a.step3_report)}</td></tr>
                  <tr><th>B4. Kết luận, nhận định</th><td>${renderRichMarkdown(a.step4_conclude)}</td></tr>
                </tbody>
              </table>
              ${figCits.length ? `<div class="fig-grid">${figCits.map((c) => `
                <figure class="fig-card"><img src="${escapeHtml(resolveFigureUrl(c.image_path))}" alt="${escapeHtml(c.figure_caption)}"><figcaption>${escapeHtml(c.figure_caption)} (tr.${c.page_number})</figcaption></figure>
              `).join('')}</div>` : ''}
              ${uniqueCits.length ? `
                <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:10px">
                  ${uniqueCits.map(({ c, ci }) => `<button type="button" class="chip" style="height:26px;font-size:11.5px" data-cit="${idx}_${ci}">${escapeHtml(shortSource(c.doc_name))} tr.${c.page_number}</button>`).join('')}
                </div>
              ` : ''}
            </div>
          `;
        }).join('')}
      `;
    } else if (state.activeTab === 'bloom') {
      const diffBadge = (d) =>
        d === 'too_hard' ? '<span class="badge badge--danger">Hơi khó</span>'
          : d === 'too_easy' ? '<span class="badge badge--warn">Hơi dễ</span>'
          : '<span class="badge badge--ok">Vừa sức</span>';
      tabBody = `
        <div class="grid-4" style="margin-bottom:16px">
          <div class="card kpi-card" style="padding:14px">
            <span class="t-caption">Bloom Alignment</span>
            <div class="kpi-card__val" style="font-size:22px;color:var(--ai)">${bm ? Math.round(bm.bloom_alignment * 100) + '%' : '—'}</div>
            <span class="t-caption">Khớp phân bố lớp</span>
          </div>
          <div class="card kpi-card" style="padding:14px">
            <span class="t-caption">Bloom Coverage</span>
            <div class="kpi-card__val" style="font-size:22px;color:var(--primary)">${bm ? Math.round(bm.bloom_coverage * 100) + '%' : '—'}</div>
            <span class="t-caption">Phủ bậc Bloom YCCĐ</span>
          </div>
          <div class="card kpi-card" style="padding:14px">
            <span class="t-caption">Bloom Progression</span>
            <div class="kpi-card__val" style="font-size:22px;color:var(--ok)">${bm ? Math.round(bm.bloom_progression * 100) + '%' : '—'}</div>
            <span class="t-caption">Tăng tiến HĐ1→HĐ4 &amp; Phiếu</span>
          </div>
          <div class="card kpi-card" style="padding:14px">
            <span class="t-caption">Verb Consistency</span>
            <div class="kpi-card__val" style="font-size:22px">${bm ? Math.round(bm.bloom_verb_consistency * 100) + '%' : '—'}</div>
            <span class="t-caption">Chống gắn nhãn ảo</span>
          </div>
        </div>

        <div class="card" style="margin-bottom:16px;background:var(--bg)">
          <h4 class="t-card" style="margin-bottom:10px">So sánh Phân bố 6 bậc Bloom: Mục tiêu theo hồ sơ lớp vs Thực tế</h4>
          ${bm ? renderBloomGroupedBarSVG(bm.target_distribution, bm.actual_distribution) : '<p class="muted">Chưa có dữ liệu Bloom.</p>'}
          ${bm?.issues?.length ? `<div class="diff-note" style="margin-top:12px;background:var(--warn-soft);border-left-color:var(--warn)"><strong>Lưu ý Bloom:</strong><ul style="margin:4px 0 0 18px">${bm.issues.map((i) => `<li>${escapeHtml(i)}</li>`).join('')}</ul></div>` : ''}
        </div>

        <div class="card" style="background:var(--bg);padding:16px;margin-bottom:16px">
          <h4 class="t-card" style="margin-bottom:8px">Chỉ số kiểm định chất lượng</h4>
          <div class="grid-2" style="gap:8px 20px;font-size:13.5px">
            <div>Faithfulness (bám nguồn): <strong>${Math.round((rep?.faithfulness_score || 0) * 100)}%</strong></div>
            <div>Citation Precision: <strong>${Math.round((rep?.citation_precision || 0) * 100)}%</strong></div>
            <div>Độ phủ YCCĐ (CT GDPT 2018): <strong>${Math.round((rep?.yccd_coverage || 0) * 100)}%</strong></div>
            <div>Năng lực Tin học: ${(rep?.tt32_competencies_covered || []).map((c) => `<span class="badge badge--primary">${escapeHtml(c)}</span>`).join(' ') || '—'}</div>
            <div>AST &amp; Sandbox: <span class="badge ${(rep?.ast_violations?.length || rep?.sandbox_failures?.length) ? 'badge--danger' : 'badge--ok'}">${(rep?.ast_violations?.length || rep?.sandbox_failures?.length) ? 'Có lỗi' : (req?.lesson_mode === 'general' ? 'N/A (Tổng quát)' : 'Đạt 100%')}</span></div>
          </div>
          ${rep?.oracle_warnings?.length ? `<div class="diff-note" style="margin-top:10px;background:var(--warn-soft);border-left-color:var(--warn)"><strong>Cảnh báo Test Oracle:</strong> ${rep.oracle_warnings.map(escapeHtml).join('<br>')}</div>` : ''}
        </div>

        <div class="card" style="background:var(--bg);padding:16px;margin-bottom:16px">
          <h4 class="t-card" style="margin-bottom:8px">Ma trận Hoạt động ↔ Bậc Bloom ↔ YCCĐ</h4>
          <div style="overflow-x:auto">
            <table class="data-table">
              <thead><tr><th style="min-width:130px">Hoạt động</th><th>Phút</th><th>Bậc Bloom</th><th>Mã YCCĐ</th></tr></thead>
              <tbody>
                ${(plan.activities || []).map((a) => `
                  <tr>
                    <td><strong>${escapeHtml(a.activity_name)}</strong></td>
                    <td>${a.duration_minutes}</td>
                    <td>${(a.bloom_levels || []).map((b) => `<span class="badge badge--ai">${escapeHtml(b)}</span>`).join(' ') || '—'}</td>
                    <td class="t-caption">${(a.yccd_ids || []).join(', ') || '—'}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>

        <h4 class="t-card" style="margin-bottom:10px">Phản hồi từ Mô phỏng 3 chân dung học sinh</h4>
        ${personas.length ? `<div class="grid-3">${personas.map((pf) => `
          <div class="card" style="padding:16px;background:var(--surface)">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
              <strong>Nhóm ${escapeHtml(pf.tier)}</strong>
              ${diffBadge(pf.perceived_difficulty)}
            </div>
            <p class="t-caption" style="margin-bottom:8px">${escapeHtml(pf.persona_summary)}</p>
            ${pf.bottlenecks?.length ? `<div class="t-caption" style="color:var(--danger);margin-bottom:6px"><strong>Điểm nghẽn:</strong> ${pf.bottlenecks.map((x) => escapeHtml(String(x).replace(/[.\s]+$/, ''))).join('; ')}.</div>` : ''}
            <div class="t-caption" style="color:var(--ok)"><strong>Gợi ý hỗ trợ:</strong> ${escapeHtml(pf.suggested_scaffolding)}</div>
          </div>
        `).join('')}</div>` : '<p class="muted">Đã tắt mô phỏng chân dung học sinh ở lần chạy này.</p>'}
      `;
    } else {
      const idx = Number(state.activeTab.replace('ws_', ''));
      const ws = worksheets[idx];
      const ver = verification[idx] || verification.find((v) => v.tier === ws?.tier);
      const isStudent = state.wsPreviewMode === 'student';
      tabBody = ws ? `
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px">
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <span class="badge badge--primary">Nhóm ${escapeHtml(ws.tier)}</span>
            <span class="badge badge--ai">${escapeHtml(ws.bloom_level || '—')}</span>
            ${ws.points ? `<span class="badge badge--neutral">${ws.points} điểm</span>` : ''}
          </div>
          <div class="segmented">
            <button type="button" class="${isStudent ? 'is-active' : ''}" data-wsmode="student">Xem trước góc nhìn học sinh</button>
            <button type="button" class="${!isStudent ? 'is-active' : ''}" data-wsmode="teacher">Chế độ giáo viên</button>
          </div>
        </div>
        <div class="card" style="background:var(--bg)">
          <h4 class="t-card" style="margin-bottom:8px">Đề bài</h4>
          <div>${renderRichMarkdown(ws.prompt_text)}</div>
          ${ws.hints?.length ? `<div class="diff-note" style="margin-top:12px"><strong>Gợi ý cho học sinh:</strong> ${ws.hints.map(escapeHtml).join(' · ')}</div>` : ''}
          ${ws.starter_code ? `<h4 class="t-label" style="margin-top:12px">Chương trình khung (starter_code)</h4><pre class="code-pre">${escapeHtml(ws.starter_code)}</pre>` : ''}
        </div>
        ${!isStudent ? `
          ${ws.rubric?.length ? `
            <div class="card" style="margin-top:14px">
              <h4 class="t-card" style="margin-bottom:8px">Tiêu chí chấm điểm (Rubric)</h4>
              <ul style="margin:0 0 0 18px;padding:0">${ws.rubric.map((r) => `<li>${escapeHtml(r)}</li>`).join('')}</ul>
            </div>
          ` : ''}
          ${ws.solution_code ? `
            <div class="card" style="margin-top:14px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
                <h4 class="t-card">Lời giải tham khảo (chỉ hiển thị cho giáo viên)</h4>
                ${ver ? `<span class="badge ${ver.ast_pass && ver.sandbox_pass ? 'badge--ok' : 'badge--danger'}">AST ${ver.ast_pass ? 'PASS' : 'FAIL'} · Test ${ver.n_passed ?? 0}/${ver.total ?? 0}</span>` : ''}
              </div>
              <pre class="code-pre">${escapeHtml(ws.solution_code)}</pre>
            </div>
          ` : ''}
          ${ws.test_cases?.length ? `
            <div class="card" style="margin-top:14px">
              <h4 class="t-card" style="margin-bottom:8px">Bộ test case kiểm thử</h4>
              <table class="data-table">
                <thead><tr><th>#</th><th>Input</th><th>Output mong đợi</th><th>Biên?</th></tr></thead>
                <tbody>${ws.test_cases.map((tc, ti) => `<tr><td>${ti + 1}</td><td class="mono" style="white-space:pre-wrap">${escapeHtml(tc.stdin_data)}</td><td class="mono" style="white-space:pre-wrap">${escapeHtml(tc.expected_stdout)}</td><td>${tc.is_edge_case ? 'Có' : 'Không'}</td></tr>`).join('')}</tbody>
              </table>
            </div>
          ` : ''}
        ` : `<p class="t-caption" style="margin-top:12px">Đang ẩn lời giải, rubric và đáp án test case để xem đúng góc nhìn phát cho học sinh.</p>`}
      ` : '<p class="muted">Không có dữ liệu phiếu.</p>';
    }

    card.innerHTML = `
      <div class="card__head">
        <div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h2 class="t-section">${req?.target_bai ? `Bài ${req.target_bai}: ` : ''}${escapeHtml(req?.topic_name || 'Kế hoạch bài dạy')}</h2>
            ${version ? `<span class="badge badge--neutral">v${version}</span>` : ''}
            <span class="badge ${passed ? 'badge--ok' : 'badge--warn'}">${passed ? 'Đạt kiểm định' : 'Có cảnh báo'}</span>
          </div>
          <p class="t-caption" style="margin-top:3px">
            ${escapeHtml(req?.class_profile_name || 'Lớp tùy chỉnh')} · ${rep?.total_minutes_checked || req?.target_minutes || 45} phút · Bloom Alignment ${bm ? Math.round(bm.bloom_alignment * 100) + '%' : '—'}
          </p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <a class="btn btn--primary btn--sm" href="/api/lesson/${encodeURIComponent(exportId)}/export?format=docx">Xuất Word (.docx)</a>
          <a class="btn btn--secondary btn--sm" href="/api/lesson/${encodeURIComponent(exportId)}/export?format=md">Markdown</a>
          <button type="button" class="btn btn--secondary btn--sm" id="btn-ask-copilot">Hỏi Trợ lý AI</button>
        </div>
      </div>

      <div class="tabs">${tabs.map((t) => `<button type="button" class="tab-btn ${state.activeTab === t.id ? 'is-active' : ''}" data-ptab="${t.id}">${escapeHtml(t.label)}</button>`).join('')}</div>
      <div>${tabBody}</div>
    `;

    card.querySelectorAll('[data-ptab]').forEach((b) => {
      b.addEventListener('click', () => { state.activeTab = b.getAttribute('data-ptab'); renderResult(); });
    });
    card.querySelectorAll('[data-wsmode]').forEach((b) => {
      b.addEventListener('click', () => { state.wsPreviewMode = b.getAttribute('data-wsmode'); renderResult(); });
    });
    card.querySelector('#btn-ask-copilot')?.addEventListener('click', () => {
      ctx.navigate('chat', { lessonId: exportId, target_bai: req?.target_bai || 20 });
    });
    card.querySelectorAll('[data-cit]').forEach((b) => {
      const [ai, ci] = b.getAttribute('data-cit').split('_').map(Number);
      const cit = plan.activities[ai]?.citations?.[ci];
      if (!cit) return;
      b.addEventListener('click', () => {
        openModal({
          title: `Nguồn trích dẫn — ${cit.doc_name}`,
          bodyHtml: `
            <p class="t-caption" style="margin-bottom:8px"><strong>${escapeHtml(cit.section_title)}</strong> · Trang ${cit.page_number}</p>
            <div class="card" style="background:var(--bg);white-space:pre-wrap;font-size:13.5px">${escapeHtml(cit.quoted_text)}</div>
            ${cit.image_path ? `<img src="${escapeHtml(resolveFigureUrl(cit.image_path))}" style="max-width:100%;margin-top:12px;border-radius:8px;border:1px solid var(--border)" alt="">` : ''}
          `,
          actions: [{ label: 'Đóng', cls: 'btn--primary' }],
        });
      });
    });
  };

  const handleEvent = (ev, data) => {
    if (ev === 'node_start') upsertTrace(data.node, data.label, 'running');
    else if (ev === 'node_end') {
      let detail = '';
      if (data.node === 'retriever') detail = `${data.summary?.n_chunks || 0} đoạn/hình`;
      if (data.node === 'classroom_simulator') detail = `${data.summary?.personas?.length || 0} chân dung HS`;
      upsertTrace(data.node, data.label, 'done', detail);
    } else if (ev === 'critic') {
      const ok = data.status === 'green';
      const ba = data.scores?.bloom_alignment != null ? ` · Bloom ${Math.round(data.scores.bloom_alignment * 100)}%` : '';
      upsertTrace('critic', `Kiểm định (vòng ${data.iteration || 1})`, ok ? 'done' : 'warn', (ok ? 'Đạt chuẩn' : 'Cần chỉnh sửa') + ba);
    } else if (ev === 'hitl_required') {
      upsertTrace('human_review', 'HITL – Chờ giáo viên duyệt khung', 'running');
      renderHitl(data);
      showToast('info', 'Tạm dừng duyệt khung', 'Vui lòng kiểm tra thời lượng và bậc Bloom trước khi soạn chi tiết.');
    } else if (ev === 'final') {
      state.result = data;
      state.activeTab = 'plan';
      container.querySelector('#planner-hitl-card').hidden = true;
      renderResult();
      traceList.hidden = true;
      toggleTraceBtn.textContent = 'Mở rộng';
      showToast('ok', 'Hoàn tất thiết kế kế hoạch bài dạy', data.version ? `Đã lưu phiên bản v${data.version} vào Lịch sử.` : '');
    } else if (ev === 'error') {
      upsertTrace('error', 'Lỗi xử lý', 'error', data.message);
      showToast('error', 'Lỗi luồng Multi-Agent', data.message);
    }
  };

  const consumeStream = async (url, body) => {
    state.busy = true;
    const btn = container.querySelector('#btn-start-plan');
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span><span>Đang chạy…</span>`;
    state.abortCtrl = new AbortController();
    try {
      await streamSSE(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }, handleEvent, state.abortCtrl.signal);
    } catch (err) {
      if (err.name !== 'AbortError') showToast('error', 'Mất kết nối luồng SSE', err.message);
    } finally {
      state.busy = false;
      btn.disabled = false;
      btn.innerHTML = `<svg viewBox="0 0 24 24"><path d="M5 3l14 9-14 9V3z"/></svg><span>Bắt đầu thiết kế</span>`;
    }
  };

  container.querySelector('#btn-start-plan').addEventListener('click', async () => {
    const isPdf = state.sourceType === 'pdf';
    if (isPdf && !state.customMaterialId) {
      showToast('warn', 'Chưa có tài liệu PDF', 'Hãy tải PDF trong mục Kho học liệu PDF trước.');
      return;
    }
    // Duplicate Version 2 check (per teammate Google Doc feedback)
    if (!isPdf) {
      try {
        const chk = await apiFetch(
          `/api/lessons/check-existing?bai=${state.target_bai}&profile=${encodeURIComponent(state.profileName)}&mode=${state.scope_mode}`
        );
        if (chk.exists) {
          const latest = chk.matches[0];
          const createNew = await confirmModal({
            title: `Bài ${state.target_bai} đã có trong lịch sử (v${latest.version})`,
            message: `Bạn đã soạn "${latest.lesson_title}" cho "${latest.class_profile_name || 'Tùy chỉnh'}" trước đó. Bạn có đồng ý tạo phiên bản mới (v${chk.next_version}) không?`,
            confirmLabel: `Tạo phiên bản v${chk.next_version}`,
          });
          if (!createNew) {
            openSaved(latest.id);
            return;
          }
        }
      } catch {}
    }

    state.trace = [];
    container.querySelector('#planner-hitl-card').hidden = true;
    traceList.hidden = false;
    toggleTraceBtn.textContent = 'Thu gọn';
    await consumeStream('/api/lesson/start', {
      target_bai: isPdf ? 0 : state.target_bai,
      scope_mode: state.scope_mode,
      target_minutes: state.scope_mode === '90m_full' ? 90 : 45,
      basic_ratio: state.b / 100,
      standard_ratio: state.s / 100,
      advanced_ratio: state.a / 100,
      lab_constraints: state.lab,
      class_profile_name: state.profileName,
      lesson_mode: isPdf ? state.lesson_mode : 'programming',
      custom_material_ids: isPdf ? [state.customMaterialId] : [],
      enable_simulation: state.simulate,
      bypass_hitl: !state.hitl,
    });
  });

  container.querySelector('#btn-demo-play').addEventListener('click', async () => {
    state.trace = [];
    traceList.hidden = false;
    toggleTraceBtn.textContent = 'Thu gọn';
    try {
      await streamSSE('/api/demo/stream?speed=2.5', { method: 'GET' }, handleEvent);
    } catch (err) {
      showToast('error', 'Không chạy được demo cache', err.message);
    }
  });

  const openSaved = async (lessonId) => {
    try {
      const bundle = await apiFetch(`/api/lessons/${encodeURIComponent(lessonId)}`);
      state.result = { ...bundle, saved_lesson_id: bundle.id };
      state.activeTab = 'plan';
      renderResult();
      showToast('ok', `Đã mở phiên bản v${bundle.version}`, bundle.lesson_title);
    } catch (err) {
      showToast('error', 'Không mở được giáo án', err.message);
    }
  };

  if (params.openLessonId) {
    await openSaved(params.openLessonId);
  }
}
