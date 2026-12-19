/* Xác thực Giảng viên, Lịch sử Giáo án riêng & Quản lý Danh sách Lớp học (auth_teacher.js). */
'use strict';

(function (global) {
  if (typeof document === 'undefined') return;

  const $ = (id) => document.getElementById(id);

  function h(tag, attrs, ...children) {
    const el = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === 'class') el.className = v;
        else if (k === 'text') el.textContent = String(v);
        else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
        else el.setAttribute(k, v === true ? '' : String(v));
      }
    }
    for (const c of children.flat()) {
      if (c === null || c === undefined || c === false) continue;
      el.appendChild(typeof c === 'string' || typeof c === 'number' ? document.createTextNode(String(c)) : c);
    }
    return el;
  }

  function clear(el) {
    while (el && el.firstChild) el.removeChild(el.firstChild);
    return el;
  }

  const FIELD_LABELS = {
    username: 'Tên đăng nhập',
    full_name: 'Họ và tên',
    password: 'Mật khẩu',
    invite_code: 'Mã mời giảng viên',
    student_code: 'Mã sinh viên',
    old_password: 'Mật khẩu hiện tại',
    new_password: 'Mật khẩu mới',
    name: 'Tên lớp',
  };

  function formatApiDetail(detail, status) {
    if (!detail) return `Lỗi máy chủ (${status})`;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      const msgs = detail.map((item) => {
        if (!item || typeof item !== 'object') return String(item);
        const loc = Array.isArray(item.loc) ? item.loc : [];
        const fieldKey = String(loc[loc.length - 1] || '');
        const label = FIELD_LABELS[fieldKey] || fieldKey || 'Dữ liệu';
        const minLen = item.ctx && item.ctx.min_length;
        const maxLen = item.ctx && item.ctx.max_length;
        if (item.type === 'missing' || (item.type === 'string_too_short' && minLen === 1)) {
          return `Vui lòng nhập ${label}.`;
        }
        if (item.type === 'string_too_short' && minLen) {
          return `${label} phải có tối thiểu ${minLen} ký tự.`;
        }
        if (item.type === 'string_too_long' && maxLen) {
          return `${label} không được vượt quá ${maxLen} ký tự.`;
        }
        return `${label}: ${item.msg || 'không hợp lệ'}.`;
      });
      return msgs.join(' ');
    }
    return String(detail);
  }

  async function apiJson(url, opts) {
    const resp = await fetch(url, {
      credentials: 'same-origin',
      ...(opts || {}),
    });
    const text = await resp.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (_) {}
    if (!resp.ok) {
      const rawMsg = data && (data.detail !== undefined ? data.detail : data.message);
      const err = new Error(formatApiDetail(rawMsg, resp.status));
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  function resetPasswordToggles(root) {
    const scope = root || document;
    scope.querySelectorAll('.pwd-toggle[data-pwd-target]').forEach((btn) => {
      const input = $(btn.getAttribute('data-pwd-target'));
      if (input) input.type = 'password';
      btn.textContent = 'Hiện';
      btn.setAttribute('aria-pressed', 'false');
      btn.setAttribute('aria-label', 'Hiện mật khẩu');
    });
  }

  function bindPasswordToggles(root) {
    const scope = root || document;
    scope.querySelectorAll('.pwd-toggle[data-pwd-target]').forEach((btn) => {
      if (btn.dataset.pwdBound === '1') return;
      btn.dataset.pwdBound = '1';
      btn.addEventListener('click', () => {
        const input = $(btn.getAttribute('data-pwd-target'));
        if (!input) return;
        const showing = input.type === 'text';
        input.type = showing ? 'password' : 'text';
        btn.textContent = showing ? 'Hiện' : 'Ẩn';
        btn.setAttribute('aria-pressed', String(!showing));
        btn.setAttribute('aria-label', showing ? 'Hiện mật khẩu' : 'Ẩn mật khẩu');
        input.focus();
        try {
          const end = input.value.length;
          input.setSelectionRange(end, end);
        } catch (_) {}
      });
    });
  }

  function clearInvalid(form) {
    if (!form) return;
    form.querySelectorAll('.is-invalid').forEach((el) => el.classList.remove('is-invalid'));
  }

  function markInvalid(input) {
    if (!input) return;
    input.classList.add('is-invalid');
    input.focus();
  }

  function fmtTime(iso) {
    if (!iso) return '—';
    try {
      const d = new Date(iso);
      if (isNaN(d.getTime())) return iso;
      return d.toLocaleString('vi-VN', {
        hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit',
      });
    } catch (_) {
      return iso;
    }
  }

  function csvEscape(v) {
    const s = String(v == null ? '' : v);
    if (/[",\r\n]/.test(s)) return '"' + s.replace(/"/g, '""') + '"';
    return s;
  }

  function downloadCsv(filename, rows) {
    const content = '\ufeff' + rows.map((r) => r.map(csvEscape).join(',')).join('\r\n');
    const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  }

  const state = {
    authRequired: true,
    teacher: null,
    classes: [],
    selectedClassId: null,
    selectedClass: null,
    lastCreds: [],
    searchQuery: '',
    lessons: [],
  };

  function showRosterAlert(kind, msg) {
    const box = $('roster-alerts');
    if (!box) return;
    clear(box);
    const closeBtn = h('button', {
      type: 'button',
      class: 'alert__close',
      'aria-label': 'Đóng',
      onclick: () => clear(box),
    }, '×');
    box.appendChild(h('div', { class: `alert alert--${kind}` }, h('span', { text: msg }), closeBtn));
  }

  function setAuthMode(mode) {
    const isLogin = mode === 'login';
    const tabLogin = $('auth-tab-login');
    const tabReg = $('auth-tab-register');
    const formLogin = $('teacher-login-form');
    const formReg = $('teacher-register-form');
    if (tabLogin) tabLogin.setAttribute('aria-selected', String(isLogin));
    if (tabReg) tabReg.setAttribute('aria-selected', String(!isLogin));
    if (formLogin) {
      formLogin.hidden = !isLogin;
      clearInvalid(formLogin);
    }
    if (formReg) {
      formReg.hidden = isLogin;
      clearInvalid(formReg);
    }
    if ($('auth-login-error')) { $('auth-login-error').hidden = true; $('auth-login-error').textContent = ''; }
    if ($('auth-reg-error')) { $('auth-reg-error').hidden = true; $('auth-reg-error').textContent = ''; }
    resetPasswordToggles($('teacher-auth-overlay'));
    if ($('auth-modal-title')) {
      $('auth-modal-title').textContent = isLogin ? 'Đăng nhập Giảng viên' : 'Đăng ký Giảng viên mới';
    }
    const firstInput = isLogin ? $('auth-login-user') : $('auth-reg-user');
    if (firstInput) firstInput.focus();
  }

  function updateTeacherUi() {
    const overlay = $('teacher-auth-overlay');
    const chip = $('teacher-user-chip');
    const logoutBtn = $('teacher-logout-btn');
    if (state.teacher) {
      if (overlay) overlay.hidden = true;
      if (chip) {
        chip.hidden = false;
        chip.textContent = `GV: ${state.teacher.full_name} (${state.teacher.username})`;
      }
      if (logoutBtn) logoutBtn.hidden = false;
    } else {
      if (overlay) overlay.hidden = !state.authRequired;
      if (chip) {
        chip.hidden = true;
        chip.textContent = '';
      }
      if (logoutBtn) logoutBtn.hidden = true;
    }
  }

  function broadcastAuthChange() {
    global.dispatchEvent(new CustomEvent('teacher-auth-changed', {
      detail: { teacher: state.teacher, authRequired: state.authRequired },
    }));
  }

  async function checkTeacherAuth() {
    try {
      const health = await apiJson('/api/health');
      if (health && typeof health.auth_required === 'boolean') {
        state.authRequired = health.auth_required;
      }
    } catch (_) {}

    try {
      const data = await apiJson('/api/auth/teacher/me');
      state.teacher = data && data.authenticated ? data.teacher : null;
    } catch (_) {
      state.teacher = null;
    }
    updateTeacherUi();
    broadcastAuthChange();
    if (state.teacher || !state.authRequired) {
      await Promise.all([loadTeacherLessons(), loadClasses()]);
    } else {
      clearLocalData();
    }
  }

  function clearLocalData() {
    state.classes = [];
    state.selectedClassId = null;
    state.selectedClass = null;
    state.lastCreds = [];
    state.lessons = [];
    renderTeacherLessons();
    renderClassList();
    renderClassDetail();
    hideCredsBanner();
  }

  // =====================================================================
  // Lịch sử Giáo án riêng của Giảng viên
  // =====================================================================

  async function loadTeacherLessons() {
    if (!state.teacher && state.authRequired) {
      state.lessons = [];
      renderTeacherLessons();
      return;
    }
    try {
      const data = await apiJson('/api/teacher/lessons');
      state.lessons = (data && data.items) || [];
    } catch (_) {
      state.lessons = [];
    }
    renderTeacherLessons();
  }

  function renderTeacherLessons() {
    const list = $('teacher-lesson-history');
    if (!list) return;
    clear(list);
    if (!state.lessons.length) {
      list.appendChild(h('p', {
        class: 'field__note',
        text: 'Chưa có giáo án nào được lưu. Khi soạn xong giáo án, hệ thống sẽ tự động lưu tại đây.',
      }));
      return;
    }
    const modeMap = { '45m_theory': '45p Lý thuyết', '45m_practice': '45p Thực hành', '90m_full': '90p Trọn bài' };
    state.lessons.forEach((item) => {
      const openBtn = h('button', {
        type: 'button',
        class: 'btn btn--ghost btn--sm',
        onclick: () => openSavedLesson(item.thread_id),
      }, 'Mở lại');
      const delBtn = h('button', {
        type: 'button',
        class: 'btn btn--danger-ghost btn--sm',
        onclick: () => deleteSavedLesson(item.thread_id),
      }, 'Xoá');
      list.appendChild(h(
        'div',
        { class: 'lesson-history-item' },
        h('div', { class: 'lesson-history-item__title', text: `Bài ${item.target_bai} – ${item.topic_name || 'Giáo án Tin 10'}` }),
        h(
          'div',
          { class: 'lesson-history-item__meta' },
          h('span', { class: 'chip chip--muted', text: modeMap[item.scope_mode] || item.scope_mode }),
          h('span', { text: fmtTime(item.updated_at) })
        ),
        h('div', { class: 'lesson-history-item__actions' }, openBtn, delBtn)
      ));
    });
  }

  async function openSavedLesson(threadId) {
    try {
      const detail = await apiJson(`/api/teacher/lessons/${encodeURIComponent(threadId)}`);
      if (typeof global.loadSavedLessonPlan === 'function') {
        global.loadSavedLessonPlan(detail);
      }
    } catch (err) {
      if (typeof global.showAlert === 'function') {
        global.showAlert('err', err.message || 'Không mở được giáo án đã lưu.');
      }
    }
  }

  async function deleteSavedLesson(threadId) {
    if (!global.confirm('Xoá giáo án này khỏi lịch sử của bạn?')) return;
    try {
      await apiJson(`/api/teacher/lessons/${encodeURIComponent(threadId)}`, { method: 'DELETE' });
      await loadTeacherLessons();
    } catch (err) {
      if (typeof global.showAlert === 'function') {
        global.showAlert('err', err.message || 'Không xoá được giáo án.');
      }
    }
  }

  // =====================================================================
  // Quản lý Lớp học & Danh sách Sinh viên
  // =====================================================================

  async function loadClasses(preferredClassId) {
    if (!state.teacher && state.authRequired) {
      state.classes = [];
      renderClassList();
      renderClassDetail();
      return [];
    }
    try {
      const data = await apiJson('/api/classes');
      state.classes = (data && data.items) || [];
    } catch (_) {
      state.classes = [];
    }
    renderClassList();
    if (preferredClassId) {
      state.selectedClassId = preferredClassId;
    } else if (state.selectedClassId && !state.classes.some((c) => c.id === state.selectedClassId)) {
      state.selectedClassId = null;
      state.selectedClass = null;
    }
    if (!state.selectedClassId && state.classes.length) {
      state.selectedClassId = state.classes[0].id;
    }
    if (state.selectedClassId) {
      await loadClassDetail(state.selectedClassId);
    } else {
      renderClassDetail();
    }
    global.dispatchEvent(new CustomEvent('teacher-classes-updated', { detail: { classes: state.classes } }));
    return state.classes;
  }

  function renderClassList() {
    const list = $('cls-roster-list');
    if (!list) return;
    clear(list);
    if (!state.classes.length) {
      list.appendChild(h('p', {
        class: 'field__note',
        text: 'Bạn chưa tạo lớp nào. Hãy điền thông tin ở khung bên dưới để tạo lớp đầu tiên.',
      }));
      return;
    }
    state.classes.forEach((cls) => {
      const btn = h(
        'button',
        {
          type: 'button',
          class: `cls-item${cls.id === state.selectedClassId ? ' is-selected' : ''}`,
          onclick: () => {
            state.selectedClassId = cls.id;
            hideCredsBanner();
            renderClassList();
            loadClassDetail(cls.id);
          },
        },
        h(
          'div',
          { class: 'cls-item__top' },
          h('span', { class: 'cls-item__title', text: cls.name }),
          cls.academic_year ? h('span', { class: 'chip chip--muted', text: cls.academic_year }) : null
        ),
        h(
          'div',
          { class: 'cls-item__meta' },
          h('span', { text: `${cls.n_students} sinh viên` }),
          h('span', { text: `${cls.n_assignments} đợt bài tập` })
        )
      );
      list.appendChild(btn);
    });
  }

  async function loadClassDetail(classId) {
    if (!classId) {
      state.selectedClass = null;
      renderClassDetail();
      return;
    }
    try {
      state.selectedClass = await apiJson(`/api/classes/${classId}`);
    } catch (err) {
      showRosterAlert('err', err.message || 'Không tải được danh sách lớp.');
      state.selectedClass = null;
    }
    renderClassDetail();
  }

  function renderClassDetail() {
    const empty = $('roster-empty-state');
    const wrap = $('roster-detail-wrap');
    if (!empty || !wrap) return;
    if (!state.selectedClass) {
      empty.hidden = false;
      wrap.hidden = true;
      return;
    }
    empty.hidden = true;
    wrap.hidden = false;

    const cls = state.selectedClass;
    const students = cls.students || [];
    const badges = $('roster-detail-badges');
    if (badges) {
      clear(badges);
      badges.appendChild(h('span', { class: 'chip chip--info', text: `${students.length} sinh viên` }));
      if (cls.academic_year) {
        badges.appendChild(h('span', { class: 'chip chip--muted', text: `Năm học ${cls.academic_year}` }));
      }
    }
    if ($('roster-detail-title')) $('roster-detail-title').textContent = `Lớp ${cls.name}`;
    if ($('roster-detail-meta')) {
      $('roster-detail-meta').textContent = cls.description || `Tạo lúc ${fmtTime(cls.created_at)} · Ánh xạ trực tiếp sang Cổng sinh viên khi giao bài.`;
    }

    renderStudentsTable();
  }

  function renderStudentsTable() {
    const wrap = $('roster-students-table-wrap');
    if (!wrap || !state.selectedClass) return;
    clear(wrap);

    const allStudents = state.selectedClass.students || [];
    const q = (state.searchQuery || '').trim().toLowerCase();
    const filtered = q
      ? allStudents.filter((s) =>
          s.student_code.toLowerCase().includes(q) || s.full_name.toLowerCase().includes(q)
        )
      : allStudents;

    if (!allStudents.length) {
      wrap.appendChild(h('p', {
        class: 'field__note',
        text: 'Lớp chưa có sinh viên nào. Hãy thêm từng em hoặc dán danh sách từ Excel ở khung phía trên.',
      }));
      return;
    }
    if (!filtered.length) {
      wrap.appendChild(h('p', { class: 'field__note', text: 'Không có sinh viên nào khớp từ khoá tìm kiếm.' }));
      return;
    }

    const tbody = h('tbody');
    filtered.forEach((st, idx) => {
      const statusBadge = st.must_change_password
        ? h('span', { class: 'pill pill--waiting', text: 'Mật khẩu mặc định' })
        : h('span', { class: 'pill pill--ok', text: 'Đã tự đổi MK' });

      const resetBtn = h('button', {
        type: 'button',
        class: 'btn btn--ghost btn--sm',
        onclick: () => handleResetStudentPassword(st),
      }, 'Đặt lại mật khẩu');

      const delBtn = h('button', {
        type: 'button',
        class: 'btn btn--danger-ghost btn--sm',
        onclick: () => handleDeleteStudent(st),
      }, 'Xoá');

      tbody.appendChild(h(
        'tr',
        null,
        h('td', { text: String(idx + 1) }),
        h('td', { class: 'mono', text: st.student_code }),
        h('td', null, h('strong', { text: st.full_name })),
        h('td', null, statusBadge),
        h('td', null, h('div', { class: 'roster-row-actions' }, resetBtn, delBtn))
      ));
    });

    const table = h(
      'table',
      { class: 'table' },
      h(
        'thead',
        null,
        h(
          'tr',
          null,
          h('th', { text: 'STT' }),
          h('th', { text: 'Mã SV/HS' }),
          h('th', { text: 'Họ và tên' }),
          h('th', { text: 'Trạng thái mật khẩu' }),
          h('th', { text: 'Thao tác' })
        )
      ),
      tbody
    );
    wrap.appendChild(h('div', { class: 'table-wrap' }, table));
  }

  function showCredsBanner(title, rows) {
    state.lastCreds = rows || [];
    const banner = $('roster-creds-banner');
    const wrap = $('roster-creds-table-wrap');
    if (!banner || !wrap) return;
    if (!state.lastCreds.length) {
      banner.hidden = true;
      return;
    }
    if ($('roster-creds-title')) $('roster-creds-title').textContent = title;
    clear(wrap);
    const tbody = h('tbody');
    state.lastCreds.forEach((c, idx) => {
      tbody.appendChild(h(
        'tr',
        null,
        h('td', { text: String(idx + 1) }),
        h('td', { class: 'mono', text: c.student_code }),
        h('td', { text: c.full_name }),
        h('td', { class: 'mono' }, h('strong', { text: c.password }))
      ));
    });
    wrap.appendChild(h(
      'div',
      { class: 'table-wrap' },
      h(
        'table',
        { class: 'table' },
        h(
          'thead',
          null,
          h('tr', null, h('th', { text: 'STT' }), h('th', { text: 'Mã SV' }), h('th', { text: 'Họ và tên' }), h('th', { text: 'Mật khẩu đăng nhập' }))
        ),
        tbody
      )
    ));
    banner.hidden = false;
  }

  function hideCredsBanner() {
    state.lastCreds = [];
    const banner = $('roster-creds-banner');
    if (banner) banner.hidden = true;
  }

  async function handleResetStudentPassword(st) {
    if (!state.selectedClass) return;
    if (!global.confirm(`Đặt lại mật khẩu ngẫu nhiên mới cho sinh viên ${st.full_name} (${st.student_code})?`)) return;
    try {
      const res = await apiJson(
        `/api/classes/${state.selectedClass.id}/students/${st.id}/reset-password`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({}),
        }
      );
      showCredsBanner(`Mật khẩu mới của ${res.full_name} (${res.student_code})`, [
        { student_code: res.student_code, full_name: res.full_name, password: res.new_password },
      ]);
      showRosterAlert('ok', `Đã đặt lại mật khẩu cho ${res.student_code}. Mật khẩu mới: ${res.new_password}`);
      await loadClassDetail(state.selectedClass.id);
    } catch (err) {
      showRosterAlert('err', err.message || 'Không đặt lại được mật khẩu.');
    }
  }

  async function handleDeleteStudent(st) {
    if (!state.selectedClass) return;
    if (!global.confirm(`Xoá sinh viên ${st.full_name} (${st.student_code}) khỏi lớp ${state.selectedClass.name}?`)) return;
    try {
      await apiJson(`/api/classes/${state.selectedClass.id}/students/${st.id}`, { method: 'DELETE' });
      showRosterAlert('ok', `Đã xoá sinh viên ${st.student_code} khỏi lớp.`);
      await loadClasses(state.selectedClass.id);
    } catch (err) {
      showRosterAlert('err', err.message || 'Không xoá được sinh viên.');
    }
  }

  async function handleDeleteClass() {
    if (!state.selectedClass) return;
    const cls = state.selectedClass;
    if (!global.confirm(`Xoá lớp "${cls.name}" và toàn bộ tài khoản sinh viên trong lớp này?`)) return;
    try {
      await apiJson(`/api/classes/${cls.id}`, { method: 'DELETE' });
      state.selectedClassId = null;
      state.selectedClass = null;
      hideCredsBanner();
      showRosterAlert('ok', `Đã xoá lớp ${cls.name}.`);
      await loadClasses();
    } catch (err) {
      showRosterAlert('err', err.message || 'Không xoá được lớp.');
    }
  }

  function bindEvents() {
    bindPasswordToggles($('teacher-auth-overlay'));

    // Tabs đăng nhập / đăng ký giảng viên
    if ($('auth-tab-login')) $('auth-tab-login').addEventListener('click', () => setAuthMode('login'));
    if ($('auth-tab-register')) $('auth-tab-register').addEventListener('click', () => setAuthMode('register'));

    const loginForm = $('teacher-login-form');
    if (loginForm) {
      loginForm.addEventListener('input', (ev) => {
        if (ev.target && ev.target.classList) ev.target.classList.remove('is-invalid');
      });
      loginForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        clearInvalid(loginForm);
        const errEl = $('auth-login-error');
        if (errEl) { errEl.hidden = true; errEl.textContent = ''; }
        const username = ($('auth-login-user').value || '').trim();
        const password = $('auth-login-pass').value || '';
        if (!username) {
          if (errEl) { errEl.textContent = 'Vui lòng nhập tên đăng nhập.'; errEl.hidden = false; }
          markInvalid($('auth-login-user'));
          return;
        }
        if (!password) {
          if (errEl) { errEl.textContent = 'Vui lòng nhập mật khẩu.'; errEl.hidden = false; }
          markInvalid($('auth-login-pass'));
          return;
        }
        const btn = $('auth-login-submit');
        if (btn) { btn.disabled = true; btn.textContent = 'Đang đăng nhập…'; }
        try {
          const data = await apiJson('/api/auth/teacher/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password }),
          });
          state.teacher = data.teacher;
          $('auth-login-pass').value = '';
          resetPasswordToggles(loginForm);
          updateTeacherUi();
          broadcastAuthChange();
          await Promise.all([loadTeacherLessons(), loadClasses()]);
        } catch (err) {
          if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
          markInvalid($('auth-login-pass'));
        } finally {
          if (btn) { btn.disabled = false; btn.textContent = 'Đăng nhập'; }
        }
      });
    }

    const regForm = $('teacher-register-form');
    if (regForm) {
      regForm.addEventListener('input', (ev) => {
        if (ev.target && ev.target.classList) ev.target.classList.remove('is-invalid');
      });
      regForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        clearInvalid(regForm);
        const errEl = $('auth-reg-error');
        if (errEl) { errEl.hidden = true; errEl.textContent = ''; }
        const username = ($('auth-reg-user').value || '').trim();
        const full_name = ($('auth-reg-name').value || '').trim();
        const password = $('auth-reg-pass').value || '';
        const password2 = $('auth-reg-pass2') ? ($('auth-reg-pass2').value || '') : password;
        const invite_code = ($('auth-reg-invite').value || '').trim();

        if (!/^[a-zA-Z0-9._-]{3,64}$/.test(username)) {
          if (errEl) { errEl.textContent = 'Tên đăng nhập gồm 3–64 ký tự không dấu (chữ, số, dấu . _ -).'; errEl.hidden = false; }
          markInvalid($('auth-reg-user'));
          return;
        }
        if (full_name.length < 2) {
          if (errEl) { errEl.textContent = 'Vui lòng nhập đầy đủ họ và tên giảng viên.'; errEl.hidden = false; }
          markInvalid($('auth-reg-name'));
          return;
        }
        if (password.length < 6) {
          if (errEl) { errEl.textContent = 'Mật khẩu phải có tối thiểu 6 ký tự.'; errEl.hidden = false; }
          markInvalid($('auth-reg-pass'));
          return;
        }
        if (password !== password2) {
          if (errEl) { errEl.textContent = 'Mật khẩu nhập lại chưa khớp.'; errEl.hidden = false; }
          markInvalid($('auth-reg-pass2'));
          return;
        }
        if (!invite_code) {
          if (errEl) { errEl.textContent = 'Vui lòng nhập mã mời giảng viên từ quản trị viên.'; errEl.hidden = false; }
          markInvalid($('auth-reg-invite'));
          return;
        }

        const btn = $('auth-reg-submit');
        if (btn) { btn.disabled = true; btn.textContent = 'Đang tạo tài khoản…'; }
        try {
          const data = await apiJson('/api/auth/teacher/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, full_name, password, invite_code }),
          });
          state.teacher = data.teacher;
          $('auth-reg-pass').value = '';
          if ($('auth-reg-pass2')) $('auth-reg-pass2').value = '';
          $('auth-reg-invite').value = '';
          resetPasswordToggles(regForm);
          updateTeacherUi();
          broadcastAuthChange();
          await Promise.all([loadTeacherLessons(), loadClasses()]);
        } catch (err) {
          if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
          if (err.status === 403) markInvalid($('auth-reg-invite'));
        } finally {
          if (btn) { btn.disabled = false; btn.textContent = 'Đăng ký & Đăng nhập'; }
        }
      });
    }

    const logoutBtn = $('teacher-logout-btn');
    if (logoutBtn) {
      logoutBtn.addEventListener('click', async () => {
        try {
          await apiJson('/api/auth/teacher/logout', { method: 'POST' });
        } catch (_) {}
        state.teacher = null;
        clearLocalData();
        updateTeacherUi();
        broadcastAuthChange();
      });
    }

    if ($('teacher-history-refresh')) {
      $('teacher-history-refresh').addEventListener('click', loadTeacherLessons);
    }

    // Quản lý lớp học
    if ($('roster-refresh-list')) {
      $('roster-refresh-list').addEventListener('click', () => loadClasses(state.selectedClassId));
    }
    if ($('roster-refresh-detail')) {
      $('roster-refresh-detail').addEventListener('click', () => loadClassDetail(state.selectedClassId));
    }
    if ($('roster-delete-class-btn')) {
      $('roster-delete-class-btn').addEventListener('click', handleDeleteClass);
    }

    const createClsForm = $('create-class-form');
    if (createClsForm) {
      createClsForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const errEl = $('create-class-error');
        if (errEl) { errEl.hidden = true; errEl.textContent = ''; }
        const name = ($('new-class-name').value || '').trim();
        const academic_year = ($('new-class-year').value || '').trim();
        const description = ($('new-class-desc').value || '').trim();
        if (!name) {
          if (errEl) { errEl.textContent = 'Vui lòng nhập tên lớp.'; errEl.hidden = false; }
          return;
        }
        const btn = $('create-class-submit');
        if (btn) btn.disabled = true;
        try {
          const created = await apiJson('/api/classes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, academic_year, description }),
          });
          $('new-class-name').value = '';
          $('new-class-desc').value = '';
          showRosterAlert('ok', `Đã tạo lớp ${created.name}.`);
          await loadClasses(created.id);
        } catch (err) {
          if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
        } finally {
          if (btn) btn.disabled = false;
        }
      });
    }

    const singleForm = $('roster-single-form');
    if (singleForm) {
      singleForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        if (!state.selectedClass) return;
        const student_code = ($('single-st-code').value || '').trim();
        const full_name = ($('single-st-name').value || '').trim();
        const password = ($('single-st-pass').value || '').trim();
        if (!student_code || !full_name) {
          showRosterAlert('err', 'Cần nhập đầy đủ Mã SV và Họ tên.');
          return;
        }
        const btn = $('single-st-submit');
        if (btn) btn.disabled = true;
        try {
          const res = await apiJson(`/api/classes/${state.selectedClass.id}/students/import`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              students: [{ student_code, full_name, password: password || null }],
              password_mode: 'same_as_code',
            }),
          });
          $('single-st-code').value = '';
          $('single-st-name').value = '';
          $('single-st-pass').value = '';
          const createdRows = (res.created || []).map((c) => ({
            student_code: c.student_code,
            full_name: c.full_name,
            password: c.initial_password,
          }));
          if (createdRows.length) {
            showCredsBanner(`Đã thêm ${createdRows.length} sinh viên mới`, createdRows);
          }
          showRosterAlert(
            'ok',
            `Hoàn tất: thêm mới ${(res.created || []).length}, cập nhật ${(res.updated || []).length}, bỏ qua ${(res.skipped || []).length}.`
          );
          await loadClasses(state.selectedClass.id);
        } catch (err) {
          showRosterAlert('err', err.message || 'Không thêm được sinh viên.');
        } finally {
          if (btn) btn.disabled = false;
        }
      });
    }

    const pwdModeSel = $('roster-pwd-mode');
    if (pwdModeSel) {
      pwdModeSel.addEventListener('change', () => {
        const wrap = $('roster-custom-pwd-wrap');
        if (wrap) wrap.hidden = pwdModeSel.value !== 'custom';
      });
    }

    const csvFile = $('roster-csv-file');
    if (csvFile) {
      csvFile.addEventListener('change', () => {
        const f = csvFile.files && csvFile.files[0];
        if (!f) return;
        const reader = new FileReader();
        reader.onload = () => {
          const ta = $('roster-bulk-text');
          if (ta) ta.value = String(reader.result || '').replace(/^\ufeff/, '');
        };
        reader.readAsText(f, 'utf-8');
        csvFile.value = '';
      });
    }

    const bulkForm = $('roster-bulk-form');
    if (bulkForm) {
      bulkForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        if (!state.selectedClass) return;
        const errEl = $('roster-bulk-error');
        if (errEl) { errEl.hidden = true; errEl.textContent = ''; }
        const raw_text = ($('roster-bulk-text').value || '').trim();
        const password_mode = $('roster-pwd-mode').value || 'same_as_code';
        const default_password = ($('roster-custom-pwd').value || '').trim();
        if (!raw_text) {
          if (errEl) { errEl.textContent = 'Vui lòng dán danh sách sinh viên (mỗi dòng: Mã SV, Họ tên).'; errEl.hidden = false; }
          return;
        }
        if (password_mode === 'custom' && default_password.length < 4) {
          if (errEl) { errEl.textContent = 'Mật khẩu chung phải có tối thiểu 4 ký tự.'; errEl.hidden = false; }
          return;
        }
        const btn = $('roster-bulk-submit');
        if (btn) btn.disabled = true;
        try {
          const res = await apiJson(`/api/classes/${state.selectedClass.id}/students/import`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ raw_text, password_mode, default_password }),
          });
          $('roster-bulk-text').value = '';
          const createdRows = (res.created || []).map((c) => ({
            student_code: c.student_code,
            full_name: c.full_name,
            password: c.initial_password,
          }));
          if (createdRows.length) {
            showCredsBanner(`Đã cấp ${createdRows.length} tài khoản sinh viên mới`, createdRows);
          }
          const skipNote = (res.skipped || []).length
            ? ` · Bỏ qua ${res.skipped.length} (${res.skipped[0].student_code}: ${res.skipped[0].reason})`
            : '';
          showRosterAlert(
            'ok',
            `Nhập thành công: ${(res.created || []).length} tài khoản mới, ${(res.updated || []).length} cập nhật${skipNote}.`
          );
          await loadClasses(state.selectedClass.id);
        } catch (err) {
          if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
        } finally {
          if (btn) btn.disabled = false;
        }
      });
    }

    if ($('roster-download-creds-btn')) {
      $('roster-download-creds-btn').addEventListener('click', () => {
        if (!state.lastCreds.length || !state.selectedClass) return;
        const rows = [['Lớp', 'Mã SV/HS', 'Họ và tên', 'Mật khẩu đăng nhập']];
        state.lastCreds.forEach((c) => {
          rows.push([state.selectedClass.name, c.student_code, c.full_name, c.password]);
        });
        const safeName = state.selectedClass.name.replace(/[^A-Za-z0-9_-]+/g, '_');
        downloadCsv(`TaiKhoan_Lop_${safeName}.csv`, rows);
      });
    }

    if ($('roster-hide-creds-btn')) {
      $('roster-hide-creds-btn').addEventListener('click', hideCredsBanner);
    }

    if ($('roster-search-input')) {
      $('roster-search-input').addEventListener('input', (ev) => {
        state.searchQuery = ev.target.value || '';
        renderStudentsTable();
      });
    }
  }

  // Expose API cho app.js / classroom.js
  global.getCurrentTeacher = () => state.teacher;
  global.getTeacherClasses = () => state.classes.slice();
  global.refreshTeacherClasses = () => loadClasses(state.selectedClassId);
  global.refreshTeacherLessonHistory = loadTeacherLessons;

  function boot() {
    bindEvents();
    checkTeacherAuth();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})(typeof window !== 'undefined' ? window : globalThis);
