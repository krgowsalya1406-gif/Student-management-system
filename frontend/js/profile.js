const { esc } = ui;
App.start({
  title: 'Profile Settings',
  render: async (main, ctx) => {
    const me = await api.get('/auth/me');
    const u = me.user, s = me.student;
    main.innerHTML = `
      <div class="page-head"><div><h1>Profile Settings</h1><p>Update your details and password</p></div></div>
      <div class="grid-2">
        <div class="card"><h2>Personal details</h2>
          <form id="pf" novalidate><div class="form-alert" role="alert"></div>
            <div class="field"><label>Email</label><input class="input" value="${esc(u.email)}" disabled></div>
            <div class="field"><label for="name">Full name <span class="req">*</span></label><input class="input" id="name" name="name" required value="${esc(u.name)}"></div>
            <div class="field"><label for="phone">Phone</label><input class="input" id="phone" name="phone" type="tel" value="${esc(u.phone || '')}"></div>
            ${s ? `<div class="field"><label for="address">Address</label><textarea class="input" id="address" name="address">${esc(s.address || '')}</textarea></div>
              <div class="field"><label for="parent_name">Parent / Guardian name</label><input class="input" id="parent_name" name="parent_name" value="${esc(s.parent_name || '')}"></div>
              <div class="field"><label for="parent_phone">Parent / Guardian phone</label><input class="input" id="parent_phone" name="parent_phone" type="tel" value="${esc(s.parent_phone || '')}"></div>` : ''}
            <button class="btn" type="submit">Save changes</button></form></div>
        <div class="card"><h2>Change password</h2>
          <form id="pw" novalidate><div class="form-alert" role="alert"></div>
            <div class="field"><label for="current_password">Current password</label><input class="input" id="current_password" name="current_password" type="password" autocomplete="current-password" required></div>
            <div class="field"><label for="new_password">New password</label><input class="input" id="new_password" name="new_password" type="password" autocomplete="new-password" required><small class="muted">At least 8 characters with a letter and a number.</small></div>
            <button class="btn" type="submit">Update password</button></form>
          ${s ? `<hr style="margin:22px 0;border:0;border-top:1px solid var(--border)"><h2>Academic information</h2><div class="kv"><div><span>Student ID</span><strong>${esc(s.student_code)}</strong></div><div><span>Department</span><strong>${esc(s.department_name || 'Not assigned')}</strong></div><div><span>Year</span><strong>${s.year || '—'}</strong></div><div><span>Status</span><strong>${esc(s.status)}</strong></div></div>` : ''}</div>
      </div>`;
    const submit = (id, fn) => main.querySelector('#' + id).addEventListener('submit', async (e) => {
      e.preventDefault();
      const form = e.target; ui.clearErrors(form);
      try { await ui.busy(form.querySelector('button[type=submit]'), () => fn(form)); } catch (err) { ui.showErrors(form, err); }
    });
    submit('pf', async (f) => { ui.toast((await api.put('/auth/me', ui.formData(f))).message, 'success'); document.querySelector('.user-chip b').textContent = f.name.value; });
    submit('pw', async (f) => { ui.toast((await api.put('/auth/password', ui.formData(f))).message, 'success'); f.reset(); });
  },
});
