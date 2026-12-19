/* Small UI toolkit: escaping, toasts, modals, confirm dialogs, form helpers. */
(function () {
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmtDate = (d) => {
    if (!d) return '—';
    const dt = new Date(String(d).length === 10 ? d + 'T00:00:00' : d);
    return isNaN(dt) ? '—' : dt.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
  };
  const fmtDateTime = (d) => (d ? new Date(d).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—');
  const todayISO = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const initials = (n) => String(n || '?').trim().split(/\s+/).slice(0, 2).map((p) => p[0]).join('').toUpperCase();
  const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
  const pctClass = (p) => (p == null ? '' : p >= 75 ? 'good' : p >= 60 ? 'warn' : 'bad');

  function toast(msg, type = 'info') {
    let box = document.querySelector('.toasts');
    if (!box) { box = document.createElement('div'); box.className = 'toasts'; box.setAttribute('role', 'status'); document.body.appendChild(box); }
    const t = document.createElement('div');
    t.className = 'toast ' + type;
    t.textContent = msg;
    box.appendChild(t);
    setTimeout(() => t.remove(), type === 'error' ? 6000 : 3500);
  }

  /** Opens a modal. Returns {el, close}. body is trusted HTML (callers escape their data). */
  function modal({ title, body, footer = '', size = '' }) {
    const ov = document.createElement('div');
    ov.className = 'overlay';
    ov.innerHTML = `<div class="modal ${size}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <div class="modal-head"><h2>${esc(title)}</h2><button type="button" data-close aria-label="Close">×</button></div>
      <div class="modal-body">${body}</div>${footer ? `<div class="modal-foot">${footer}</div>` : ''}</div>`;
    document.body.appendChild(ov);
    const close = () => { ov.remove(); document.removeEventListener('keydown', onKey); };
    const onKey = (e) => { if (e.key === 'Escape') close(); };
    document.addEventListener('keydown', onKey);
    ov.addEventListener('mousedown', (e) => { if (e.target === ov) close(); });
    ov.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', close));
    const first = ov.querySelector('input,select,textarea,button.btn');
    if (first) first.focus();
    return { el: ov, close };
  }

  /** Confirmation dialog -> Promise<boolean> */
  function confirmDialog(message, { title = 'Please confirm', confirmText = 'Delete', danger = true } = {}) {
    return new Promise((resolve) => {
      const m = modal({
        title, size: 'sm', body: `<p>${message}</p>`,
        footer: `<button class="btn ghost" data-no>Cancel</button><button class="btn ${danger ? 'danger' : ''}" data-yes>${esc(confirmText)}</button>`,
      });
      const done = (v) => { m.close(); resolve(v); };
      m.el.querySelector('[data-yes]').addEventListener('click', () => done(true));
      m.el.querySelector('[data-no]').addEventListener('click', () => done(false));
      m.el.querySelector('[data-close]').addEventListener('click', () => resolve(false));
      m.el.querySelector('[data-no]').focus();
    });
  }

  function formData(form) {
    const o = {};
    new FormData(form).forEach((v, k) => { o[k] = typeof v === 'string' ? v.trim() : v; });
    return o;
  }
  function clearErrors(form) {
    form.querySelectorAll('.err').forEach((e) => e.remove());
    form.querySelectorAll('.invalid').forEach((e) => e.classList.remove('invalid'));
    const a = form.querySelector('.form-alert'); if (a) a.classList.remove('show', 'ok');
  }
  /** Show server-side validation errors beside each field; returns true if shown. */
  function showErrors(form, err) {
    clearErrors(form);
    const alert = form.querySelector('.form-alert');
    if (alert) { alert.textContent = err.message; alert.classList.add('show'); }
    if (err.details) {
      for (const [name, msg] of Object.entries(err.details)) {
        const input = form.querySelector(`[name="${name.split('.')[0]}"]`);
        if (!input) continue;
        input.classList.add('invalid');
        const e = document.createElement('div'); e.className = 'err'; e.textContent = msg;
        (input.closest('.field') || input.parentNode).appendChild(e);
      }
    }
  }
  /** Disable a button and show a spinner while an async task runs. */
  async function busy(btn, fn) {
    const label = btn.innerHTML;
    btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Please wait';
    try { return await fn(); } finally { btn.disabled = false; btn.innerHTML = label; }
  }
  function pager(meta, label = 'records') {
    if (!meta) return '';
    const from = meta.total ? (meta.page - 1) * meta.limit + 1 : 0;
    const to = Math.min(meta.page * meta.limit, meta.total);
    return `<div class="pager"><span>Showing ${from}–${to} of ${meta.total} ${label}</span>
      <div class="btns"><button class="btn ghost sm" data-page="${meta.page - 1}" ${meta.page <= 1 ? 'disabled' : ''}>‹ Prev</button>
      <span style="align-self:center">Page ${meta.page} / ${meta.pages}</span>
      <button class="btn ghost sm" data-page="${meta.page + 1}" ${meta.page >= meta.pages ? 'disabled' : ''}>Next ›</button></div></div>`;
  }
  const options = (list, valueKey, labelFn, selected, placeholder) =>
    (placeholder !== undefined ? `<option value="">${esc(placeholder)}</option>` : '') +
    list.map((o) => `<option value="${esc(o[valueKey])}" ${String(o[valueKey]) === String(selected ?? '') ? 'selected' : ''}>${esc(labelFn(o))}</option>`).join('');

  window.ui = { esc, fmtDate, fmtDateTime, todayISO, initials, debounce, pctClass, toast, modal, confirmDialog, formData, clearErrors, showErrors, busy, pager, options };
})();
