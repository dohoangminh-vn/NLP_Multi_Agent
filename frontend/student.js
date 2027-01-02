/**
 * Cổng Làm Bài Tập Lập Trình cho Sinh viên / Học sinh (student.html).
 * - Kết nối nhóm API `/api/student/assignments/{code}...`
 * - Tuyệt đối không dùng innerHTML với dữ liệu từ máy chủ (an toàn XSS 100%).
 * - Hỗ trợ tự động lưu nháp (localStorage), đánh số dòng code, Tab 4 khoảng trắng,
 *   chạy thử (test mẫu hoặc custom stdin), nộp bài chấm tự động AST + Sandbox, và hỏi đáp với giảng viên.
 */
(function () {
  'use strict';
  if (typeof document === 'undefined') return;

  const STORAGE_ID_KEY = 'tin10_student_identity_v1';
  const $ = (id) => document.getElementById(id);

  function h(tag, props) {
    const node = document.createElement(tag);
    if (props) {
      Object.keys(props).forEach((k) => {
        const v = props[k];
        if (v == null || v === false) return;
        if (k === 'class') node.className = v;
        else if (k.slice(0, 2) === 'on' && typeof v === 'function') node.addEventListener(k.slice(2), v);
        else node.setAttribute(k, v === true ? '' : String(v));
      });
    }
    for (let i = 2; i < arguments.length; i++) append(node, arguments[i]);
    return node;
  }

  function append(parent, child) {
    if (child == null || child === false) return;
    if (Array.isArray(child)) {
      child.forEach((c) => append(parent, c));
      return;
    }
    parent.appendChild(child instanceof Node ? child : document.createTextNode(String(child)));
  }

  function clear(node) {
    while (node && node.firstChild) node.removeChild(node.firstChild);
  }

  function badge(text, kind) {
    return h('span', { class: 'badge badge--' + (kind || 'muted') }, text);
  }

  function formatTime(iso) {
    if (!iso) return '—';
    try {
      return new Date(iso).toLocaleString('vi-VN', {
        hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit',
      });
    } catch (_) {
      return String(iso);
    }
  }

  function richInline(str) {
    const parts = String(str == null ? '' : str).split(/`([^`]+)`/);
    return parts.map((p, i) => (i % 2 === 1 ? h('code', { class: 'inline-code' }, p) : p));
  }

  function renderPromptText(raw) {
    const lines = String(raw || '').replace(/\r\n/g, '\n').split('\n');
    const wrap = h('div', { class: 'rich-blocks' });
    let inFence = false;
    let codeBuf = [];
    let textBuf = [];

    function flushText() {
      const t = textBuf.join('\n').trim();
      if (t) wrap.appendChild(h('div', { class: 'prewrap' }, richInline(t)));
      textBuf = [];
    }
    function flushCode() {
      wrap.appendChild(h('pre', { class: 'code' }, h('code', null, codeBuf.join('\n'))));
      codeBuf = [];
    }

    lines.forEach((ln) => {
      if (/^\s*```/.test(ln)) {
        if (!inFence) { flushText(); inFence = true; }
        else { flushCode(); inFence = false; }
      } else if (inFence) codeBuf.push(ln);
      else textBuf.push(ln);
    });
    if (inFence) flushCode();
    else flushText();
    return wrap;
  }

  const VERDICT_META = {
    ACCEPTED: { label: 'ĐẠT 100% (ACCEPTED)', pill: 'pill--green', banner: 'ok' },
    SCOPE_VIOLATION: { label: 'Đúng test · Vượt phạm vi bài', pill: 'pill--waiting', banner: 'warn' },
    PARTIAL: { label: 'Đạt một phần (PARTIAL)', pill: 'pill--waiting', banner: 'warn' },
    INCOMPLETE: { label: 'Chưa hoàn thiện bài làm', pill: 'pill--red', banner: 'bad' },
    WRONG_ANSWER: { label: 'Sai kết quả (WRONG ANSWER)', pill: 'pill--red', banner: 'bad' },
    SYNTAX_ERROR: { label: 'Lỗi cú pháp (SYNTAX ERROR)', pill: 'pill--red', banner: 'bad' },
    RUNTIME_ERROR: { label: 'Lỗi khi chạy (RUNTIME ERROR)', pill: 'pill--red', banner: 'bad' },
    TIMEOUT: { label: 'Quá thời gian 2s (TIMEOUT)', pill: 'pill--red', banner: 'bad' },
  };

  function stripCodeForEffortCheck(src) {
    return String(src || '')
      .replace(/\r\n/g, '\n')
      .split('\n')
      .map((ln) => ln.split('#')[0].trim().replace(/\s+/g, ' '))
      .filter(Boolean)
      .join('\n');
  }

  function hasUnfilledBlank(src) {
    return String(src || '')
      .split('\n')
      .some((ln) => /(?:^|[^A-Za-z0-9])_{3,}(?:$|[^A-Za-z0-9])/.test(ln.split('#')[0]));
  }

  const state = {
    student: null,
    classAssignments: [],
    pendingUrlCode: '',
    code: '',
    studentName: '',
    studentCode: '',
    assignment: null,
    wsIndex: 0,
    progress: {},
    submissions: [],
    questions: [],
    busy: false,
    pollTimer: null,
  };

  function draftKey(wsIdx) {
    return [
      'tin10_draft',
      state.code.toUpperCase(),
      state.studentCode.toUpperCase(),
      wsIdx,
    ].join(':');
  }

  function saveIdentity() {
    try {
      localStorage.setItem(STORAGE_ID_KEY, JSON.stringify({
        code: state.code,
        studentName: state.studentName,
        studentCode: state.studentCode,
      }));
    } catch (_) { /* ignore quota */ }
  }

  function loadSavedIdentity() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_ID_KEY) || '{}') || {};
    } catch (_) {
      return {};
    }
  }

  function notify(kind, title, msg) {
    const box = h('div', { class: 'alert alert--' + (kind === 'error' ? 'error' : 'info') },
      h('div', { class: 'alert__body' },
        h('strong', null, title),
        msg ? ' ' + msg : null),
      h('button', { type: 'button', class: 'alert__close', onclick: () => box.remove() }, '×')
    );
    clear($('st-alerts'));
    $('st-alerts').appendChild(box);
  }

  const FIELD_LABELS = {
    student_code: 'Mã sinh viên',
    password: 'Mật khẩu',
    old_password: 'Mật khẩu hiện tại',
    new_password: 'Mật khẩu mới',
  };

  function formatApiDetail(detail, status) {
    if (!detail) return 'Lỗi HTTP ' + status;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail.map((item) => {
        if (!item || typeof item !== 'object') return String(item);
        const loc = Array.isArray(item.loc) ? item.loc : [];
        const key = String(loc[loc.length - 1] || '');
        const label = FIELD_LABELS[key] || key || 'Dữ liệu';
        const minLen = item.ctx && item.ctx.min_length;
        if (item.type === 'missing' || (item.type === 'string_too_short' && minLen === 1)) {
          return 'Vui lòng nhập ' + label + '.';
        }
        if (item.type === 'string_too_short' && minLen) {
          return label + ' phải có tối thiểu ' + minLen + ' ký tự.';
        }
        return label + ': ' + (item.msg || 'không hợp lệ') + '.';
      }).join(' ');
    }
    return String(detail);
  }

  const SVG_NS = 'http://www.w3.org/2000/svg';

  function makeSvgEl(tag, attrs) {
    const el = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach((k) => el.setAttribute(k, String(attrs[k])));
    }
    return el;
  }

  function setEyeIcon(btn, showing) {
    clear(btn);
    const svg = makeSvgEl('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
    if (showing) {
      svg.appendChild(makeSvgEl('path', { d: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z' }));
      svg.appendChild(makeSvgEl('circle', { cx: '12', cy: '12', r: '3' }));
    } else {
      svg.appendChild(makeSvgEl('path', { d: 'M17.94 17.94A10.94 10.94 0 0112 19c-6.5 0-10-7-10-7a21.8 21.8 0 015.06-5.94' }));
      svg.appendChild(makeSvgEl('path', { d: 'M9.9 4.24A9.12 9.12 0 0112 4c6.5 0 10 7 10 7a21.8 21.8 0 01-2.16 3.19' }));
      svg.appendChild(makeSvgEl('path', { d: 'M14.12 14.12a3 3 0 01-4.24-4.24' }));
      svg.appendChild(makeSvgEl('line', { x1: '1', y1: '1', x2: '23', y2: '23' }));
    }
    btn.appendChild(svg);
    btn.setAttribute('aria-pressed', String(Boolean(showing)));
    btn.setAttribute('aria-label', showing ? 'Ẩn mật khẩu' : 'Hiện mật khẩu');
    btn.setAttribute('title', showing ? 'Ẩn mật khẩu' : 'Hiện mật khẩu');
  }

  function resetPasswordToggles(root) {
    const scope = root || document;
    scope.querySelectorAll('.pwd-toggle[data-pwd-target]').forEach((btn) => {
      const input = $(btn.getAttribute('data-pwd-target'));
      if (input) input.type = 'password';
      setEyeIcon(btn, false);
    });
  }

  function bindPasswordToggles() {
    document.querySelectorAll('.pwd-toggle[data-pwd-target]').forEach((btn) => {
      if (btn.dataset.pwdBound === '1') return;
      btn.dataset.pwdBound = '1';
      setEyeIcon(btn, false);
      btn.addEventListener('click', () => {
        const input = $(btn.getAttribute('data-pwd-target'));
        if (!input) return;
        const willShow = input.type !== 'text';
        input.type = willShow ? 'text' : 'password';
        setEyeIcon(btn, willShow);
        input.focus();
        try {
          const end = input.value.length;
          input.setSelectionRange(end, end);
        } catch (_) {}
      });
    });
  }

  async function apiFetch(url, options) {
    const resp = await fetch(url, Object.assign({
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    }, options || {}));
    const text = await resp.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; } catch (_) { data = { detail: text }; }
    if (!resp.ok) {
      const err = new Error(formatApiDetail(data && data.detail, resp.status));
      err.status = resp.status;
      // Nếu phiên đăng nhập hết hạn / bị đá ra do đăng nhập máy khác / bị khoá tài khoản
      if (resp.status === 401 && url.indexOf('/api/auth/student/login') === -1 && state.student) {
        clearStudentLocalData();
        state.student = null;
        state.assignment = null;
        state.classAssignments = [];
        state.code = '';
        if (state.pollTimer) clearInterval(state.pollTimer);
        showStudentScreen('login');
        const loginErr = $('st-login-error');
        if (loginErr) {
          loginErr.textContent = 'Phiên đăng nhập đã kết thúc (do đăng nhập trên thiết bị khác, đổi mật khẩu hoặc tài khoản bị khoá). Vui lòng đăng nhập lại.';
          loginErr.hidden = false;
        }
      }
      throw err;
    }
    return data;
  }

  /* ---------------- Cập nhật giao diện làm bài ---------------- */

  function updateLineNumbers() {
    const ta = $('st-code-area');
    const gutter = $('st-line-numbers');
    const lines = (ta.value || '').split('\n').length;
    const nums = [];
    for (let i = 1; i <= lines; i++) nums.push(i);
    gutter.textContent = nums.join('\n');
    gutter.scrollTop = ta.scrollTop;
  }

  function currentWorksheet() {
    const list = (state.assignment && state.assignment.worksheets) || [];
    return list[state.wsIndex] || list[0] || null;
  }

  function getEditorInitialCode(ws, idx) {
    try {
      const savedDraft = localStorage.getItem(draftKey(idx));
      if (savedDraft !== null && savedDraft !== '') return savedDraft;
    } catch (_) { /* ignore */ }
    const prog = state.progress[idx];
    if (prog && prog.last_code) return prog.last_code;
    return (ws && ws.starter_code) || '';
  }

  function updateStudentTopbar(inWorkspace) {
    const st = state.student;
    if (st) {
      $('st-user-badge').textContent = st.full_name + ' · ' + st.student_code + ' · Lớp ' + st.class_name;
      $('st-user-badge').hidden = false;
      $('st-pwd-open-btn').hidden = false;
      $('st-logout-btn').hidden = false;
      $('st-back-dash-btn').hidden = !inWorkspace;
    } else {
      $('st-user-badge').hidden = true;
      $('st-pwd-open-btn').hidden = true;
      $('st-logout-btn').hidden = true;
      $('st-back-dash-btn').hidden = true;
    }
  }

  function showStudentScreen(screen) {
    $('st-login-section').hidden = screen !== 'login';
    $('st-dashboard-section').hidden = screen !== 'dashboard';
    $('st-workspace').hidden = screen !== 'workspace';
    updateStudentTopbar(screen === 'workspace');
    if (screen !== 'workspace') {
      $('st-header-title').textContent = 'Cổng Làm Bài Tập Lập Trình';
    }
  }

  function clearStudentLocalData() {
    try {
      localStorage.removeItem(STORAGE_ID_KEY);
      const keysToDrop = [];
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (k && k.indexOf('tin10_draft:') === 0) keysToDrop.push(k);
      }
      keysToDrop.forEach((k) => localStorage.removeItem(k));
    } catch (_) { /* ignore */ }
  }

  function renderDashboard() {
    const st = state.student;
    if (!st) return;
    $('st-dash-title').textContent = 'Bài tập của lớp ' + st.class_name;
    $('st-dash-sub').textContent = 'Xin chào ' + st.full_name + ' (' + st.student_code + '). Chọn bài tập bên dưới để vào làm và nộp chấm tự động.';
    $('st-must-change-pwd-banner').hidden = !st.must_change_password;

    const grid = $('st-class-assignments');
    clear(grid);
    if (!state.classAssignments.length) {
      grid.appendChild(h('p', { class: 'muted' }, 'Lớp ' + st.class_name + ' hiện chưa có đợt bài tập nào được giao. Bạn có thể bấm Làm mới hoặc nhập mã bài tập ở khung bên dưới.'));
      return;
    }
    state.classAssignments.forEach((a) => {
      const doneText = a.completed_worksheets + '/' + a.n_worksheets + ' phiếu đã nộp';
      const avgText = a.average_score != null ? ('Điểm TB: ' + a.average_score + '/10') : 'Chưa có điểm';
      const card = h('article', { class: 'st-assign-card' },
        h('div', null,
          h('div', { class: 'st-banner__badges' },
            badge(a.code, 'info'),
            badge('Bài ' + a.target_bai, 'muted'),
            a.status === 'open' ? badge('Đang mở', 'ok') : badge('Đã đóng', 'bad')
          ),
          h('div', { class: 'st-assign-card__title' }, a.title),
          h('div', { class: 'st-assign-card__meta' },
            h('span', null, doneText),
            h('span', null, avgText),
            a.due_at ? h('span', null, 'Hạn: ' + formatTime(a.due_at)) : null
          )
        ),
        h('div', { class: 'st-assign-card__foot' },
          h('span', { class: 'muted', style: 'font-size:12px' }, 'Giao lúc ' + formatTime(a.created_at)),
          h('button', {
            type: 'button',
            class: 'btn btn--primary btn--sm',
            onclick: () => enterAssignment(a.code),
          }, a.status === 'open' ? 'Vào làm bài' : 'Xem lại bài')
        )
      );
      grid.appendChild(card);
    });
  }

  async function loadStudentSession(autoOpenPending) {
    try {
      const data = await apiFetch('/api/auth/student/me');
      if (!data || !data.authenticated || !data.student) {
        state.student = null;
        state.classAssignments = [];
        showStudentScreen('login');
        return false;
      }
      state.student = data.student;
      state.studentName = data.student.full_name;
      state.studentCode = data.student.student_code;
      state.classAssignments = data.assignments || [];
      renderDashboard();
      if (data.student.force_pwd_change && data.student.must_change_password) {
        showStudentScreen('dashboard');
        openPwdModal(true);
        return true;
      }
      if (autoOpenPending && state.pendingUrlCode) {
        const codeToOpen = state.pendingUrlCode;
        state.pendingUrlCode = '';
        await enterAssignment(codeToOpen);
      } else {
        showStudentScreen('dashboard');
      }
      return true;
    } catch (_) {
      state.student = null;
      showStudentScreen('login');
      return false;
    }
  }

  function renderBannerAndTabs() {
    const a = state.assignment;
    if (!a) return;

    $('st-header-title').textContent = a.title;
    updateStudentTopbar(true);

    const badges = $('st-assignment-badges');
    clear(badges);
    badges.appendChild(badge('Mã: ' + a.code, 'info'));
    badges.appendChild(badge('Bài ' + a.target_bai + (a.topic_name ? ' · ' + a.topic_name : ''), 'muted'));
    if (a.class_name) badges.appendChild(badge('Lớp: ' + a.class_name, 'muted'));
    badges.appendChild(a.status === 'open' ? badge('Đang mở nộp bài', 'ok') : badge('Đã đóng nộp bài', 'bad'));
    if (a.due_at) badges.appendChild(badge('Hạn: ' + formatTime(a.due_at), 'warn'));

    $('st-assignment-title').textContent = a.title;
    const noteEl = $('st-assignment-note');
    if (a.teacher_note) {
      noteEl.textContent = 'Ghi chú giảng viên: ' + a.teacher_note;
      noteEl.hidden = false;
    } else {
      noteEl.hidden = true;
    }

    const worksheets = a.worksheets || [];
    let completed = 0;
    let sumScore = 0;
    worksheets.forEach((_, idx) => {
      const p = state.progress[idx];
      if (p && p.best_score != null) {
        completed++;
        sumScore += Number(p.best_score) || 0;
      }
    });

    const progBox = $('st-overall-progress');
    clear(progBox);
    progBox.appendChild(h('div', { class: 'st-progress-box__label' }, 'Tiến độ hoàn thành'));
    progBox.appendChild(h('div', { class: 'st-progress-box__val' },
      completed + '/' + worksheets.length + ' phiếu' +
      (completed > 0 ? ' · TB ' + (sumScore / worksheets.length).toFixed(1) : '')
    ));

    const tabs = $('st-ws-tabs');
    clear(tabs);
    worksheets.forEach((ws, idx) => {
      const p = state.progress[idx];
      const hasScore = p && p.best_score != null;
      const scoreBadge = hasScore
        ? badge(p.best_score + '/10', Number(p.best_score) >= 8 ? 'ok' : 'warn')
        : badge('Chưa nộp', 'muted');

      const btn = h('button', {
        type: 'button',
        role: 'tab',
        class: 'st-ws-tab',
        'aria-selected': idx === state.wsIndex ? 'true' : 'false',
        onclick: () => selectWorksheet(idx),
      }, 'Phiếu ' + (ws.tier || '#' + (idx + 1)), scoreBadge);
      tabs.appendChild(btn);
    });
  }

  function selectWorksheet(idx) {
    state.wsIndex = idx;
    renderBannerAndTabs();

    const a = state.assignment;
    const ws = currentWorksheet();
    if (!ws) return;

    $('st-problem-title').textContent = 'Phiếu ' + (ws.tier || '#' + (idx + 1));
    $('st-problem-meta').textContent =
      (ws.bloom_level ? 'Mức độ: ' + ws.bloom_level + ' · ' : '') +
      'Tổng số test chấm điểm: ' + (ws.total_test_cases || 0);

    const p = state.progress[idx];
    const bestPill = $('st-ws-best-pill');
    if (p && p.best_score != null) {
      bestPill.className = 'pill ' + (Number(p.best_score) >= 9.9 ? 'pill--green' : 'pill--waiting');
      bestPill.textContent = 'Điểm cao nhất: ' + p.best_score + '/10';
    } else {
      bestPill.className = 'pill pill--muted';
      bestPill.textContent = 'Chưa nộp';
    }

    clear($('st-problem-body'));
    $('st-problem-body').appendChild(renderPromptText(ws.prompt_text || '(Chưa có đề bài)'));
    $('st-scope-text').textContent = a.scope_summary || '';

    const hiddenCnt = Number(ws.hidden_test_cases || 0);
    const pubCnt = (ws.public_test_cases || []).length;
    $('st-hidden-test-note').textContent = (pubCnt === 0 && hiddenCnt > 0)
      ? ('Chấm bằng ' + hiddenCnt + ' test ẩn (ẩn đáp án mẫu)')
      : (hiddenCnt > 0 ? ('+ ' + hiddenCnt + ' test chấm ẩn khi nộp bài') : 'Hiển thị toàn bộ test');

    renderPublicTests(ws.public_test_cases || []);

    const ta = $('st-code-area');
    ta.value = getEditorInitialCode(ws, idx);
    updateLineNumbers();
    $('st-autosave-status').textContent = 'Tự động lưu nháp';
    $('st-submit-btn').disabled = a.status !== 'open';
    $('st-result-panel').hidden = true;

    updateRunStats();
    renderWorksheetHistory();
    renderQuestions();
  }

  function renderPublicTests(publicCases) {
    const box = $('st-public-tests');
    clear(box);
    if (!publicCases.length) {
      box.appendChild(h('p', { class: 'muted' },
        'Bài tập này chấm điểm tự động trên bộ test ẩn (không hiển thị trước đáp án đầu ra). Hãy viết câu lệnh/biểu thức theo yêu cầu đề bài và bấm Chạy thử để kiểm tra kết quả chương trình của bạn.'));
      return;
    }
    const tbody = h('tbody');
    publicCases.forEach((tc, i) => {
      tbody.appendChild(h('tr', null,
        h('td', null, '#' + (i + 1)),
        h('td', null, h('pre', { class: 'cell-code' }, tc.stdin_data || '(trống)')),
        h('td', null, h('pre', { class: 'cell-code' }, tc.expected_stdout || '(trống)'))
      ));
    });
    box.appendChild(h('div', { class: 'table-wrap' },
      h('table', { class: 'table' },
        h('thead', null, h('tr', null,
          h('th', null, 'Test'),
          h('th', null, 'Đầu vào (stdin)'),
          h('th', null, 'Đầu ra mong đợi')
        )),
        tbody
      )
    ));
  }

  function updateRunStats() {
    const p = state.progress[state.wsIndex] || { run_count: 0, submit_count: 0 };
    const maxSub = Number((state.assignment && state.assignment.settings && state.assignment.settings.max_submissions) || 0);
    const subLabel = maxSub > 0 ? (p.submit_count + '/' + maxSub) : String(p.submit_count || 0);
    $('st-run-stats').textContent = 'Chạy thử: ' + (p.run_count || 0) + ' lần · Đã nộp: ' + subLabel + ' lần';
  }

  function renderAstAlerts(messages, warnings) {
    const all = [].concat(messages || [], warnings || []);
    if (!all.length) return null;
    return h('div', { class: 'st-ast-box' },
      h('div', { class: 'st-ast-box__title' }, 'Lưu ý kiểm định cú pháp & phạm vi SGK (AST Guard):'),
      h('ul', null, all.map((m) => h('li', null, m)))
    );
  }

  function renderCasesTable(cases) {
    if (!cases || !cases.length) return null;
    const tbody = h('tbody');
    cases.forEach((c, idx) => {
      const ok = !!c.passed;
      const isHidden = !!c.hidden;
      const detailNode = isHidden
        ? h('span', { class: 'muted' }, 'Test biên ẩn (chỉ hiện trạng thái Đạt / Chưa đạt)')
        : (c.error_type
            ? h('span', { class: 'text-bad' },
                c.error_type + (c.error_line ? ' (dòng ' + c.error_line + ')' : '') +
                (c.error_msg ? ': ' + c.error_msg : ''))
            : h('div', null,
                h('div', null, h('strong', null, 'Input: '), h('code', { class: 'mono' }, c.stdin || '(trống)')),
                h('div', null, h('strong', null, 'Mong đợi: '), h('code', { class: 'mono' }, c.expected || '(trống)')),
                h('div', null, h('strong', null, 'Kết quả code bạn: '), h('code', { class: 'mono' }, c.actual || '(trống)'))
              )
          );

      tbody.appendChild(h('tr', { class: ok ? '' : 'row-bad' },
        h('td', null, '#' + ((c.index != null ? c.index : idx) + 1) + (c.is_edge_case ? ' (biên)' : '')),
        h('td', null, badge(ok ? 'PASS' : c.status, ok ? 'ok' : 'bad')),
        h('td', null, detailNode)
      ));
    });

    return h('div', { class: 'table-wrap' },
      h('table', { class: 'table' },
        h('thead', null, h('tr', null,
          h('th', null, 'Test'),
          h('th', null, 'Trạng thái'),
          h('th', null, 'Chi tiết đối chiếu')
        )),
        tbody
      )
    );
  }

  function showRunResult(res) {
    const panel = $('st-result-panel');
    const pill = $('st-result-pill');
    const body = $('st-result-body');
    clear(body);
    panel.hidden = false;

    if (res.mode === 'custom_stdin') {
      $('st-result-title').textContent = 'Kết quả chạy thử với dữ liệu tự nhập';
      const ok = res.status === 'OK';
      pill.className = 'pill ' + (ok ? 'pill--green' : 'pill--red');
      pill.textContent = ok ? 'CHẠY THÀNH CÔNG' : res.status;

      const astBox = renderAstAlerts(res.ast_messages, res.ast_warnings);
      if (astBox) body.appendChild(astBox);

      if (res.error_type) {
        body.appendChild(h('p', { class: 'text-bad' },
          res.error_type + (res.error_line ? ' tại dòng ' + res.error_line : '') + ': ' + (res.error_msg || '')));
      }
      body.appendChild(h('div', { class: 'field' },
        h('span', { class: 'field__label' }, 'Kết quả in ra màn hình (stdout):'),
        h('pre', { class: 'code' }, h('code', null, res.stdout || '(không có dữ liệu in ra)'))
      ));
    } else if (res.verdict === 'INCOMPLETE') {
      $('st-result-title').textContent = 'Chưa hoàn thiện mã nguồn';
      pill.className = 'pill pill--red';
      pill.textContent = 'CHƯA LÀM BÀI';
      const astBox = renderAstAlerts(res.ast_messages, res.ast_warnings);
      if (astBox) body.appendChild(astBox);
    } else {
      $('st-result-title').textContent = 'Kết quả chạy thử trên bộ Test mẫu';
      const allPass = res.passed_count === res.total_count && res.total_count > 0;
      pill.className = 'pill ' + (allPass ? 'pill--green' : 'pill--waiting');
      pill.textContent = 'Đạt ' + res.passed_count + '/' + res.total_count + ' test mẫu (chưa tính nộp chính thức)';

      const astBox = renderAstAlerts(res.ast_messages, res.ast_warnings);
      if (astBox) body.appendChild(astBox);
      const tbl = renderCasesTable(res.cases);
      if (tbl) body.appendChild(tbl);
    }
    panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function showSubmitResult(sub) {
    const panel = $('st-result-panel');
    const pill = $('st-result-pill');
    const body = $('st-result-body');
    clear(body);
    panel.hidden = false;

    const meta = VERDICT_META[sub.verdict] || { label: sub.verdict, pill: 'pill--muted', banner: 'warn' };
    $('st-result-title').textContent = 'Kết quả chấm bài chính thức (Lần nộp #' + sub.id + ')';
    pill.className = 'pill ' + meta.pill;
    pill.textContent = meta.label;

    body.appendChild(h('div', { class: 'st-score-banner st-score-banner--' + meta.banner },
      h('div', null,
        h('strong', null, 'Điểm chấm tự động'),
        h('p', { class: 'muted' },
          'Vượt qua ' + sub.passed_count + '/' + sub.total_count + ' test case · Thời gian chấm: ' + (sub.duration_ms || 0) + ' ms')
      ),
      h('div', { class: 'st-score-big' }, sub.final_score + ' / 10')
    ));

    const astBox = renderAstAlerts(sub.ast_messages, sub.ast_warnings);
    if (astBox) body.appendChild(astBox);
    const tbl = renderCasesTable(sub.cases);
    if (tbl) body.appendChild(tbl);
    panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function renderWorksheetHistory() {
    const box = $('st-history-list');
    clear(box);
    const wsSubs = state.submissions.filter((s) => Number(s.worksheet_index) === Number(state.wsIndex));
    $('st-history-count').textContent = wsSubs.length ? (wsSubs.length + ' lần nộp') : '';
    if (!wsSubs.length) {
      box.appendChild(h('p', { class: 'muted' }, 'Bạn chưa nộp bài lần nào cho phiếu này.'));
      return;
    }
    const list = h('div', { class: 'st-history-list' });
    wsSubs.forEach((s, i) => {
      const attemptNo = wsSubs.length - i;
      const meta = VERDICT_META[s.verdict] || { label: s.verdict };
      const item = h('div', { class: 'st-history-item' },
        h('div', { class: 'st-history-item__top' },
          h('div', { class: 'st-banner__badges' },
            h('strong', null, 'Lần #' + attemptNo),
            badge(s.final_score + '/10', Number(s.final_score) >= 8 ? 'ok' : (Number(s.final_score) > 0 ? 'warn' : 'bad')),
            badge(s.passed_count + '/' + s.total_count + ' test', 'muted'),
            badge(meta.label, s.verdict === 'ACCEPTED' ? 'ok' : 'muted')
          ),
          h('div', { class: 'st-banner__badges' },
            h('span', { class: 'muted', style: 'font-size:12px' }, formatTime(s.submitted_at)),
            h('button', {
              type: 'button',
              class: 'link-btn',
              onclick: () => {
                $('st-code-area').value = s.code || '';
                updateLineNumbers();
                showSubmitResult(s);
              },
            }, 'Xem kết quả & nạp lại code')
          )
        )
      );
      if (s.teacher_comment || s.teacher_score != null) {
        item.appendChild(h('div', { class: 'st-teacher-feedback' },
          h('strong', null, 'Nhận xét của giảng viên' + (s.teacher_score != null ? ' (Điểm GV: ' + s.teacher_score + '/10)' : '') + ': '),
          s.teacher_comment || 'Đã chấm điểm.'
        ));
      }
      list.appendChild(item);
    });
    box.appendChild(list);
  }

  function renderQuestions() {
    const box = $('st-qa-list');
    clear(box);
    if (!state.questions.length) {
      box.appendChild(h('p', { class: 'muted' }, 'Chưa có thắc mắc nào được gửi.'));
      return;
    }
    state.questions.forEach((q) => {
      const answered = q.status === 'answered' && q.teacher_reply;
      const card = h('div', { class: 'st-qa-card' + (answered ? ' st-qa-card--answered' : '') },
        h('div', { class: 'st-qa-card__head' },
          h('span', null, 'Phiếu ' + (q.tier || '#' + (q.worksheet_index + 1)) + ' · ' + formatTime(q.created_at)),
          answered ? badge('Đã trả lời', 'ok') : badge('Đang chờ giảng viên', 'warn')
        ),
        h('div', { class: 'st-qa-card__q' }, q.question_text)
      );
      if (answered) {
        card.appendChild(h('div', { class: 'st-qa-card__reply' },
          h('strong', null, 'Giảng viên phản hồi: '),
          q.teacher_reply
        ));
      }
      box.appendChild(card);
    });
  }

  /* ---------------- Giao tiếp API ---------------- */

  async function refreshHistoryOnly() {
    if (!state.code || !state.studentCode) return;
    const hist = await apiFetch(
      '/api/student/assignments/' + encodeURIComponent(state.code) +
      '/history?student_code=' + encodeURIComponent(state.studentCode)
    );
    state.progress = hist.progress || {};
    state.submissions = hist.submissions || [];
    state.questions = hist.questions || [];
  }

  async function enterAssignment(code) {
    const manualErr = $('st-manual-error');
    if (manualErr) manualErr.hidden = true;
    if (!state.student) {
      state.pendingUrlCode = (code || '').trim().toUpperCase();
      showStudentScreen('login');
      return;
    }
    try {
      const cleanCode = String(code || '').trim().toUpperCase();
      const pub = await apiFetch('/api/student/assignments/' + encodeURIComponent(cleanCode));
      state.code = pub.code;
      state.studentName = state.student.full_name;
      state.studentCode = state.student.student_code;
      state.assignment = pub;
      saveIdentity();

      await refreshHistoryOnly();

      const url = new URL(window.location.href);
      url.searchParams.set('code', state.code);
      window.history.replaceState({}, '', url.toString());

      showStudentScreen('workspace');
      selectWorksheet(0);
      startLightPolling();
    } catch (err) {
      const msg = err.message || 'Không thể vào bài tập.';
      if (!$('st-dashboard-section').hidden && manualErr) {
        manualErr.textContent = msg;
        manualErr.hidden = false;
      } else {
        notify('error', 'Không vào được bài tập:', msg);
        showStudentScreen('dashboard');
      }
    }
  }

  function startLightPolling() {
    if (state.pollTimer) clearInterval(state.pollTimer);
    // Chỉ làm mới nhẹ mỗi 25s khi tab đang mở và có câu hỏi đang chờ giảng viên hoặc bài chấm tay
    state.pollTimer = setInterval(async () => {
      if (document.hidden || state.busy || $('st-workspace').hidden) return;
      const hasOpenQ = state.questions.some((q) => q.status === 'open');
      if (!hasOpenQ && !state.submissions.length) return;
      try {
        await refreshHistoryOnly();
        renderBannerAndTabs();
        renderWorksheetHistory();
        renderQuestions();
      } catch (_) { /* bỏ qua lỗi mạng tạm thời */ }
    }, 25000);
  }

  async function handleRun() {
    if (state.busy) return;
    const code = $('st-code-area').value;
    if (!code.trim()) {
      notify('error', 'Chưa có code:', 'Hãy viết chương trình Python trước khi bấm Chạy thử.');
      return;
    }
    const useCustom = $('st-use-custom-stdin').checked;
    const customStdin = useCustom ? $('st-custom-stdin').value : null;

    state.busy = true;
    $('st-run-btn').disabled = true;
    $('st-submit-btn').disabled = true;
    $('st-run-btn').textContent = 'Đang chạy…';
    try {
      const res = await apiFetch('/api/student/assignments/' + encodeURIComponent(state.code) + '/run', {
        method: 'POST',
        body: JSON.stringify({
          student_name: state.studentName,
          student_code: state.studentCode,
          worksheet_index: state.wsIndex,
          code,
          custom_stdin: customStdin,
        }),
      });
      const prev = state.progress[state.wsIndex] || { run_count: 0, submit_count: 0 };
      prev.run_count = res.run_count || ((prev.run_count || 0) + 1);
      state.progress[state.wsIndex] = prev;
      updateRunStats();
      showRunResult(res);
    } catch (err) {
      notify('error', 'Không chạy thử được:', err.message);
    } finally {
      state.busy = false;
      $('st-run-btn').disabled = false;
      $('st-submit-btn').disabled = state.assignment.status !== 'open';
      $('st-run-btn').textContent = 'Chạy thử (Run)';
    }
  }

  async function handleSubmit() {
    if (state.busy) return;
    const code = $('st-code-area').value;
    const ws = currentWorksheet();
    const cleanedCode = stripCodeForEffortCheck(code);
    if (!cleanedCode) {
      notify('error', 'Chưa có câu lệnh Python:', 'Mã nguồn đang để trống hoặc chỉ có dòng chú thích. Hãy viết chương trình trước khi nộp bài.');
      $('st-code-area').focus();
      return;
    }
    if (hasUnfilledBlank(code)) {
      notify('error', 'Chưa hoàn thiện chỗ trống:', 'Mã nguồn vẫn còn chỗ khuyết `___` chưa được điền. Hãy hoàn thiện trước khi nộp chấm điểm.');
      $('st-code-area').focus();
      return;
    }
    const cleanedStarter = stripCodeForEffortCheck(ws && ws.starter_code);
    if (cleanedStarter && cleanedCode === cleanedStarter) {
      notify('error', 'Bạn chưa làm bài:', 'Mã nguồn hiện tại vẫn giữ nguyên 100% code khung ban đầu. Hãy viết hoặc sửa lời giải theo yêu cầu đề bài trước khi nộp.');
      $('st-code-area').focus();
      return;
    }
    state.busy = true;
    $('st-run-btn').disabled = true;
    $('st-submit-btn').disabled = true;
    $('st-submit-btn').textContent = 'Đang chấm điểm…';
    try {
      const sub = await apiFetch('/api/student/assignments/' + encodeURIComponent(state.code) + '/submit', {
        method: 'POST',
        body: JSON.stringify({
          student_name: state.studentName,
          student_code: state.studentCode,
          worksheet_index: state.wsIndex,
          code,
        }),
      });
      await refreshHistoryOnly();
      renderBannerAndTabs();
      updateRunStats();
      renderWorksheetHistory();
      const p = state.progress[state.wsIndex];
      if (p && p.best_score != null) {
        const bestPill = $('st-ws-best-pill');
        bestPill.className = 'pill ' + (Number(p.best_score) >= 9.9 ? 'pill--green' : 'pill--waiting');
        bestPill.textContent = 'Điểm cao nhất: ' + p.best_score + '/10';
      }
      showSubmitResult(sub);
    } catch (err) {
      notify('error', 'Không nộp được bài:', err.message);
    } finally {
      state.busy = false;
      $('st-run-btn').disabled = false;
      $('st-submit-btn').disabled = state.assignment.status !== 'open';
      $('st-submit-btn').textContent = 'Nộp bài chấm điểm';
    }
  }

  async function handleAskQuestion(e) {
    e.preventDefault();
    const input = $('st-qa-input');
    const questionText = input.value.trim();
    if (questionText.length < 2) {
      notify('error', 'Câu hỏi quá ngắn:', 'Hãy mô tả cụ thể thắc mắc của bạn.');
      return;
    }
    const attach = $('st-qa-attach-code').checked;
    $('st-qa-send').disabled = true;
    try {
      await apiFetch('/api/student/assignments/' + encodeURIComponent(state.code) + '/questions', {
        method: 'POST',
        body: JSON.stringify({
          student_name: state.studentName,
          student_code: state.studentCode,
          worksheet_index: state.wsIndex,
          question_text: questionText,
          code_snapshot: attach ? $('st-code-area').value : '',
        }),
      });
      input.value = '';
      await refreshHistoryOnly();
      renderQuestions();
      notify('info', 'Đã gửi thắc mắc!', 'Giảng viên sẽ nhận được câu hỏi kèm ngữ cảnh bài làm của bạn.');
    } catch (err) {
      notify('error', 'Không gửi được câu hỏi:', err.message);
    } finally {
      $('st-qa-send').disabled = false;
    }
  }

  /* ---------------- Khởi tạo sự kiện ---------------- */

  function bindCodeEditorShortcuts() {
    const ta = $('st-code-area');
    let saveTimer = null;

    ta.addEventListener('scroll', () => {
      $('st-line-numbers').scrollTop = ta.scrollTop;
    });

    ta.addEventListener('input', () => {
      updateLineNumbers();
      $('st-autosave-status').textContent = 'Đang lưu nháp…';
      if (saveTimer) clearTimeout(saveTimer);
      saveTimer = setTimeout(() => {
        try {
          localStorage.setItem(draftKey(state.wsIndex), ta.value);
          $('st-autosave-status').textContent = 'Đã lưu nháp';
        } catch (_) {
          $('st-autosave-status').textContent = 'Tự động lưu nháp';
        }
      }, 300);
    });

    ta.addEventListener('keydown', (e) => {
      if (e.key === 'Tab') {
        e.preventDefault();
        const start = ta.selectionStart;
        const end = ta.selectionEnd;
        const val = ta.value;
        if (!e.shiftKey) {
          ta.value = val.slice(0, start) + '    ' + val.slice(end);
          ta.selectionStart = ta.selectionEnd = start + 4;
        } else {
          const lineStart = val.lastIndexOf('\n', start - 1) + 1;
          const prefix = val.slice(lineStart, lineStart + 4);
          const remove = prefix === '    ' ? 4 : (prefix.startsWith(' ') ? prefix.match(/^ +/)[0].length : 0);
          if (remove > 0) {
            ta.value = val.slice(0, lineStart) + val.slice(lineStart + remove);
            ta.selectionStart = ta.selectionEnd = Math.max(lineStart, start - remove);
          }
        }
        ta.dispatchEvent(new Event('input'));
      } else if (e.key === 'Enter') {
        const start = ta.selectionStart;
        const val = ta.value;
        const lineStart = val.lastIndexOf('\n', start - 1) + 1;
        const currentLine = val.slice(lineStart, start);
        const indentMatch = /^([ \t]*)/.exec(currentLine);
        let indent = indentMatch ? indentMatch[1] : '';
        if (currentLine.trimEnd().endsWith(':')) indent += '    ';
        if (indent) {
          e.preventDefault();
          const end = ta.selectionEnd;
          ta.value = val.slice(0, start) + '\n' + indent + val.slice(end);
          ta.selectionStart = ta.selectionEnd = start + 1 + indent.length;
          ta.dispatchEvent(new Event('input'));
        }
      }
    });
  }

  let forcePwdMode = false;

  function openPwdModal(forced) {
    forcePwdMode = Boolean(forced);
    $('st-pwd-old').value = '';
    $('st-pwd-new').value = '';
    $('st-pwd-confirm').value = '';
    $('st-pwd-error').hidden = true;
    if ($('st-pwd-close')) $('st-pwd-close').hidden = forcePwdMode;
    if ($('st-pwd-cancel')) $('st-pwd-cancel').hidden = forcePwdMode;
    if ($('st-pwd-force-note')) $('st-pwd-force-note').hidden = !forcePwdMode;
    resetPasswordToggles($('st-pwd-modal'));
    $('st-pwd-modal').hidden = false;
    $('st-pwd-old').focus();
  }

  function closePwdModal() {
    if (forcePwdMode) return;
    resetPasswordToggles($('st-pwd-modal'));
    $('st-pwd-modal').hidden = true;
  }

  function init() {
    bindPasswordToggles();
    const saved = loadSavedIdentity();
    const params = new URLSearchParams(window.location.search);
    const urlCode = (params.get('code') || '').trim().toUpperCase();
    state.pendingUrlCode = urlCode;

    if ($('st-login-code') && saved.studentCode) {
      $('st-login-code').value = saved.studentCode;
    }
    if (urlCode && $('st-pending-code-note')) {
      $('st-pending-code-note').textContent = 'Sau khi đăng nhập, hệ thống sẽ tự động mở bài tập mã ' + urlCode + '.';
      $('st-pending-code-note').hidden = false;
    }

    $('st-login-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const errEl = $('st-login-error');
      errEl.hidden = true;
      const student_code = ($('st-login-code').value || '').trim();
      const password = $('st-login-pass').value || '';
      if (!student_code || !password) {
        errEl.textContent = 'Vui lòng nhập đầy đủ Mã SV/HS và mật khẩu.';
        errEl.hidden = false;
        return;
      }
      $('st-login-submit').disabled = true;
      $('st-login-submit').textContent = 'Đang đăng nhập…';
      try {
        const res = await apiFetch('/api/auth/student/login', {
          method: 'POST',
          body: JSON.stringify({ student_code, password }),
        });
        $('st-login-pass').value = '';
        resetPasswordToggles($('st-login-form'));
        state.student = res.student;
        state.studentName = res.student.full_name;
        state.studentCode = res.student.student_code;
        saveIdentity();
        await loadStudentSession(true);
      } catch (err) {
        errEl.textContent = err.message || 'Đăng nhập thất bại.';
        errEl.hidden = false;
      } finally {
        $('st-login-submit').disabled = false;
        $('st-login-submit').textContent = 'Đăng nhập';
      }
    });

    $('st-manual-code-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const code = ($('st-manual-code-input').value || '').trim();
      if (!code) return;
      enterAssignment(code);
    });

    $('st-dash-refresh').addEventListener('click', () => loadStudentSession(false));

    $('st-back-dash-btn').addEventListener('click', async () => {
      state.assignment = null;
      state.code = '';
      const url = new URL(window.location.href);
      url.searchParams.delete('code');
      window.history.replaceState({}, '', url.toString());
      await loadStudentSession(false);
    });

    $('st-logout-btn').addEventListener('click', async () => {
      try { await apiFetch('/api/auth/student/logout', { method: 'POST' }); } catch (_) {}
      clearStudentLocalData();
      state.student = null;
      state.assignment = null;
      state.classAssignments = [];
      state.code = '';
      if ($('st-login-code')) $('st-login-code').value = '';
      if ($('st-code-area')) $('st-code-area').value = '';
      if (state.pollTimer) clearInterval(state.pollTimer);
      forcePwdMode = false;
      if ($('st-pwd-modal')) $('st-pwd-modal').hidden = true;
      showStudentScreen('login');
    });

    $('st-pwd-open-btn').addEventListener('click', () => openPwdModal(false));
    $('st-banner-pwd-btn').addEventListener('click', () => openPwdModal(false));
    $('st-pwd-close').addEventListener('click', closePwdModal);
    $('st-pwd-cancel').addEventListener('click', closePwdModal);
    $('st-pwd-modal').addEventListener('click', (e) => {
      if (e.target === $('st-pwd-modal')) closePwdModal();
    });

    $('st-pwd-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const errEl = $('st-pwd-error');
      errEl.hidden = true;
      const old_password = $('st-pwd-old').value || '';
      const new_password = $('st-pwd-new').value || '';
      const confirm_password = $('st-pwd-confirm').value || '';
      if (new_password.length < 6) {
        errEl.textContent = 'Mật khẩu mới cần tối thiểu 6 ký tự.';
        errEl.hidden = false;
        return;
      }
      if (new_password !== confirm_password) {
        errEl.textContent = 'Mật khẩu nhập lại không khớp.';
        errEl.hidden = false;
        return;
      }
      $('st-pwd-submit').disabled = true;
      try {
        await apiFetch('/api/auth/student/change-password', {
          method: 'POST',
          body: JSON.stringify({ old_password, new_password }),
        });
        const wasForced = forcePwdMode;
        forcePwdMode = false;
        if (state.student) {
          state.student.must_change_password = false;
          $('st-must-change-pwd-banner').hidden = true;
        }
        closePwdModal();
        notify('info', 'Đã đổi mật khẩu thành công!', 'Các thiết bị khác (nếu có) đã được đăng xuất để bảo vệ tài khoản của bạn.');
        if (wasForced && state.pendingUrlCode) {
          const codeToOpen = state.pendingUrlCode;
          state.pendingUrlCode = '';
          await enterAssignment(codeToOpen);
        }
      } catch (err) {
        errEl.textContent = err.message || 'Không đổi được mật khẩu.';
        errEl.hidden = false;
      } finally {
        $('st-pwd-submit').disabled = false;
      }
    });

    $('st-reset-code').addEventListener('click', () => {
      const ws = currentWorksheet();
      $('st-code-area').value = (ws && ws.starter_code) || '';
      try { localStorage.removeItem(draftKey(state.wsIndex)); } catch (_) { /* ignore */ }
      updateLineNumbers();
      $('st-autosave-status').textContent = 'Đã khôi phục code khung';
    });

    $('st-use-custom-stdin').addEventListener('change', (e) => {
      $('st-custom-stdin-wrap').hidden = !e.target.checked;
    });

    $('st-run-btn').addEventListener('click', handleRun);
    $('st-submit-btn').addEventListener('click', handleSubmit);
    $('st-qa-form').addEventListener('submit', handleAskQuestion);
    $('st-qa-refresh').addEventListener('click', async () => {
      try {
        await refreshHistoryOnly();
        renderQuestions();
        renderWorksheetHistory();
      } catch (err) {
        notify('error', 'Không tải lại được:', err.message);
      }
    });

    bindCodeEditorShortcuts();
    loadStudentSession(true);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
