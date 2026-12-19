const { esc, fmtDate } = ui;
const gradeBadge = (r) => `<span class="badge ${r.result === 'Pass' ? 'b-green' : 'b-red'}">${r.result}</span> <span class="badge b-indigo">${r.grade}</span>`;

App.start({
  title: 'Marks & Results',
  render: async (main, ctx) => {
    const isAdmin = ctx.user.role === 'admin';
    const exams = (await api.get('/exams')).data;
    main.innerHTML = `
      <div class="page-head"><div><h1>Marks &amp; Results</h1><p>${isAdmin ? 'Enter marks for an examination and review results' : 'Your examination results'}</p></div></div>
      ${isAdmin ? `<div class="card" style="margin-bottom:18px"><h2>Enter marks</h2>
        <div class="toolbar"><select class="input" id="mExam" style="min-width:260px"><option value="">Select examination…</option>${ui.options(exams, 'id', (e) => `${e.name} – ${e.course_code} (${fmtDate(e.exam_date)})`, '')}</select>
        <button class="btn" id="mLoad">Load students</button></div><div id="sheet"></div></div>` : ''}
      <div class="card"><h2>Results</h2>
        ${isAdmin ? `<div class="toolbar"><select class="input" id="rExam"><option value="">All examinations</option>${ui.options(exams, 'id', (e) => `${e.name} – ${e.course_code}`, '')}</select></div>` : ''}
        <div id="results"></div></div>`;
    const $ = (id) => main.querySelector('#' + id);
    let page = 1;

    async function loadResults() {
      const qs = new URLSearchParams({ page, limit: 10 });
      if (isAdmin && $('rExam').value) qs.set('exam_id', $('rExam').value);
      const res = await api.get('/marks?' + qs);
      $('results').innerHTML = res.data.length ? `<div class="table-wrap" style="box-shadow:none"><table><thead><tr>${isAdmin ? '<th>Student</th>' : ''}<th>Examination</th><th>Course</th><th>Date</th><th>Marks</th><th>%</th><th>Result</th>${isAdmin ? '<th></th>' : ''}</tr></thead><tbody>${res.data.map((r) =>
        `<tr>${isAdmin ? `<td><b>${esc(r.student_name)}</b><br><small class="muted">${esc(r.student_code)}</small></td>` : ''}<td>${esc(r.exam_name)}</td><td>${esc(r.course_code)}</td><td>${fmtDate(r.exam_date)}</td><td><b>${r.marks_obtained}</b> / ${r.max_marks}</td><td>${r.percentage}%</td><td>${gradeBadge(r)}</td>${isAdmin ? `<td class="actions"><button class="btn soft-red sm" data-del="${r.id}">Delete</button></td>` : ''}</tr>`).join('')}</tbody></table></div>${ui.pager(res.meta, 'results')}` : '<div class="empty"><span class="big">📊</span>No results available yet</div>';
    }
    main.addEventListener('click', async (e) => {
      const pg = e.target.closest('[data-page]');
      if (pg && !pg.disabled) { page = Number(pg.dataset.page); loadResults(); }
      const del = e.target.closest('[data-del]');
      if (del && await ui.confirmDialog('Delete this mark?')) {
        try { ui.toast((await api.del('/marks/' + del.dataset.del)).message, 'success'); loadResults(); } catch (err) { ui.toast(err.message, 'error'); }
      }
    });
    if (isAdmin) {
      $('rExam').addEventListener('change', () => { page = 1; loadResults(); });
      $('mLoad').addEventListener('click', async () => {
        if (!$('mExam').value) return ui.toast('Select an examination first', 'error');
        try {
          await ui.busy($('mLoad'), async () => {
            const r = await api.get('/marks/sheet?exam_id=' + $('mExam').value);
            if (!r.data.length) { $('sheet').innerHTML = '<div class="empty">No active students in this course\'s department.</div>'; return; }
            const ex = r.exam;
            $('sheet').innerHTML = `<p class="muted" style="margin-bottom:10px">${esc(ex.name)} · ${esc(ex.course_code)} · maximum <b>${ex.max_marks}</b>, pass <b>${ex.pass_marks}</b>. Leave blank to skip a student.</p>
              <div class="table-wrap" style="box-shadow:none"><table><thead><tr><th>Student</th><th style="width:170px">Marks</th></tr></thead><tbody>${r.data.map((s) =>
                `<tr data-sid="${s.student_id}"><td><b>${esc(s.name)}</b> <small class="muted">${esc(s.student_code)}</small></td><td><input class="input" type="number" min="0" max="${ex.max_marks}" step="0.5" value="${s.marks_obtained ?? ''}" aria-label="Marks for ${esc(s.name)}"></td></tr>`).join('')}</tbody></table></div>
              <div style="text-align:right;margin-top:14px"><button class="btn" id="saveMarks">Save marks</button></div>`;
            $('saveMarks').addEventListener('click', async () => {
              const entries = [...$('sheet').querySelectorAll('tr[data-sid]')].filter((tr) => tr.querySelector('input').value !== '')
                .map((tr) => ({ student_id: Number(tr.dataset.sid), marks_obtained: Number(tr.querySelector('input').value) }));
              if (!entries.length) return ui.toast('Enter at least one mark', 'error');
              try { await ui.busy($('saveMarks'), async () => { ui.toast((await api.post('/marks/bulk', { exam_id: Number($('mExam').value), entries })).message, 'success'); }); loadResults(); }
              catch (err) { ui.toast(err.message, 'error'); }
            });
          });
        } catch (err) { ui.toast(err.message, 'error'); }
      });
    }
    await loadResults();
  },
});
