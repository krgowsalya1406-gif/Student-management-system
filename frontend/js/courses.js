App.start({
  title: 'Courses', roles: ['admin', 'student'],
  render: (main, ctx) => Crud.mount(main, {
    title: 'Courses', subtitle: 'Subjects offered by each department', noun: 'course', icon: '📘',
    endpoint: '/courses', searchPlaceholder: 'Search by course code or name…', canWrite: ctx.user.role === 'admin',
    filters: [
      { name: 'department_id', label: 'All departments', lookup: '/departments', text: (d) => d.name },
      { name: 'semester', label: 'All semesters', options: [1, 2, 3, 4, 5, 6, 7, 8].map((s) => ({ value: s, label: `Semester ${s}` })) },
    ],
    columns: [
      { label: 'Code', render: (r) => `<span class="badge b-indigo">${ui.esc(r.code)}</span>` },
      { label: 'Course', render: (r) => `<b>${ui.esc(r.name)}</b>` },
      { label: 'Department', render: (r) => ui.esc(r.department_name) },
      { label: 'Teacher', render: (r) => ui.esc(r.teacher_name || '—') },
      { label: 'Credits', render: (r) => r.credits },
      { label: 'Sem', render: (r) => r.semester || '—' },
    ],
    fields: [
      { name: 'code', label: 'Course code', required: true, maxlength: 20, placeholder: 'e.g. CS101' },
      { name: 'name', label: 'Course name', required: true, maxlength: 140 },
      { name: 'department_id', label: 'Department', type: 'select', required: true, lookup: '/departments', text: (d) => d.name },
      { name: 'teacher_id', label: 'Teacher', type: 'select', placeholder: 'Not assigned', lookup: '/teachers', text: (t) => t.name },
      { name: 'credits', label: 'Credits', type: 'number', required: true, min: 1, max: 10 },
      { name: 'semester', label: 'Semester', type: 'number', min: 1, max: 12 },
    ],
    defaults: { credits: 3 },
    deleteMessage: (r) => `Delete course <b>${ui.esc(r.code)} – ${ui.esc(r.name)}</b>? Its attendance records and examinations (with marks) will be deleted too.`,
  }),
});
