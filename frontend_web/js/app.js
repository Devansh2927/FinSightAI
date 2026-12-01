/* App shell: login, sidebar, topbar, hash router, theme. */
(function () {
  'use strict';
  const FS = window.FS, $ = FS.$, esc = FS.esc;
  const app = document.getElementById('app');
  const NAV = [
    ['dashboard', 'Dashboard', 'dashboard', 'Live overview of fraud, value and alerts'],
    ['transactions', 'Transactions', 'list', 'Search and inspect every transaction'],
    ['check', 'Live Check', 'bolt', 'Score a transaction in real time'],
    ['alerts', 'Alerts', 'bell', 'Investigation board'],
    ['customers', 'Customers', 'users', 'Customer risk profiles'],
    ['model', 'Model', 'brain', 'Held-out model performance'],
  ];
  let cleanup = null, healthTimer = null, navSeq = 0;

  const theme = () => document.documentElement.getAttribute('data-theme');
  function toggleTheme() {
    const t = theme() === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', t); FS.store.set('fs-theme', t);
    const b = $('#theme-btn'); if (b) b.innerHTML = FS.icon(t === 'dark' ? 'sun' : 'moon');
    route(true);          // redraw charts with the new palette
  }

  /* ---------- login ---------- */
  function renderLogin() {
    if (cleanup) { cleanup(); cleanup = null; }
    clearInterval(healthTimer);
    const demo = ['localhost', '127.0.0.1'].includes(location.hostname) || new URLSearchParams(location.search).has('demo');
    app.innerHTML = `
      <div class="login">
        <section class="login-hero">
          <div class="brand" style="padding:0"><img src="/assets/logo.svg" alt="" style="width:48px;height:48px"><div><b style="font-size:22px">Fin<span>Sight</span> AI</b><small>Fraud &amp; Transaction Intelligence</small></div></div>
          <h2>Catch fraud <span>before the money moves.</span></h2>
          <p>Machine-learning risk scoring, explainable alerts and an investigation workflow — trained on millions of transactions and built to show analysts <em>why</em>, not just <em>what</em>.</p>
          <div class="feats">
            <div class="feat"><b>3.5M</b><span>transactions in training data</span></div>
            <div class="feat"><b>0.93</b><span>held-out PR-AUC (synthetic)</span></div>
            <div class="feat"><b>&lt;50 ms</b><span>per live risk score</span></div>
            <div class="feat"><b>4 layers</b><span>ML · anomaly · rules · reasons</span></div>
          </div>
        </section>
        <section class="login-form-wrap">
          <form class="login-card" id="lf" autocomplete="on">
            <div><h3>Welcome back</h3><div class="muted">Sign in to the analyst console</div></div>
            <div class="field"><label for="u">Username</label><input class="input" id="u" name="username" autocomplete="username" required></div>
            <div class="field"><label for="p">Password</label><input class="input" id="p" name="password" type="password" autocomplete="current-password" required></div>
            <div class="err" id="le" role="alert"></div>
            <button class="btn primary" style="justify-content:center;padding:12px" id="lb">Sign in ${FS.icon('arrowr')}</button>
            ${demo ? `<div><div class="hint" style="margin-bottom:8px">Demo accounts (development mode)</div><div class="demo">
              ${[['admin', 'admin123!'], ['analyst', 'analyst123!'], ['viewer', 'viewer123!']].map(([u, p]) => `<button type="button" class="chip" data-u="${u}" data-p="${p}">${u}</button>`).join('')}</div></div>` : ''}
            <div class="hint">Simulated data for demonstration — no real customer information.</div>
          </form>
        </section>
      </div>`;
    app.querySelectorAll('[data-u]').forEach((b) => b.onclick = () => { $('#u').value = b.dataset.u; $('#p').value = b.dataset.p; $('#lf').requestSubmit(); });
    $('#lf').onsubmit = async (e) => {
      e.preventDefault();
      const btn = $('#lb'), err = $('#le'); btn.disabled = true; btn.textContent = 'Signing in…'; err.textContent = '';
      try { await FS.login($('#u').value.trim(), $('#p').value); renderShell(); }
      catch (ex) { err.textContent = ex.message; $('#lf').classList.remove('shake'); void $('#lf').offsetWidth; $('#lf').classList.add('shake'); btn.disabled = false; btn.innerHTML = `Sign in ${FS.icon('arrowr')}`; }
    };
    $('#u').focus();
  }
  FS.pages.__renderLogin = renderLogin;

  /* ---------- shell ---------- */
  function renderShell() {
    const u = FS.state.user || '?';
    app.innerHTML = `
      <div class="shell">
        <aside class="side" id="side">
          <div class="brand"><img src="/assets/logo.svg" alt="FinSight AI"><div><b>Fin<span>Sight</span> AI</b><small>Fraud Intelligence</small></div></div>
          <nav class="nav" aria-label="Main">
            <div class="nav-label">Workspace</div>
            ${NAV.map(([id, label, ico]) => `<a href="#/${id}" data-nav="${id}">${FS.icon(ico)}<span>${label}</span>${id === 'alerts' ? '<span class="badge" id="nb-alerts" hidden></span>' : ''}</a>`).join('')}
          </nav>
          <div class="side-foot">
            <div class="status-card"><div class="row"><span class="dot warn" id="hdot"></span><span id="htxt">Checking system…</span></div></div>
          </div>
        </aside>
        <div class="main">
          <header class="top">
            <button class="icon-btn burger" id="burger" aria-label="Menu">${FS.icon('menu')}</button>
            <div><h1 id="ttl"></h1><div class="sub" id="sub"></div></div>
            <div class="search">${FS.icon('search')}<input id="gs" placeholder="Txn ID or customer (C123…)" aria-label="Search"><kbd>/</kbd></div>
            <button class="icon-btn" id="theme-btn" aria-label="Toggle theme">${FS.icon(theme() === 'dark' ? 'sun' : 'moon')}</button>
            <div style="position:relative"><div class="user" id="ubtn" tabindex="0"><span class="avatar">${esc(u[0])}</span><div><b>${esc(u)}</b><small>${esc(FS.state.role)}</small></div></div><div id="umenu"></div></div>
          </header>
          <main id="view"></main>
        </div>
      </div>`;
    $('#theme-btn').onclick = toggleTheme;
    $('#burger').onclick = () => $('#side').classList.toggle('open');
    $('#side').addEventListener('click', (e) => { if (e.target.closest('a')) $('#side').classList.remove('open'); });
    $('#ubtn').onclick = (e) => {
      e.stopPropagation(); const m = $('#umenu');
      if (m.innerHTML) { m.innerHTML = ''; return; }
      m.innerHTML = `<div class="menu"><div style="padding:8px 12px"><b>${esc(u)}</b><div class="muted" style="text-transform:capitalize;font-size:12px">${esc(FS.state.role)} access</div></div><hr><button id="mt">${FS.icon(theme() === 'dark' ? 'sun' : 'moon')} Switch theme</button><button id="mo">${FS.icon('logout')} Sign out</button></div>`;
      $('#mt').onclick = toggleTheme; $('#mo').onclick = () => FS.logout();
    };
    document.addEventListener('click', () => { const m = $('#umenu'); if (m) m.innerHTML = ''; });
    const gs = $('#gs');
    gs.onkeydown = (e) => {
      if (e.key !== 'Enter') return;
      const q = gs.value.trim(); if (!q) return;
      if (/^\d+$/.test(q)) FS.openTransaction(q); else location.hash = `#/customers/${encodeURIComponent(q)}`;
      gs.value = ''; gs.blur();
    };
    pollHealth(); healthTimer = setInterval(pollHealth, 30000);
    route();
  }

  async function pollHealth() {
    const dot = $('#hdot'), txt = $('#htxt'); if (!dot) return;
    try {
      const h = await FS.api('GET', '/health');
      const ok = h.status === 'healthy';
      dot.className = 'dot' + (ok ? '' : ' warn'); txt.textContent = ok ? 'All systems operational' : (h.model_loaded ? 'Degraded' : 'Model not loaded');
    } catch (e) { dot.className = 'dot off'; txt.textContent = 'API unreachable'; }
    try {
      const s = await FS.get('/fraud-alerts/summary');
      const open = (s.by_status_and_band || []).filter((r) => r.status === 'OPEN').reduce((a, r) => a + r.n, 0);
      const nb = $('#nb-alerts'); if (nb) { nb.textContent = FS.compact(open); nb.hidden = !open; }
    } catch (e) { /* non-critical */ }
  }

  /* ---------- router ---------- */
  function route() {
    if (!FS.state.token) return;
    const [, id = 'dashboard', arg] = (location.hash || '#/dashboard').split('/');
    const page = FS.pages[id] || FS.pages.dashboard, pid = FS.pages[id] ? id : 'dashboard';
    FS.drawer.close(true);
    if (cleanup) { try { cleanup(); } catch (e) { /* ignore */ } cleanup = null; }
    const meta = NAV.find((n) => n[0] === pid);
    $('#ttl').textContent = meta[1]; $('#sub').textContent = meta[3]; document.title = `${meta[1]} · FinSight AI`;
    FS.$$('[data-nav]').forEach((a) => a.classList.toggle('active', a.dataset.nav === pid));
    const view = $('#view'); view.innerHTML = '<div class="page" id="page"></div>';
    const my = ++navSeq, host = $('#page');
    let r;
    try { r = page.render(host, arg ? decodeURIComponent(arg) : null); }
    catch (e) { host.innerHTML = FS.empty(e.message || 'Something went wrong', 'alert'); return; }
    // A slow page may finish after the user has already moved on: ignore its result and errors then.
    if (r && r.then) r.then((c) => { if (my === navSeq) cleanup = c || null; else if (typeof c === 'function') c(); })
      .catch((e) => { if (my === navSeq) host.innerHTML = FS.empty(e.message || 'Something went wrong', 'alert'); });
    else cleanup = r || null;
    window.scrollTo(0, 0);
  }
  window.addEventListener('hashchange', () => route());
  document.addEventListener('keydown', (e) => {
    if (e.key === '/' && !['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) { const g = $('#gs'); if (g) { e.preventDefault(); g.focus(); } }
  });

  /* ---------- boot ---------- */
  function start() {
    if (FS.restore()) renderShell(); else renderLogin();
    const b = document.getElementById('boot'); setTimeout(() => { b.classList.add('done'); setTimeout(() => b.remove(), 450); }, 350);
  }
  start();
})();
