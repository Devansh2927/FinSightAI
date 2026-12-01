/* Live Check: what-if scoring with scenario presets, animated gauge and plain-language reasons. */
(function () {
  'use strict';
  const FS = window.FS, $ = FS.$, esc = FS.esc;
  const TYPES = ['TRANSFER', 'CASH_OUT', 'PAYMENT', 'CASH_IN', 'DEBIT'];
  const PRESETS = [
    { id: 'normal', name: 'Everyday payment', note: 'Small merchant payment', v: { type: 'PAYMENT', amount: 2400, old_balance_org: 54000, name_dest: 'M1979787155', old_balance_dest: 0, txn_count_24h: 1, amount_zscore: 0.2 } },
    { id: 'withdraw', name: 'Normal withdrawal', note: 'Takes 8% of balance', v: { type: 'CASH_OUT', amount: 20000, old_balance_org: 250000, name_dest: 'C553264065', old_balance_dest: 41000, txn_count_24h: 1, amount_zscore: 0.5 } },
    { id: 'ato', name: 'Account takeover', note: 'New device, foreign IP, near-total transfer', v: { type: 'TRANSFER', amount: 182000, old_balance_org: 182000, name_dest: 'C1100439041', old_balance_dest: 0, new_balance_dest: 0, is_new_device: true, is_foreign_ip: true, is_new_beneficiary: true, amount_zscore: 6 } },
    { id: 'mule', name: 'Mule cash-out', note: 'Whole balance withdrawn at once', v: { type: 'CASH_OUT', amount: 95000, old_balance_org: 95000, name_dest: 'C38997010', old_balance_dest: 21182, is_new_beneficiary: true } },
    { id: 'bigok', name: 'Large legitimate transfer', note: 'Big amount, but only 6% of balance', v: { type: 'TRANSFER', amount: 300000, old_balance_org: 5000000, name_dest: 'C932583850', old_balance_dest: 600000, txn_count_24h: 1, amount_zscore: 1.2 } },
  ];
  const ACTIONS = { CRITICAL: ['Block and escalate', 'Stop the payment and send straight to an investigator.'], HIGH: ['Hold for review', 'Place on hold; an analyst should check before release.'], MEDIUM: ['Step-up verification', 'Ask the customer to confirm (OTP / call-back).'], LOW: ['Approve', 'No action needed. Behaviour looks normal.'] };
  const DEFAULTS = { type: 'TRANSFER', amount: 5000, old_balance_org: 60000, name_dest: '', old_balance_dest: 0, new_balance_dest: '', is_new_device: false, is_foreign_ip: false, is_new_beneficiary: false, amount_zscore: 0, txn_count_1h: 0, txn_count_24h: 0 };

  FS.pages.check = {
    render(root) {
      const s = { ...DEFAULTS };
      if (FS.checkPrefill) { Object.assign(s, FS.checkPrefill); FS.checkPrefill = null; }
      const num = (id, label, step = 'any') => `<div class="field"><label for="${id}">${label}</label><input class="input" id="${id}" type="number" min="0" step="${step}"></div>`;
      const sw = (k, label) => `<div class="switch" data-sw="${k}" role="switch" tabindex="0"><span>${label}</span><i></i></div>`;
      root.innerHTML = `
        <div class="card" style="margin-bottom:18px"><div class="card-h"><h3>Try a scenario</h3><span class="sub">Pick one to load it and score instantly — then tweak any field.</span></div>
          <div class="chips" id="presets">${PRESETS.map((p) => `<span class="chip" data-p="${p.id}" title="${esc(p.note)}">${esc(p.name)}</span>`).join('')}</div></div>
        <div class="grid g-split">
          <div class="card"><div class="card-h"><h3>Transaction</h3><span class="sub" id="auto">scores as you type</span></div>
            <div style="display:grid;gap:14px">
              <div class="field"><label>Type</label><div class="seg" id="type" style="width:100%">${TYPES.map((t) => `<button type="button" data-t="${t}" style="flex:1">${t.replace('_', ' ')}</button>`).join('')}</div></div>
              <div class="row2">${num('amount', 'Amount')}${num('old_balance_org', 'Sender balance before')}</div>
              <div class="field"><label for="name_dest">Receiver ID (C… or M…)</label><input class="input" id="name_dest" placeholder="optional" maxlength="20"></div>
              <div class="row2">${num('old_balance_dest', 'Receiver balance before')}${num('new_balance_dest', 'Receiver balance after (blank = normal)')}</div>
              <div class="row2">${num('txn_count_1h', 'Earlier txns this hour', '1')}${num('txn_count_24h', 'Earlier txns in 24h', '1')}</div>
              <div class="field"><label>Amount vs customer's normal: <b id="zv" class="num">0</b> σ</label><input type="range" id="amount_zscore" min="-3" max="10" step="0.5"></div>
              <div class="row2">${sw('is_new_device', 'New device')}${sw('is_foreign_ip', 'Foreign IP')}</div>${sw('is_new_beneficiary', 'First payment to this receiver')}
              <button class="btn primary" id="go" style="justify-content:center;padding:12px">${FS.icon('bolt')} Score transaction</button>
              ${FS.canWrite() ? '' : '<div class="hint">Your role is read-only — live scoring needs an analyst or admin account.</div>'}
            </div></div>
          <div class="card" id="result" style="min-height:520px"></div>
        </div>`;
      const fill = () => {
        TYPES.forEach((t) => $(`#type [data-t="${t}"]`).classList.toggle('on', s.type === t));
        ['amount', 'old_balance_org', 'name_dest', 'old_balance_dest', 'new_balance_dest', 'txn_count_1h', 'txn_count_24h', 'amount_zscore'].forEach((k) => { $('#' + k).value = s[k] ?? ''; });
        $('#zv').textContent = Number(s.amount_zscore || 0).toFixed(1);
        ['is_new_device', 'is_foreign_ip', 'is_new_beneficiary'].forEach((k) => $(`[data-sw="${k}"]`).classList.toggle('on', !!s[k]));
      };
      const payload = () => {
        const n = (v) => (v === '' || v == null ? undefined : Number(v));
        const p = { type: s.type, amount: n(s.amount), old_balance_org: n(s.old_balance_org) ?? 0, old_balance_dest: n(s.old_balance_dest) ?? 0, new_balance_dest: n(s.new_balance_dest), txn_count_1h: n(s.txn_count_1h), txn_count_24h: n(s.txn_count_24h), amount_zscore: n(s.amount_zscore), is_new_device: !!s.is_new_device, is_foreign_ip: !!s.is_foreign_ip, is_new_beneficiary: !!s.is_new_beneficiary };
        if (s.name_dest) p.name_dest = String(s.name_dest).trim();
        return p;
      };
      let seq = 0, gaugeEl = null;
      const empty = () => { $('#result').innerHTML = `<div class="empty" style="padding-top:120px">${FS.icon('target')}<div>Choose a scenario or enter a transaction to see its risk score.</div></div>`; gaugeEl = null; };
      const run = async () => {
        if (!(Number(s.amount) > 0)) { empty(); return; }
        const my = ++seq; $('#auto').textContent = 'scoring…';
        try {
          const r = await FS.post('/predict', payload());
          if (my !== seq) return;
          $('#auto').textContent = 'scores as you type';
          const band = r.risk_band, [act, why] = ACTIONS[band] || ACTIONS.LOW;
          const top = Object.entries(r.features || {}).filter(([k, v]) => v && !k.startsWith('type_') && !['amount_log', 'hours_since_prev', 'hour_of_day'].includes(k)).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 6);
          const html = (g) => `
            <div class="card-h"><h3>Risk assessment</h3><div class="right"><span class="pill neutral">${r.is_alert ? 'Alert raised' : 'No alert'}</span></div></div>
            <div id="g">${g}</div>
            <div style="text-align:center;margin:18px 0 22px"><div style="font-size:18px;font-weight:700;color:${FS.bandColor(band)}">${esc(act)}</div><div class="muted">${esc(why)}</div></div>
            <div class="sect-t">How the score is built</div>
            ${[['ML model probability', r.fraud_probability, 'var(--brand-2)', 60], ['Anomaly score', r.anomaly_score, 'var(--brand-1)', 25], ['Rule score', r.rule_score, 'var(--high)', 15]].map(([n, v, c, w]) => `<div class="hbar" style="grid-template-columns:185px 1fr 74px"><span class="text2">${n} <span class="muted">· ${w}%</span></span><div class="track"><i style="width:${Math.max(1.5, (v || 0) * 100)}%;background:${c}"></i></div><b class="num">${FS.pct(v, 1)}</b></div>`).join('')}
            <div class="sect-t" style="margin-top:20px">Why</div>${FS.reasonHtml(r.reason_codes)}
            ${top.length ? `<div class="sect-t" style="margin-top:16px">Strongest signals</div>${top.map(([k, v]) => `<div class="hbar" style="grid-template-columns:1fr auto;padding:4px 0"><span class="text2">${esc(FS.label(k))}</span><b class="num">${Number(v) % 1 === 0 ? FS.int(v) : Number(v).toFixed(2)}</b></div>`).join('')}` : ''}`;
          if (gaugeEl && $('#g')) { /* keep DOM, just refresh below the gauge */ }
          $('#result').innerHTML = html('<div id="gg"></div>');
          FS.charts.gauge($('#gg'), r.risk_score, band);
        } catch (e) { if (my !== seq) return; $('#auto').textContent = 'scores as you type'; $('#result').innerHTML = FS.empty(e.status === 403 ? 'Your account is read-only. Sign in as analyst or admin to score transactions.' : e.message, 'alert'); }
      };
      const deb = FS.debounce(run, 420);
      FS.$$('#type [data-t]').forEach((b) => b.onclick = () => { s.type = b.dataset.t; fill(); run(); });
      ['amount', 'old_balance_org', 'name_dest', 'old_balance_dest', 'new_balance_dest', 'txn_count_1h', 'txn_count_24h'].forEach((k) => $('#' + k).oninput = (e) => { s[k] = e.target.value; deb(); });
      $('#amount_zscore').oninput = (e) => { s.amount_zscore = Number(e.target.value); $('#zv').textContent = s.amount_zscore.toFixed(1); deb(); };
      FS.$$('[data-sw]').forEach((el) => { const t = () => { s[el.dataset.sw] = !s[el.dataset.sw]; fill(); run(); }; el.onclick = t; el.onkeydown = (e) => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); t(); } }; });
      FS.$$('#presets [data-p]').forEach((c) => c.onclick = () => {
        const p = PRESETS.find((x) => x.id === c.dataset.p);
        Object.assign(s, DEFAULTS, p.v); FS.$$('#presets .chip').forEach((x) => x.classList.toggle('on', x === c)); fill(); run();
      });
      $('#go').onclick = run;
      fill(); if (Number(s.amount) > 0 && s.name_dest) run(); else empty();
    },
  };
})();
