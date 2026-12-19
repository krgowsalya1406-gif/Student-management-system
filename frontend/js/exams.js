App.start({
  title: 'Examinations', roles: ['admin', 'student'],
  render: (main, ctx) => Crud.mount(main, {
    title: 'Examinations', subtitle: 'Schedule and manage examinations', noun: 'examination', icon: '📝',
    endpoint: '/exams', searchPlaceholder: 'Search exam or course…', addLabel: 'Schedule Examination', canWrite: ctx.user.role === 'admin',
    filters: [
      { name: 'course_id', label: 'All courses', lookup: '/courses', text: (c) => `${c.code} – ${c.name}` },
      { name: 'when', label: 'All dates', options: [{ value: 'upcoming', label: 'Upcoming' }, { value: 'past', label: 'Completed' }] },
    ],
    columns: [
      { label: 'Examination', render: (r) => `<b>${ui.esc(r.name)}</b>` },
      { label: 'Course', render: (r) => `<span class="badge b-indigo">${ui.esc(r.course_code)}</span> ${ui.esc(r.course_name)}` },
      { label: 'Date', render: (r) => ui.fmtDate(r.exam_date) },
      { label: 'Max / Pass', render: (r) => `${r.max_marks} / ${r.pass_marks}` },
      { label: 'Marks entered', render: (r) => r.marks_count },
    ],
    fields: [
      { name: 'name', label: 'Examination name', required: true, full: true, placeholder: 'e.g. Internal Test 1' },
      { name: 'course_id', label: 'Course', type: 'select', required: true, lookup: '/courses', text: (c) => `${c.code} – ${c.name}`, full: true },
      { name: 'exam_date', label: 'Date', type: 'date', required: true },
      { name: 'max_marks', label: 'Maximum marks', type: 'number', required: true, min: 1, step: '0.5' },
      { name: 'pass_marks', label: 'Pass marks', type: 'number', required: true, min: 0, step: '0.5' },
    ],
    defaults: { max_marks: 100, pass_marks: 40 },
    toForm: (r) => ({ ...r, exam_date: String(r.exam_date).slice(0, 10) }),
    deleteMessage: (r) => `Delete <b>${ui.esc(r.name)}</b>? All marks entered for it will be deleted too.`,
  }),
});
