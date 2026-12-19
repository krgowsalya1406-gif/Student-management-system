/* Thin fetch wrapper around the REST API. Sessions use an httpOnly cookie set by the server. */
(function () {
  async function request(method, url, body) {
    let res;
    try {
      res = await fetch('/api' + url, {
        method,
        credentials: 'same-origin',
        headers: body ? { 'Content-Type': 'application/json' } : {},
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch {
      throw Object.assign(new Error('Cannot reach the server. Check your connection.'), { status: 0 });
    }
    let data = null;
    try { data = await res.json(); } catch { /* no body */ }
    if (!res.ok) {
      if (res.status === 401 && !location.pathname.match(/(index|signup|forgetpassword|resetpassword)\.html$|\/$/)) {
        location.href = 'index.html';
      }
      throw Object.assign(new Error((data && data.error) || 'Request failed'), { status: res.status, details: data && data.details });
    }
    return data;
  }
  window.api = {
    get: (u) => request('GET', u),
    post: (u, b) => request('POST', u, b || {}),
    put: (u, b) => request('PUT', u, b || {}),
    del: (u) => request('DELETE', u),
  };
})();
