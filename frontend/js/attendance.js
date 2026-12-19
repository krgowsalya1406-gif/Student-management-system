const { esc, fmtDate, pctClass } = ui;
const badge = (s) => `<span class="badge ${{ Present: 'b-green', Absent: 'b-red', Late: 'b-amber' }[s]}">${s}</span>`;

App.start({
  title: 'Attendance',
  render: async (main, ctx) => {
    const isAdmin = ctx.user.role === 'admin';
    const courses = (await api.get('/courses')).data;
    const courseOpts = ui.options(courses, 'id', (c) => `${c.code} – ${c.name}`, '', 'All courses');
    main.innerHTML = `
      <div class="page-head"><div><h1>Attendance</h1><p>${isAdmin ? 'Record daily attendance and review reports' : 'Your attendance record'}</p></div></div>
      ${isAdmin ? `<div class="card" style="margin-bottom:18px"><h2>Record attendance</h2>
        <div class="toolbar"><select class="input" id="mCourse"><option value="">Select course…</option>${ui.options(courses, 'id', (c) => `${c.code} – ${c.name}`, '')}</select>
          <input class="input" type="date" id="mDate" value="${ui.todayISO()}" max="${ui.todayISO()}">
          <button class="btn" id="mLoad">Load students</button></div><div id="sheet"></div></div>` : ''}
      <div class="card" style="margin-bottom:18px"><h2>Attendance summary</h2>
        ${isAdmin ? `<div class="toolbar"><select class="input" id="sCourse">${courseOpts}</select></div>` : ''}<div id="summary"></div></div>
      <div class="card"><h2>Attendance records</h2>
        <div class="toolbar">${isAdmin ? `<select class="input" id="rCourse">${courseOpts}</select>` : ''}
          <select class="input" id="rStatus"><option value="">All statuses</option><option>Present</option><option>Absent</option><option>Late</option></select>
          <input class="input" type="date" id="rFrom" aria-label="From date"><input class="input" type="date" id="rTo" aria-label="To date">
          <button class="btn ghost" id="rReset">Reset</button></div><div id="records"></div></div>`;
    const $ = (id) => main.querySelector('#' + id);
    let page = 1;

    async function loadSummary() {
      const q = isAdmin && $('sCourse').value ? `?course_id=${$('sCourse').value}` : '';
      const rows = (await api.get('/attendance/summary' + q)).data;
      $('summary').innerHTML = rows.length ? `<div class="table-wrap" style="box-shadow:none"><table><thead><tr>${isAdmin ? '<th>Student</th>' : ''}<th>Course</th><th>Present</th><th>Late</th><th>Absent</th><th>Total</th><th style="min-width:150px">Attendance</th></tr></thead><tbody>${rows.map((r) =>
        `<tr>${isAdmin ? `<td><b>${esc(r.student_name)}</b><br><small class="muted">${esc(r.student_code)}</small></td>` : ''}<td>${esc(r.course_code)} <small class="muted">${esc(r.course_name)}</small></td><td>${r.present}</td><td>${r.late}</td><td>${r.absent}</td><td>${r.total}</td>
        <td><div class="progress ${pctClass(r.percentage)}"><span style="width:${r.percentage}%"></span></div><small><b>${r.percentage}%</b></small></td></tr>`).join('')}</tbody></table></div>` : '<div class="empty"><span class="big">📅</span>No attendance recorded yet</div>';
    }
    async function loadRecords() {
      const qs = new URLSearchParams({ page, limit: 10 });
      if (isAdmin && $('rCourse').value) qs.set('course_id', $('rCourse').value);
      if ($('rStatus').value) qs.set('status', $('rStatus').value);
      if ($('rFrom').value) qs.set('from', $('rFrom').value);
      if ($('rTo').value) qs.set('to', $('rTo').value);
      const res = await api.get('/attendance?' + qs);
      $('records').innerHTML = res.data.length ? `<div class="table-wrap" style="box-shadow:none"><table><thead><tr><th>Date</th>${isAdmin ? '<th>Student</th>' : ''}<th>Course</th><th>Status</th>${isAdmin ? '<th></th>' : ''}</tr></thead><tbody>${res.data.map((r) =>
        `<tr><td>${fmtDate(r.date)}</td>${isAdmin ? `<td>${esc(r.student_name)} <small class="muted">${esc(r.student_code)}</small></td>` : ''}<td>${esc(r.course_code)}</td><td>${badge(r.status)}</td>${isAdmin ? `<td class="actions"><button class="btn soft-red sm" data-del="${r.id}">Delete</button></td>` : ''}</tr>`).join('')}</tbody></table></div>${ui.pager(res.meta, 'records')}` : '<div class="empty"><span class="big">📭</span>No records match</div>';
    }
    const refresh = () => Promise.all([loadSummary(), loadRecords()]);

    main.addEventListener('click', async (e) => {
      const pg = e.target.closest('[data-page]');
      if (pg && !pg.disabled) { page = Number(pg.dataset.page); loadRecords(); }
      const del = e.target.closest('[data-del]');
      if (del && await ui.confirmDialog('Delete this attendance record?')) {
        try { ui.toast((await api.del('/attendance/' + del.dataset.del)).message, 'success'); refresh(); } catch (err) { ui.toast(err.message, 'error'); }
      }
    });
    ['rStatus', 'rFrom', 'rTo'].forEach((id) => $(id).addEventListener('change', () => { page = 1; loadRecords(); }));
    $('rReset').addEventListener('click', () => { ['rStatus', 'rFrom', 'rTo'].forEach((id) => { $(id).value = ''; }); if (isAdmin) $('rCourse').value = ''; page = 1; loadRecords(); });
    if (isAdmin) {
      $('rCourse').addEventListener('change', () => { page = 1; loadRecords(); });
      $('sCourse').addEventListener('change', loadSummary);
      $('mLoad').addEventListener('click', async () => {
        if (!$('mCourse').value) return ui.toast('Select a course first', 'error');
        if (!$('mDate').value) return ui.toast('Select a date', 'error');
        try {
          await ui.busy($('mLoad'), async () => {
            const r = await api.get(`/attendance/sheet?course_id=${$('mCourse').value}&date=${$('mDate').value}`);
            if (!r.data.length) { $('sheet').innerHTML = '<div class="empty">No active students in this course\'s department.</div>'; return; }
            $('sheet').innerHTML = `<p class="muted" style="margin-bottom:10px">${r.recorded ? 'Attendance already recorded for this date – saving will update it.' : 'Mark each student, then save.'}
              <button class="btn ghost sm" id="allP" type="button">Mark all present</button></p>
              <div class="table-wrap" style="box-shadow:none"><table><thead><tr><th>Student</th><th>Status</th></tr></thead><tbody>${r.data.map((s) =>
                `<tr data-sid="${s.student_id}"><td><b>${esc(s.name)}</b> <small class="muted">${esc(s.student_code)}</small></td><td><div class="seg">${['Present', 'Absent', 'Late'].map((st, i) =>
                  `<label><input type="radio" class="${'pal'[i]}" name="st${s.student_id}" value="${st}" ${(s.status || 'Present') === st ? 'checked' : ''}><span>${st}</span></label>`).join('')}</div></td></tr>`).join('')}</tbody></table></div>
              <div style="text-align:right;margin-top:14px"><button class="btn" id="saveAtt">Save attendance</button></div>`;
            $('allP').addEventListener('click', () => $('sheet').querySelectorAll('input.p').forEach((i) => { i.checked = true; }));
            $('saveAtt').addEventListener('click', async () => {
              const records = [...$('sheet').querySelectorAll('tr[data-sid]')].map((tr) => ({ student_id: Number(tr.dataset.sid), status: tr.querySelector('input:checked').value }));
              try { await ui.busy($('saveAtt'), async () => { ui.toast((await api.post('/attendance/bulk', { course_id: Number($('mCourse').value), date: $('mDate').value, records })).message, 'success'); }); refresh(); }
              catch (err) { ui.toast(err.message, 'error'); }
            });
          });
        } catch (err) { ui.toast(err.message, 'error'); }
      });
    }
    await refresh();
  },
});
