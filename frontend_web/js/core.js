/* FinSight AI web app — core helpers (state, API, formatting, UI primitives). No dependencies. */
(function () {
  'use strict';
  const FS = (window.FS = { pages: {}, state: { token: null, user: null, role: null } });
  const params = new URLSearchParams(location.search);
  FS.base = (params.get('api') || '').replace(/\/$/, '');

  /* ---------- storage (wrapped: can throw in private windows) ---------- */
  FS.store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } },
    del(k) { try { localStorage.removeItem(k); } catch (e) { /* ignore */ } },
  };

  /* ---------- formatting ---------- */
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  FS.esc = esc;
  FS.int = (n) => (n == null || isNaN(n) ? '—' : Math.round(n).toLocaleString('en-US'));
  FS.compact = (n) => {
    if (n == null || isNaN(n)) return '—';
    const a = Math.abs(n);
    if (a >= 1e9) return (n / 1e9).toFixed(2).replace(/\.?0+$/, '') + 'B';
    if (a >= 1e6) return (n / 1e6).toFixed(2).replace(/\.?0+$/, '') + 'M';
    if (a >= 1e4) return (n / 1e3).toFixed(1).replace(/\.0$/, '') + 'K';
    return Math.round(n).toLocaleString('en-US');
  };
  FS.money = (n) => (n == null || isNaN(n) ? '—' : Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  FS.pct = (n, d = 1) => (n == null || isNaN(n) ? '—' : (n * 100).toFixed(d) + '%');
  FS.score = (n) => (n == null || isNaN(n) ? '—' : Number(n).toFixed(1));
  FS.when = (ts) => (ts ? String(ts).replace('T', ' ').slice(0, 16) : '—');
  FS.bandColor = (b) => ({ LOW: 'var(--low)', MEDIUM: 'var(--medium)', HIGH: 'var(--high)', CRITICAL: 'var(--critical)' }[b] || 'var(--muted)');
  FS.bandOf = (s) => (s >= 80 ? 'CRITICAL' : s >= 55 ? 'HIGH' : s >= 30 ? 'MEDIUM' : 'LOW');
  FS.pill = (band) => `<span class="pill ${esc(band || 'LOW')}">${esc(band || 'LOW')}</span>`;
  FS.riskBar = (score, band) => {
    const b = band || FS.bandOf(score);
    return `<span class="riskbar"><span class="bar"><i style="width:${Math.min(100, score || 0)}%;background:${FS.bandColor(b)}"></i></span><b class="num">${FS.score(score)}</b></span>`;
  };
  FS.typeTag = (t) => `<span class="tag">${esc((t || '').replace('_', ' '))}</span>`;
  FS.STATUS = {
    OPEN: 'Open', UNDER_INVESTIGATION: 'Under investigation', CLOSED_FRAUD: 'Confirmed fraud', CLOSED_FALSE_POSITIVE: 'False positive',
  };
  FS.FEATURE_LABELS = {
    amount_log: 'Transaction amount (log)', balance_drain_ratio: 'Share of balance moved', orig_balance_error: 'Sender balance mismatch',
    dest_balance_error: 'Receiver balance mismatch', orig_zero_after: 'Sender left with zero', dest_old_zero: 'Receiver was empty',
    is_dest_merchant: 'Merchant receiver', is_exact_drain: 'Moved exact whole balance', orig_old_zero: 'Sender balance was zero',
    amount_exceeds_balance: 'Amount above balance', dest_books_balance: 'Receiver balance rose by amount', dest_new_zero: 'Receiver recorded as zero',
    hour_of_day: 'Hour of day', is_night: 'Night-time', prior_txn_count: 'Account history length', txn_count_1h: 'Transactions this hour',
    txn_count_24h: 'Transactions in 24h', amount_sum_24h_log: 'Value moved in 24h (log)', hours_since_prev: 'Hours since previous',
    amount_zscore: 'Amount vs own history (z)', is_new_beneficiary: 'New beneficiary', is_new_device: 'Unregistered device',
    is_foreign_ip: 'Foreign IP', type_transfer: 'Type: transfer', type_cash_out: 'Type: cash-out', type_payment: 'Type: payment',
    type_cash_in: 'Type: cash-in', type_debit: 'Type: debit',
  };
  FS.label = (k) => FS.FEATURE_LABELS[k] || k.replace(/_/g, ' ');
  FS.reasonHtml = (codes) => (codes || []).map((c) => {
    const rule = c.startsWith('RULE:');
    const text = rule ? c.slice(5).replace(/_/g, ' ').toLowerCase() : c.replace(/^MODEL:/, '');
    return `<div class="reason"><span class="k ${rule ? 'rule' : 'model'}">${rule ? 'RULE' : 'MODEL'}</span><span>${esc(text)}</span></div>`;
  }).join('') || '<div class="muted">No specific reasons recorded.</div>';

  /* ---------- icons (inline, stroke-based) ---------- */
  const P = {
    dashboard: '<rect x="3" y="3" width="7" height="9" rx="2"/><rect x="14" y="3" width="7" height="5" rx="2"/><rect x="14" y="12" width="7" height="9" rx="2"/><rect x="3" y="16" width="7" height="5" rx="2"/>',
    list: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="3.500" cy="6" r="1"/><circle cx="3.500" cy="12" r="1"/><circle cx="3.500" cy="18" r="1"/>',
    bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7l1-8Z"/>',
    bell: '<path d="M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8"/><path d="M10.300 21a1.940 1.940 0 0 0 3.400 0"/>',
    users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.870M16 3.130a4 4 0 0 1 0 7.750"/>',
    brain: '<path d="M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.770 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z"/><path d="M12 5a3 3 0 1 1 5.997.125 4 4 0 0 1 2.526 5.770 4 4 0 0 1-.556 6.588A4 4 0 1 1 12 18Z"/><path d="M12 5v13"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.300-4.300"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.900 4.900l1.400 1.400M17.700 17.700l1.400 1.400M2 12h2M20 12h2M4.900 19.100l1.400-1.400M17.700 6.300l1.400-1.400"/>',
    moon: '<path d="M21 12.800A9 9 0 1 1 11.200 3a7 7 0 0 0 9.800 9.800Z"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
    refresh: '<path d="M21 12a9 9 0 0 0-15.500-6.200L3 8"/><path d="M3 3v5h5M3 12a9 9 0 0 0 15.500 6.200L21 16"/><path d="M16 16h5v5"/>',
    shield: '<path d="M12 2 4 5v6c0 5 3.400 9.200 8 11 4.600-1.800 8-6 8-11V5Z"/><path d="m9 12 2 2 4-4"/>',
    cash: '<rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="2.500"/><path d="M6 12h.01M18 12h.01"/>',
    arrows: '<path d="M7 7h13l-3-3M17 17H4l3 3"/>',
    alert: '<path d="M10.300 3.900 1.800 18a2 2 0 0 0 1.700 3h17a2 2 0 0 0 1.700-3L13.700 3.900a2 2 0 0 0-3.400 0Z"/><path d="M12 9v4M12 17h.01"/>',
    target: '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
    check: '<path d="M20 6 9 17l-5-5"/>', x: '<path d="M18 6 6 18M6 6l12 12"/>', play: '<path d="m6 3 14 9-14 9Z"/>',
    inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.500 5.100 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.500-6.900A2 2 0 0 0 16.700 4H7.300a2 2 0 0 0-1.800 1.100Z"/>',
    plus: '<path d="M12 5v14M5 12h14"/>', arrowr: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  };
  FS.icon = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n] || ''}</svg>`;
  FS.$ = (sel, root = document) => root.querySelector(sel);
  FS.$$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  FS.debounce = (fn, ms = 280) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
  FS.empty = (msg, icon = 'inbox') => `<div class="empty">${FS.icon(icon)}<div>${esc(msg)}</div></div>`;
  FS.skeleton = (h = 120) => `<div class="skeleton" style="height:${h}px"></div>`;

  /* ---------- toasts ---------- */
  FS.toast = (msg, kind = 'info', ms = 4200) => {
    const root = document.getElementById('toasts');
    const el = document.createElement('div');
    el.className = `toast ${kind === 'error' ? 'err' : kind === 'ok' ? 'ok' : ''}`;
    el.innerHTML = `<span style="color:${kind === 'error' ? 'var(--critical)' : kind === 'ok' ? 'var(--low)' : 'var(--brand-3)'};width:18px;flex:none">${FS.icon(kind === 'error' ? 'alert' : 'check')}</span><span>${esc(msg)}</span>`;
    root.appendChild(el);
    setTimeout(() => { el.style.transition = 'opacity .3s, transform .3s'; el.style.opacity = 0; el.style.transform = 'translateY(8px)'; setTimeout(() => el.remove(), 320); }, ms);
  };

  /* ---------- count-up ---------- */
  FS.countUp = (el, to, fmt = FS.int, ms = 900) => {
    if (!el) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { el.textContent = fmt(to); return; }
    const t0 = performance.now();
    const tick = (t) => {
      const k = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - k, 3);
      el.textContent = fmt(to * e);
      if (k < 1) requestAnimationFrame(tick); else el.textContent = fmt(to);
    };
    requestAnimationFrame(tick);
  };

  /* ---------- API ---------- */
  FS.ApiError = class extends Error { constructor(status, msg) { super(msg); this.status = status; } };
  FS.api = async function (method, path, opts = {}) {
    const url = new URL(`${FS.base}/api/v1${path}`, location.origin);
    Object.entries(opts.params || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v); });
    const headers = {};
    if (FS.state.token) headers.Authorization = `Bearer ${FS.state.token}`;
    let body;
    if (opts.form) { body = new URLSearchParams(opts.form); }
    else if (opts.body) { body = JSON.stringify(opts.body); headers['Content-Type'] = 'application/json'; }
    const slow = setTimeout(() => FS.toast('Server is waking up — free hosting can take up to a minute on first request.', 'info', 9000), 5000);
    let res;
    try { res = await fetch(url, { method, headers, body }); }
    catch (e) { throw new FS.ApiError(0, 'Cannot reach the API. Is the backend running?'); }
    finally { clearTimeout(slow); }
    let data = null;
    try { data = await res.json(); } catch (e) { /* empty body */ }
    if (!res.ok) {
      let d = data && data.detail;
      if (Array.isArray(d)) d = d.map((x) => `${(x.loc || []).slice(1).join('.')}: ${x.msg}`).join('; ');
      if (res.status === 401 && FS.state.token) { FS.logout(true); }
      throw new FS.ApiError(res.status, d || res.statusText);
    }
    return data;
  };
  FS.get = (p, params) => FS.api('GET', p, { params });
  FS.post = (p, body) => FS.api('POST', p, { body });
  FS.patch = (p, body) => FS.api('PATCH', p, { body });
  FS.canWrite = () => ['analyst', 'admin'].includes(FS.state.role);

  /* ---------- auth ---------- */
  FS.login = async (username, password) => {
    const r = await FS.api('POST', '/auth/login', { form: { username, password } });
    FS.state = { token: r.access_token, user: r.username, role: r.role };
    FS.store.set('fs-session', JSON.stringify(FS.state));
  };
  FS.logout = (expired) => {
    FS.state = { token: null, user: null, role: null };
    FS.store.del('fs-session');
    if (expired) FS.toast('Session expired — please sign in again.', 'error');
    FS.pages.__renderLogin && FS.pages.__renderLogin();
  };
  FS.restore = () => { try { const s = JSON.parse(FS.store.get('fs-session') || 'null'); if (s && s.token) { FS.state = s; return true; } } catch (e) { /* ignore */ } return false; };

  /* ---------- drawer ---------- */
  FS.drawer = {
    open(title, html, { onClose } = {}) {
      FS.drawer.close(true);
      const root = document.getElementById('drawer-root');
      root.innerHTML = `<div class="scrim" data-x></div><aside class="drawer" role="dialog" aria-label="${esc(title)}"><div class="drawer-h"><h2>${title}</h2><span style="margin-left:auto"></span><button class="icon-btn" data-x aria-label="Close">${FS.icon('x')}</button></div><div class="drawer-b" id="drawer-body">${html}</div></aside>`;
      FS.drawer._onClose = onClose;
      root.querySelectorAll('[data-x]').forEach((e) => e.addEventListener('click', () => FS.drawer.close()));
      return document.getElementById('drawer-body');
    },
    close(silent) {
      const root = document.getElementById('drawer-root');
      if (!root.innerHTML) return;
      root.innerHTML = '';
      if (!silent && FS.drawer._onClose) FS.drawer._onClose();
      FS.drawer._onClose = null;
    },
  };
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') FS.drawer.close(); });

  /* ---------- shared: transaction drawer ---------- */
  FS.openTransaction = async function (id) {
    const body = FS.drawer.open(`Transaction <span class="mono muted">#${esc(id)}</span>`, FS.skeleton(280));
    try {
      const d = await FS.get(`/transactions/${id}`);
      const t = d.transaction, r = d.risk || {}, a = d.alert, f = d.features || {};
      const score = r.risk_score ?? 0, band = r.risk_band || FS.bandOf(score);
      const feats = Object.entries(f).filter(([k, v]) => v !== null && Math.abs(Number(v)) > 0 && !k.startsWith('type_') && k !== 'amount_log' && k !== 'hours_since_prev').slice(0, 10);
      body.innerHTML = `
        <div class="gauge" id="dg"></div>
        <div class="kv">
          <div><small>Type</small><b>${FS.typeTag(t.type)}</b></div><div><small>Amount</small><b class="num">${FS.money(t.amount)}</b></div>
          <div><small>Sender</small><b class="mono">${esc(t.name_orig)}</b></div><div><small>Receiver</small><b class="mono">${esc(t.name_dest)}</b></div>
          <div><small>Time</small><b>${FS.when(t.txn_ts)}</b></div><div><small>Channel</small><b>${esc(t.channel || '—')}</b></div>
          <div><small>Sender balance</small><b class="num">${FS.money(t.old_balance_org)} → ${FS.money(t.new_balance_org)}</b></div>
          <div><small>Receiver balance</small><b class="num">${FS.money(t.old_balance_dest)} → ${FS.money(t.new_balance_dest)}</b></div>
          <div><small>Fraud probability</small><b class="num">${FS.pct(r.fraud_probability, 2)}</b></div>
          <div><small>Dataset label</small><b>${t.is_fraud ? '<span class="pill fraud">Fraud</span>' : '<span class="pill neutral">Legitimate</span>'}</b></div>
        </div>
        <div><div class="sect-t">Why this score</div>${a ? FS.reasonHtml(a.reason_codes) : '<div class="muted">Below the alert threshold (risk 30) — no alert raised.</div>'}</div>
        ${feats.length ? `<div><div class="sect-t">Signals that fired</div>${feats.map(([k, v]) => `<div class="hbar" style="grid-template-columns:1fr auto"><span class="text2">${esc(FS.label(k))}</span><b class="num">${Number(v) % 1 === 0 ? FS.int(v) : Number(v).toFixed(2)}</b></div>`).join('')}</div>` : ''}
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          ${a ? `<button class="btn primary" id="d-alert">${FS.icon('bell')} View alert</button>` : ''}
          <button class="btn" id="d-whatif">${FS.icon('bolt')} Run what-if</button>
          <button class="btn" id="d-cust">${FS.icon('users')} Customer profile</button>
        </div>`;
      FS.charts.gauge(FS.$('#dg', body), score, band);
      const go = (h) => { FS.drawer.close(true); location.hash = h; };
      FS.$('#d-whatif', body).onclick = () => { FS.checkPrefill = { type: t.type, amount: t.amount, old_balance_org: t.old_balance_org, name_dest: t.name_dest, old_balance_dest: t.old_balance_dest }; go('#/check'); };
      FS.$('#d-cust', body).onclick = () => go(`#/customers/${encodeURIComponent(t.name_orig)}`);
      if (a) FS.$('#d-alert', body).onclick = () => { FS.drawer.close(true); FS.openAlert(a); };
    } catch (e) { body.innerHTML = FS.empty(e.message, 'alert'); }
  };
})();
