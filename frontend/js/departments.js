App.start({
  title: 'Departments', roles: ['admin'],
  render: (main) => Crud.mount(main, {
    title: 'Departments', subtitle: 'Academic departments and their heads', noun: 'department', icon: '🏛️',
    endpoint: '/departments', searchPlaceholder: 'Search departments…',
    columns: [
      { label: 'Code', render: (r) => `<span class="badge b-indigo">${ui.esc(r.code)}</span>` },
      { label: 'Department', render: (r) => `<b>${ui.esc(r.name)}</b><br><small class="muted">${ui.esc(r.description || '')}</small>` },
      { label: 'Head', render: (r) => ui.esc(r.head || '—') },
      { label: 'Students', render: (r) => r.student_count },
      { label: 'Courses', render: (r) => r.course_count },
      { label: 'Teachers', render: (r) => r.teacher_count },
    ],
    fields: [
      { name: 'code', label: 'Code', required: true, maxlength: 10, placeholder: 'e.g. CSE' },
      { name: 'name', label: 'Department name', required: true, maxlength: 120 },
      { name: 'head', label: 'Head of department', full: true },
      { name: 'description', label: 'Description', type: 'textarea', full: true },
    ],
    deleteMessage: (r) => `Delete department <b>${ui.esc(r.name)}</b>? Students and teachers will be unassigned. Departments that still have courses cannot be deleted.`,
  }),
});
