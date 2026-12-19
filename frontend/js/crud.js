/* Generic list + add/edit/view/delete screen driven by a config object. Every action calls the REST API. */
(function () {
  const { esc } = window.ui;

  async function resolveLookups(fields, filters) {
    const jobs = [];
    for (const f of [...fields, ...filters]) {
      if (f.lookup && !f.resolved) {
        jobs.push(api.get(f.lookup).then((r) => {
          f.options = r.data.map((x) => ({ value: x[f.value || 'id'], label: f.text(x) }));
          f.resolved = true;
        }));
      }
    }
    await Promise.all(jobs);
  }

  function fieldHtml(f, v) {
    const val = v ?? '';
    const common = `name="${f.name}" id="f_${f.name}" class="input" ${f.required ? 'required' : ''} ${f.maxlength ? `maxlength="${f.maxlength}"` : ''}`;
    let input;
    if (f.type === 'select') {
      input = `<select ${common}>${f.required && !f.noBlank ? '<option value="">Select…</option>' : (f.placeholder !== undefined ? `<option value="">${esc(f.placeholder)}</option>` : '')}${
        (f.options || []).map((o) => `<option value="${esc(o.value)}" ${String(o.value) === String(val) ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}</select>`;
    } else if (f.type === 'textarea') {
      input = `<textarea ${common} placeholder="${esc(f.placeholder || '')}">${esc(val)}</textarea>`;
    } else {
      input = `<input ${common} type="${f.type || 'text'}" value="${esc(val)}" placeholder="${esc(f.placeholder || '')}" ${f.min !== undefined ? `min="${f.min}"` : ''} ${f.max !== undefined ? `max="${f.max}"` : ''} ${f.step ? `step="${f.step}"` : ''} ${f.type === 'date' && f.noFuture ? `max="${ui.todayISO()}"` : ''}>`;
    }
    return `<div class="field ${f.full ? 'full' : ''}"><label for="f_${f.name}">${esc(f.label)}${f.required ? ' <span class="req">*</span>' : ''}</label>${input}</div>`;
  }

  async function mount(main, cfg, ctx) {
    const state = { q: '', page: 1, filters: {} };
    const fields = cfg.fields || [];
    const filters = cfg.filters || [];
    const canWrite = cfg.canWrite !== false;
    await resolveLookups(fields, filters);

    main.innerHTML = `
      <div class="page-head"><div><h1>${esc(cfg.title)}</h1><p>${esc(cfg.subtitle || '')}</p></div>
        ${canWrite ? `<button class="btn" id="addBtn">＋ ${esc(cfg.addLabel || 'Add ' + cfg.noun)}</button>` : ''}</div>
      ${cfg.summary ? '<div id="summary"></div>' : ''}
      <div class="toolbar">
        <input class="input search" id="q" type="search" placeholder="🔍 ${esc(cfg.searchPlaceholder || 'Search…')}" aria-label="Search">
        ${filters.map((f) => `<select class="input" data-filter="${f.name}" aria-label="${esc(f.label)}"><option value="">${esc(f.label)}</option>${
          (f.options || []).map((o) => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join('')}</select>`).join('')}
        <button class="btn ghost" id="resetBtn" type="button">Reset</button>
      </div>
      <div id="list"><div class="page-loading"><span class="spinner dark"></span></div></div>`;

    const list = main.querySelector('#list');
    let rows = [];

    async function load() {
      list.style.opacity = '.55';
      const qs = new URLSearchParams();
      if (state.q) qs.set('q', state.q);
      for (const [k, v] of Object.entries(state.filters)) if (v) qs.set(k, v);
      if (cfg.paged) { qs.set('page', state.page); qs.set('limit', cfg.limit || 10); }
      let res;
      try { res = await api.get(`${cfg.endpoint}?${qs}`); } catch (e) {
        list.style.opacity = '1';
        list.innerHTML = `<div class="card empty"><span class="big">⚠️</span>${esc(e.message)}</div>`; return;
      }
      rows = res.data;
      list.style.opacity = '1';
      if (cfg.summary) main.querySelector('#summary').innerHTML = cfg.summary(rows, res);
      if (!rows.length) {
        list.innerHTML = `<div class="card empty"><span class="big">${cfg.icon || '📭'}</span>No ${esc(cfg.noun)} records found${state.q || Object.values(state.filters).some(Boolean) ? ' for the current search/filters' : ''}.</div>`;
        return;
      }
      list.innerHTML = `<div class="table-wrap"><table><thead><tr>${cfg.columns.map((c) => `<th>${esc(c.label)}</th>`).join('')}<th></th></tr></thead><tbody>${
        rows.map((r) => `<tr>${cfg.columns.map((c) => `<td>${c.render(r)}</td>`).join('')}
          <td class="actions">${cfg.view ? `<button class="btn soft sm" data-act="view" data-id="${r.id}">View</button>` : ''}${
          canWrite ? `<button class="btn ghost sm" data-act="edit" data-id="${r.id}">Edit</button><button class="btn soft-red sm" data-act="del" data-id="${r.id}">Delete</button>` : ''}</td></tr>`).join('')}</tbody></table></div>${ui.pager(res.meta, cfg.noun + ' records')}`;
    }

    function openForm(row) {
      const editing = !!row;
      const values = editing ? (cfg.toForm ? cfg.toForm(row) : row) : (cfg.defaults || {});
      const m = ui.modal({
        title: editing ? `Edit ${cfg.noun}` : `Add ${cfg.noun}`,
        body: `<form id="crudForm" novalidate><div class="form-alert" role="alert"></div><div class="form-grid">${fields.map((f) => fieldHtml(f, values[f.name])).join('')}</div></form>`,
        footer: `<button class="btn ghost" data-close type="button">Cancel</button><button class="btn" id="saveBtn" type="button">${editing ? 'Save changes' : `Add ${esc(cfg.noun)}`}</button>`,
      });
      const form = m.el.querySelector('#crudForm');
      const save = async () => {
        if (!form.reportValidity()) return;
        ui.clearErrors(form);
        try {
          await ui.busy(m.el.querySelector('#saveBtn'), async () => {
            const body = ui.formData(form);
            const res = editing ? await api.put(`${cfg.endpoint}/${row.id}`, body) : await api.post(cfg.endpoint, body);
            ui.toast(res.message || 'Saved', 'success');
          });
          m.close(); load();
        } catch (e) { ui.showErrors(form, e); }
      };
      m.el.querySelector('#saveBtn').addEventListener('click', save);
      form.addEventListener('submit', (e) => { e.preventDefault(); save(); });
    }

    main.addEventListener('click', async (e) => {
      const pg = e.target.closest('[data-page]');
      if (pg && !pg.disabled) { state.page = Number(pg.dataset.page); return load(); }
      const btn = e.target.closest('[data-act]');
      if (!btn) return;
      const row = rows.find((r) => String(r.id) === btn.dataset.id);
      if (!row) return;
      if (btn.dataset.act === 'edit') openForm(row);
      if (btn.dataset.act === 'view') ui.modal({ title: cfg.view.title ? cfg.view.title(row) : `${cfg.noun} details`, body: cfg.view.render(row), size: cfg.view.size });
      if (btn.dataset.act === 'del') {
        const ok = await ui.confirmDialog(cfg.deleteMessage ? cfg.deleteMessage(row) : `Delete this ${esc(cfg.noun)}? This cannot be undone.`);
        if (!ok) return;
        try { const r = await api.del(`${cfg.endpoint}/${row.id}`); ui.toast(r.message || 'Deleted', 'success'); load(); }
        catch (err) { ui.toast(err.message, 'error'); }
      }
    });
    main.querySelector('#addBtn')?.addEventListener('click', () => openForm(null));
    main.querySelector('#q').addEventListener('input', ui.debounce((e) => { state.q = e.target.value.trim(); state.page = 1; load(); }));
    main.querySelectorAll('[data-filter]').forEach((s) => s.addEventListener('change', () => { state.filters[s.dataset.filter] = s.value; state.page = 1; load(); }));
    main.querySelector('#resetBtn').addEventListener('click', () => {
      state.q = ''; state.page = 1; state.filters = {};
      main.querySelector('#q').value = ''; main.querySelectorAll('[data-filter]').forEach((s) => { s.value = ''; });
      load();
    });
    await load();
  }
  window.Crud = { mount };
})();
