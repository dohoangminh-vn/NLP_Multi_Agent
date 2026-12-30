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
    email: 'Email',
    phone: 'Số điện thoại',
    department: 'Chức danh / Bộ môn',
    organization: 'Trường / Đơn vị công tác',
    avatar_url: 'Ảnh đại diện',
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

  const SVG_NS = 'http://www.w3.org/2000/svg';

  function makeSvgEl(tag, attrs) {
    const el = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        el.setAttribute(k, String(v));
      }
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

  function bindPasswordToggles(root) {
    const scope = root || document;
    scope.querySelectorAll('.pwd-toggle[data-pwd-target]').forEach((btn) => {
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
    authConfig: { google_client_id: '', invite_required: true, methods: ['password'], remember_days: 30, student_portal_url: '' },
    googleInitDone: false,
    googleRendered: false,
    pendingGoogleCredential: '',
    pendingAvatarUrl: null,
    teacher: null,
    classes: [],
    selectedClassId: null,
    selectedClass: null,
    lastCreds: [],
    searchQuery: '',
    lessons: [],
  };

  function isSafeAvatarUrl(url) {
    const s = String(url || '').trim();
    if (!s) return false;
    if (/^https?:\/\//i.test(s)) return true;
    return /^data:image\/(png|jpeg|jpg|webp);base64,[A-Za-z0-9+/=]+$/.test(s);
  }

  function renderAvatarNode(el, teacher) {
    if (!el) return;
    clear(el);
    const url = teacher && teacher.avatar_url ? String(teacher.avatar_url).trim() : '';
    if (isSafeAvatarUrl(url)) {
      el.appendChild(h('img', { src: url, alt: teacher.full_name || teacher.username || 'Ảnh đại diện' }));
    } else {
      el.textContent = teacher ? teacherInitials(teacher.full_name || teacher.username) : 'GV';
    }
  }

  function applyAuthConfigUi() {
    const inviteWrap = $('auth-reg-invite-wrap');
    const inviteInput = $('auth-reg-invite');
    if (inviteWrap) inviteWrap.hidden = !state.authConfig.invite_required;
    if (inviteInput) inviteInput.required = Boolean(state.authConfig.invite_required);

    ensureGoogleButtonRendered();
    const studentBase = String(state.authConfig.student_portal_url || '').trim();
    if (studentBase) {
      const sideLink = $('nav-student-portal-link');
      if (sideLink) sideLink.setAttribute('href', studentBase);
    }
  }

  function showGoogleAuthError(msg) {
    const isReg = $('teacher-register-form') && !$('teacher-register-form').hidden;
    const errEl = isReg ? $('auth-reg-error') : $('auth-login-error');
    const noteEl = $('auth-google-note');
    if (errEl) {
      errEl.textContent = msg;
      errEl.hidden = false;
    } else if (noteEl) {
      noteEl.textContent = msg;
      noteEl.hidden = false;
    }
  }

  function hideGoogleInviteBox() {
    state.pendingGoogleCredential = '';
    const box = $('auth-google-invite-box');
    const inp = $('auth-google-invite-input');
    if (box) box.hidden = true;
    if (inp) inp.value = '';
  }

  function loadGoogleGsiScript() {
    return new Promise((resolve, reject) => {
      if (global.google && global.google.accounts && global.google.accounts.id) {
        resolve();
        return;
      }
      const existing = document.querySelector('script[data-gis-sdk="1"]');
      if (existing) {
        existing.addEventListener('load', () => resolve(), { once: true });
        existing.addEventListener('error', () => reject(new Error('Không tải được Google Sign-In SDK.')), { once: true });
        return;
      }
      const sc = document.createElement('script');
      sc.src = 'https://accounts.google.com/gsi/client';
      sc.async = true;
      sc.defer = true;
      sc.dataset.gisSdk = '1';
      sc.onload = () => resolve();
      sc.onerror = () => reject(new Error('Không tải được Google Sign-In SDK.'));
      document.head.appendChild(sc);
    });
  }

  async function submitGoogleToken(idToken, inviteCode) {
    const remember_me = $('auth-login-remember') ? Boolean($('auth-login-remember').checked) : true;
    const data = await apiJson('/api/auth/teacher/google', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        id_token: idToken,
        remember_me,
        invite_code: String(inviteCode || '').trim(),
      }),
    });
    hideGoogleInviteBox();
    state.teacher = data.teacher;
    updateTeacherUi();
    broadcastAuthChange();
    await Promise.all([loadTeacherLessons(), loadClasses()]);
  }

  async function handleGoogleCredential(response) {
    if ($('auth-login-error')) { $('auth-login-error').hidden = true; $('auth-login-error').textContent = ''; }
    if ($('auth-reg-error')) { $('auth-reg-error').hidden = true; $('auth-reg-error').textContent = ''; }
    if ($('auth-google-note')) { $('auth-google-note').hidden = true; $('auth-google-note').textContent = ''; }
    if (!response || !response.credential) return;

    const existingInvite = $('auth-reg-invite') ? ($('auth-reg-invite').value || '').trim() : '';
    try {
      await submitGoogleToken(response.credential, existingInvite);
    } catch (err) {
      if (err && err.status === 403) {
        // Tài khoản Google mới chưa có trong hệ thống → hiện khung nhập mã mời inline (không dùng prompt dễ bị chặn)
        state.pendingGoogleCredential = response.credential;
        const box = $('auth-google-invite-box');
        const inp = $('auth-google-invite-input');
        if (box) box.hidden = false;
        if (inp) {
          inp.value = existingInvite;
          inp.focus();
        }
        return;
      }
      showGoogleAuthError((err && err.message) || 'Đăng nhập Google thất bại.');
    }
  }

  async function ensureGoogleButtonRendered() {
    const clientId = String(state.authConfig.google_client_id || '').trim();
    const overlay = $('teacher-auth-overlay');
    const mount = $('auth-google-mount');
    const fallbackBtn = $('auth-google-btn');
    if (!clientId || !mount) return;
    if (overlay && overlay.hidden) return;
    if (state.googleRendered && mount.childElementCount > 0) return;

    try {
      await loadGoogleGsiScript();
      if (!global.google || !global.google.accounts || !global.google.accounts.id) return;
      if (!state.googleInitDone) {
        global.google.accounts.id.initialize({
          client_id: clientId,
          callback: handleGoogleCredential,
          auto_select: false,
        });
        state.googleInitDone = true;
      }
      const parentW = mount.parentElement ? mount.parentElement.clientWidth : 0;
      const btnWidth = parentW >= 240 ? Math.min(360, parentW - 4) : 320;
      clear(mount);
      global.google.accounts.id.renderButton(mount, {
        theme: 'outline',
        size: 'large',
        shape: 'rectangular',
        text: 'continue_with',
        width: btnWidth,
        locale: 'vi',
      });
      mount.hidden = false;
      if (fallbackBtn) fallbackBtn.hidden = true;
      state.googleRendered = true;
    } catch (_) {
      const noteEl = $('auth-google-note');
      if (noteEl) {
        noteEl.textContent = 'Không tải được nút đăng nhập Google (kiểm tra kết nối mạng hoặc chặn trình theo dõi).';
        noteEl.hidden = false;
      }
    }
  }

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
    if ($('auth-google-btn-label')) {
      $('auth-google-btn-label').textContent = isLogin ? 'Đăng nhập bằng Google' : 'Đăng ký bằng Google';
    }
    if ($('auth-google-note')) { $('auth-google-note').hidden = true; $('auth-google-note').textContent = ''; }
    hideGoogleInviteBox();
    const firstInput = isLogin ? $('auth-login-user') : $('auth-reg-user');
    if (firstInput) firstInput.focus();
  }

  function teacherInitials(fullName) {
    const parts = String(fullName || '').trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return 'GV';
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }

  function updateTeacherUi() {
    const overlay = $('teacher-auth-overlay');
    const chip = $('teacher-user-chip');
    const avatar = $('teacher-avatar-chip');
    const logoutBtn = $('teacher-logout-btn');
    if (state.teacher) {
      if (overlay) overlay.hidden = true;
      if (chip) {
        chip.hidden = false;
        chip.textContent = state.teacher.full_name || state.teacher.username;
      }
      if (avatar) {
        avatar.hidden = false;
        renderAvatarNode(avatar, state.teacher);
      }
      if (logoutBtn) logoutBtn.hidden = false;
    } else {
      if (overlay) overlay.hidden = !state.authRequired;
      if (chip) {
        chip.hidden = true;
        chip.textContent = '';
      }
      if (avatar) {
        avatar.hidden = true;
        clear(avatar);
      }
      if (logoutBtn) logoutBtn.hidden = true;
      if (state.authRequired) {
        setTimeout(() => ensureGoogleButtonRendered(), 30);
      }
    }
    renderAccountView();
    renderDashboardOverview();
  }

  function renderAccountView() {
    const t = state.teacher;
    const avatarEl = $('acc-avatar');
    const nameEl = $('acc-display-name');
    const handleEl = $('acc-handle');
    const emailEl = $('acc-email-val');
    const deptEl = $('acc-dept-val');
    const phoneEl = $('acc-phone-val');
    const orgEl = $('acc-org-val');
    const methodsEl = $('acc-methods-val');
    const editBtn = $('acc-edit-btn');
    const pwdBtn = $('acc-open-pwd-btn');
    const logoutBtn = $('acc-logout-btn');

    if (!t) {
      if (avatarEl) renderAvatarNode(avatarEl, null);
      if (nameEl) nameEl.textContent = 'Chưa đăng nhập';
      if (handleEl) handleEl.textContent = '@guest';
      if (emailEl) emailEl.textContent = '—';
      if (deptEl) deptEl.textContent = '—';
      if (phoneEl) phoneEl.textContent = '—';
      if (orgEl) orgEl.textContent = '—';
      if (methodsEl) methodsEl.textContent = '—';
      if (editBtn) editBtn.disabled = true;
      if (pwdBtn) pwdBtn.disabled = true;
      if (logoutBtn) logoutBtn.disabled = true;
      return;
    }

    if (editBtn) editBtn.disabled = false;
    if (pwdBtn) pwdBtn.disabled = false;
    if (logoutBtn) logoutBtn.disabled = false;

    if (avatarEl) renderAvatarNode(avatarEl, t);
    if (nameEl) nameEl.textContent = t.full_name || t.username || 'Giảng viên';
    if (handleEl) handleEl.textContent = '@' + (t.username || 'teacher');
    if (emailEl) emailEl.textContent = t.email || 'Chưa cập nhật';
    if (deptEl) deptEl.textContent = t.department || 'Giảng viên Tin học 10';
    if (phoneEl) phoneEl.textContent = t.phone || 'Chưa cập nhật';
    if (orgEl) orgEl.textContent = t.organization || 'Chưa cập nhật';

    if (methodsEl) {
      const idents = ['Tên đăng nhập'];
      if (t.email) idents.push('Email');
      if (t.phone) idents.push('SĐT');
      const parts = ['Mật khẩu (' + idents.join(' / ') + ')'];
      if (t.google_linked) parts.push('Google (đã liên kết)');
      else if (state.authConfig.google_client_id) parts.push('Google (sẵn sàng)');
      methodsEl.textContent = parts.join(' · ');
    }
  }

  function openAccountEditModal() {
    if (!state.teacher) return;
    const t = state.teacher;
    state.pendingAvatarUrl = null;
    if ($('acc-edit-name')) $('acc-edit-name').value = t.full_name || '';
    if ($('acc-edit-email')) $('acc-edit-email').value = t.email || '';
    if ($('acc-edit-phone')) $('acc-edit-phone').value = t.phone || '';
    if ($('acc-edit-dept')) $('acc-edit-dept').value = t.department || '';
    if ($('acc-edit-org')) $('acc-edit-org').value = t.organization || '';
    if ($('acc-edit-error')) { $('acc-edit-error').hidden = true; $('acc-edit-error').textContent = ''; }
    clearInvalid($('acc-edit-form'));
    if ($('acc-edit-modal')) $('acc-edit-modal').hidden = false;
    if ($('acc-edit-name')) $('acc-edit-name').focus();
  }

  function closeAccountEditModal() {
    state.pendingAvatarUrl = null;
    if ($('acc-edit-modal')) $('acc-edit-modal').hidden = true;
  }

  function openAccountPwdModal() {
    if (!state.teacher) return;
    const form = $('acc-pwd-form');
    if (form) {
      form.reset();
      clearInvalid(form);
      resetPasswordToggles(form);
    }
    if ($('acc-pwd-error')) { $('acc-pwd-error').hidden = true; $('acc-pwd-error').textContent = ''; }
    if ($('acc-pwd-modal')) $('acc-pwd-modal').hidden = false;
    if ($('acc-pwd-old')) $('acc-pwd-old').focus();
  }

  function closeAccountPwdModal() {
    const form = $('acc-pwd-form');
    if (form) {
      form.reset();
      resetPasswordToggles(form);
    }
    if ($('acc-pwd-modal')) $('acc-pwd-modal').hidden = true;
  }

  function compressAvatarFile(file) {
    return new Promise((resolve, reject) => {
      if (!file || !/^image\/(png|jpeg|jpg|webp)$/i.test(file.type || '')) {
        reject(new Error('Chỉ hỗ trợ ảnh PNG, JPEG hoặc WebP.'));
        return;
      }
      if (file.size > 6 * 1024 * 1024) {
        reject(new Error('Ảnh gốc quá lớn (tối đa 6 MB).'));
        return;
      }
      const reader = new FileReader();
      reader.onerror = () => reject(new Error('Không đọc được tệp ảnh.'));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => reject(new Error('Tệp ảnh không hợp lệ.'));
        img.onload = () => {
          const size = 240;
          const canvas = document.createElement('canvas');
          canvas.width = size;
          canvas.height = size;
          const ctx = canvas.getContext('2d');
          const minSide = Math.min(img.width, img.height);
          const sx = (img.width - minSide) / 2;
          const sy = (img.height - minSide) / 2;
          ctx.drawImage(img, sx, sy, minSide, minSide, 0, 0, size, size);
          resolve(canvas.toDataURL('image/jpeg', 0.85));
        };
        img.src = String(reader.result || '');
      };
      reader.readAsDataURL(file);
    });
  }

  async function doTeacherLogout() {
    try {
      await apiJson('/api/auth/teacher/logout', { method: 'POST' });
    } catch (_) {}
    state.teacher = null;
    clearLocalData();
    updateTeacherUi();
    broadcastAuthChange();
    if (typeof global.switchMainView === 'function') global.switchMainView('dashboard');
  }

  function broadcastAuthChange() {
    global.dispatchEvent(new CustomEvent('teacher-auth-changed', {
      detail: { teacher: state.teacher, authRequired: state.authRequired },
    }));
  }

  async function checkTeacherAuth() {
    try {
      const [health, cfg] = await Promise.all([
        apiJson('/api/health').catch(() => null),
        apiJson('/api/auth/config').catch(() => null),
      ]);
      if (health && typeof health.auth_required === 'boolean') {
        state.authRequired = health.auth_required;
      }
      if (cfg && typeof cfg === 'object') {
        state.authConfig = {
          google_client_id: String(cfg.google_client_id || ''),
          invite_required: cfg.invite_required !== false,
          methods: Array.isArray(cfg.methods) ? cfg.methods : ['password'],
          remember_days: Number(cfg.remember_days || 30),
          student_portal_url: String(cfg.student_portal_url || '').replace(/\/+$/, ''),
        };
        applyAuthConfigUi();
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
      renderDashboardOverview();
      return;
    }
    try {
      const data = await apiJson('/api/teacher/lessons');
      state.lessons = (data && data.items) || [];
    } catch (_) {
      state.lessons = [];
    }
    renderTeacherLessons();
    renderDashboardOverview();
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
        class: 'ico-del-btn has-tip',
        'aria-label': 'Xoá giáo án này',
        'data-tip': 'Xoá giáo án',
        onclick: () => deleteSavedLesson(item.thread_id, `Bài ${item.target_bai} – ${item.topic_name || 'Giáo án Tin học 10'}`),
      }, makeBtnIcon(['M18 6L6 18', 'M6 6l12 12']));
      list.appendChild(h(
        'div',
        { class: 'lesson-history-item' },
        h(
          'div',
          { class: 'lesson-history-item__top' },
          h(
            'div',
            { class: 'lesson-history-item__info' },
            h('div', { class: 'lesson-history-item__title', text: `Bài ${item.target_bai} – ${item.topic_name || 'Giáo án Tin 10'}` }),
            h(
              'div',
              { class: 'lesson-history-item__meta' },
              h('span', { class: 'chip chip--muted', text: modeMap[item.scope_mode] || item.scope_mode }),
              h('span', { text: fmtTime(item.updated_at) })
            )
          ),
          h('div', { class: 'lesson-history-item__actions' }, delBtn)
        ),
        h('div', { class: 'lesson-history-item__actions' }, openBtn)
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

  async function deleteSavedLesson(threadId, label) {
    const ok = await confirmDeleteDialog(
      `Bạn có chắc chắn muốn xoá giáo án "${label || 'này'}" khỏi lịch sử của bạn không?`,
      'Xoá giáo án?'
    );
    if (!ok) return;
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
    renderDashboardOverview();
    return state.classes;
  }

  // =====================================================================
  // Bảng điều khiển Tổng quan (Dashboard 1:1 Dribbble Soft-UI)
  // =====================================================================

  function formatDashDateHeader(d) {
    return `${d.getDate()} Tháng ${d.getMonth() + 1}, ${d.getFullYear()}`;
  }

  function greetingByHour(hr) {
    if (hr < 12) return 'Chào buổi sáng,';
    if (hr < 18) return 'Chào buổi chiều,';
    return 'Chào buổi tối,';
  }

  function pad2(n) {
    return n < 10 ? '0' + n : String(n);
  }

  function makeBtnIcon(paths) {
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', 'btn-ico');
    svg.setAttribute('aria-hidden', 'true');
    paths.forEach((d) => {
      const p = document.createElementNS(NS, 'path');
      p.setAttribute('d', d);
      svg.appendChild(p);
    });
    return svg;
  }

  function formatEventDateShort(iso) {
    const parts = String(iso || '').split('-').map(Number);
    if (parts.length !== 3 || parts.some(isNaN)) return iso || '—';
    return `${pad2(parts[2])} Thg ${parts[1]}, ${parts[0]}`;
  }

  function makeBookmarkFlag(kind, label) {
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', 'bm-ico');
    svg.setAttribute('aria-hidden', 'true');
    const p = document.createElementNS(NS, 'path');
    p.setAttribute('d', 'M5 4.2A2.2 2.2 0 0 1 7.2 2h9.6A2.2 2.2 0 0 1 19 4.2V21a1 1 0 0 1-1.52.85L12 18.2l-5.48 3.65A1 1 0 0 1 5 21V4.2z');
    svg.appendChild(p);
    return h('span', {
      class: 'bm-flag bm-flag--' + kind + ' has-tip',
      role: 'img',
      tabindex: '0',
      'aria-label': label,
      'data-tip': label,
    }, svg);
  }

  function makeRowIconBtn(paths, label, onClick, isPrimary) {
    return h('button', {
      type: 'button',
      class: 'dash-ico-btn has-tip' + (isPrimary ? ' is-primary' : ''),
      'aria-label': label,
      'data-tip': label,
      onclick: onClick,
    }, makeBtnIcon(paths));
  }

  function renderDashboardOverview() {
    if (!$('dashboard-view')) return;
    const now = new Date();
    if ($('dash-date-eyebrow')) $('dash-date-eyebrow').textContent = formatDashDateHeader(now);
    if ($('dash-greeting-prefix')) $('dash-greeting-prefix').textContent = greetingByHour(now.getHours());
    if ($('dash-greeting-name')) {
      const tName = state.teacher ? (state.teacher.full_name || state.teacher.username) : 'Giảng viên';
      $('dash-greeting-name').textContent = ' ' + tName + '!';
    }

    // KPI 1: Giáo án đã soạn
    const nLessons = state.lessons.length;
    if ($('dash-kpi-lessons')) $('dash-kpi-lessons').textContent = nLessons < 10 && nLessons > 0 ? '0' + nLessons : String(nLessons);
    if ($('dash-kpi-lessons-sub')) {
      $('dash-kpi-lessons-sub').textContent = nLessons > 0
        ? `Mới nhất: Bài ${state.lessons[0].target_bai}`
        : 'Chuẩn Công văn 5512';
    }

    // KPI 2: Lớp & Sinh viên
    const nClasses = state.classes.length;
    const totalStudents = state.classes.reduce((acc, c) => acc + (Number(c.n_students) || 0), 0);
    if ($('dash-kpi-classes')) $('dash-kpi-classes').textContent = nClasses < 10 && nClasses > 0 ? '0' + nClasses : String(nClasses);
    if ($('dash-kpi-classes-sub')) $('dash-kpi-classes-sub').textContent = `${totalStudents} sinh viên`;

    // KPI 3: Bài nộp & Thắc mắc
    const assigns = typeof global.getTeacherAssignmentsSummary === 'function' ? global.getTeacherAssignmentsSummary() : [];
    const totalSubs = assigns.reduce((acc, a) => acc + (Number(a.n_submissions) || 0), 0);
    const openQs = assigns.reduce((acc, a) => acc + (Number(a.n_open_questions) || 0), 0);
    if ($('dash-kpi-subs')) $('dash-kpi-subs').textContent = totalSubs < 10 && totalSubs > 0 ? '0' + totalSubs : String(totalSubs);
    if ($('dash-kpi-subs-sub')) {
      $('dash-kpi-subs-sub').textContent = openQs > 0 ? `${openQs} thắc mắc mới` : `${assigns.length} đợt bài tập`;
    }

    // Lịch dạy sắp tới
    const upBox = $('dash-upcoming-rows');
    if (upBox) {
      clear(upBox);
      const todayIso = `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`;
      const events = typeof global.getTeacherScheduleEvents === 'function' ? global.getTeacherScheduleEvents() : [];
      const upcoming = events
        .filter((e) => e.event_date >= todayIso)
        .sort((a, b) => (a.event_date !== b.event_date ? (a.event_date < b.event_date ? -1 : 1) : (a.start_time || '').localeCompare(b.start_time || '')))
        .slice(0, 4);

      if (!upcoming.length) {
        upBox.appendChild(h('div', { class: 'dash-row' },
          h('div', { class: 'dash-row__marks' }, makeBookmarkFlag('sky', 'Lịch giảng dạy')),
          h('div', { class: 'dash-row__info' },
            h('div', { class: 'dash-row__title', text: 'Chưa có lịch dạy hoặc sự kiện nào sắp tới' }),
            h('div', { class: 'dash-row__meta', text: 'Thêm thời khoá biểu, tiết thực hành hoặc hạn nộp bài để quản lý tập trung.' })
          ),
          h('div', { class: 'dash-row__actions' },
            makeRowIconBtn(['M12 5v14', 'M5 12h14'], 'Thêm lịch dạy', () => {
              if (typeof global.switchMainView === 'function') global.switchMainView('schedule');
              if (typeof global.openScheduleAddModal === 'function') global.openScheduleAddModal();
            }, true)
          )
        ));
      } else {
        const savedBaiSet = new Set(state.lessons.map((l) => Number(l.target_bai)));
        upcoming.forEach((ev) => {
          const marks = h('div', { class: 'dash-row__marks' });
          if (ev.event_type === 'deadline') {
            marks.appendChild(makeBookmarkFlag('red', 'Hạn nộp bài'));
          } else if (ev.target_bai && savedBaiSet.has(Number(ev.target_bai))) {
            marks.appendChild(makeBookmarkFlag('done', 'Đã soạn giáo án'));
          } else {
            marks.appendChild(makeBookmarkFlag('sky', 'Sắp dạy'));
          }
          if (ev.is_highlighted) {
            marks.appendChild(makeBookmarkFlag('dark', 'Sự kiện nổi bật'));
          }

          const meta = h('div', { class: 'dash-row__meta' });
          const dateLabel = formatEventDateShort(ev.event_date);
          if (ev.start_time && ev.end_time) {
            meta.appendChild(h('span', { text: `${dateLabel} · ${ev.start_time} – ${ev.end_time}` }));
          } else if (ev.start_time) {
            meta.appendChild(h('span', { text: `${dateLabel} · ${ev.start_time}` }));
          } else {
            meta.appendChild(h('span', { text: `${dateLabel} · Cả ngày` }));
          }
          if (ev.class_name) {
            meta.appendChild(h('span', { class: 'dash-row__sep', text: '·' }));
            meta.appendChild(h('span', { text: `Lớp ${ev.class_name}` }));
          }
          if (ev.location) {
            meta.appendChild(h('span', { class: 'dash-row__sep', text: '·' }));
            meta.appendChild(h('span', { text: ev.location }));
          }

          const isTeaching = ev.event_type === 'teaching';
          const actionBtn = makeRowIconBtn(
            isTeaching
              ? ['M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z', 'M14 2v6h6', 'M8 13h8', 'M8 17h5']
              : ['M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z', 'M12 9a3 3 0 100 6 3 3 0 000-6z'],
            isTeaching ? 'Soạn giáo án cho tiết này' : 'Xem chi tiết sự kiện',
            () => {
              if (isTeaching && typeof global.planLessonFromScheduleEvent === 'function') {
                global.planLessonFromScheduleEvent(ev);
              } else if (typeof global.openScheduleEventDetail === 'function') {
                global.openScheduleEventDetail(ev);
              }
            },
            isTeaching
          );

          upBox.appendChild(h('div', { class: 'dash-row' },
            marks,
            h('div', { class: 'dash-row__info' },
              h('div', { class: 'dash-row__title', text: ev.title }),
              meta
            ),
            h('div', { class: 'dash-row__actions' }, actionBtn)
          ));
        });
      }
    }

    // Giáo án đã lưu gần đây
    const recSec = $('dash-recent-lessons-sec');
    const recBox = $('dash-recent-rows');
    if (recSec && recBox) {
      clear(recBox);
      if (!state.lessons.length) {
        recSec.hidden = true;
      } else {
        recSec.hidden = false;
        const modeMap = { '45m_theory': '45p Lý thuyết', '45m_practice': '45p Thực hành', '90m_full': '90p Trọn bài' };
        state.lessons.slice(0, 3).forEach((item) => {
          const isOk = Boolean(item.is_passed);
          recBox.appendChild(h('div', { class: 'dash-row' },
            h('div', { class: 'dash-row__marks' },
              makeBookmarkFlag(isOk ? 'done' : 'red', isOk ? 'Đã soạn · Đạt chuẩn' : 'Cần xem lại')
            ),
            h('div', { class: 'dash-row__info' },
              h('div', { class: 'dash-row__title', text: `Bài ${item.target_bai} – ${item.topic_name || 'Giáo án Tin học 10'}` }),
              h('div', { class: 'dash-row__meta' },
                h('span', { text: modeMap[item.scope_mode] || item.scope_mode }),
                h('span', { class: 'dash-row__sep', text: '·' }),
                h('span', { text: `Cập nhật ${fmtTime(item.updated_at)}` })
              )
            ),
            h('div', { class: 'dash-row__actions' },
              makeRowIconBtn(
                ['M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z', 'M14 2v6h6', 'M8 13h8'],
                'Mở xem giáo án',
                () => openSavedLesson(item.thread_id),
                false
              )
            )
          ));
        });
      }
    }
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
    if ($('roster-force-pwd-chk')) $('roster-force-pwd-chk').checked = Boolean(cls.force_pwd_change);
    if ($('roster-single-sess-chk')) $('roster-single-sess-chk').checked = Boolean(cls.single_session);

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
    const recentCredsMap = {};
    (state.lastCreds || []).forEach((c) => {
      if (c && c.student_code && c.password) {
        recentCredsMap[String(c.student_code).toUpperCase()] = c.password;
      }
    });

    filtered.forEach((st, idx) => {
      const isActive = st.is_active !== false;
      let statusCell;
      if (st.must_change_password) {
        const plainPwd = st.initial_password || recentCredsMap[String(st.student_code || '').toUpperCase()] || '';
        const textNode = h('span', { class: 'cls-st-inline cls-st-inline--in-progress' },
          h('span', { class: 'cls-st-dot', 'aria-hidden': 'true' }),
          'Mật khẩu mặc định'
        );
        const pwdValNode = h('span', { class: 'roster-pwd-val', hidden: true });
        let showing = false;
        const eyeBtn = h('button', {
          type: 'button',
          class: 'roster-pwd-eye',
          onclick: () => {
            showing = !showing;
            setEyeIcon(eyeBtn, showing);
            textNode.hidden = showing;
            pwdValNode.hidden = !showing;
            if (showing) {
              pwdValNode.textContent = plainPwd || 'Đã xoá / Chưa lưu (bấm Đặt lại MK)';
              pwdValNode.classList.toggle('is-empty', !plainPwd);
            }
          },
        });
        setEyeIcon(eyeBtn, false);
        statusCell = h('div', { class: 'roster-pwd-cell' }, textNode, pwdValNode, eyeBtn);
      } else {
        statusCell = h('span', { class: 'cls-st-inline cls-st-inline--submitted' },
          h('span', { class: 'cls-st-dot', 'aria-hidden': 'true' }),
          'Đã tự đổi MK'
        );
      }

      const acctCell = h('span', { class: 'cls-st-inline ' + (isActive ? 'cls-st-inline--submitted' : 'cls-st-inline--locked') },
        h('span', { class: 'cls-st-dot', 'aria-hidden': 'true' }),
        isActive ? 'Hoạt động' : 'Đã khoá'
      );

      const otherClasses = Array.isArray(st.other_classes) ? st.other_classes : [];
      const nameNode = h('div', null,
        h('strong', { text: st.full_name }),
        otherClasses.length
          ? h('div', { class: 'muted', style: 'font-size:11.5px;margin-top:2px', text: `Học thêm: ${otherClasses.join(', ')}` })
          : null
      );

      const lastLoginNode = h('span', {
        class: st.last_login_at ? '' : 'muted',
        style: 'font-size:12.5px',
        text: st.last_login_at ? fmtTime(st.last_login_at) : 'Chưa đăng nhập',
      });

      const editBtn = h('button', {
        type: 'button',
        class: 'ico-action-btn has-tip',
        'aria-label': `Sửa sinh viên ${st.full_name}`,
        'data-tip': 'Sửa thông tin / Chuyển lớp',
        onclick: () => openEditStudentModal(st),
      }, makeBtnIcon(['M12 20h9', 'M16.5 3.5a2.12 2.12 0 113 3L7 19l-4 1 1-4 12.5-12.5z']));

      const lockBtn = h('button', {
        type: 'button',
        class: 'ico-action-btn has-tip' + (isActive ? '' : ' is-closed'),
        'aria-label': isActive ? `Khoá tài khoản ${st.full_name}` : `Mở khoá ${st.full_name}`,
        'data-tip': isActive ? 'Tạm khoá tài khoản' : 'Mở khoá tài khoản',
        onclick: () => handleToggleStudentActive(st),
      }, makeBtnIcon(isActive
        ? ['M4 11h16v10H4z', 'M8 11V7a4 4 0 018 0v4']
        : ['M4 11h16v10H4z', 'M8 11V7a4 4 0 017.5-1.9']
      ));

      const resetBtn = h('button', {
        type: 'button',
        class: 'ico-action-btn has-tip',
        'aria-label': `Đặt lại mật khẩu ${st.full_name}`,
        'data-tip': 'Đặt lại mật khẩu',
        onclick: () => handleResetStudentPassword(st),
      }, makeBtnIcon(['M21 2l-2 2m-7.61 7.61a5.5 5.5 0 11-7.778 7.778 5.5 5.5 0 017.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4']));

      const delBtn = h('button', {
        type: 'button',
        class: 'ico-del-btn has-tip',
        'aria-label': `Xoá sinh viên ${st.full_name}`,
        'data-tip': otherClasses.length ? 'Gỡ khỏi lớp này' : 'Xoá khỏi lớp',
        onclick: () => handleDeleteStudent(st),
      }, makeBtnIcon(['M18 6L6 18', 'M6 6l12 12']));

      tbody.appendChild(h(
        'tr',
        { class: isActive ? '' : 'roster-row--locked' },
        h('td', { text: String(idx + 1) }),
        h('td', { class: 'cls-num-cell', text: st.student_code }),
        h('td', null, nameNode),
        h('td', null, acctCell),
        h('td', null, statusCell),
        h('td', null, lastLoginNode),
        h('td', null, h('div', { class: 'roster-row-actions' }, editBtn, lockBtn, resetBtn, delBtn))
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
          h('th', { text: 'Tài khoản' }),
          h('th', { text: 'Mật khẩu' }),
          h('th', { text: 'Đăng nhập cuối' }),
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

  let editingStudent = null;

  function openEditStudentModal(st) {
    if (!state.selectedClass || !st) return;
    editingStudent = st;
    if ($('roster-edit-code')) $('roster-edit-code').value = st.student_code || '';
    if ($('roster-edit-name')) $('roster-edit-name').value = st.full_name || '';
    if ($('roster-edit-error')) $('roster-edit-error').hidden = true;
    if ($('roster-edit-clear-pwd')) $('roster-edit-clear-pwd').checked = false;
    if ($('roster-edit-clear-pwd-wrap')) $('roster-edit-clear-pwd-wrap').hidden = !st.initial_password;

    const clsSel = $('roster-edit-class');
    const addSel = $('roster-edit-add-class');
    if (clsSel) {
      clear(clsSel);
      (state.classes || []).forEach((c) => {
        const opt = h('option', { value: String(c.id), text: c.name });
        if (Number(c.id) === Number(st.class_id)) opt.selected = true;
        clsSel.appendChild(opt);
      });
    }
    if (addSel) {
      clear(addSel);
      addSel.appendChild(h('option', { value: '', text: 'Không thêm lớp khác' }));
      (state.classes || []).forEach((c) => {
        if (Number(c.id) === Number(state.selectedClass.id)) return;
        addSel.appendChild(h('option', { value: String(c.id), text: c.name }));
      });
    }
    const modal = $('roster-edit-modal');
    if (modal) {
      modal.hidden = false;
      if ($('roster-edit-name')) $('roster-edit-name').focus();
    }
  }

  function closeEditStudentModal() {
    editingStudent = null;
    if ($('roster-edit-modal')) $('roster-edit-modal').hidden = true;
  }

  async function handleToggleStudentActive(st) {
    if (!state.selectedClass) return;
    const willLock = st.is_active !== false;
    const ok = await confirmDeleteDialog(
      willLock
        ? `Tạm khoá tài khoản sinh viên ${st.full_name} (${st.student_code})? Sinh viên sẽ bị đăng xuất ngay nhưng lịch sử điểm & bài nộp vẫn giữ nguyên.`
        : `Mở khoá tài khoản cho sinh viên ${st.full_name} (${st.student_code})?`,
      willLock ? 'Tạm khoá tài khoản?' : 'Mở khoá tài khoản?'
    );
    if (!ok) return;
    try {
      await apiJson(`/api/classes/${state.selectedClass.id}/students/${st.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ is_active: !willLock }),
      });
      showRosterAlert('ok', willLock
        ? `Đã tạm khoá tài khoản ${st.student_code} và thu hồi mọi phiên đăng nhập.`
        : `Đã mở khoá tài khoản ${st.student_code}.`);
      await loadClasses(state.selectedClass.id);
    } catch (err) {
      showRosterAlert('err', err.message || 'Không cập nhật được trạng thái tài khoản.');
    }
  }

  async function updateClassSecuritySettings() {
    if (!state.selectedClass) return;
    const force_pwd_change = Boolean($('roster-force-pwd-chk') && $('roster-force-pwd-chk').checked);
    const single_session = Boolean($('roster-single-sess-chk') && $('roster-single-sess-chk').checked);
    try {
      const updated = await apiJson(`/api/classes/${state.selectedClass.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force_pwd_change, single_session }),
      });
      state.selectedClass = updated;
      showRosterAlert('ok', 'Đã lưu cài đặt bảo mật cho lớp ' + updated.name + '.');
    } catch (err) {
      showRosterAlert('err', err.message || 'Không lưu được cài đặt lớp học.');
      await loadClassDetail(state.selectedClass.id);
    }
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
    const ok = await confirmDeleteDialog(
      `Bạn có chắc chắn muốn xoá sinh viên ${st.full_name} (${st.student_code}) khỏi lớp ${state.selectedClass.name} không?`,
      'Xoá sinh viên?'
    );
    if (!ok) return;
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
    const ok = await confirmDeleteDialog(
      `Bạn có chắc chắn muốn xoá lớp "${cls.name}" và toàn bộ tài khoản sinh viên trong lớp này không?`,
      'Xoá lớp học?'
    );
    if (!ok) return;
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

  let deleteResolve = null;

  function closeDeleteDialog(result) {
    const modal = $('confirm-delete-modal');
    if (modal) modal.hidden = true;
    const fn = deleteResolve;
    deleteResolve = null;
    if (fn) fn(Boolean(result));
  }

  function confirmDeleteDialog(message, title) {
    const modal = $('confirm-delete-modal');
    if (!modal) return Promise.resolve(global.confirm(message || 'Bạn có chắc chắn muốn xoá không?'));
    if (deleteResolve) closeDeleteDialog(false);
    if ($('confirm-delete-title')) $('confirm-delete-title').textContent = title || 'Xác nhận xoá';
    if ($('confirm-delete-msg')) $('confirm-delete-msg').textContent = message || 'Bạn có chắc chắn muốn xoá mục này không?';
    modal.hidden = false;
    if ($('confirm-delete-cancel')) $('confirm-delete-cancel').focus();
    return new Promise((resolve) => {
      deleteResolve = resolve;
    });
  }
  global.confirmDeleteDialog = confirmDeleteDialog;

  function bindEvents() {
    bindPasswordToggles(document);

    // Tabs đăng nhập / đăng ký giảng viên
    if ($('auth-tab-login')) $('auth-tab-login').addEventListener('click', () => setAuthMode('login'));
    if ($('auth-tab-register')) $('auth-tab-register').addEventListener('click', () => setAuthMode('register'));

    if ($('auth-google-btn')) {
      $('auth-google-btn').addEventListener('click', () => {
        const noteEl = $('auth-google-note');
        const clientId = String(state.authConfig.google_client_id || '').trim();
        if (clientId) {
          state.googleRendered = false;
          ensureGoogleButtonRendered();
          return;
        }
        if (noteEl) {
          noteEl.textContent = 'Máy chủ chưa có GOOGLE_OAUTH_CLIENT_ID trong file .env. Hãy tạo OAuth 2.0 Web Client ID trên Google Cloud Console (thêm origin ' + global.location.origin + '), dán vào .env rồi khởi động lại Docker.';
          noteEl.hidden = false;
        }
      });
    }

    if ($('auth-google-invite-cancel')) {
      $('auth-google-invite-cancel').addEventListener('click', hideGoogleInviteBox);
    }

    if ($('auth-google-invite-box')) {
      $('auth-google-invite-box').addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const inp = $('auth-google-invite-input');
        const btn = $('auth-google-invite-submit');
        const code = inp ? (inp.value || '').trim() : '';
        if (!code) {
          showGoogleAuthError('Vui lòng nhập mã mời giảng viên.');
          if (inp) markInvalid(inp);
          return;
        }
        if (!state.pendingGoogleCredential) {
          hideGoogleInviteBox();
          showGoogleAuthError('Phiên xác thực Google đã hết hạn, vui lòng bấm lại nút Google.');
          return;
        }
        if (btn) { btn.disabled = true; btn.textContent = 'Đang xác nhận…'; }
        try {
          await submitGoogleToken(state.pendingGoogleCredential, code);
        } catch (err) {
          showGoogleAuthError((err && err.message) || 'Mã mời không đúng hoặc tạo tài khoản thất bại.');
          if (inp) markInvalid(inp);
        } finally {
          if (btn) { btn.disabled = false; btn.textContent = 'Xác nhận'; }
        }
      });
    }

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
        const remember_me = $('auth-login-remember') ? Boolean($('auth-login-remember').checked) : true;
        if (username.length < 2) {
          if (errEl) { errEl.textContent = 'Vui lòng nhập tên đăng nhập, email hoặc số điện thoại.'; errEl.hidden = false; }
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
            body: JSON.stringify({ username, password, remember_me }),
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
        const email = $('auth-reg-email') ? ($('auth-reg-email').value || '').trim() : '';
        const phone = $('auth-reg-phone') ? ($('auth-reg-phone').value || '').trim() : '';
        const password = $('auth-reg-pass').value || '';
        const password2 = $('auth-reg-pass2') ? ($('auth-reg-pass2').value || '') : password;
        const invite_code = $('auth-reg-invite') ? ($('auth-reg-invite').value || '').trim() : '';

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
        if (email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
          if (errEl) { errEl.textContent = 'Địa chỉ email không đúng định dạng.'; errEl.hidden = false; }
          markInvalid($('auth-reg-email'));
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
        if (state.authConfig.invite_required && !invite_code) {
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
            body: JSON.stringify({ username, full_name, email, phone, password, invite_code }),
          });
          state.teacher = data.teacher;
          $('auth-reg-pass').value = '';
          if ($('auth-reg-pass2')) $('auth-reg-pass2').value = '';
          if ($('auth-reg-invite')) $('auth-reg-invite').value = '';
          resetPasswordToggles(regForm);
          updateTeacherUi();
          broadcastAuthChange();
          await Promise.all([loadTeacherLessons(), loadClasses()]);
        } catch (err) {
          if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
          if (err.status === 403 && $('auth-reg-invite')) markInvalid($('auth-reg-invite'));
        } finally {
          if (btn) { btn.disabled = false; btn.textContent = 'Đăng ký & Đăng nhập'; }
        }
      });
    }

    if ($('teacher-logout-btn')) $('teacher-logout-btn').addEventListener('click', doTeacherLogout);
    if ($('acc-logout-btn')) $('acc-logout-btn').addEventListener('click', doTeacherLogout);

    // Màn hình Tài khoản (My Account) + Hộp thoại Chỉnh sửa hồ sơ & Đổi mật khẩu
    if ($('acc-edit-btn')) $('acc-edit-btn').addEventListener('click', openAccountEditModal);
    if ($('acc-edit-close')) $('acc-edit-close').addEventListener('click', closeAccountEditModal);
    if ($('acc-edit-cancel')) $('acc-edit-cancel').addEventListener('click', closeAccountEditModal);
    if ($('acc-edit-modal')) {
      $('acc-edit-modal').addEventListener('click', (ev) => {
        if (ev.target === $('acc-edit-modal')) closeAccountEditModal();
      });
    }
    if ($('acc-avatar-file')) {
      $('acc-avatar-file').addEventListener('change', async (ev) => {
        const f = ev.target.files && ev.target.files[0];
        ev.target.value = '';
        if (!f) return;
        const errEl = $('acc-edit-error');
        if (errEl) { errEl.hidden = true; errEl.textContent = ''; }
        try {
          state.pendingAvatarUrl = await compressAvatarFile(f);
          if ($('acc-avatar')) {
            renderAvatarNode($('acc-avatar'), { ...state.teacher, avatar_url: state.pendingAvatarUrl });
          }
        } catch (err) {
          if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
        }
      });
    }
    if ($('acc-avatar-clear')) {
      $('acc-avatar-clear').addEventListener('click', () => {
        state.pendingAvatarUrl = '';
        if ($('acc-avatar') && state.teacher) {
          renderAvatarNode($('acc-avatar'), { ...state.teacher, avatar_url: '' });
        }
      });
    }
    if ($('acc-edit-form')) {
      $('acc-edit-form').addEventListener('submit', async (ev) => {
        ev.preventDefault();
        clearInvalid($('acc-edit-form'));
        const errEl = $('acc-edit-error');
        if (errEl) { errEl.hidden = true; errEl.textContent = ''; }
        const full_name = ($('acc-edit-name').value || '').trim();
        const email = ($('acc-edit-email').value || '').trim();
        const phone = ($('acc-edit-phone').value || '').trim();
        const department = ($('acc-edit-dept').value || '').trim();
        const organization = ($('acc-edit-org').value || '').trim();
        if (full_name.length < 2) {
          if (errEl) { errEl.textContent = 'Họ và tên giảng viên cần tối thiểu 2 ký tự.'; errEl.hidden = false; }
          markInvalid($('acc-edit-name'));
          return;
        }
        const payload = { full_name, email, phone, department, organization };
        if (state.pendingAvatarUrl !== null) payload.avatar_url = state.pendingAvatarUrl;
        const btn = $('acc-edit-save');
        if (btn) { btn.disabled = true; btn.textContent = 'Đang lưu…'; }
        try {
          const data = await apiJson('/api/auth/teacher/profile', {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          });
          state.teacher = data.teacher;
          closeAccountEditModal();
          updateTeacherUi();
          broadcastAuthChange();
        } catch (err) {
          if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
        } finally {
          if (btn) { btn.disabled = false; btn.textContent = 'Lưu thông tin'; }
        }
      });
    }

    if ($('acc-open-pwd-btn')) $('acc-open-pwd-btn').addEventListener('click', openAccountPwdModal);
    if ($('acc-pwd-close')) $('acc-pwd-close').addEventListener('click', closeAccountPwdModal);
    if ($('acc-pwd-cancel')) $('acc-pwd-cancel').addEventListener('click', closeAccountPwdModal);
    if ($('acc-pwd-modal')) {
      $('acc-pwd-modal').addEventListener('click', (ev) => {
        if (ev.target === $('acc-pwd-modal')) closeAccountPwdModal();
      });
    }
    if ($('acc-pwd-form')) {
      $('acc-pwd-form').addEventListener('submit', async (ev) => {
        ev.preventDefault();
        clearInvalid($('acc-pwd-form'));
        const errEl = $('acc-pwd-error');
        if (errEl) { errEl.hidden = true; errEl.textContent = ''; }
        const old_password = $('acc-pwd-old').value || '';
        const new_password = $('acc-pwd-new').value || '';
        const confirm = $('acc-pwd-confirm').value || '';
        if (!old_password) {
          if (errEl) { errEl.textContent = 'Vui lòng nhập mật khẩu hiện tại.'; errEl.hidden = false; }
          markInvalid($('acc-pwd-old'));
          return;
        }
        if (new_password.length < 6) {
          if (errEl) { errEl.textContent = 'Mật khẩu mới cần tối thiểu 6 ký tự.'; errEl.hidden = false; }
          markInvalid($('acc-pwd-new'));
          return;
        }
        if (new_password !== confirm) {
          if (errEl) { errEl.textContent = 'Mật khẩu nhập lại chưa khớp.'; errEl.hidden = false; }
          markInvalid($('acc-pwd-confirm'));
          return;
        }
        const btn = $('acc-pwd-save');
        if (btn) { btn.disabled = true; btn.textContent = 'Đang cập nhật…'; }
        try {
          await apiJson('/api/auth/teacher/change-password', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ old_password, new_password }),
          });
          closeAccountPwdModal();
          global.alert('Đã đổi mật khẩu giảng viên thành công.');
        } catch (err) {
          if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
          markInvalid($('acc-pwd-old'));
        } finally {
          if (btn) { btn.disabled = false; btn.textContent = 'Cập nhật mật khẩu'; }
        }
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
    if ($('roster-force-pwd-chk')) {
      $('roster-force-pwd-chk').addEventListener('change', updateClassSecuritySettings);
    }
    if ($('roster-single-sess-chk')) {
      $('roster-single-sess-chk').addEventListener('change', updateClassSecuritySettings);
    }
    if ($('roster-edit-close')) $('roster-edit-close').addEventListener('click', closeEditStudentModal);
    if ($('roster-edit-cancel')) $('roster-edit-cancel').addEventListener('click', closeEditStudentModal);
    if ($('roster-edit-modal')) {
      $('roster-edit-modal').addEventListener('click', (ev) => {
        if (ev.target === $('roster-edit-modal')) closeEditStudentModal();
      });
    }
    if ($('roster-edit-form')) {
      $('roster-edit-form').addEventListener('submit', async (ev) => {
        ev.preventDefault();
        if (!editingStudent || !state.selectedClass) return;
        const errEl = $('roster-edit-error');
        if (errEl) errEl.hidden = true;
        const student_code = ($('roster-edit-code').value || '').trim();
        const full_name = ($('roster-edit-name').value || '').trim();
        const class_id = $('roster-edit-class').value ? Number($('roster-edit-class').value) : null;
        const add_class_id = $('roster-edit-add-class').value ? Number($('roster-edit-add-class').value) : null;
        const clear_initial_password = Boolean($('roster-edit-clear-pwd') && $('roster-edit-clear-pwd').checked);
        const btn = $('roster-edit-save');
        if (btn) btn.disabled = true;
        try {
          await apiJson(`/api/classes/${state.selectedClass.id}/students/${editingStudent.id}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ student_code, full_name, class_id, add_class_id, clear_initial_password }),
          });
          closeEditStudentModal();
          showRosterAlert('ok', `Đã cập nhật sinh viên ${full_name} (${student_code}) và đồng bộ lịch sử điểm.`);
          await loadClasses(state.selectedClass.id);
        } catch (err) {
          if (errEl) { errEl.textContent = err.message || 'Không lưu được thay đổi.'; errEl.hidden = false; }
        } finally {
          if (btn) btn.disabled = false;
        }
      });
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

    // Nút điều hướng nhanh trên màn hình Tổng quan (Dashboard)
    const goView = (v) => () => { if (typeof global.switchMainView === 'function') global.switchMainView(v); };
    if ($('dash-new-plan-btn')) $('dash-new-plan-btn').addEventListener('click', goView('planner'));
    if ($('dash-cta-planner')) $('dash-cta-planner').addEventListener('click', goView('planner'));
    if ($('dash-cta-classes')) $('dash-cta-classes').addEventListener('click', goView('classes'));
    if ($('dash-cta-classroom')) $('dash-cta-classroom').addEventListener('click', goView('classroom'));
    if ($('dash-view-all-schedule')) $('dash-view-all-schedule').addEventListener('click', goView('schedule'));
    if ($('dash-view-all-lessons')) $('dash-view-all-lessons').addEventListener('click', goView('planner'));

    global.addEventListener('teacher-assignments-updated', renderDashboardOverview);
    global.addEventListener('teacher-schedule-updated', renderDashboardOverview);

    if ($('confirm-delete-close')) $('confirm-delete-close').addEventListener('click', () => closeDeleteDialog(false));
    if ($('confirm-delete-cancel')) $('confirm-delete-cancel').addEventListener('click', () => closeDeleteDialog(false));
    if ($('confirm-delete-ok')) $('confirm-delete-ok').addEventListener('click', () => closeDeleteDialog(true));
    if ($('confirm-delete-modal')) {
      $('confirm-delete-modal').addEventListener('click', (ev) => {
        if (ev.target === $('confirm-delete-modal')) closeDeleteDialog(false);
      });
    }
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && $('confirm-delete-modal') && !$('confirm-delete-modal').hidden) {
        closeDeleteDialog(false);
      }
    });

    // Hộp thoại xác nhận trước khi rời trang giảng viên để mở Cổng sinh viên
    let pendingPortalLink = null;
    const portalModal = $('confirm-portal-modal');
    const portalDesc = $('confirm-portal-desc');
    const portalOkBtn = $('confirm-portal-ok');

    function closePortalConfirm() {
      pendingPortalLink = null;
      if (portalModal) portalModal.hidden = true;
    }

    function openPortalConfirm(anchor) {
      pendingPortalLink = {
        href: anchor.getAttribute('href') || 'student.html',
        newTab: (anchor.getAttribute('target') || '').toLowerCase() === '_blank',
      };
      if (portalDesc) {
        portalDesc.textContent = pendingPortalLink.newTab
          ? 'Cổng làm bài dành cho sinh viên sẽ mở trong tab mới (trang giảng viên vẫn được giữ nguyên).'
          : 'Trang hiện tại sẽ chuyển sang Cổng làm bài dành cho sinh viên.';
      }
      if (portalModal) {
        portalModal.hidden = false;
        if (portalOkBtn) portalOkBtn.focus();
      }
    }

    document.addEventListener('click', (ev) => {
      if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey || ev.button !== 0) return;
      const anchor = ev.target && ev.target.closest ? ev.target.closest('a[href]') : null;
      if (!anchor) return;
      const href = anchor.getAttribute('href') || '';
      const studentBase = String(state.authConfig.student_portal_url || '').trim();
      const isStudentLink = /(^|\/)student\.html(\?|#|$)/.test(href) || (studentBase && href.indexOf(studentBase) === 0);
      if (!isStudentLink) return;
      ev.preventDefault();
      openPortalConfirm(anchor);
    });

    if ($('confirm-portal-close')) $('confirm-portal-close').addEventListener('click', closePortalConfirm);
    if ($('confirm-portal-cancel')) $('confirm-portal-cancel').addEventListener('click', closePortalConfirm);
    if (portalModal) {
      portalModal.addEventListener('click', (ev) => {
        if (ev.target === portalModal) closePortalConfirm();
      });
    }
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && portalModal && !portalModal.hidden) closePortalConfirm();
    });
    if (portalOkBtn) {
      portalOkBtn.addEventListener('click', () => {
        const target = pendingPortalLink;
        closePortalConfirm();
        if (!target) return;
        if (target.newTab) {
          global.open(target.href, '_blank', 'noopener');
        } else {
          global.location.href = target.href;
        }
      });
    }
  }

  // Expose API cho app.js / classroom.js
  global.getCurrentTeacher = () => state.teacher;
  global.getTeacherClasses = () => state.classes.slice();
  global.refreshTeacherClasses = () => loadClasses(state.selectedClassId);
  global.refreshTeacherLessonHistory = loadTeacherLessons;
  global.refreshDashboardOverview = renderDashboardOverview;
  global.renderAccountView = renderAccountView;
  global.getStudentPortalBaseUrl = () => String(state.authConfig.student_portal_url || '').trim();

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
