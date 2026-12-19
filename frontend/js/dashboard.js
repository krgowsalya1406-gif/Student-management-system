const { esc, fmtDate, fmtDateTime, pctClass } = ui;
const stat = (icon, cls, num, label, sub, href) =>
  `<${href ? `a href="${href}"` : 'div'} class="stat"><span class="ico ${cls}">${icon}</span><div><div class="num">${num}</div><div class="lbl">${label}</div>${sub ? `<div class="sub">${sub}</div>` : ''}</div></${href ? 'a' : 'div'}>`;
const pct = (v) => (v == null ? '—' : v + '%');

function adminView(d) {
  const maxTrend = 100;
  const act = { attendance: ['📅', 'i-green'], exam: ['📝', 'i-amber'], marks: ['📊', 'i-blue'], student: ['👨‍🎓', 'i-indigo'] };
  return `
  <div class="page-head"><div><h1>Admin Dashboard</h1><p>Live overview calculated from the database</p></div></div>
  <div class="stats">
    ${stat('👨‍🎓', 'i-indigo', d.counts.students, 'Total Students', `${d.counts.active_students} active`, 'student.html')}
    ${stat('🏛️', 'i-amber', d.counts.departments, 'Departments', `${d.counts.teachers} teachers`, 'department.html')}
    ${stat('📘', 'i-blue', d.counts.courses, 'Total Courses', '', 'courses.html')}
    ${stat('📅', 'i-green', pct(d.attendance.overall.percentage), 'Overall Attendance', `${d.attendance.overall.total} records`, 'attendance.html')}
    ${stat('📝', 'i-red', d.exams.total, 'Examinations', `${d.exams.upcoming} upcoming · ${d.exams.completed} completed`, 'exams.html')}
    ${stat('🏆', 'i-green', pct(d.exams.pass_percentage), 'Pass Rate', d.exams.results ? `avg score ${pct(d.exams.average_percentage)}` : 'no results yet', 'marks.html')}
  </div>
  <div class="grid-3-1">
    <div class="card"><h2>Attendance – last 7 days</h2>
      <div class="bar-chart">${d.attendance.trend.map((t) => `<div class="bar-col"><span class="v">${t.percentage == null ? '' : t.percentage + '%'}</span><div class="track"><div class="bar ${t.percentage == null ? 'none' : ''}" style="height:${t.percentage == null ? 2 : t.percentage / maxTrend * 100}%"></div></div><span class="d">${esc(t.label)}</span></div>`).join('')}</div>
      <p class="muted" style="margin-top:10px;font-size:13px">Today: <b>${d.attendance.today.present}</b> present · <b>${d.attendance.today.late}</b> late · <b>${d.attendance.today.absent}</b> absent</p></div>
    <div class="card"><h2>Students by department</h2>${d.departments.length ? d.departments.map((x) => {
      const m = Math.max(...d.departments.map((y) => y.students), 1);
      return `<div style="margin-bottom:12px"><div class="row-between" style="font-size:13.5px"><span>${esc(x.name)}</span><b>${x.students}</b></div><div class="progress"><span style="width:${x.students / m * 100}%"></span></div></div>`;
    }).join('') : '<div class="empty">No students yet</div>'}</div>
  </div>
  <div class="grid-3-1">
    <div class="card"><h2>Recently registered students <a href="student.html" style="font-size:13px">View all →</a></h2>
      ${d.recent_students.length ? `<div class="table-wrap" style="box-shadow:none"><table><thead><tr><th>Student</th><th>Department</th><th>Registered</th></tr></thead><tbody>${d.recent_students.map((s) =>
        `<tr><td><div class="name-cell"><span class="avatar">${esc(ui.initials(s.name))}</span><div><b>${esc(s.name)}</b><br><small class="muted">${esc(s.student_code)}</small></div></div></td><td>${esc(s.department_name || '—')}</td><td>${fmtDate(s.created_at)}</td></tr>`).join('')}</tbody></table></div>` : '<div class="empty"><span class="big">👨‍🎓</span>No students registered yet</div>'}</div>
    <div class="card"><h2>Recent academic activity</h2>${d.activity.length ? `<ul class="list">${d.activity.map((a) =>
      `<li><span class="dot ${act[a.type][1]}">${act[a.type][0]}</span><div>${esc(a.text)}<br><small>${fmtDateTime(a.at)}</small></div></li>`).join('')}</ul>` : '<div class="empty">No activity yet</div>'}</div>
  </div>`;
}

function studentView(d) {
  const s = d.student;
  return `
  <div class="page-head"><div><h1>Welcome, ${esc(s.name)}</h1><p>${esc(s.student_code)} · ${esc(s.department_name || 'No department assigned yet')}${s.year ? ' · Year ' + s.year : ''}</p></div></div>
  <div class="stats">
    ${stat('📅', 'i-green', pct(d.attendance.percentage), 'My Attendance', `${d.attendance.total} classes · ${d.attendance.absent} absent`, 'attendance.html')}
    ${stat('📊', 'i-indigo', pct(d.average_percentage), 'Average Score', `${d.marks.length ? 'from your results' : 'no results yet'}`, 'marks.html')}
    ${stat('📘', 'i-blue', d.courses.length, 'My Courses', esc(s.department_name || ''), 'courses.html')}
    ${stat('📝', 'i-amber', d.upcoming_exams.length, 'Upcoming Exams', '', 'exams.html')}
  </div>
  <div class="grid-2">
    <div class="card"><h2>Attendance by course</h2>${d.courses.length ? d.courses.map((c) => `<div style="margin-bottom:14px"><div class="row-between" style="font-size:14px"><span><b>${esc(c.code)}</b> ${esc(c.name)}</span><b>${pct(c.percentage)}</b></div><div class="progress ${pctClass(c.percentage)}"><span style="width:${c.percentage || 0}%"></span></div></div>`).join('') : '<div class="empty">No courses for your department yet</div>'}</div>
    <div class="card"><h2>Recent results</h2>${d.marks.length ? `<ul class="list">${d.marks.map((m) => `<li><span class="dot ${m.passed ? 'i-green' : 'i-red'}">${m.passed ? '✔' : '✖'}</span><div><b>${esc(m.exam_name)}</b> <small>(${esc(m.course_code)})</small><br>${m.marks_obtained} / ${m.max_marks} · <span class="badge ${m.passed ? 'b-green' : 'b-red'}">${m.passed ? 'Pass' : 'Fail'}</span></div></li>`).join('')}</ul>` : '<div class="empty"><span class="big">📊</span>No results published yet</div>'}</div>
  </div>
  <div class="card"><h2>Upcoming examinations</h2>${d.upcoming_exams.length ? `<ul class="list">${d.upcoming_exams.map((e) => `<li><span class="dot i-amber">📝</span><div><b>${esc(e.name)}</b> – ${esc(e.course_code)} ${esc(e.course_name)}<br><small>${fmtDate(e.exam_date)} · ${e.max_marks} marks</small></div></li>`).join('')}</ul>` : '<div class="empty">No upcoming examinations</div>'}</div>`;
}

App.start({
  title: 'Dashboard',
  render: async (main, ctx) => {
    if (ctx.user.role === 'admin') main.innerHTML = adminView(await api.get('/dashboard/admin'));
    else {
      try { main.innerHTML = studentView(await api.get('/dashboard/student')); }
      catch (e) { main.innerHTML = `<div class="card empty"><span class="big">ℹ️</span>${esc(e.message)}</div>`; }
    }
  },
});
