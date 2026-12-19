App.start({
  title: 'Teachers', roles: ['admin'],
  render: (main) => Crud.mount(main, {
    title: 'Teachers', subtitle: 'Faculty members and their departments', noun: 'teacher', icon: '🧑‍🏫',
    endpoint: '/teachers', searchPlaceholder: 'Search teacher name or email…',
    filters: [{ name: 'department_id', label: 'All departments', lookup: '/departments', text: (d) => d.name }],
    columns: [
      { label: 'Teacher', render: (r) => `<div class="name-cell"><span class="avatar">${ui.esc(ui.initials(r.name))}</span><b>${ui.esc(r.name)}</b></div>` },
      { label: 'Designation', render: (r) => ui.esc(r.designation || '—') },
      { label: 'Department', render: (r) => ui.esc(r.department_name || '—') },
      { label: 'Email', render: (r) => ui.esc(r.email) },
      { label: 'Phone', render: (r) => ui.esc(r.phone || '—') },
    ],
    fields: [
      { name: 'name', label: 'Full name', required: true },
      { name: 'email', label: 'Email', type: 'email', required: true },
      { name: 'phone', label: 'Phone', type: 'tel' },
      { name: 'designation', label: 'Designation', placeholder: 'e.g. Professor' },
      { name: 'department_id', label: 'Department', type: 'select', placeholder: 'Not assigned', lookup: '/departments', text: (d) => d.name, full: true },
    ],
  }),
});
