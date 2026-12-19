/* App shell: checks the session, renders sidebar + top bar, then runs the page's render function. */
(function () {
  const { esc, initials } = window.ui;
  const NAV = [
    { href: 'dashboard.html', icon: '🏠', label: 'Dashboard', roles: ['admin', 'student'] },
    { href: 'student.html', icon: '👨‍🎓', label: 'Students', roles: ['admin'] },
    { href: 'teacher.html', icon: '🧑‍🏫', label: 'Teachers', roles: ['admin'] },
    { href: 'department.html', icon: '🏛️', label: 'Departments', roles: ['admin'] },
    { href: 'courses.html', icon: '📘', label: 'Courses', roles: ['admin', 'student'] },
    { href: 'attendance.html', icon: '📅', label: 'Attendance', roles: ['admin', 'student'] },
    { href: 'exams.html', icon: '📝', label: 'Examinations', roles: ['admin', 'student'] },
    { href: 'marks.html', icon: '📊', label: 'Marks & Results', roles: ['admin', 'student'] },
    { href: 'profile.html', icon: '⚙️', label: 'Profile Settings', roles: ['admin', 'student'] },
  ];

  /**
   * App.start({ title, roles, render(main, ctx) })
   * ctx = { user, student, reload() }
   */
  async function start({ title, roles = ['admin', 'student'], render }) {
    const page = location.pathname.split('/').pop() || 'index.html';
    let me;
    try { me = await api.get('/auth/me'); } catch { return; /* api.js redirects on 401 */ }
    const user = me.user;
    if (!roles.includes(user.role)) { location.replace('dashboard.html'); return; }

    document.title = `${title} · CampusNexus`;
    document.body.innerHTML = `
      <aside class="sidebar" id="sidebar">
        <div class="brand"><span class="logo-sm">🎓</span> CampusNexus</div>
        <nav class="nav" aria-label="Main">${NAV.filter((n) => n.roles.includes(user.role)).map((n) =>
          `<a href="${n.href}" class="${n.href === page ? 'active' : ''}"><span class="icon">${n.icon}</span>${n.label}</a>`).join('')}</nav>
        <div class="nav-foot"><button id="logout"><span class="icon">↩️</span> Logout</button></div>
      </aside>
      <div class="scrim" id="scrim"></div>
      <div class="main">
        <header class="topbar">
          <button class="burger" id="burger" aria-label="Open menu">☰</button>
          <div class="title">${esc(title)}</div>
          <a class="user-chip" href="profile.html"><span class="avatar">${esc(initials(user.name))}</span>
            <div><b>${esc(user.name)}</b><small>${user.role === 'admin' ? 'Administrator' : 'Student'}</small></div></a>
        </header>
        <main class="content" id="main"><div class="page-loading"><span class="spinner dark"></span></div></main>
      </div>`;
    const toggle = (open) => document.body.classList.toggle('nav-open', open);
    document.getElementById('burger').addEventListener('click', () => toggle(true));
    document.getElementById('scrim').addEventListener('click', () => toggle(false));
    document.getElementById('logout').addEventListener('click', async () => {
      if (!(await ui.confirmDialog('Do you want to sign out?', { title: 'Logout', confirmText: 'Logout', danger: false }))) return;
      try { await api.post('/auth/logout'); } catch { /* ignore */ }
      location.href = 'index.html';
    });

    const main = document.getElementById('main');
    const ctx = { user, student: me.student, reload: () => render(main, ctx) };
    try { await render(main, ctx); } catch (err) {
      main.innerHTML = `<div class="card empty"><span class="big">⚠️</span>${esc(err.message)}<br><br><button class="btn" id="retry">Try again</button></div>`;
      document.getElementById('retry')?.addEventListener('click', ctx.reload);
    }
  }
  window.App = { start };
})();
