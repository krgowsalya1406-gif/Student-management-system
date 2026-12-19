App.start({
  title: 'Students', roles: ['admin'],
  render: (main) => Crud.mount(main, {
    title: 'Students', subtitle: 'Register, search and manage student records', noun: 'student', icon: '👨‍🎓',
    endpoint: '/students', paged: true, limit: 10, addLabel: 'Register Student', searchPlaceholder: 'Search by name, ID, email or phone…',
    filters: [
      { name: 'department_id', label: 'All departments', lookup: '/departments', text: (d) => d.name },
      { name: 'year', label: 'All years', options: [1, 2, 3, 4].map((y) => ({ value: y, label: `Year ${y}` })) },
      { name: 'gender', label: 'All genders', options: ['Male', 'Female', 'Other'].map((g) => ({ value: g, label: g })) },
      { name: 'status', label: 'All statuses', options: ['Active', 'Inactive', 'Graduated'].map((g) => ({ value: g, label: g })) },
    ],
    columns: [
      { label: 'Student', render: (r) => `<div class="name-cell"><span class="avatar">${ui.esc(ui.initials(r.name))}</span><div><b>${ui.esc(r.name)}</b><br><small class="muted">${ui.esc(r.student_code)}</small></div></div>` },
      { label: 'Email', render: (r) => ui.esc(r.email) },
      { label: 'Department', render: (r) => ui.esc(r.department_name || '—') },
      { label: 'Year', render: (r) => r.year || '—' },
      { label: 'Status', render: (r) => `<span class="badge ${{ Active: 'b-green', Inactive: 'b-gray', Graduated: 'b-blue' }[r.status]}">${ui.esc(r.status)}</span>` },
    ],
    fields: [
      { name: 'name', label: 'Full name', required: true, maxlength: 120 },
      { name: 'student_code', label: 'Student ID', placeholder: 'Auto-generated if empty', maxlength: 20 },
      { name: 'email', label: 'Email', type: 'email', required: true },
      { name: 'phone', label: 'Phone number', type: 'tel' },
      { name: 'dob', label: 'Date of birth', type: 'date', noFuture: true },
      { name: 'gender', label: 'Gender', type: 'select', placeholder: 'Select…', options: ['Male', 'Female', 'Other'].map((g) => ({ value: g, label: g })) },
      { name: 'department_id', label: 'Department', type: 'select', placeholder: 'Not assigned', lookup: '/departments', text: (d) => d.name },
      { name: 'year', label: 'Year', type: 'select', placeholder: 'Not set', options: [1, 2, 3, 4, 5, 6].map((y) => ({ value: y, label: `Year ${y}` })) },
      { name: 'status', label: 'Status', type: 'select', noBlank: true, options: ['Active', 'Inactive', 'Graduated'].map((g) => ({ value: g, label: g })) },
      { name: 'parent_name', label: 'Parent / Guardian name' },
      { name: 'parent_phone', label: 'Parent / Guardian phone', type: 'tel' },
      { name: 'address', label: 'Address', type: 'textarea', full: true },
    ],
    defaults: { status: 'Active' },
    deleteMessage: (r) => `Delete <b>${ui.esc(r.name)}</b>? Their attendance, marks and login will also be removed. This cannot be undone.`,
    view: {
      title: (r) => r.name, size: '',
      render: (r) => `<div class="profile-head"><span class="avatar">${ui.esc(ui.initials(r.name))}</span><div><h2 style="margin:0">${ui.esc(r.name)}</h2><span class="muted">${ui.esc(r.student_code)} · ${ui.esc(r.department_name || 'No department')}</span></div></div>
        <div class="kv">
          <div><span>Student ID</span><strong>${ui.esc(r.student_code)}</strong></div><div><span>Full name</span><strong>${ui.esc(r.name)}</strong></div>
          <div><span>Date of birth</span><strong>${ui.fmtDate(r.dob)}</strong></div><div><span>Gender</span><strong>${ui.esc(r.gender || '—')}</strong></div>
          <div><span>Email</span><strong>${ui.esc(r.email)}</strong></div><div><span>Phone</span><strong>${ui.esc(r.phone || '—')}</strong></div>
          <div><span>Department</span><strong>${ui.esc(r.department_name || '—')}</strong></div><div><span>Year / Status</span><strong>${r.year ? 'Year ' + r.year : '—'} · ${ui.esc(r.status)}</strong></div>
          <div class="full"><span>Address</span><strong>${ui.esc(r.address || '—')}</strong></div>
          <div><span>Parent / Guardian</span><strong>${ui.esc(r.parent_name || '—')}</strong></div><div><span>Guardian phone</span><strong>${ui.esc(r.parent_phone || '—')}</strong></div>
          <div><span>Registered</span><strong>${ui.fmtDate(r.created_at)}</strong></div></div>`,
    },
  }),
});
