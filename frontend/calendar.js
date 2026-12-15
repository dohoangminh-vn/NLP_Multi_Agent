/* Lịch trình & Lịch dạy của Giảng viên (calendar.js).
 * Hiển thị lịch tháng, khối sự kiện nổi bật & sắp tới, hỗ trợ Xem / Thêm / Sửa / Xoá
 * và liên kết trực tiếp sang form Soạn giáo án. Tuyệt đối không dùng innerHTML.
 */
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

  const EVENT_TYPE_META = {
    teaching: { label: 'Tiết dạy', badgeKind: 'info' },
    exam: { label: 'Kiểm tra / Thực hành', badgeKind: 'warn' },
    deadline: { label: 'Hạn nộp bài', badgeKind: 'bad' },
    other: { label: 'Sự kiện khác', badgeKind: 'muted' },
  };

  const WEEKDAYS_VI = ['Chủ nhật', 'Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7'];

  function pad2(n) {
    return n < 10 ? '0' + n : String(n);
  }

  function toIsoDate(d) {
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }

  function parseIsoDate(iso) {
    const parts = String(iso || '').split('-').map(Number);
    if (parts.length !== 3 || parts.some(isNaN)) return null;
    return new Date(parts[0], parts[1] - 1, parts[2]);
  }

  function formatDateVi(iso) {
    const d = parseIsoDate(iso);
    if (!d) return iso || '—';
    return WEEKDAYS_VI[d.getDay()] + ', ' + pad2(d.getDate()) + '/' + pad2(d.getMonth() + 1) + '/' + d.getFullYear();
  }

  function relativeDayTag(iso) {
    const today = new Date();
    const t0 = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    const d = parseIsoDate(iso);
    if (!d) return iso;
    const diffDays = Math.round((d.getTime() - t0.getTime()) / 86400000);
    if (diffDays === 0) return 'Hôm nay';
    if (diffDays === 1) return 'Ngày mai';
    if (diffDays > 1 && diffDays <= 7) return 'Còn ' + diffDays + ' ngày';
    return pad2(d.getDate()) + '/' + pad2(d.getMonth() + 1);
  }

  function timeRangeText(ev) {
    if (ev.start_time && ev.end_time) return ev.start_time + ' – ' + ev.end_time;
    if (ev.start_time) return ev.start_time;
    return 'Cả ngày';
  }

  function formatApiDetail(detail, status) {
    if (!detail) return 'Lỗi máy chủ (' + status + ')';
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail.map((item) => (item && item.msg ? item.msg : String(item))).join(' ');
    }
    return String(detail);
  }

  async function apiJson(url, opts) {
    const resp = await fetch(url, Object.assign({ credentials: 'same-origin' }, opts || {}));
    const text = await resp.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (_) {}
    if (!resp.ok) {
      const raw = data && (data.detail !== undefined ? data.detail : data.message);
      const err = new Error(formatApiDetail(raw, resp.status));
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  const now = new Date();
  const cal = {
    year: now.getFullYear(),
    month: now.getMonth(), // 0..11
    filter: 'all', // 'all' | 'teaching' | 'exam' | 'deadline' | 'highlighted'
    events: [],
    activeEvent: null, // event đang xem hoặc sửa
    editingId: null,
  };

  function filteredEvents() {
    if (cal.filter === 'all') return cal.events;
    if (cal.filter === 'highlighted') return cal.events.filter((e) => e.is_highlighted);
    return cal.events.filter((e) => e.event_type === cal.filter);
  }

  async function loadScheduleEvents() {
    if (typeof global.getCurrentTeacher === 'function' && !global.getCurrentTeacher()) {
      cal.events = [];
      renderCalendar();
      return;
    }
    try {
      const data = await apiJson('/api/schedule/events');
      cal.events = (data && data.items) || [];
    } catch (_) {
      cal.events = [];
    }
    renderCalendar();
  }

  function renderUpcoming() {
    const listEl = $('cal-upcoming-list');
    const countEl = $('cal-upcoming-count');
    if (!listEl) return;
    clear(listEl);

    const todayIso = toIsoDate(new Date());
    const upcoming = cal.events
      .filter((ev) => ev.event_date >= todayIso)
      .sort((a, b) => {
        if (a.event_date !== b.event_date) return a.event_date < b.event_date ? -1 : 1;
        if (a.is_highlighted !== b.is_highlighted) return a.is_highlighted ? -1 : 1;
        return (a.start_time || '').localeCompare(b.start_time || '');
      })
      .slice(0, 6);

    if (countEl) {
      countEl.textContent = upcoming.length ? (upcoming.length + ' sự kiện gần nhất') : 'Chưa có lịch sắp tới';
    }

    if (!upcoming.length) {
      listEl.appendChild(h('p', {
        class: 'cal-upcoming-empty',
        text: 'Chưa có tiết dạy hay sự kiện nào sắp tới. Nhấn "Thêm sự kiện" hoặc bấm trực tiếp vào một ngày trên lịch bên dưới để tạo mới.',
      }));
      return;
    }

    upcoming.forEach((ev) => {
      const meta = EVENT_TYPE_META[ev.event_type] || EVENT_TYPE_META.other;
      const clsName = 'cal-up-card cal-up-card--' + ev.event_type + (ev.is_highlighted ? ' cal-up-card--highlighted' : '');
      const card = h(
        'button',
        {
          type: 'button',
          class: clsName,
          onclick: () => openDetailModal(ev),
        },
        h(
          'div',
          { class: 'cal-up-card__top' },
          h('span', { text: relativeDayTag(ev.event_date) + ' · ' + timeRangeText(ev) }),
          h('span', { text: ev.is_highlighted ? 'Nổi bật' : meta.label })
        ),
        h('div', { class: 'cal-up-card__title', text: ev.title }),
        h(
          'div',
          { class: 'cal-up-card__meta' },
          ev.class_name ? h('span', { text: 'Lớp ' + ev.class_name }) : null,
          ev.target_bai ? h('span', { text: 'Bài ' + ev.target_bai }) : null,
          ev.location ? h('span', { text: ev.location }) : null
        )
      );
      listEl.appendChild(card);
    });
  }

  function renderCalendar() {
    const grid = $('cal-grid');
    const label = $('cal-month-label');
    if (!grid) return;

    if (label) {
      label.textContent = 'Tháng ' + (cal.month + 1) + ' / ' + cal.year;
    }

    renderUpcoming();
    clear(grid);

    const todayIso = toIsoDate(new Date());
    const firstOfMonth = new Date(cal.year, cal.month, 1);
    // Đổi hệ Chủ nhật=0 sang Thứ 2=0 .. Chủ nhật=6
    const startOffset = (firstOfMonth.getDay() + 6) % 7;
    const gridStart = new Date(cal.year, cal.month, 1 - startOffset);

    const byDate = {};
    filteredEvents().forEach((ev) => {
      if (!byDate[ev.event_date]) byDate[ev.event_date] = [];
      byDate[ev.event_date].push(ev);
    });

    // 42 ô (6 hàng × 7 ngày) để khung lịch luôn ổn định, không giật chiều cao khi chuyển tháng
    for (let i = 0; i < 42; i++) {
      const d = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i);
      const iso = toIsoDate(d);
      const isCurrentMonth = d.getMonth() === cal.month;
      const isToday = iso === todayIso;
      const dayEvents = byDate[iso] || [];

      const cellClasses = ['cal-cell'];
      if (!isCurrentMonth) cellClasses.push('cal-cell--other-month');
      if (isToday) cellClasses.push('cal-cell--today');

      const evListEl = h('div', { class: 'cal-cell__events' });
      const visible = dayEvents.slice(0, 3);
      visible.forEach((ev) => {
        const chipCls = 'cal-ev-chip cal-ev-chip--' + ev.event_type + (ev.is_highlighted ? ' cal-ev-chip--highlighted' : '');
        const prefix = ev.start_time ? (ev.start_time + ' ') : '';
        evListEl.appendChild(h('button', {
          type: 'button',
          class: chipCls,
          title: ev.title + (ev.class_name ? ' (' + ev.class_name + ')' : ''),
          onclick: (e) => {
            e.stopPropagation();
            openDetailModal(ev);
          },
        }, prefix + ev.title));
      });
      if (dayEvents.length > 3) {
        evListEl.appendChild(h('span', {
          class: 'cal-more-note',
          text: '+ ' + (dayEvents.length - 3) + ' sự kiện khác',
        }));
      }

      const cell = h(
        'div',
        {
          class: cellClasses.join(' '),
          role: 'gridcell',
          'data-date': iso,
          onclick: () => openFormModal(null, iso),
        },
        h(
          'div',
          { class: 'cal-cell__head' },
          h('span', { class: 'cal-day-num', text: String(d.getDate()) }),
          h('span', { class: 'cal-cell__add-hint', text: '+ Thêm' })
        ),
        evListEl
      );
      grid.appendChild(cell);
    }
  }

  /* ---------------- Nạp dữ liệu dropdown Lớp & Bài SGK ---------------- */

  function populateModalDropdowns(selectedClassId, selectedBai) {
    const clsSel = $('cal-ev-class');
    if (clsSel) {
      clear(clsSel);
      clsSel.appendChild(h('option', { value: '' }, 'Không gắn lớp cụ thể'));
      const classes = typeof global.getTeacherClasses === 'function' ? global.getTeacherClasses() : [];
      classes.forEach((c) => {
        const opt = h('option', { value: String(c.id), 'data-name': c.name }, c.name + ' (' + c.n_students + ' SV)');
        if (selectedClassId != null && Number(selectedClassId) === Number(c.id)) opt.selected = true;
        clsSel.appendChild(opt);
      });
    }

    const baiSel = $('cal-ev-bai');
    if (baiSel) {
      clear(baiSel);
      baiSel.appendChild(h('option', { value: '' }, 'Không gắn bài học'));
      const lessonSelect = $('lesson-select');
      if (lessonSelect && lessonSelect.options.length) {
        Array.from(lessonSelect.options).forEach((o) => {
          const opt = h('option', { value: o.value }, o.textContent);
          if (selectedBai != null && String(selectedBai) === String(o.value)) opt.selected = true;
          baiSel.appendChild(opt);
        });
      } else {
        for (let b = 16; b <= 29; b++) {
          const opt = h('option', { value: String(b) }, 'Bài ' + b);
          if (selectedBai != null && Number(selectedBai) === b) opt.selected = true;
          baiSel.appendChild(opt);
        }
      }
    }
  }

  /* ---------------- Modal Xem chi tiết / Thêm / Sửa / Xoá ---------------- */

  function closeModal() {
    const modal = $('cal-event-modal');
    if (modal) modal.hidden = true;
    cal.activeEvent = null;
    cal.editingId = null;
  }

  function openDetailModal(ev) {
    cal.activeEvent = ev;
    cal.editingId = null;

    $('cal-modal-title').textContent = 'Chi tiết sự kiện';
    $('cal-modal-sub').textContent = formatDateVi(ev.event_date);
    $('cal-detail-view').hidden = false;
    $('cal-event-form').hidden = true;

    const meta = EVENT_TYPE_META[ev.event_type] || EVENT_TYPE_META.other;
    const badges = $('cal-detail-badges');
    clear(badges);
    badges.appendChild(h('span', { class: 'badge badge--' + meta.badgeKind, text: meta.label }));
    if (ev.is_highlighted) {
      badges.appendChild(h('span', { class: 'badge badge--warn', text: 'Sự kiện nổi bật' }));
    }
    if (ev.class_name) {
      badges.appendChild(h('span', { class: 'badge badge--muted', text: 'Lớp ' + ev.class_name }));
    }

    $('cal-detail-title').textContent = ev.title;

    const dl = $('cal-detail-meta');
    clear(dl);
    const rows = [
      ['Ngày', formatDateVi(ev.event_date)],
      ['Khung giờ', timeRangeText(ev)],
      ['Lớp học', ev.class_name || 'Chưa gắn lớp'],
      ['Bài SGK Tin 10', ev.target_bai ? ('Bài ' + ev.target_bai) : 'Chưa gắn bài'],
      ['Phòng / Địa điểm', ev.location || '—'],
    ];
    rows.forEach(([k, v]) => {
      dl.appendChild(h('dt', { text: k }));
      dl.appendChild(h('dd', { text: v }));
    });

    const notesWrap = $('cal-detail-notes-wrap');
    if (ev.notes) {
      $('cal-detail-notes').textContent = ev.notes;
      notesWrap.hidden = false;
    } else {
      notesWrap.hidden = true;
    }

    $('cal-event-modal').hidden = false;
  }

  function openFormModal(existingEvent, presetDateIso) {
    const isEdit = !!existingEvent;
    cal.activeEvent = existingEvent || null;
    cal.editingId = isEdit ? existingEvent.id : null;

    $('cal-modal-title').textContent = isEdit ? 'Chỉnh sửa sự kiện' : 'Thêm lịch dạy / sự kiện mới';
    $('cal-modal-sub').textContent = isEdit
      ? 'Cập nhật thông tin buổi dạy hoặc mốc thời gian này.'
      : 'Ghi lịch dạy, lịch kiểm tra hoặc hạn nộp bài vào lịch cá nhân của bạn.';

    $('cal-detail-view').hidden = true;
    $('cal-event-form').hidden = false;
    $('cal-ev-error').hidden = true;
    $('cal-ev-error').textContent = '';

    $('cal-ev-title').value = isEdit ? (existingEvent.title || '') : '';
    $('cal-ev-date').value = isEdit ? (existingEvent.event_date || '') : (presetDateIso || toIsoDate(new Date()));
    $('cal-ev-start').value = isEdit ? (existingEvent.start_time || '') : '07:30';
    $('cal-ev-end').value = isEdit ? (existingEvent.end_time || '') : '08:15';
    $('cal-ev-type').value = isEdit ? (existingEvent.event_type || 'teaching') : 'teaching';
    $('cal-ev-location').value = isEdit ? (existingEvent.location || '') : '';
    $('cal-ev-notes').value = isEdit ? (existingEvent.notes || '') : '';
    $('cal-ev-highlight').checked = isEdit ? !!existingEvent.is_highlighted : false;

    const repeatWrap = $('cal-ev-repeat-wrap');
    if (repeatWrap) repeatWrap.hidden = isEdit;
    if ($('cal-ev-repeat')) $('cal-ev-repeat').value = '1';

    populateModalDropdowns(
      isEdit ? existingEvent.class_id : null,
      isEdit ? existingEvent.target_bai : null
    );

    $('cal-event-modal').hidden = false;
    $('cal-ev-title').focus();
  }

  async function handleSaveEvent(e) {
    e.preventDefault();
    const errEl = $('cal-ev-error');
    errEl.hidden = true;
    errEl.textContent = '';

    const title = ($('cal-ev-title').value || '').trim();
    const event_date = ($('cal-ev-date').value || '').trim();
    const start_time = ($('cal-ev-start').value || '').trim();
    const end_time = ($('cal-ev-end').value || '').trim();
    const event_type = $('cal-ev-type').value || 'teaching';
    const clsSel = $('cal-ev-class');
    const class_id = clsSel && clsSel.value ? Number(clsSel.value) : null;
    const selectedClsOpt = clsSel && clsSel.selectedIndex >= 0 ? clsSel.options[clsSel.selectedIndex] : null;
    const class_name = selectedClsOpt && selectedClsOpt.getAttribute('data-name') ? selectedClsOpt.getAttribute('data-name') : '';
    const baiVal = $('cal-ev-bai').value;
    const target_bai = baiVal ? Number(baiVal) : null;
    const location = ($('cal-ev-location').value || '').trim();
    const notes = ($('cal-ev-notes').value || '').trim();
    const is_highlighted = $('cal-ev-highlight').checked;
    const repeat_weeks = Number(($('cal-ev-repeat') && $('cal-ev-repeat').value) || 1);

    if (!title) {
      errEl.textContent = 'Vui lòng nhập tiêu đề sự kiện hoặc tiết dạy.';
      errEl.hidden = false;
      $('cal-ev-title').focus();
      return;
    }
    if (!event_date) {
      errEl.textContent = 'Vui lòng chọn ngày diễn ra sự kiện.';
      errEl.hidden = false;
      $('cal-ev-date').focus();
      return;
    }
    if (start_time && end_time && end_time < start_time) {
      errEl.textContent = 'Giờ kết thúc phải sau hoặc bằng giờ bắt đầu.';
      errEl.hidden = false;
      $('cal-ev-end').focus();
      return;
    }

    const saveBtn = $('cal-ev-save');
    saveBtn.disabled = true;
    saveBtn.textContent = 'Đang lưu…';
    try {
      if (cal.editingId != null) {
        await apiJson('/api/schedule/events/' + cal.editingId, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title,
            event_date,
            start_time,
            end_time,
            event_type,
            class_id,
            class_name,
            clear_class: class_id === null,
            target_bai,
            clear_bai: target_bai === null,
            location,
            notes,
            is_highlighted,
          }),
        });
      } else {
        await apiJson('/api/schedule/events', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title,
            event_date,
            start_time,
            end_time,
            event_type,
            class_id,
            class_name,
            target_bai,
            location,
            notes,
            is_highlighted,
            repeat_weeks,
          }),
        });
      }
      // Nhảy lịch sang tháng chứa ngày vừa lưu nếu đang xem tháng khác
      const savedDate = parseIsoDate(event_date);
      if (savedDate) {
        cal.year = savedDate.getFullYear();
        cal.month = savedDate.getMonth();
      }
      closeModal();
      await loadScheduleEvents();
    } catch (err) {
      errEl.textContent = err.message || 'Không lưu được sự kiện.';
      errEl.hidden = false;
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = 'Lưu sự kiện';
    }
  }

  async function handleDeleteEvent() {
    if (!cal.activeEvent) return;
    const ev = cal.activeEvent;
    if (!global.confirm('Xoá sự kiện "' + ev.title + '" khỏi lịch của bạn?')) return;
    const btn = $('cal-detail-delete');
    btn.disabled = true;
    try {
      await apiJson('/api/schedule/events/' + ev.id, { method: 'DELETE' });
      closeModal();
      await loadScheduleEvents();
    } catch (err) {
      if (typeof global.showAlert === 'function') {
        global.showAlert('error', 'Không xoá được sự kiện:', err.message);
      }
    } finally {
      btn.disabled = false;
    }
  }

  function handlePlanFromEvent() {
    const ev = cal.activeEvent;
    if (!ev) return;
    if (ev.target_bai && $('lesson-select')) {
      $('lesson-select').value = String(ev.target_bai);
      $('lesson-select').dispatchEvent(new Event('change'));
    }
    const parts = [];
    if (ev.class_name) parts.push('Lớp ' + ev.class_name);
    if (ev.location) parts.push(ev.location);
    if (ev.notes) parts.push(ev.notes);
    if (parts.length && $('lab-constraints')) {
      $('lab-constraints').value = parts.join(' · ');
    }
    closeModal();
    if (typeof global.showAlert === 'function') {
      global.showAlert(
        'info',
        'Đã nạp thông tin từ lịch dạy:',
        (ev.target_bai ? 'Bài ' + ev.target_bai + ' · ' : '') + ev.title + '. Kiểm tra lại cấu hình bên trái rồi bấm "Bắt đầu soạn giáo án".'
      );
    }
    const startBtn = $('start-btn');
    if (startBtn) startBtn.focus();
  }

  function bindEvents() {
    if ($('cal-add-btn')) {
      $('cal-add-btn').addEventListener('click', () => openFormModal(null, toIsoDate(new Date())));
    }
    if ($('cal-prev-btn')) {
      $('cal-prev-btn').addEventListener('click', () => {
        cal.month -= 1;
        if (cal.month < 0) { cal.month = 11; cal.year -= 1; }
        renderCalendar();
      });
    }
    if ($('cal-next-btn')) {
      $('cal-next-btn').addEventListener('click', () => {
        cal.month += 1;
        if (cal.month > 11) { cal.month = 0; cal.year += 1; }
        renderCalendar();
      });
    }
    if ($('cal-today-btn')) {
      $('cal-today-btn').addEventListener('click', () => {
        const d = new Date();
        cal.year = d.getFullYear();
        cal.month = d.getMonth();
        renderCalendar();
      });
    }

    document.querySelectorAll('#cal-filter-bar [data-cal-filter]').forEach((btn) => {
      btn.addEventListener('click', () => {
        cal.filter = btn.getAttribute('data-cal-filter') || 'all';
        document.querySelectorAll('#cal-filter-bar [data-cal-filter]').forEach((b) => {
          b.classList.toggle('is-active', b === btn);
        });
        renderCalendar();
      });
    });

    if ($('cal-modal-close')) $('cal-modal-close').addEventListener('click', closeModal);
    if ($('cal-ev-cancel')) $('cal-ev-cancel').addEventListener('click', closeModal);
    if ($('cal-event-modal')) {
      $('cal-event-modal').addEventListener('click', (e) => {
        if (e.target === $('cal-event-modal')) closeModal();
      });
    }
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && $('cal-event-modal') && !$('cal-event-modal').hidden) {
        closeModal();
      }
    });

    if ($('cal-event-form')) $('cal-event-form').addEventListener('submit', handleSaveEvent);
    if ($('cal-detail-edit')) {
      $('cal-detail-edit').addEventListener('click', () => {
        if (cal.activeEvent) openFormModal(cal.activeEvent);
      });
    }
    if ($('cal-detail-delete')) $('cal-detail-delete').addEventListener('click', handleDeleteEvent);
    if ($('cal-detail-plan')) $('cal-detail-plan').addEventListener('click', handlePlanFromEvent);

    // Tự động làm mới khi đổi tài khoản giảng viên
    global.addEventListener('teacher-auth-changed', (ev) => {
      const detail = (ev && ev.detail) || {};
      if (!detail.teacher && detail.authRequired) {
        cal.events = [];
        closeModal();
        renderCalendar();
      } else {
        loadScheduleEvents();
      }
    });
  }

  global.refreshTeacherCalendar = loadScheduleEvents;

  function boot() {
    if (!$('cal-grid')) return;
    bindEvents();
    renderCalendar();
    loadScheduleEvents();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})(typeof window !== 'undefined' ? window : globalThis);
