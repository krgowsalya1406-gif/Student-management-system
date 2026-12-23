// Runs before first paint so the saved theme does not flash.
try {
  var t = localStorage.getItem('theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.documentElement.setAttribute('data-bs-theme', t);
  if (localStorage.getItem('sidebar') === 'mini') document.documentElement.classList.add('mini');
} catch (e) {}
