/* Login, registration and password-reset pages. */
(function () {
  const $ = (id) => document.getElementById(id);

  document.querySelectorAll('[data-toggle]').forEach((b) => b.addEventListener('click', () => {
    const i = $(b.dataset.toggle);
    i.type = i.type === 'password' ? 'text' : 'password';
    b.textContent = i.type === 'password' ? 'Show' : 'Hide';
  }));

  function handle(formId, fn) {
    const form = $(formId);
    if (!form) return;
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      ui.clearErrors(form);
      try { await ui.busy(form.querySelector('button[type=submit]'), () => fn(form, ui.formData(form))); }
      catch (err) { ui.showErrors(form, err); }
    });
  }
  const localError = (form, field, message) => { const err = Object.assign(new Error(message), { details: field ? { [field]: message } : null }); ui.showErrors(form, err); return err; };

  // Already signed in? go straight to the dashboard (login / signup pages only)
  if ($('loginForm') || $('signupForm')) api.get('/auth/me').then(() => location.replace('dashboard.html')).catch(() => {});

  handle('loginForm', async (form, d) => {
    await api.post('/auth/login', { email: d.email, password: d.password });
    location.href = 'dashboard.html';
  });

  handle('signupForm', async (form, d) => {
    if (d.password !== d.confirmPassword) throw localError(form, 'confirmPassword', 'Passwords do not match');
    await api.post('/auth/register', { name: d.name, email: d.email, phone: d.phone, password: d.password });
    location.href = 'dashboard.html';
  });

  handle('forgotForm', async (form, d) => {
    const r = await api.post('/auth/forgot-password', { email: d.email });
    const box = $('devLink');
    box.classList.add('show');
    box.textContent = r.message;
    if (r.dev_reset_link) { // only returned by the server outside production (no mail server bundled)
      box.appendChild(document.createElement('br'));
      const a = document.createElement('a'); a.href = r.dev_reset_link; a.textContent = 'Open reset link (development mode)';
      box.appendChild(a);
    }
  });

  handle('resetForm', async (form, d) => {
    const token = new URLSearchParams(location.search).get('token');
    if (!token) throw localError(form, null, 'This reset link is missing its token. Request a new one.');
    if (d.password !== d.confirmPassword) throw localError(form, 'confirmPassword', 'Passwords do not match');
    const r = await api.post('/auth/reset-password', { token, password: d.password });
    ui.toast(r.message, 'success');
    setTimeout(() => { location.href = 'index.html'; }, 1200);
  });
})();
