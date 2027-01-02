/**
 * Phân hệ Giảng viên: Giao bài tập trực tuyến, theo dõi Bảng điểm, xem chi tiết bài làm
 * (code + từng test case + AST Guard) và phản hồi thắc mắc của sinh viên.
 * Tái sử dụng tiện ích DOM an toàn XSS của `app.js` ($, h, clear, badge, codeBlock, statTile, state…).
 */
(function () {
  'use strict';
  if (typeof document === 'undefined') return;

  const VERDICT_BADGE = {
    ACCEPTED: ['ACCEPTED · Đạt 100%', 'ok'],
    SCOPE_VIOLATION: ['Vượt phạm vi AST', 'warn'],
    PARTIAL: ['Đạt một phần', 'warn'],
    INCOMPLETE: ['Chưa làm (code mẫu)', 'bad'],
    WRONG_ANSWER: ['Sai kết quả', 'bad'],
    SYNTAX_ERROR: ['Lỗi cú pháp', 'bad'],
    RUNTIME_ERROR: ['Lỗi khi chạy', 'bad'],
    TIMEOUT: ['Quá thời gian 2s', 'bad'],
  };

  const VIEW_TITLES = {
    dashboard: 'Tổng quan',
    planner: 'Soạn giáo án',
    schedule: 'Lịch giảng dạy',
    classroom: 'Bài tập & Bài nộp',
    classes: 'Quản lý lớp học',
    chat: 'Trợ lý AI',
    account: 'Tài khoản',
  };

  const cls = {
    view: 'dashboard', // 'dashboard' | 'planner' | 'schedule' | 'classroom' | 'classes' | 'chat' | 'account'
    assignments: [],
    selectedId: null,
    dashboard: null,
    activeTab: 'students', // 'students' | 'submissions' | 'questions'
    studentSearch: '',
    studentStateFilter: '',
    subFilterStudent: '',
    subFilterTier: '',
    subFilterVerdict: '',
    qFilterStatus: 'all', // 'all' | 'open'
    pollTimer: null,
    customWorksheets: null,
    customTargetBai: null,
    modalSeedWorksheets: [],
    modalPreparedWorksheets: [],
    modalCountsDirty: false,
    modalAutoTitle: '',
    preparingWorksheets: false,
  };

  window.getActiveClassroomAssignment = function () {
    return cls.dashboard && cls.dashboard.assignment ? cls.dashboard.assignment : null;
  };

  function fmtTime(iso) {
    if (!iso) return '—';
    try {
      return new Date(iso).toLocaleString('vi-VN', {
        hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit',
      });
    } catch (_) {
      return String(iso);
    }
  }

  function studentPortalUrl(code) {
    const customBase = typeof window.getStudentPortalBaseUrl === 'function' ? window.getStudentPortalBaseUrl() : '';
    const url = customBase
      ? new URL(customBase.endsWith('/') ? customBase : customBase + '/')
      : new URL('student.html', window.location.href);
    url.searchParams.set('code', code);
    return url.toString();
  }

  async function clsFetch(url, options) {
    const resp = await fetch(url, Object.assign({
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    }, options || {}));
    const raw = await resp.text();
    let data = {};
    try { data = raw ? JSON.parse(raw) : {}; } catch (_) { data = { detail: raw }; }
    if (!resp.ok) {
      if (resp.status === 404 || resp.status === 405) {
        if (url.indexOf('/api/assignments') === 0 && (detailText(data) === 'Not Found' || resp.status === 405)) {
          throw new Error('Máy chủ đang chạy image cũ chưa nạp API Bài tập. Hãy chạy `docker compose up -d --build` để cập nhật backend.');
        }
      }
      const detail = detailText(data) || ('HTTP ' + resp.status);
      throw new Error(detail);
    }
    return data;
  }

  function detailText(data) {
    if (!data || !data.detail) return '';
    return typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
  }

  function clsNotify(kind, title, msg) {
    const wrap = $('cls-alerts');
    if (!wrap) return;
    clear(wrap);
    wrap.appendChild(h('div', { class: 'alert alert--' + (kind === 'error' ? 'error' : 'info') },
      h('div', { class: 'alert__body' }, h('strong', null, title), msg ? ' ' + msg : null),
      h('button', { type: 'button', class: 'alert__close', onclick: (e) => e.target.closest('.alert').remove() }, '×')
    ));
  }

  /* ---------------- Chuyển đổi giữa Soạn Giáo Án, Bài tập & Quản lý Lớp ---------------- */

  function switchMainView(view) {
    cls.view = view;
    const views = [
      ['dashboard', 'dashboard-view', 'nav-dashboard-btn'],
      ['planner', 'planner-view', 'nav-planner-btn'],
      ['schedule', 'schedule-view', 'nav-schedule-btn'],
      ['classroom', 'classroom-view', 'nav-classroom-btn'],
      ['classes', 'classes-view', 'nav-classes-btn'],
      ['chat', 'chat-view', 'nav-chat-btn'],
      ['account', 'account-view', 'nav-account-btn'],
    ];
    views.forEach(([key, viewId, btnId]) => {
      const active = view === key;
      const vEl = $(viewId);
      const bEl = $(btnId);
      if (vEl) vEl.hidden = !active;
      if (bEl) {
        bEl.classList.toggle('is-active', active);
        bEl.setAttribute('aria-pressed', active ? 'true' : 'false');
      }
    });

    if ($('topbar-page-title')) {
      $('topbar-page-title').textContent = VIEW_TITLES[view] || 'Tổng quan';
    }

    if (view === 'classroom') {
      loadAssignmentsList(true);
    } else if (view === 'classes' && typeof window.refreshTeacherClasses === 'function') {
      window.refreshTeacherClasses();
    } else if (view === 'schedule' && typeof window.refreshTeacherCalendar === 'function') {
      window.refreshTeacherCalendar();
    } else if (view === 'dashboard' && typeof window.refreshDashboardOverview === 'function') {
      window.refreshDashboardOverview();
    } else if (view === 'chat' && typeof window.onTeacherChatShown === 'function') {
      window.onTeacherChatShown();
    } else if (view === 'account' && typeof window.renderAccountView === 'function') {
      window.renderAccountView();
    }
  }
  window.switchMainView = switchMainView;
  window.getTeacherAssignmentsSummary = () => cls.assignments.slice();

  function populateAssignClassSelect() {
    const sel = $('assign-class-select');
    if (!sel) return;
    const prev = sel.value;
    clear(sel);
    sel.appendChild(h('option', { value: '' }, 'Không giới hạn theo lớp (mọi SV có mã đều vào được)'));
    const classes = typeof window.getTeacherClasses === 'function' ? window.getTeacherClasses() : [];
    classes.forEach((c) => {
      const opt = h('option', { value: String(c.id), 'data-name': c.name }, c.name + ' (' + c.n_students + ' sinh viên)');
      if (String(c.id) === prev) opt.selected = true;
      sel.appendChild(opt);
    });
  }

  /* ---------------- Modal Giao bài tập (hỗ trợ tuỳ chỉnh số lượng bài ở từng mức độ) ---------------- */

  const FALLBACK_LESSONS = [
    { bai: 16, title: 'Ngôn ngữ lập trình bậc cao và Python' },
    { bai: 17, title: 'Biến và lệnh gán' },
    { bai: 18, title: 'Các lệnh vào ra đơn giản' },
    { bai: 19, title: 'Câu lệnh rẽ nhánh if' },
    { bai: 20, title: 'Câu lệnh lặp for' },
    { bai: 21, title: 'Câu lệnh lặp while' },
    { bai: 22, title: 'Kiểu dữ liệu danh sách' },
    { bai: 23, title: 'Một số lệnh làm việc với dữ liệu danh sách' },
    { bai: 24, title: 'Xâu kí tự' },
    { bai: 25, title: 'Một số lệnh làm việc với xâu kí tự' },
    { bai: 26, title: 'Hàm trong Python' },
    { bai: 27, title: 'Tham số của hàm' },
    { bai: 28, title: 'Phạm vi của biến' },
    { bai: 29, title: 'Nhận biết lỗi chương trình' },
  ];

  function availableLessons() {
    const list = asArray(state && state.lessons);
    return list.length ? list : FALLBACK_LESSONS;
  }

  function detectTierKey(tierStr) {
    const raw = String(tierStr || '').toLowerCase()
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd');
    if (raw.indexOf('co ban') >= 0 || raw.indexOf('basic') >= 0) return 'basic';
    if (raw.indexOf('nang cao') >= 0 || raw.indexOf('advanced') >= 0) return 'advanced';
    return 'standard';
  }

  function countWorksheetsByTier(worksheets) {
    const counts = { basic: 0, standard: 0, advanced: 0 };
    asArray(worksheets).forEach((ws) => {
      counts[detectTierKey(ws && ws.tier)] += 1;
    });
    return counts;
  }

  function getStepperCounts() {
    const clamp = (v) => Math.max(0, Math.min(10, Math.round(Number(v) || 0)));
    return {
      basic: clamp($('assign-cnt-basic') && $('assign-cnt-basic').value),
      standard: clamp($('assign-cnt-standard') && $('assign-cnt-standard').value),
      advanced: clamp($('assign-cnt-advanced') && $('assign-cnt-advanced').value),
    };
  }

  function setStepperCounts(counts) {
    if ($('assign-cnt-basic')) $('assign-cnt-basic').value = String(counts.basic || 0);
    if ($('assign-cnt-standard')) $('assign-cnt-standard').value = String(counts.standard || 0);
    if ($('assign-cnt-advanced')) $('assign-cnt-advanced').value = String(counts.advanced || 0);
    updateTierCountSummary();
  }

  function updateTierCountSummary() {
    const wanted = getStepperCounts();
    const totalWanted = wanted.basic + wanted.standard + wanted.advanced;
    const loaded = countWorksheetsByTier(cls.modalPreparedWorksheets);
    const selectedBai = Number(($('assign-bai-select') && $('assign-bai-select').value) || cls.customTargetBai || DEFAULT_LESSON);
    const customReq = ($('assign-custom-req') && $('assign-custom-req').value.trim()) || '';

    const mismatch = (
      wanted.basic !== loaded.basic ||
      wanted.standard !== loaded.standard ||
      wanted.advanced !== loaded.advanced ||
      selectedBai !== Number(cls.customTargetBai) ||
      Boolean(customReq)
    );
    cls.modalCountsDirty = mismatch;

    const lbl = $('assign-total-count-label');
    if (lbl) {
      lbl.textContent = 'Tổng: ' + totalWanted + ' bài (' +
        wanted.basic + ' Cơ bản · ' + wanted.standard + ' Đạt chuẩn · ' + wanted.advanced + ' Nâng cao)';
    }
    const prepBtn = $('assign-prepare-btn');
    if (prepBtn && !cls.preparingWorksheets) {
      prepBtn.textContent = mismatch ? ('Áp dụng & Tạo ' + totalWanted + ' bài') : 'Tạo lại bộ đề';
      prepBtn.classList.toggle('assign-prepare-btn--dirty', mismatch);
    }
  }

  function populateAssignLessonSelect(selectedBai) {
    const sel = $('assign-bai-select');
    if (!sel) return;
    clear(sel);
    availableLessons().forEach((ls) => {
      const opt = h('option', { value: String(ls.bai) }, 'Bài ' + ls.bai + ' – ' + ls.title);
      if (Number(ls.bai) === Number(selectedBai)) opt.selected = true;
      sel.appendChild(opt);
    });
  }

  function defaultTitleForBai(bai) {
    const lesson = findLesson(bai) || availableLessons().find((l) => Number(l.bai) === Number(bai));
    return 'Bài tập Bài ' + bai + (lesson && lesson.title ? ' – ' + lesson.title : '');
  }

  function makeDeleteSvgButton(tip, onClick) {
    const btn = h('button', {
      type: 'button',
      class: 'ico-del-btn has-tip',
      'aria-label': tip,
      'data-tip': tip,
      onclick: onClick,
    });
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    const p1 = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p1.setAttribute('d', 'M18 6L6 18');
    const p2 = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p2.setAttribute('d', 'M6 6l12 12');
    svg.appendChild(p1);
    svg.appendChild(p2);
    btn.appendChild(svg);
    return btn;
  }

  function renderPreparedWorksheetsList() {
    const checksBox = $('assign-ws-checkboxes');
    if (!checksBox) return;
    clear(checksBox);
    const list = asArray(cls.modalPreparedWorksheets);
    if (!list.length) {
      checksBox.appendChild(h('p', { class: 'muted', style: 'margin:4px 0;font-size:13px' },
        'Chưa có đề bài nào trong danh sách. Hãy chọn số lượng bài ở trên rồi bấm Áp dụng.'));
      return;
    }

    list.forEach((ws, i) => {
      const nTests = asArray(ws.test_cases).length;
      const hiddenTests = asArray(ws.test_cases).filter((t) => t && t.is_edge_case).length;
      const tkey = detectTierKey(ws.tier);
      const chk = h('input', { type: 'checkbox', value: String(i), checked: true });
      const firstLine = String(ws.prompt_text || '').split('\n')[0].trim();

      const editorWrap = h('div', { class: 'assign-ws-editor', hidden: true });
      const promptTa = h('textarea', {
        class: 'input textarea',
        rows: '3',
        oninput: (e) => { ws.prompt_text = e.target.value; },
      }, ws.prompt_text || '');
      const starterTa = h('textarea', {
        class: 'input textarea mono',
        rows: '3',
        oninput: (e) => { ws.starter_code = e.target.value; },
      }, ws.starter_code || '');
      editorWrap.appendChild(h('div', { class: 'field' },
        h('span', { class: 'field__label' }, 'Nội dung đề bài hiển thị cho sinh viên'),
        promptTa
      ));
      editorWrap.appendChild(h('div', { class: 'field' },
        h('span', { class: 'field__label' }, 'Code khung ban đầu (`starter_code` – không chứa đáp án)'),
        starterTa
      ));

      const editToggle = h('button', {
        type: 'button',
        class: 'link-btn',
        onclick: () => {
          editorWrap.hidden = !editorWrap.hidden;
          editToggle.textContent = editorWrap.hidden ? 'Xem / sửa đề' : 'Thu gọn';
        },
      }, 'Xem / sửa đề');

      const removeBtn = makeDeleteSvgButton('Bỏ phiếu này khỏi đợt giao', async () => {
        const label = 'Phiếu ' + textOrDash(ws.tier);
        if (typeof window.confirmDeleteDialog === 'function') {
          const ok = await window.confirmDeleteDialog(
            'Bạn có chắc chắn muốn bỏ "' + label + '" khỏi đợt giao bài tập này không?',
            'Bỏ phiếu bài tập?'
          );
          if (!ok) return;
        }
        cls.modalPreparedWorksheets.splice(i, 1);
        setStepperCounts(countWorksheetsByTier(cls.modalPreparedWorksheets));
        renderPreparedWorksheetsList();
      });

      const row = h('div', { class: 'assign-ws-item' },
        h('div', { class: 'assign-ws-item__head' },
          h('label', { class: 'checkbox assign-ws-item__chk' },
            chk,
            h('span', { class: 'assign-tier-dot assign-tier-dot--' + tkey, 'aria-hidden': 'true' }),
            h('strong', null, 'Phiếu ' + textOrDash(ws.tier)),
            h('span', { class: 'assign-ws-item__meta' },
              textOrDash(ws.bloom_level) + ' · ' + nTests + ' test' + (hiddenTests ? ' (' + hiddenTests + ' ẩn)' : '')
            )
          ),
          h('div', { class: 'assign-ws-item__actions' }, editToggle, removeBtn)
        ),
        firstLine ? h('div', { class: 'assign-ws-item__preview' }, firstLine) : null,
        editorWrap
      );
      checksBox.appendChild(row);
    });
  }

  async function requestPrepareWorksheets(reuseSeeds) {
    const errEl = $('assign-create-error');
    const statusEl = $('assign-prepare-status');
    const prepBtn = $('assign-prepare-btn');
    if (errEl) errEl.hidden = true;

    const counts = getStepperCounts();
    const total = counts.basic + counts.standard + counts.advanced;
    if (total <= 0) {
      if (errEl) {
        errEl.textContent = 'Tổng số lượng bài tập phải lớn hơn hoặc bằng 1.';
        errEl.hidden = false;
      }
      return false;
    }

    const selectedBai = Number(($('assign-bai-select') && $('assign-bai-select').value) || cls.customTargetBai || DEFAULT_LESSON);
    const sameBaiAsSeeds = Number(selectedBai) === Number(cls.customTargetBai);
    const customReq = ($('assign-custom-req') && $('assign-custom-req').value.trim()) || '';

    cls.preparingWorksheets = true;
    if (prepBtn) {
      prepBtn.disabled = true;
      prepBtn.textContent = 'Đang chuẩn bị ' + total + ' bài…';
    }
    if (statusEl) {
      statusEl.textContent = 'Đang tạo và kiểm định AST + Sandbox cho ' + total + ' bài tập Bài ' + selectedBai + '…';
      statusEl.hidden = false;
    }

    try {
      const seeds = (reuseSeeds && sameBaiAsSeeds)
        ? (cls.modalPreparedWorksheets.length ? cls.modalPreparedWorksheets : cls.modalSeedWorksheets)
        : [];
      const res = await clsFetch('/api/assignments/prepare-worksheets', {
        method: 'POST',
        body: JSON.stringify({
          target_bai: selectedBai,
          basic_count: counts.basic,
          standard_count: counts.standard,
          advanced_count: counts.advanced,
          seed_worksheets: seeds,
          custom_request: customReq,
          reuse_seeds: Boolean(reuseSeeds && sameBaiAsSeeds && !customReq),
        }),
      });
      cls.customTargetBai = Number(res.target_bai) || selectedBai;
      cls.modalPreparedWorksheets = objs(res.worksheets);
      cls.customWorksheets = cls.modalPreparedWorksheets;
      if ($('assign-custom-req')) $('assign-custom-req').value = '';
      setStepperCounts(countWorksheetsByTier(cls.modalPreparedWorksheets));
      renderPreparedWorksheetsList();
      if (statusEl) {
        const modeTxt = res.mode === 'llm_hybrid' ? 'AI + Kiểm định AST/Sandbox' : 'Kho đề chuẩn kiểm định AST/Sandbox';
        statusEl.textContent = 'Đã sẵn sàng ' + cls.modalPreparedWorksheets.length + ' bài tập (' + modeTxt + ', đã lọc sạch chống lộ đáp án).';
        statusEl.hidden = false;
      }
      return true;
    } catch (err) {
      if (errEl) {
        errEl.textContent = err.message || 'Không chuẩn bị được bộ bài tập.';
        errEl.hidden = false;
      }
      if (statusEl) statusEl.hidden = true;
      return false;
    } finally {
      cls.preparingWorksheets = false;
      if (prepBtn) prepBtn.disabled = false;
      updateTierCountSummary();
    }
  }

  function populateAssignModal(worksheets, bai, titleText) {
    const resolvedBai = Number(bai) || DEFAULT_LESSON;
    cls.customTargetBai = resolvedBai;
    cls.modalSeedWorksheets = objs(worksheets).map((w) => Object.assign({}, w));
    cls.modalPreparedWorksheets = objs(worksheets).map((w) => Object.assign({}, w));

    populateAssignLessonSelect(resolvedBai);
    const autoTitle = defaultTitleForBai(resolvedBai);
    cls.modalAutoTitle = autoTitle;
    $('assign-title-input').value = titleText || autoTitle;
    $('assign-create-error').hidden = true;
    if ($('assign-prepare-status')) $('assign-prepare-status').hidden = true;
    if ($('assign-custom-req')) $('assign-custom-req').value = '';
    populateAssignClassSelect();

    if (cls.modalPreparedWorksheets.length) {
      setStepperCounts(countWorksheetsByTier(cls.modalPreparedWorksheets));
    } else {
      setStepperCounts({ basic: 1, standard: 1, advanced: 1 });
    }
    renderPreparedWorksheetsList();

    $('assign-modal').hidden = false;
    $('assign-title-input').focus();

    if (!cls.modalPreparedWorksheets.length) {
      requestPrepareWorksheets(false);
    }
  }

  function openAssignModal() {
    cls.customWorksheets = null;
    cls.customTargetBai = null;
    const run = state.run;
    const plan = run && run.final && run.final.plan;
    const worksheets = objs(plan && plan.worksheets);
    const bai = (run && run.lessonBai) || Number($('lesson-select') && $('lesson-select').value) || DEFAULT_LESSON;
    populateAssignModal(worksheets, bai, null);
  }

  function openStandaloneAssignModal() {
    cls.customWorksheets = null;
    const run = state.run;
    const plan = run && run.final && run.final.plan;
    const bai = (run && run.lessonBai) || Number($('lesson-select') && $('lesson-select').value) || DEFAULT_LESSON;
    const seeds = (run && Number(run.lessonBai) === Number(bai)) ? objs(plan && plan.worksheets) : [];
    populateAssignModal(seeds, bai, null);
  }

  window.openAssignModalWithWorksheets = function (worksheets, targetBai, suggestedTitle) {
    const list = objs(worksheets);
    if (!list.length) return;
    cls.customWorksheets = list;
    cls.customTargetBai = Number(targetBai) || DEFAULT_LESSON;
    populateAssignModal(list, cls.customTargetBai, suggestedTitle);
  };

  function closeAssignModal() {
    $('assign-modal').hidden = true;
    cls.customWorksheets = null;
    cls.customTargetBai = null;
    cls.modalSeedWorksheets = [];
    cls.modalPreparedWorksheets = [];
    cls.modalCountsDirty = false;
  }

  async function submitCreateAssignment(e) {
    e.preventDefault();
    const errEl = $('assign-create-error');
    errEl.hidden = true;

    // Nếu giảng viên vừa chỉnh số lượng bài hoặc đổi Bài học mà chưa bấm "Áp dụng", tự động đồng bộ trước khi tạo!
    if (cls.modalCountsDirty || !cls.modalPreparedWorksheets.length) {
      const ok = await requestPrepareWorksheets(true);
      if (!ok) return;
    }

    const run = state.run;
    const worksheets = cls.modalPreparedWorksheets;
    const checked = Array.from($('assign-ws-checkboxes').querySelectorAll('input[type="checkbox"]:checked'))
      .map((el) => Number(el.value))
      .filter((idx) => idx >= 0 && idx < worksheets.length);

    if (!checked.length) {
      errEl.textContent = 'Hãy chọn ít nhất 1 phiếu học tập để giao.';
      errEl.hidden = false;
      return;
    }

    const bai = Number(($('assign-bai-select') && $('assign-bai-select').value) || cls.customTargetBai || DEFAULT_LESSON);
    const lesson = findLesson(bai) || availableLessons().find((l) => Number(l.bai) === Number(bai));
    $('assign-submit-btn').disabled = true;

    const classSel = $('assign-class-select');
    const selectedClassId = classSel && classSel.value ? Number(classSel.value) : null;

    try {
      const created = await clsFetch('/api/assignments', {
        method: 'POST',
        body: JSON.stringify({
          title: $('assign-title-input').value.trim(),
          class_name: $('assign-class-input').value.trim(),
          class_id: selectedClassId,
          target_bai: bai,
          topic_name: (lesson && lesson.title) || '',
          thread_id: (run && Number(run.lessonBai) === Number(bai) && run.threadId) ? run.threadId : null,
          worksheets,
          selected_indices: checked,
          teacher_note: $('assign-note-input').value.trim(),
          settings: {
            ast_mode: $('assign-ast-mode').value,
            hide_edge_cases: $('assign-hide-edge').checked,
            max_submissions: Number($('assign-maxsub-input').value) || 0,
          },
        }),
      });
      closeAssignModal();
      cls.selectedId = created.id;
      switchMainView('classroom');
      clsNotify('info', 'Đã tạo đợt bài tập ' + created.code + ' (' + checked.length + ' bài)!', 'Sao chép đường link bên dưới để gửi cho cả lớp vào làm bài.');
    } catch (err) {
      errEl.textContent = err.message || 'Không tạo được đợt bài tập.';
      errEl.hidden = false;
    } finally {
      $('assign-submit-btn').disabled = false;
    }
  }

  /* ---------------- Danh sách Đợt bài tập & Bảng điều khiển ---------------- */

  function updateGlobalUnreadBadge() {
    const totalOpenQ = cls.assignments.reduce((s, a) => s + (Number(a.n_open_questions) || 0), 0);
    const badgeEl = $('nav-unread-q');
    const bellDot = $('util-bell-dot');
    if (bellDot) bellDot.hidden = totalOpenQ <= 0;
    if (!badgeEl) return;
    if (totalOpenQ > 0) {
      badgeEl.textContent = String(totalOpenQ);
      badgeEl.hidden = false;
    } else {
      badgeEl.hidden = true;
    }
  }

  async function loadAssignmentsList(loadDetailAfter) {
    try {
      const data = await clsFetch('/api/assignments');
      cls.assignments = objs(data && data.items);
      updateGlobalUnreadBadge();
      renderAssignmentsSidebar();
      window.dispatchEvent(new CustomEvent('teacher-assignments-updated', { detail: { assignments: cls.assignments } }));

      if (loadDetailAfter) {
        if (!cls.selectedId && cls.assignments.length) {
          cls.selectedId = cls.assignments[0].id;
        }
        if (cls.selectedId) {
          await loadAssignmentDetail(cls.selectedId);
        } else {
          $('cls-empty-state').hidden = false;
          $('cls-detail-wrap').hidden = true;
        }
      }
    } catch (err) {
      if (cls.view === 'classroom') {
        clsNotify('error', 'Không tải được danh sách bài tập:', err.message);
      }
    }
  }

  function renderAssignmentsSidebar() {
    const box = $('cls-assignment-list');
    if (!box) return;
    clear(box);
    if (!cls.assignments.length) {
      box.appendChild(h('p', { class: 'muted' }, 'Chưa có đợt bài tập nào.'));
      return;
    }
    cls.assignments.forEach((a) => {
      const active = Number(a.id) === Number(cls.selectedId);
      const btn = h('button', {
        type: 'button',
        class: 'cls-item' + (active ? ' is-selected' : ''),
        onclick: () => {
          cls.selectedId = a.id;
          renderAssignmentsSidebar();
          loadAssignmentDetail(a.id);
        },
      },
        h('div', { class: 'cls-item__top' },
          h('span', { class: 'cls-item__code' }, a.code),
          h('div', { style: 'display:flex;gap:6px;align-items:center' },
            a.n_open_questions > 0 ? badge(a.n_open_questions + ' hỏi', 'bad') : null,
            h('span', {
              class: 'cls-status-dot cls-item__status-dot ' + (a.status === 'open' ? 'is-open' : 'is-closed'),
              title: a.status === 'open' ? 'Đang mở nhận bài' : 'Đã đóng nộp bài',
              'aria-label': a.status === 'open' ? 'Đang mở nhận bài' : 'Đã đóng nộp bài',
              role: 'img',
            })
          )
        ),
        h('div', { class: 'cls-item__title' }, a.title),
        h('div', { class: 'cls-item__meta' },
          a.class_name ? h('span', null, 'Lớp: ' + a.class_name) : null,
          h('span', null, a.n_submitted_students + ' SV nộp (' + a.n_submissions + ' lượt)'),
          a.avg_score != null ? h('span', null, 'TB: ' + a.avg_score) : null
        )
      );
      box.appendChild(btn);
    });
  }

  async function loadAssignmentDetail(assignmentId) {
    try {
      const dash = await clsFetch('/api/assignments/' + encodeURIComponent(assignmentId));
      cls.dashboard = dash;
      $('cls-empty-state').hidden = true;
      $('cls-detail-wrap').hidden = false;
      renderAssignmentHeader(dash);
      renderActiveSubtab();
    } catch (err) {
      clsNotify('error', 'Không tải được chi tiết bài tập:', err.message);
    }
  }

  function renderAssignmentHeader(dash) {
    const a = dash.assignment;
    const st = dash.stats;
    const isOpen = a.status === 'open';

    $('cls-detail-title').textContent = a.title;

    const badges = $('cls-detail-badges');
    clear(badges);
    badges.appendChild(
      h('span', { class: 'cls-status-inline ' + (isOpen ? 'is-open' : 'is-closed') },
        h('span', { class: 'cls-status-dot', 'aria-hidden': 'true' }),
        isOpen ? 'Đang mở' : 'Đã đóng'
      )
    );

    const metaEl = $('cls-detail-meta');
    if (metaEl) {
      if (a.teacher_note) {
        metaEl.textContent = 'Lời dặn: ' + a.teacher_note + ' · Tạo lúc ' + fmtTime(a.created_at);
        metaEl.hidden = false;
      } else {
        metaEl.textContent = '';
        metaEl.hidden = true;
      }
    }

    const toggleBtn = $('cls-toggle-status-btn');
    if (toggleBtn) {
      const tip = isOpen ? 'Đóng nộp bài' : 'Mở lại nộp bài';
      toggleBtn.setAttribute('aria-label', tip);
      toggleBtn.setAttribute('data-tip', tip);
      toggleBtn.classList.toggle('is-closed', !isOpen);
    }

    $('cls-share-code-val').textContent = a.code;
    const shareUrl = studentPortalUrl(a.code);
    $('cls-share-url').value = shareUrl;
    $('cls-open-student-link').href = shareUrl;

    const qTab = $('cls-tab-questions');
    qTab.textContent = 'Thắc mắc' + (st.n_open_questions > 0 ? ' (' + st.n_open_questions + ' mới)' : ' (' + st.n_total_questions + ')');

    const statsGrid = $('cls-stats-grid');
    clear(statsGrid);
    const hasRoster = Number(st.roster_size || 0) > 0;
    const denom = hasRoster ? Math.max(1, Number(st.roster_size || 0)) : Math.max(1, Number(st.n_active_students || 0));
    const submittedCount = Number(st.n_submitted_students || 0);
    const pct = Math.min(100, Math.round((submittedCount / denom) * 100));

    const notSubmitted = hasRoster
      ? Math.max(0, Number(st.roster_size || 0) - submittedCount)
      : Math.max(0, Number(st.n_active_students || 0) - submittedCount);

    const parts = [];
    if (a.class_name) parts.push(h('strong', { class: 'cls-sum-strong' }, 'Lớp ' + a.class_name));
    parts.push(h('span', null,
      hasRoster
        ? (submittedCount + '/' + st.roster_size + ' đã nộp')
        : (submittedCount + ' đã nộp')
    ));
    parts.push(h('span', null, notSubmitted + ' chưa nộp'));

    parts.forEach((node, idx) => {
      if (idx > 0) statsGrid.appendChild(h('span', { class: 'cls-sum-sep', 'aria-hidden': 'true' }, '·'));
      statsGrid.appendChild(node);
    });

    const progFill = $('cls-progress-fill');
    if (progFill) {
      progFill.style.width = (hasRoster ? pct : (submittedCount > 0 ? 100 : 0)) + '%';
    }
  }

  /* ---------------- 3 Sub-tabs Chi tiết ---------------- */

  function selectSubtab(tabName) {
    cls.activeTab = tabName;
    document.querySelectorAll('#cls-subtabs [data-cls-tab]').forEach((btn) => {
      const active = btn.getAttribute('data-cls-tab') === tabName;
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    renderActiveSubtab();
  }

  function renderActiveSubtab() {
    const box = $('cls-tab-content');
    const toolbar = $('cls-tab-toolbar');
    if (!box || !cls.dashboard) return;
    clear(box);
    if (toolbar) clear(toolbar);
    if (cls.activeTab === 'students') renderStudentsTab(box, cls.dashboard);
    else if (cls.activeTab === 'submissions') renderSubmissionsTab(box, cls.dashboard);
    else renderQuestionsTab(box, cls.dashboard);
  }

  /* 1. Bảng điểm tổng hợp theo từng sinh viên */
  function renderStudentsTab(box, dash) {
    const worksheets = asArray(dash.assignment.worksheets);
    const searchInput = h('input', {
      type: 'search',
      class: 'cls-toolbar-input',
      placeholder: 'Tìm theo tên hoặc mã SV…',
      value: cls.studentSearch,
      oninput: (e) => {
        cls.studentSearch = e.target.value;
        renderTableRows();
      },
    });
    const stateFilter = h('select', {
      class: 'cls-toolbar-select',
      onchange: (e) => {
        cls.studentStateFilter = e.target.value;
        renderTableRows();
      },
    },
      h('option', { value: '' }, 'Tất cả trạng thái'),
      h('option', { value: 'submitted' }, 'Đã nộp bài'),
      h('option', { value: 'in_progress' }, 'Đang chạy thử'),
      h('option', { value: 'not_started' }, 'Chưa vào làm')
    );
    stateFilter.value = cls.studentStateFilter || '';
    const toolbar = $('cls-tab-toolbar');
    if (toolbar) {
      toolbar.appendChild(searchInput);
      toolbar.appendChild(stateFilter);
    } else {
      box.appendChild(h('div', { class: 'cls-filter-bar' }, searchInput, stateFilter));
    }

    if (!dash.students.length) {
      box.appendChild(h('p', { class: 'muted' }, 'Chưa có sinh viên nào vào chạy thử hoặc nộp bài.'));
      return;
    }

    const tbody = h('tbody');
    function statePill(activityState) {
      if (activityState === 'submitted') {
        return h('span', { class: 'cls-st-inline cls-st-inline--submitted' },
          h('span', { class: 'cls-st-dot', 'aria-hidden': 'true' }), 'Đã nộp'
        );
      }
      if (activityState === 'in_progress') {
        return h('span', { class: 'cls-st-inline cls-st-inline--in-progress' },
          h('span', { class: 'cls-st-dot', 'aria-hidden': 'true' }), 'Đang chạy thử'
        );
      }
      return h('span', { class: 'cls-st-inline cls-st-inline--not-started' },
        h('span', { class: 'cls-st-dot', 'aria-hidden': 'true' }), 'Chưa vào làm'
      );
    }

    function renderTableRows() {
      clear(tbody);
      const q = cls.studentSearch.trim().toLowerCase();
      const sf = cls.studentStateFilter || '';
      const filtered = dash.students.filter((st) => {
        if (sf && (st.activity_state || 'not_started') !== sf) return false;
        if (q && !st.student_name.toLowerCase().includes(q) && !st.student_code.toLowerCase().includes(q)) return false;
        return true;
      });
      if (!filtered.length) {
        tbody.appendChild(h('tr', null, h('td', { colspan: String(7 + worksheets.length), class: 'muted' }, 'Không tìm thấy sinh viên phù hợp.')));
        return;
      }
      filtered.forEach((st) => {
        const wsCells = worksheets.map((_, idx) => {
          const w = (st.worksheets && st.worksheets[idx]) || {};
          if (w.final_best_score == null) return h('td', { class: 'muted cls-nowrap' }, w.run_count ? ('Đang thử (' + w.run_count + ')') : '—');
          const kind = w.final_best_score >= 8 ? 'ok' : (w.final_best_score > 0 ? 'warn' : 'bad');
          return h('td', { class: 'cls-nowrap' },
            h('span', { class: 'cls-score cls-score--' + kind }, w.final_best_score + '/10'),
            w.ast_pass === false ? ' ' : null,
            w.ast_pass === false ? h('span', { class: 'cls-ast-flag', title: 'Có dùng lệnh vượt phạm vi bài' }, 'AST!') : null
          );
        });

        tbody.appendChild(h('tr', null,
          h('td', { class: 'cls-nowrap cls-num-cell' }, st.student_code),
          h('td', { class: 'cls-nowrap' }, h('strong', null, st.student_name)),
          h('td', { class: 'cls-nowrap' }, statePill(st.activity_state)),
          h('td', { class: 'cls-nowrap' }, st.completed_worksheets + '/' + st.total_worksheets),
          h('td', { class: 'cls-nowrap muted' }, st.total_runs + ' chạy · ' + st.total_submits + ' nộp'),
          wsCells,
          h('td', { class: 'cls-nowrap' }, st.average_score != null ? h('strong', null, String(st.average_score)) : '—'),
          h('td', { class: 'cls-nowrap' },
            st.total_submits > 0
              ? h('button', {
                  type: 'button',
                  class: 'link-btn cls-nowrap',
                  onclick: () => {
                    cls.subFilterStudent = st.student_code;
                    selectSubtab('submissions');
                  },
                }, 'Xem code (' + st.total_submits + ')')
              : h('span', { class: 'muted' }, 'Chưa nộp')
          )
        ));
      });
    }

    renderTableRows();
    const headRow = h('tr', null,
      h('th', null, 'Mã SV/HS'),
      h('th', null, 'Họ và tên'),
      h('th', null, 'Trạng thái'),
      h('th', null, 'Hoàn thành'),
      h('th', null, 'Hoạt động'),
      worksheets.map((ws, i) => h('th', null, 'Phiếu ' + (ws.tier || '#' + (i + 1)))),
      h('th', null, 'Điểm TB'),
      h('th', null, 'Chi tiết')
    );
    box.appendChild(h('div', { class: 'table-wrap cls-table-wrap' },
      h('table', { class: 'table cls-table' }, h('thead', null, headRow), tbody)
    ));
  }

  /* 2. Danh sách từng bài nộp + Xem toàn bộ Code + Test + Chấm nhận xét */
  function renderSubmissionsTab(box, dash) {
    const worksheets = asArray(dash.assignment.worksheets);

    const studentFilter = h('input', {
      type: 'search',
      class: 'input input--sm',
      placeholder: 'Lọc theo tên / mã SV…',
      value: cls.subFilterStudent,
      oninput: (e) => { cls.subFilterStudent = e.target.value; renderList(); },
    });

    const tierSelect = h('select', {
      class: 'input input--sm',
      onchange: (e) => { cls.subFilterTier = e.target.value; renderList(); },
    }, h('option', { value: '' }, 'Tất cả phiếu'));
    worksheets.forEach((ws, i) => {
      const opt = h('option', { value: String(i) }, 'Phiếu ' + (ws.tier || '#' + (i + 1)));
      if (cls.subFilterTier === String(i)) opt.selected = true;
      tierSelect.appendChild(opt);
    });

    const verdictSelect = h('select', {
      class: 'input input--sm',
      onchange: (e) => { cls.subFilterVerdict = e.target.value; renderList(); },
    },
      h('option', { value: '' }, 'Mọi kết quả'),
      Object.keys(VERDICT_BADGE).map((v) => {
        const opt = h('option', { value: v }, VERDICT_BADGE[v][0]);
        if (cls.subFilterVerdict === v) opt.selected = true;
        return opt;
      })
    );

    const clearFilterBtn = h('button', {
      type: 'button',
      class: 'btn btn--ghost btn--sm',
      onclick: () => {
        cls.subFilterStudent = '';
        cls.subFilterTier = '';
        cls.subFilterVerdict = '';
        renderActiveSubtab();
      },
    }, 'Xoá bộ lọc');

    box.appendChild(h('div', { class: 'cls-filter-bar' }, studentFilter, tierSelect, verdictSelect, clearFilterBtn));

    const listWrap = h('div', { class: 'cls-sub-list' });
    box.appendChild(listWrap);

    function renderList() {
      clear(listWrap);
      const q = cls.subFilterStudent.trim().toLowerCase();
      const items = asArray(dash.submissions).filter((s) => {
        if (q && !s.student_name.toLowerCase().includes(q) && !s.student_code.toLowerCase().includes(q)) return false;
        if (cls.subFilterTier !== '' && String(s.worksheet_index) !== cls.subFilterTier) return false;
        if (cls.subFilterVerdict && s.verdict !== cls.subFilterVerdict) return false;
        return true;
      });

      if (!items.length) {
        listWrap.appendChild(h('p', { class: 'muted' }, 'Không có bài nộp nào khớp bộ lọc.'));
        return;
      }

      items.forEach((sub) => {
        const vmeta = VERDICT_BADGE[sub.verdict] || [sub.verdict, 'muted'];
        const detailContainer = h('div', { hidden: true });
        let renderedDetail = false;

        const toggleBtn = h('button', {
          type: 'button',
          class: 'btn btn--ghost btn--sm',
          onclick: () => {
            detailContainer.hidden = !detailContainer.hidden;
            toggleBtn.textContent = detailContainer.hidden ? 'Xem code & chi tiết test' : 'Thu gọn';
            if (!renderedDetail) {
              renderedDetail = true;
              populateSubmissionDetail(detailContainer, sub);
            }
          },
        }, 'Xem code & chi tiết test');

        const card = h('article', { class: 'cls-sub-card' },
          h('div', { class: 'cls-sub-head' },
            h('div', { class: 'st-banner__badges', style: 'margin:0' },
              h('strong', null, sub.student_name),
              badge(sub.student_code, 'muted'),
              badge('Phiếu ' + sub.tier, 'info'),
              badge('Điểm: ' + sub.final_score + '/10' + (sub.teacher_score != null ? ' (GV sửa)' : ''), Number(sub.final_score) >= 8 ? 'ok' : 'warn'),
              badge(sub.passed_count + '/' + sub.total_count + ' test', 'muted'),
              badge(vmeta[0], vmeta[1]),
              !sub.ast_pass ? badge('AST vượt bài', 'warn') : null
            ),
            h('div', { style: 'display:flex;align-items:center;gap:10px' },
              h('span', { class: 'muted', style: 'font-size:12.5px' },
                'Chạy thử ' + sub.run_count_at_submit + ' lần · ' + sub.duration_ms + 'ms · ' + fmtTime(sub.submitted_at)),
              toggleBtn
            )
          ),
          sub.teacher_comment
            ? h('div', { class: 'cls-teacher-feedback' },
                h('span', { class: 'cls-teacher-feedback__label' }, 'Nhận xét của giảng viên'),
                h('div', { class: 'cls-teacher-feedback__body' }, sub.teacher_comment)
              )
            : null,
          detailContainer
        );
        listWrap.appendChild(card);
      });
    }

    renderList();
  }

  function populateSubmissionDetail(container, sub) {
    clear(container);
    const wrap = h('div', { style: 'display:flex;flex-direction:column;gap:12px;margin-top:6px' });

    // 1. Mã nguồn đầy đủ của sinh viên
    wrap.appendChild(h('div', null,
      h('div', { class: 'sub-title', style: 'margin-bottom:6px' }, 'Mã nguồn sinh viên nộp (`solution.py`)'),
      codeBlock(sub.code, '(Trống)')
    ));

    // 2. Cảnh báo AST Guard (nếu có)
    const astAll = [].concat(sub.ast_messages || [], sub.ast_warnings || []);
    if (astAll.length) {
      wrap.appendChild(h('div', { class: 'note note--warn', style: 'margin:0' },
        h('strong', null, 'Phát hiện từ AST Guard:'),
        h('ul', { style: 'margin:4px 0 0;padding-left:18px' }, astAll.map((m) => h('li', null, m)))
      ));
    }

    // 3. Bảng toàn bộ test case (giảng viên thấy đủ cả test biên ẩn)
    const cases = asArray(sub.cases);
    if (cases.length) {
      const tbody = h('tbody');
      cases.forEach((c, i) => {
        tbody.appendChild(h('tr', { class: c.passed ? '' : 'row-bad' },
          h('td', null, '#' + ((c.index != null ? c.index : i) + 1) + (c.is_edge_case ? ' (biên)' : '')),
          h('td', null, badge(c.passed ? 'PASS' : c.status, c.passed ? 'ok' : 'bad')),
          h('td', null, h('pre', { class: 'cell-code' }, c.stdin || '(trống)')),
          h('td', null, h('pre', { class: 'cell-code' }, c.expected || '(trống)')),
          h('td', null, c.error_type
            ? h('span', { class: 'text-bad' }, c.error_type + (c.error_line ? ' (dòng ' + c.error_line + ')' : '') + ': ' + (c.error_msg || ''))
            : h('pre', { class: 'cell-code' }, c.actual || '(trống)')
          )
        ));
      });
      wrap.appendChild(h('div', { class: 'table-wrap' },
        h('table', { class: 'table' },
          h('thead', null, h('tr', null,
            h('th', null, 'Test'),
            h('th', null, 'Kết quả'),
            h('th', null, 'Input (stdin)'),
            h('th', null, 'Output chuẩn'),
            h('th', null, 'Output của SV / Lỗi')
          )),
          tbody
        )
      ));
    }

    // 4. Form nhận xét & điều chỉnh điểm của giảng viên (mở rộng toàn chiều ngang, dễ đọc/viết)
    const scoreInput = h('input', {
      type: 'number',
      class: 'cls-review-score-input',
      min: '0',
      max: '10',
      step: '0.25',
      placeholder: String(sub.auto_score),
      value: sub.teacher_score != null ? String(sub.teacher_score) : '',
    });
    const commentInput = h('textarea', {
      class: 'cls-review-textarea',
      rows: '4',
      maxlength: '2000',
      placeholder: 'Nhập đánh giá chi tiết, góp ý sửa lỗi hoặc lời khen cho sinh viên (sinh viên sẽ đọc được ngay trong lịch sử nộp bài)…',
    }, sub.teacher_comment || '');
    const charCount = h('span', { class: 'cls-review-count' }, (sub.teacher_comment || '').length + ' / 2000 ký tự');
    commentInput.addEventListener('input', () => {
      charCount.textContent = commentInput.value.length + ' / 2000 ký tự';
    });
    const saveBtn = h('button', { type: 'button', class: 'cls-csv-btn' }, 'Lưu đánh giá & nhận xét');

    saveBtn.addEventListener('click', async () => {
      saveBtn.disabled = true;
      try {
        const rawScore = scoreInput.value.trim();
        await clsFetch('/api/submissions/' + encodeURIComponent(sub.id) + '/review', {
          method: 'PATCH',
          body: JSON.stringify({
            teacher_score: rawScore === '' ? null : Number(rawScore),
            teacher_comment: commentInput.value.trim(),
          }),
        });
        clsNotify('info', 'Đã lưu nhận xét cho ' + sub.student_name + '!', '');
        await loadAssignmentDetail(cls.selectedId);
      } catch (err) {
        clsNotify('error', 'Không lưu được nhận xét:', err.message);
      } finally {
        saveBtn.disabled = false;
      }
    });

    wrap.appendChild(h('div', { class: 'cls-review-box' },
      h('div', { class: 'cls-review-box__head' },
        h('div', { class: 'cls-review-box__title' }, 'Đánh giá & Nhận xét của giảng viên'),
        h('div', { class: 'cls-review-box__score' },
          h('label', { class: 'cls-review-box__score-lbl' }, 'Điểm điều chỉnh (0–10):'),
          scoreInput,
          h('span', { class: 'muted', style: 'font-size:12px' }, 'Chấm tự động: ' + sub.auto_score + '/10')
        )
      ),
      commentInput,
      h('div', { class: 'cls-review-box__foot' }, charCount, saveBtn)
    ));

    container.appendChild(wrap);
  }

  /* 3. Hộp thư Thắc mắc của sinh viên */
  function renderQuestionsTab(box, dash) {
    const filterSel = h('select', {
      class: 'input input--sm',
      onchange: (e) => { cls.qFilterStatus = e.target.value; renderQList(); },
    },
      h('option', { value: 'all', selected: cls.qFilterStatus === 'all' }, 'Tất cả câu hỏi (' + dash.questions.length + ')'),
      h('option', { value: 'open', selected: cls.qFilterStatus === 'open' }, 'Chưa trả lời (' + dash.stats.n_open_questions + ')')
    );
    box.appendChild(h('div', { class: 'cls-filter-bar' }, filterSel));

    const listWrap = h('div', { class: 'cls-sub-list' });
    box.appendChild(listWrap);

    function renderQList() {
      clear(listWrap);
      const qs = asArray(dash.questions).filter((q) => cls.qFilterStatus !== 'open' || q.status === 'open');
      if (!qs.length) {
        listWrap.appendChild(h('p', { class: 'muted' }, 'Không có thắc mắc nào trong mục này.'));
        return;
      }
      qs.forEach((q) => {
        const isOpen = q.status === 'open';
        const replyInput = h('textarea', {
          class: 'cls-reply-textarea',
          rows: '5',
          maxlength: '3000',
          placeholder: 'Nhập hướng dẫn / giải đáp gửi cho ' + q.student_name + '…',
        });
        replyInput.value = q.teacher_reply || '';

        function autoSizeReply() {
          replyInput.style.height = 'auto';
          const targetH = Math.min(420, Math.max(136, replyInput.scrollHeight + 4));
          replyInput.style.height = targetH + 'px';
        }
        replyInput.addEventListener('input', () => {
          autoSizeReply();
          replyCount.textContent = replyInput.value.length + ' / 3000 ký tự';
        });

        const replyCount = h('span', { class: 'cls-review-count' }, replyInput.value.length + ' / 3000 ký tự');
        const sendBtn = h('button', { type: 'button', class: 'cls-csv-btn' },
          isOpen ? 'Gửi phản hồi' : 'Cập nhật phản hồi'
        );

        sendBtn.addEventListener('click', async () => {
          const text = replyInput.value.trim();
          if (!text) return;
          sendBtn.disabled = true;
          try {
            await clsFetch('/api/questions/' + encodeURIComponent(q.id) + '/reply', {
              method: 'POST',
              body: JSON.stringify({ teacher_reply: text }),
            });
            await loadAssignmentsList(false);
            await loadAssignmentDetail(cls.selectedId);
          } catch (err) {
            clsNotify('error', 'Không gửi được phản hồi:', err.message);
          } finally {
            sendBtn.disabled = false;
          }
        });

        const aiNote = h('span', { class: 'cls-q-ai-note' });
        const socraticBtn = h('button', { type: 'button', class: 'cls-q-ai-btn' }, 'Gợi ý sư phạm (AI)');
        const detailedBtn = h('button', { type: 'button', class: 'cls-q-ai-btn' }, 'Giải chi tiết (AI)');

        async function runSuggest(style, btn) {
          socraticBtn.disabled = true;
          detailedBtn.disabled = true;
          const prevLabel = btn.textContent;
          btn.textContent = 'Đang soạn gợi ý…';
          aiNote.textContent = '';
          try {
            const res = await clsFetch('/api/questions/' + encodeURIComponent(q.id) + '/suggest-reply', {
              method: 'POST',
              body: JSON.stringify({ style }),
            });
            replyInput.value = res.suggested_reply || '';
            replyCount.textContent = replyInput.value.length + ' / 3000 ký tự';
            autoSizeReply();
            replyInput.focus();
            const astInfo = asArray(res.ast_notes).length ? (' · AST phát hiện ' + res.ast_notes.length + ' lỗi cú pháp/phạm vi') : '';
            aiNote.textContent = 'Đã điền bản nháp (' + (style === 'socratic' ? 'Sư phạm' : 'Chi tiết') + (res.mode === 'offline' ? ' · Offline' : '') + astInfo + ') — kiểm tra rồi bấm Gửi.';
          } catch (err) {
            clsNotify('error', 'Không tạo được gợi ý AI:', err.message);
          } finally {
            socraticBtn.disabled = false;
            detailedBtn.disabled = false;
            btn.textContent = prevLabel;
          }
        }

        socraticBtn.addEventListener('click', () => runSuggest('socratic', socraticBtn));
        detailedBtn.addEventListener('click', () => runSuggest('detailed', detailedBtn));

        const card = h('article', { class: 'cls-q-card' + (isOpen ? ' cls-q-card--open' : '') },
          h('div', { class: 'cls-sub-head' },
            h('div', { class: 'cls-q-meta' },
              h('strong', { class: 'cls-q-author' }, q.student_name),
              h('span', { class: 'cls-sum-sep', 'aria-hidden': 'true' }, '·'),
              h('span', { class: 'muted cls-num-cell', style: 'font-size:12.5px' }, q.student_code),
              h('span', { class: 'cls-sum-sep', 'aria-hidden': 'true' }, '·'),
              h('span', { style: 'font-size:12.5px;color:var(--text-2)' }, 'Phiếu ' + (q.tier || '#' + (q.worksheet_index + 1))),
              h('span', { class: 'cls-sum-sep', 'aria-hidden': 'true' }, '·'),
              h('span', { class: 'cls-st-inline ' + (isOpen ? 'cls-st-inline--in-progress' : 'cls-st-inline--submitted') },
                h('span', { class: 'cls-st-dot', 'aria-hidden': 'true' }),
                isOpen ? 'Chờ trả lời' : 'Đã trả lời'
              )
            ),
            h('span', { class: 'muted', style: 'font-size:12.5px' }, fmtTime(q.created_at))
          ),
          h('div', { class: 'cls-q-question prewrap' }, q.question_text),
          q.code_snapshot
            ? h('details', { class: 'st-scope-details' },
                h('summary', null, 'Xem đoạn code sinh viên đính kèm lúc đặt câu hỏi'),
                h('div', { style: 'margin-top:8px' }, codeBlock(q.code_snapshot))
              )
            : null,
          h('div', { class: 'cls-reply-form' },
            h('div', { class: 'cls-q-ai-bar' }, socraticBtn, detailedBtn, aiNote),
            replyInput,
            h('div', { class: 'cls-reply-form__foot' }, replyCount, sendBtn)
          )
        );
        listWrap.appendChild(card);
        requestAnimationFrame(autoSizeReply);
      });
    }

    renderQList();
  }

  /* ---------------- Khởi tạo ---------------- */

  function init() {
    if (!$('nav-classroom-btn')) return;

    if ($('nav-dashboard-btn')) {
      $('nav-dashboard-btn').addEventListener('click', () => switchMainView('dashboard'));
    }
    $('nav-planner-btn').addEventListener('click', () => switchMainView('planner'));
    if ($('nav-schedule-btn')) {
      $('nav-schedule-btn').addEventListener('click', () => switchMainView('schedule'));
    }
    $('nav-classroom-btn').addEventListener('click', () => switchMainView('classroom'));
    if ($('nav-classes-btn')) {
      $('nav-classes-btn').addEventListener('click', () => switchMainView('classes'));
    }
    if ($('nav-chat-btn')) {
      $('nav-chat-btn').addEventListener('click', () => switchMainView('chat'));
    }
    if ($('nav-account-btn')) {
      $('nav-account-btn').addEventListener('click', () => switchMainView('account'));
    }
    if ($('teacher-user-chip')) {
      $('teacher-user-chip').addEventListener('click', () => switchMainView('account'));
    }
    if ($('teacher-avatar-chip')) {
      $('teacher-avatar-chip').addEventListener('click', () => switchMainView('account'));
    }
    if ($('util-bell-btn')) {
      $('util-bell-btn').addEventListener('click', () => {
        switchMainView('classroom');
        selectSubtab('questions');
      });
    }

    if ($('assign-class-select')) {
      $('assign-class-select').addEventListener('change', (e) => {
        const sel = e.target;
        const opt = sel.options[sel.selectedIndex];
        const cname = opt ? opt.getAttribute('data-name') : '';
        if (cname && $('assign-class-input')) {
          $('assign-class-input').value = cname;
        }
      });
    }

    window.addEventListener('teacher-classes-updated', populateAssignClassSelect);
    window.addEventListener('teacher-auth-changed', (ev) => {
      const detail = (ev && ev.detail) || {};
      if (!detail.teacher && detail.authRequired) {
        cls.assignments = [];
        cls.selectedId = null;
        cls.dashboard = null;
        updateGlobalUnreadBadge();
        renderAssignmentsSidebar();
        $('cls-empty-state').hidden = false;
        $('cls-detail-wrap').hidden = true;
        window.dispatchEvent(new CustomEvent('teacher-assignments-updated', { detail: { assignments: [] } }));
      } else {
        cls.selectedId = null;
        cls.dashboard = null;
        loadAssignmentsList(cls.view === 'classroom');
      }
    });

    if ($('assign-open-btn')) {
      $('assign-open-btn').addEventListener('click', openAssignModal);
    }
    if ($('cls-new-assign-btn')) {
      $('cls-new-assign-btn').addEventListener('click', openStandaloneAssignModal);
    }
    if ($('cls-empty-new-btn')) {
      $('cls-empty-new-btn').addEventListener('click', openStandaloneAssignModal);
    }
    if ($('assign-bai-select')) {
      $('assign-bai-select').addEventListener('change', () => {
        const nextBai = Number($('assign-bai-select').value) || DEFAULT_LESSON;
        const curTitle = $('assign-title-input').value.trim();
        if (!curTitle || curTitle === cls.modalAutoTitle) {
          const nextTitle = defaultTitleForBai(nextBai);
          $('assign-title-input').value = nextTitle;
          cls.modalAutoTitle = nextTitle;
        }
        updateTierCountSummary();
      });
    }
    document.querySelectorAll('#assign-tier-counts [data-tier-step]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const tierKey = btn.getAttribute('data-tier-step');
        const delta = Number(btn.getAttribute('data-delta')) || 0;
        const inputEl = $('assign-cnt-' + tierKey);
        if (!inputEl) return;
        const nextVal = Math.max(0, Math.min(10, (Number(inputEl.value) || 0) + delta));
        inputEl.value = String(nextVal);
        updateTierCountSummary();
      });
    });
    ['assign-cnt-basic', 'assign-cnt-standard', 'assign-cnt-advanced'].forEach((id) => {
      if ($(id)) $(id).addEventListener('input', updateTierCountSummary);
    });
    if ($('assign-custom-req')) {
      $('assign-custom-req').addEventListener('input', updateTierCountSummary);
    }
    if ($('assign-prepare-btn')) {
      $('assign-prepare-btn').addEventListener('click', () => requestPrepareWorksheets(true));
    }
    $('assign-modal-close').addEventListener('click', closeAssignModal);
    $('assign-cancel-btn').addEventListener('click', closeAssignModal);
    $('assign-modal').addEventListener('click', (e) => {
      if (e.target === $('assign-modal')) closeAssignModal();
    });
    $('assign-create-form').addEventListener('submit', submitCreateAssignment);

    $('cls-refresh-list').addEventListener('click', () => loadAssignmentsList(true));
    $('cls-refresh-detail').addEventListener('click', () => {
      if (cls.selectedId) loadAssignmentDetail(cls.selectedId);
    });
    if ($('cls-ai-analyze-btn')) {
      $('cls-ai-analyze-btn').addEventListener('click', () => {
        if (!cls.dashboard || typeof window.openTeacherChat !== 'function') return;
        const a = cls.dashboard.assignment;
        window.openTeacherChat({
          presetMessage: '/phantichlop Phân tích kết quả, nhóm lỗi sai phổ biến và đề xuất kịch bản chữa bài cho đợt ' + a.code,
          autoSend: true,
        });
      });
    }

    $('cls-copy-link-btn').addEventListener('click', async () => {
      const btn = $('cls-copy-link-btn');
      const prevTip = 'Bấm để sao chép link gửi SV';
      try {
        await copyToClipboard($('cls-share-url').value);
        btn.setAttribute('data-tip', 'Đã sao chép link!');
        btn.classList.add('is-copied');
        setTimeout(() => {
          btn.setAttribute('data-tip', prevTip);
          btn.classList.remove('is-copied');
        }, 1600);
      } catch (_) {
        btn.setAttribute('data-tip', 'Không sao chép được');
      }
    });

    $('cls-toggle-status-btn').addEventListener('click', async () => {
      if (!cls.dashboard) return;
      const cur = cls.dashboard.assignment.status;
      const next = cur === 'open' ? 'closed' : 'open';
      try {
        await clsFetch('/api/assignments/' + encodeURIComponent(cls.selectedId), {
          method: 'PATCH',
          body: JSON.stringify({ status: next }),
        });
        await loadAssignmentsList(false);
        await loadAssignmentDetail(cls.selectedId);
      } catch (err) {
        clsNotify('error', 'Không đổi được trạng thái:', err.message);
      }
    });

    $('cls-export-csv-btn').addEventListener('click', () => {
      if (!cls.selectedId) return;
      window.location.href = '/api/assignments/' + encodeURIComponent(cls.selectedId) + '/export.csv';
    });

    if ($('cls-delete-assign-btn')) {
      $('cls-delete-assign-btn').addEventListener('click', async () => {
        if (!cls.selectedId || !cls.dashboard) return;
        const a = cls.dashboard.assignment;
        const label = (a && a.title ? '"' + a.title + '"' : 'này') + (a && a.code ? ' (' + a.code + ')' : '');
        const msg = 'Bạn có chắc chắn muốn xoá đợt bài tập ' + label + ' cùng toàn bộ bài nộp và điểm số của đợt này không?';
        const ok = typeof window.confirmDeleteDialog === 'function'
          ? await window.confirmDeleteDialog(msg, 'Xoá đợt bài tập?')
          : window.confirm(msg);
        if (!ok) return;
        const btn = $('cls-delete-assign-btn');
        if (btn) btn.disabled = true;
        try {
          await clsFetch('/api/assignments/' + encodeURIComponent(cls.selectedId), { method: 'DELETE' });
          cls.selectedId = null;
          cls.dashboard = null;
          $('cls-detail-wrap').hidden = true;
          clsNotify('info', 'Đã xoá đợt bài tập', label + '.');
          await loadAssignmentsList(true);
        } catch (err) {
          clsNotify('error', 'Không xoá được đợt bài tập:', err.message);
        } finally {
          if (btn) btn.disabled = false;
        }
      });
    }

    document.querySelectorAll('#cls-subtabs [data-cls-tab]').forEach((btn) => {
      btn.addEventListener('click', () => selectSubtab(btn.getAttribute('data-cls-tab')));
    });

    // Tải nhẹ danh sách ban đầu để hiện badge số câu hỏi chưa trả lời trên thanh điều hướng
    loadAssignmentsList(false);
    cls.pollTimer = setInterval(() => {
      if (document.hidden) return;
      loadAssignmentsList(false);
    }, 20000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
