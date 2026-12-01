/* Customers: searchable list + risk profile panel. Deep-linkable via #/customers/<id>. */
(function () {
  'use strict';
  const FS = window.FS, $ = FS.$, esc = FS.esc;

  FS.pages.customers = {
    render(root, deepId) {
      let search = '', segment = '', selected = deepId;
      root.innerHTML = `
        <div class="grid" style="grid-template-columns:minmax(300px,380px) 1fr;align-items:start" id="cgrid">
          <div class="card" style="padding:16px">
            <div class="field"><input class="input" id="cs" placeholder="Search by ID or name…" value="${esc(deepId || '')}" aria-label="Search customers"></div>
            <div class="chips" style="margin:12px 0" id="seg"><span class="chip on" data-v="">All</span><span class="chip" data-v="HIGH">High</span><span class="chip" data-v="MEDIUM">Medium</span><span class="chip" data-v="LOW">Low</span></div>
            <div id="clist" style="max-height:calc(100vh - 290px);overflow:auto;margin:0 -6px;padding:0 6px">${FS.skeleton(300)}</div><div class="hint" id="ctotal" style="margin-top:8px"></div>
          </div>
          <div id="cprofile"><div class="card">${FS.empty('Select a customer to see their risk profile.', 'users')}</div></div>
        </div>`;
      const mq = window.matchMedia('(max-width: 900px)'); if (mq.matches) $('#cgrid').style.gridTemplateColumns = '1fr';

      const loadList = async () => {
        try {
          const d = await FS.get('/customers', { search: search.trim(), risk_segment: segment, limit: 40 });
          $('#clist').innerHTML = d.items.length ? d.items.map((c) => `<div class="list-item ${c.customer_id === selected ? 'on' : ''}" data-id="${esc(c.customer_id)}"><span class="avatar" style="background:${FS.bandColor(c.risk_segment)};width:34px;height:34px;font-size:12px">${esc((c.full_name || 'C')[0])}</span><div style="flex:1;min-width:0"><b class="${c.full_name ? '' : 'mono'}">${esc(c.full_name || c.customer_id)}</b><div class="muted" style="font-size:11.5px">${c.full_name ? `<span class="mono">${esc(c.customer_id)}</span> · ` : ''}${esc(c.country_code || '')} · KYC ${esc(c.kyc_level ?? '—')}</div></div>${FS.pill(c.risk_segment || 'LOW')}</div>`).join('') : FS.empty('No customers found.', 'search');
          $('#ctotal').textContent = `${FS.int(d.total)} customers${d.total > d.items.length ? ' · showing first 40' : ''}`;
          FS.$$('#clist .list-item').forEach((el) => el.onclick = () => { selected = el.dataset.id; history.replaceState(null, '', `#/customers/${encodeURIComponent(selected)}`); FS.$$('#clist .list-item').forEach((x) => x.classList.toggle('on', x === el)); loadProfile(); });
        } catch (e) { $('#clist').innerHTML = FS.empty(e.message, 'alert'); }
      };

      const loadProfile = async () => {
        if (!selected) return;
        const box = $('#cprofile'); box.innerHTML = `<div class="card">${FS.skeleton(380)}</div>`;
        try {
          const p = await FS.get(`/customers/${encodeURIComponent(selected)}/risk`);
          const c = p.customer, act = p.activity, bands = p.transactions_by_band || {}, band = p.customer_risk_band;
          box.innerHTML = `
            <div class="grid g-split">
              <div class="card" style="text-align:center"><div class="card-h"><h3>${esc(c.full_name || c.customer_id)}</h3>${c.full_name ? `<span class="sub mono">${esc(c.customer_id)}</span>` : ''}</div>
                <div id="cg"></div><div class="muted" style="font-size:12px;margin-top:16px">${esc(p.method)}</div></div>
              <div class="card"><div class="card-h"><h3>Profile</h3></div>
                <div class="grid g2" style="gap:12px">
                  <div class="stat"><small>Country</small><b>${esc(c.country_code || '—')}</b></div><div class="stat"><small>KYC level</small><b>${esc(c.kyc_level ?? '—')}</b></div>
                  <div class="stat"><small>Transactions</small><b>${FS.int(act.txn_count)}</b></div><div class="stat"><small>Total value</small><b>${FS.compact(act.total_amount)}</b></div>
                  <div class="stat"><small>Labelled fraud</small><b style="color:${act.labelled_fraud ? 'var(--critical)' : 'inherit'}">${FS.int(act.labelled_fraud)}</b></div><div class="stat"><small>Registered devices</small><b>${FS.int(p.registered_devices)}</b></div></div>
                <div class="sect-t" style="margin-top:18px">Transactions by risk band</div>
                ${FS.charts.hbars(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((b) => ({ label: b, value: bands[b] || 0, color: FS.bandColor(b) })))}
              </div></div>
            <div class="card mt"><div class="card-h"><h3>Recent alerts</h3><span class="sub">${p.recent_alerts.length} shown</span></div>
              ${p.recent_alerts.length ? `<div class="tbl-wrap" style="border:0"><table><thead><tr><th>Alert</th><th>Type</th><th class="r">Amount</th><th>Risk</th><th>Status</th><th>Main reason</th></tr></thead><tbody>
              ${p.recent_alerts.map((a) => `<tr class="click" data-t="${a.txn_id}"><td class="mono muted">#${a.alert_id}</td><td>${FS.typeTag(a.type)}</td><td class="r num"><b>${FS.money(a.amount)}</b></td><td>${FS.riskBar(a.risk_score, a.risk_band)}</td><td><span class="pill neutral">${esc(FS.STATUS[a.status] || a.status)}</span></td><td class="text2">${esc(((a.reason_codes || [])[0] || '').replace(/^(RULE|MODEL):/, '').replace(/_/g, ' ').toLowerCase())}</td></tr>`).join('')}</tbody></table></div>` : FS.empty('No alerts for this customer — behaviour looks normal.', 'shield')}</div>`;
          FS.charts.gauge($('#cg'), p.customer_risk_score, band);
          FS.$$('#cprofile tr[data-t]').forEach((tr) => tr.onclick = () => FS.openTransaction(tr.dataset.t));
        } catch (e) { box.innerHTML = `<div class="card">${FS.empty(e.status === 404 ? `Customer “${selected}” not found.` : e.message, 'alert')}</div>`; }
      };

      $('#cs').oninput = FS.debounce((e) => { search = e.target.value; loadList(); }, 300);
      FS.$$('#seg .chip').forEach((c) => c.onclick = () => { segment = c.dataset.v; FS.$$('#seg .chip').forEach((x) => x.classList.toggle('on', x === c)); loadList(); });
      if (deepId) search = deepId;
      loadList(); if (deepId) loadProfile();
    },
  };
})();
