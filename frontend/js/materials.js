/* Multimodal PDF Materials Repository & SGK Corpus Inspector */
import { apiFetch, confirmModal, escapeHtml, formatDate, renderRichMarkdown, resolveFigureUrl, showToast } from './api.js';

export async function renderMaterials(container, ctx) {
  container.innerHTML = `
    <div class="grid-2-asym">
      <div class="card">
        <div class="card__head">
          <div>
            <h2 class="t-section">Kho học liệu &amp; Xử lý PDF</h2>
            <p class="t-caption">Gồm bộ SGK/SBT/Chương trình GDPT 2018 đã chuẩn hóa cho Bài 16–29 và các file PDF đề cương do giáo viên tải lên.</p>
          </div>
          <button type="button" class="btn btn--secondary btn--sm" id="mat-refresh">Làm mới</button>
        </div>
        <div id="mat-list"><div class="skeleton" style="height:80px"></div></div>
      </div>

      <div class="card">
        <h3 class="t-section" style="margin-bottom:8px">Tải lên PDF đề cương / bài học</h3>
        <p class="t-caption" style="margin-bottom:14px">Hệ thống tự kiểm tra lỗi mã font (mojibake), tách văn bản theo đoạn/bảng, trích xuất hình minh họa (&ge; 120×80px) và lập chỉ mục BM25 cục bộ.</p>
        <form id="pdf-upload-form">
          <div class="dropzone" id="pdf-dropzone">
            <input type="file" id="pdf-file-input" accept="application/pdf,.pdf" hidden>
            <p style="font-weight:600;color:var(--primary)" id="pdf-file-label">Kéo thả tệp PDF vào đây hoặc bấm để chọn</p>
            <p class="t-caption">Hỗ trợ đề cương, bài giảng hoặc các chương khác của SGK Tin học 10</p>
          </div>
          <div class="field" style="margin-top:12px">
            <label for="pdf-title">Tiêu đề học liệu</label>
            <input class="input" id="pdf-title" placeholder="VD: Đề cương Chủ đề A — Thông tin & Xử lý thông tin">
          </div>
          <div class="field">
            <label for="pdf-category">Phân loại</label>
            <input class="input" id="pdf-category" value="Tài liệu giáo viên">
          </div>
          <div class="field">
            <label for="pdf-mode">Chế độ soạn bài</label>
            <select class="select" id="pdf-mode">
              <option value="general">Tổng quát (không ép code Python)</option>
              <option value="programming">Lập trình Python</option>
            </select>
          </div>
          <button type="submit" class="btn btn--primary" style="width:100%" id="pdf-upload-btn">
            <span>Xử lý &amp; Nạp vào kho học liệu</span>
          </button>
        </form>
        <div id="pdf-upload-result" style="margin-top:12px"></div>
      </div>
    </div>

    <section class="card">
      <div class="card__head">
        <div>
          <h2 class="t-section">Kiểm tra nội dung trích xuất (PDF &amp; SGK Inspector)</h2>
          <p class="t-caption">Đối chiếu trực tiếp đoạn văn bản (text chunks), hình ảnh sơ đồ cắt từ SGK, Yêu cầu cần đạt (YCCĐ) và cú pháp Python mở khóa theo từng bài.</p>
        </div>
        <select class="select" id="insp-lesson-sel" style="width:300px">
          ${(ctx.meta?.lessons || []).map((l) => `<option value="${l.bai_so}" ${l.bai_so === 20 ? 'selected' : ''}>Bài ${l.bai_so}: ${escapeHtml(l.title)}</option>`).join('')}
        </select>
      </div>
      <div class="tabs" id="insp-tabs">
        <button type="button" class="tab-btn is-active" data-it="chunks">Văn bản trích xuất</button>
        <button type="button" class="tab-btn" data-it="figures">Hình ảnh SGK</button>
        <button type="button" class="tab-btn" data-it="yccd">YCCĐ &amp; Phạm vi cú pháp</button>
      </div>
      <div id="insp-body"><div class="skeleton" style="height:100px"></div></div>
    </section>
  `;

  let selectedFile = null;
  let inspData = null;
  let inspTab = 'chunks';

  const loadMaterials = async (notify = false) => {
    const el = container.querySelector('#mat-list');
    try {
      const data = await apiFetch('/api/materials');
      const items = data.items || [];
      el.innerHTML = items.map((m) => `
        <div class="list-row" style="align-items:flex-start">
          <div class="list-row__main" style="flex:1">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
              <span class="badge ${m.source_type === 'builtin' ? 'badge--ok' : m.source_type === 'upload' ? 'badge--primary' : 'badge--warn'}">
                ${m.source_type === 'builtin' ? 'Chuẩn hóa sẵn' : m.source_type === 'upload' ? 'PDF tải lên' : 'Bản gốc cục bộ'}
              </span>
              <strong>${escapeHtml(m.title)}</strong>
            </div>
            <div class="list-row__meta" style="margin-top:4px">
              <span>${escapeHtml(m.filename)}</span>
              <span>· ${m.page_count} trang</span>
              <span>· ${m.text_chunks_count} đoạn văn bản</span>
              <span>· ${m.figures_count} hình ảnh</span>
              ${m.created_at ? `<span>· ${formatDate(m.created_at)}</span>` : ''}
            </div>
            ${m.encoding_warning ? `<div class="t-caption" style="color:var(--warn);margin-top:4px">⚠ ${(m.warnings || []).map(escapeHtml).join(' ')}</div>` : ''}
          </div>
          <div style="display:flex;gap:6px;flex-shrink:0">
            ${m.source_type === 'upload' ? `
              <button type="button" class="btn btn--primary btn--sm" data-use-mat="${escapeHtml(m.material_id)}" data-mat-mode="${escapeHtml(m.lesson_mode)}">Soạn bài</button>
              <button type="button" class="btn btn--ghost btn--sm" style="color:var(--danger)" data-del-mat="${escapeHtml(m.material_id)}" data-mat-title="${escapeHtml(m.title)}">Xóa</button>
            ` : ''}
          </div>
        </div>
      `).join('');
      el.querySelectorAll('[data-use-mat]').forEach((btn) => {
        btn.addEventListener('click', () => {
          ctx.navigate('planner', {
            customMaterialId: btn.getAttribute('data-use-mat'),
            lesson_mode: btn.getAttribute('data-mat-mode') || 'general',
          });
        });
      });
      el.querySelectorAll('[data-del-mat]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const ok = await confirmModal({
            title: 'Xóa tài liệu PDF?',
            message: `Xóa "${btn.getAttribute('data-mat-title')}" cùng toàn bộ chunks và hình ảnh đã trích xuất?`,
            confirmLabel: 'Xóa',
            danger: true,
          });
          if (!ok) return;
          await apiFetch(`/api/materials/${encodeURIComponent(btn.getAttribute('data-del-mat'))}`, { method: 'DELETE' });
          showToast('ok', 'Đã xóa học liệu PDF');
          loadMaterials(false);
        });
      });
      if (notify) showToast('ok', 'Đã làm mới kho học liệu');
    } catch (err) {
      el.innerHTML = `<p style="color:var(--danger)">Lỗi tải kho học liệu: ${escapeHtml(err.message)}</p>`;
    }
  };

  const renderInspector = () => {
    const body = container.querySelector('#insp-body');
    if (!inspData) return;
    if (inspTab === 'chunks') {
      const list = inspData.text_chunks || [];
      body.innerHTML = `<p class="t-caption" style="margin-bottom:10px">Tổng cộng <strong>${list.length}</strong> đoạn văn bản từ SGK/SBT/Chương trình GDPT 2018 (trang in ${escapeHtml(inspData.sgk_pages)}).</p>`
        + list.slice(0, 12).map((c) => `
          <div class="list-row" style="align-items:flex-start">
            <div class="list-row__main" style="width:100%">
              <div class="list-row__meta">
                <span class="badge badge--neutral">${escapeHtml(c.doc_type?.toUpperCase() || 'SGK')}</span>
                <span><strong>${escapeHtml(c.section_title)}</strong></span>
                <span>· tr.${c.page_number}</span>
                ${(c.yccd_ids || []).map((y) => `<span class="badge badge--primary">${escapeHtml(y)}</span>`).join('')}
              </div>
              <div class="t-body" style="font-size:13px;color:var(--text-2);margin-top:4px">${renderRichMarkdown(c.content)}</div>
            </div>
          </div>
        `).join('');
    } else if (inspTab === 'figures') {
      const figs = inspData.figures || [];
      if (!figs.length) {
        body.innerHTML = `<div class="empty-state"><p>Bài ${inspData.bai_so} chưa có hình sơ đồ trích xuất riêng. (Hiện có ảnh cho Bài 16, 19, 20, 21, 29.)</p></div>`;
      } else {
        body.innerHTML = `<div class="fig-grid">${figs.map((f) => `
          <figure class="fig-card">
            <img src="${escapeHtml(resolveFigureUrl(f.image_path))}" alt="${escapeHtml(f.figure_caption)}">
            <figcaption><strong>${escapeHtml(f.figure_caption)}</strong> (tr.${f.page_number})<div class="t-caption" style="margin-top:4px">${escapeHtml(f.description)}</div></figcaption>
          </figure>
        `).join('')}</div>`;
      }
    } else {
      const ys = inspData.yccd_items || [];
      body.innerHTML = `
        <h4 class="t-card" style="margin-bottom:8px">Yêu cầu cần đạt (Chương trình GDPT 2018)</h4>
        <table class="data-table" style="margin-bottom:14px">
          <thead><tr><th style="width:120px">Mã YCCĐ</th><th>Mô tả</th><th style="width:140px">Năng lực</th><th style="width:150px">Bậc Bloom</th></tr></thead>
          <tbody>
            ${ys.map((y) => `
              <tr>
                <td><span class="badge badge--primary">${escapeHtml(y.yccd_id)}</span></td>
                <td>${escapeHtml(y.description)}</td>
                <td>${(y.competency_codes || []).map((c) => `<span class="badge badge--neutral">${escapeHtml(c)}</span>`).join(' ')}</td>
                <td>${(y.bloom_levels || []).map((b) => `<span class="badge badge--ai">${escapeHtml(b)}</span>`).join(' ')}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
        <h4 class="t-card" style="margin-bottom:6px">Phạm vi cú pháp Python được phép (AST Guard)</h4>
        <pre class="code-pre" style="white-space:pre-wrap">${escapeHtml(inspData.scope_summary || 'Không áp dụng')}</pre>
      `;
    }
  };

  const loadInspector = async (bai) => {
    container.querySelector('#insp-body').innerHTML = `<div class="skeleton" style="height:90px"></div>`;
    try {
      inspData = await apiFetch(`/api/materials/lesson/${bai}`);
      renderInspector();
    } catch (err) {
      container.querySelector('#insp-body').innerHTML = `<p style="color:var(--danger)">${escapeHtml(err.message)}</p>`;
    }
  };

  // Drag & drop PDF upload
  const dz = container.querySelector('#pdf-dropzone');
  const fi = container.querySelector('#pdf-file-input');
  const fl = container.querySelector('#pdf-file-label');
  const setFile = (f) => {
    selectedFile = f;
    fl.textContent = f ? `Đã chọn: ${f.name} (${(f.size / 1024).toFixed(1)} KB)` : 'Kéo thả tệp PDF vào đây hoặc bấm để chọn';
    if (f && !container.querySelector('#pdf-title').value) {
      container.querySelector('#pdf-title').value = f.name.replace(/\.pdf$/i, '');
    }
  };
  dz.addEventListener('click', () => fi.click());
  fi.addEventListener('change', () => setFile(fi.files?.[0] || null));
  dz.addEventListener('dragover', (e) => { e.preventDefault(); dz.classList.add('is-drag'); });
  dz.addEventListener('dragleave', () => dz.classList.remove('is-drag'));
  dz.addEventListener('drop', (e) => { e.preventDefault(); dz.classList.remove('is-drag'); setFile(e.dataTransfer?.files?.[0] || null); });

  container.querySelector('#pdf-upload-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      showToast('warn', 'Chưa chọn tệp PDF');
      return;
    }
    const btn = container.querySelector('#pdf-upload-btn');
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span><span>Đang trích xuất PDF…</span>`;
    try {
      const fd = new FormData();
      fd.append('file', selectedFile);
      fd.append('title', container.querySelector('#pdf-title').value.trim());
      fd.append('category', container.querySelector('#pdf-category').value.trim());
      fd.append('lesson_mode', container.querySelector('#pdf-mode').value);
      const res = await apiFetch('/api/materials/upload', { method: 'POST', body: fd });
      container.querySelector('#pdf-upload-result').innerHTML = `
        <div class="diff-note" style="border-left-color:${res.encoding_warning ? 'var(--warn)' : 'var(--ok)'};background:${res.encoding_warning ? 'var(--warn-soft)' : 'var(--ok-soft)'}">
          <strong>${escapeHtml(res.title)}</strong>: ${res.page_count} trang → ${res.text_chunks_count} đoạn văn bản, ${res.figures_count} hình ảnh, ${res.tables_count} bảng.
          ${(res.warnings || []).map((w) => `<div class="t-caption" style="margin-top:4px;color:var(--warn)">⚠ ${escapeHtml(w)}</div>`).join('')}
        </div>
      `;
      showToast(res.encoding_warning ? 'warn' : 'ok', 'Đã xử lý PDF xong', `${res.text_chunks_count} đoạn, ${res.figures_count} hình.`);
      setFile(null);
      container.querySelector('#pdf-title').value = '';
      loadMaterials(false);
    } catch (err) {
      showToast('error', 'Lỗi xử lý PDF', err.message);
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<span>Xử lý &amp; Nạp vào kho học liệu</span>`;
    }
  });

  container.querySelector('#mat-refresh').addEventListener('click', () => loadMaterials(true));
  container.querySelector('#insp-lesson-sel').addEventListener('change', (e) => loadInspector(Number(e.target.value)));
  container.querySelectorAll('[data-it]').forEach((btn) => {
    btn.addEventListener('click', () => {
      container.querySelectorAll('[data-it]').forEach((b) => b.classList.remove('is-active'));
      btn.classList.add('is-active');
      inspTab = btn.getAttribute('data-it');
      renderInspector();
    });
  });

  await Promise.all([loadMaterials(false), loadInspector(20)]);
}
