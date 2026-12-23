(function () {
  const root = document.documentElement;
  const save = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
  const mobile = () => matchMedia('(max-width: 991px)').matches;

  document.querySelectorAll('[data-toggle-sidebar]').forEach(el => el.addEventListener('click', () => {
    if (mobile()) document.body.classList.toggle('nav-open');
    else { root.classList.toggle('mini'); save('sidebar', root.classList.contains('mini') ? 'mini' : 'full'); }
  }));

  function drawCharts() {
    const style = getComputedStyle(document.body);
    Chart.defaults.color = style.getPropertyValue('--bs-body-color');
    Chart.defaults.borderColor = style.getPropertyValue('--bs-border-color');
    const colours = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#06b6d4', '#8b5cf6'];
    document.querySelectorAll('canvas[data-chart]').forEach(canvas => {
      const cfg = JSON.parse(canvas.dataset.chart), round = cfg.type === 'doughnut';
      Chart.getChart(canvas)?.destroy();
      new Chart(canvas, {
        type: cfg.type,
        data: { labels: cfg.labels, datasets: cfg.datasets.map(d => ({
          label: d.label, data: d.data, borderRadius: 6, tension: .3, spanGaps: true, maxBarThickness: 46,
          backgroundColor: round ? colours : '#6366f1', borderColor: round ? style.getPropertyValue('--bs-body-bg') : '#6366f1' })) },
        options: { responsive: true, maintainAspectRatio: false,
          plugins: { legend: { display: round, position: 'bottom' } },
          scales: round ? {} : { y: { beginAtZero: true, suggestedMax: cfg.suffix === '%' ? 100 : undefined } } }
      });
      canvas.parentElement.querySelector('.spinner-border')?.remove();
    });
  }
  drawCharts();

  document.getElementById('theme')?.addEventListener('click', () => {
    const next = root.getAttribute('data-bs-theme') === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-bs-theme', next);
    save('theme', next);
    drawCharts();
  });

  document.querySelectorAll('.toast').forEach(t => new bootstrap.Toast(t).show());

  // confirmation dialog for destructive or bulk actions
  const modalEl = document.getElementById('confirm');
  let pending = null;
  document.addEventListener('submit', e => {
    const form = e.target;
    if (form.dataset.confirm && !form.dataset.ok) {
      e.preventDefault();
      pending = form;
      document.getElementById('confirm-text').textContent = form.dataset.confirm;
      bootstrap.Modal.getOrCreateInstance(modalEl).show();
      return;
    }
    if (form.method === 'post') {  // loading state, and no double submission
      const b = form.querySelector('button:not([type=button])');
      if (b) { b.disabled = true; b.insertAdjacentHTML('afterbegin', '<span class="spinner-border spinner-border-sm me-1" aria-hidden="true"></span>'); }
    }
  });
  document.getElementById('confirm-ok')?.addEventListener('click', () => {
    if (pending) { pending.dataset.ok = '1'; bootstrap.Modal.getInstance(modalEl).hide(); pending.requestSubmit(); }
  });

  document.querySelectorAll('input.quick').forEach(input => input.addEventListener('input', () => {
    const q = input.value.toLowerCase();
    input.closest('.card').querySelectorAll('tbody tr').forEach(tr => {
      const text = tr.textContent + [...tr.querySelectorAll('input,select')].map(x => x.value).join(' ');
      tr.hidden = !text.toLowerCase().includes(q);
    });
  }));

  const search = document.getElementById('smart-search'), box = document.getElementById('suggest');
  let timer, seq = 0;
  search?.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const q = search.value.trim(), mine = ++seq;
      box.replaceChildren();
      if (q.length < 2) return;
      const res = await fetch(search.dataset.url + '?q=' + encodeURIComponent(q));
      if (!res.ok || mine !== seq) return;
      const rows = await res.json();
      for (const r of rows.length ? rows : [{ name: 'No matching students', meta: '' }]) {
        const a = document.createElement(r.url ? 'a' : 'span');
        a.className = 'list-group-item list-group-item-action';
        if (r.url) a.href = r.url;
        a.textContent = r.name;
        const small = document.createElement('small');
        small.textContent = r.meta;
        a.appendChild(small);
        box.appendChild(a);
      }
    }, 200);
  });
  document.addEventListener('click', e => { if (!e.target.closest('.search')) box?.replaceChildren(); });
})();
