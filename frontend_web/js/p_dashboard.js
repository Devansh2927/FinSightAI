/* Dashboard: KPIs, trend chart with metric switch, alert-band donut, hourly profile, type/geo breakdown, top risk, live alert feed. */
(function () {
  'use strict';
  const FS = window.FS, $ = FS.$, esc = FS.esc;

  FS.pages.dashboard = {
    async render(root) {
      root.innerHTML = `
        <div class="grid g4" id="kpis">${[0, 1, 2, 3].map(() => `<div class="card">${FS.skeleton(86)}</div>`).join('')}</div>
        <div class="grid g-main mt">
          <div class="card"><div class="card-h"><h3>Activity over time</h3><span class="sub" id="trend-sub"></span><div class="right"><div class="seg" id="metric">
            <button data-m="txn_count" class="on">Transactions</button><button data-m="amount">Value</button><button data-m="fraud_count">Fraud</button><button data-m="fraud_rate">Fraud rate</button></div></div></div>
            <div id="trend">${FS.skeleton(250)}</div></div>
          <div class="card"><div class="card-h"><h3>Alerts by risk band</h3><div class="right"><a class="btn sm" href="#/alerts">Open board</a></div></div>
            <div id="donut">${FS.skeleton(190)}</div><div class="legend" id="donut-legend" style="justify-content:center;margin-top:14px"></div></div>
        </div>
        <div class="grid g3 mt">
          <div class="card"><div class="card-h"><h3>Hour-of-day profile</h3><span class="sub">volume &amp; fraud rate</span></div><div id="hourly">${FS.skeleton(230)}</div></div>
          <div class="card"><div class="card-h"><h3>By transaction type</h3><span class="sub">volume · fraud count</span></div><div id="bytype">${FS.skeleton(200)}</div></div>
          <div class="card"><div class="card-h"><h3>Detection performance</h3><span class="sub">at alert level</span></div><div id="perf">${FS.skeleton(200)}</div></div>
        </div>
        <div class="grid g-split mt">
          <div class="card"><div class="card-h"><h3>Highest-risk alerts</h3><span class="sub">tap a row for the full explanation</span><div class="right"><a class="btn sm" href="#/transactions">All transactions</a></div></div><div id="feed">${FS.skeleton(260)}</div></div>
          <div class="card"><div class="card-h"><h3>Top risk customers</h3></div><div id="topc">${FS.skeleton(260)}</div><div class="card-h mt" id="geo-h" hidden><h3>Geography</h3><span class="sub">by IP country</span></div><div id="geo"></div></div>
        </div>`;

      const [ov, trend, hourly, bytype, bands, geo, top, alerts] = await Promise.all([
        FS.get('/analytics/overview'), FS.get('/analytics/trends'), FS.get('/analytics/hourly'), FS.get('/analytics/by-type'),
        FS.get('/analytics/risk-bands'), FS.get('/analytics/geo').catch(() => []), FS.get('/analytics/top-risk-customers', { limit: 8 }), FS.get('/fraud-alerts', { limit: 8 }),
      ]);

      /* KPIs */
      const sp = (k) => FS.charts.spark(trend.map((d) => d[k]));
      const kpi = (ico, cls, label, id, delta, spark) => `<div class="card kpi hover"><div class="label"><span class="ico ${cls}">${FS.icon(ico)}</span>${label}</div><div class="value" id="${id}">0</div><div class="delta">${delta}</div><div class="spark">${spark || ''}</div></div>`;
      $('#kpis').innerHTML =
        kpi('arrows', '', 'Transactions', 'k1', `${FS.int(ov.customers)} customers`, sp('txn_count')) +
        kpi('cash', 'green', 'Value processed', 'k2', `${FS.compact(ov.fraud_amount)} labelled as fraud`, sp('amount')) +
        kpi('shield', 'red', 'Fraud rate', 'k3', `${FS.int(ov.labelled_fraud_transactions)} labelled fraud transactions`, sp('fraud_rate')) +
        kpi('bell', 'amber', 'Open alerts', 'k4', `${FS.int(ov.high_risk_alerts)} high or critical`, '');
      FS.countUp($('#k1'), ov.total_transactions); FS.countUp($('#k2'), ov.total_amount, FS.compact);
      FS.countUp($('#k3'), ov.fraud_rate * 100, (v) => v.toFixed(2) + '%'); FS.countUp($('#k4'), ov.open_alerts);

      /* trend with metric switch */
      const labels = trend.map((d) => (d.date || '').slice(5));
      const defs = {
        txn_count: { name: 'Transactions', fmt: FS.compact, color: 'var(--brand-2)' }, amount: { name: 'Value', fmt: FS.compact, color: 'var(--brand-3)' },
        fraud_count: { name: 'Fraud transactions', fmt: FS.compact, color: 'var(--critical)' }, fraud_rate: { name: 'Fraud rate', fmt: (v) => FS.pct(v, 2), color: 'var(--high)' },
      };
      const drawTrend = (m) => {
        const d = defs[m];
        FS.charts.area($('#trend'), { labels, values: trend.map((x) => x[m]), color: d.color, fmt: d.fmt, name: d.name, height: 250 });
        $('#trend-sub').textContent = `${trend.length} days · ${d.name.toLowerCase()}`;
      };
      drawTrend('txn_count');
      FS.$$('#metric button').forEach((b) => b.onclick = () => { FS.$$('#metric button').forEach((x) => x.classList.toggle('on', x === b)); drawTrend(b.dataset.m); });

      /* alert-band donut */
      const bandCount = Object.fromEntries(bands.map((b) => [b.risk_band, b.count]));
      const donutItems = ['CRITICAL', 'HIGH', 'MEDIUM'].map((b) => ({ label: b, value: bandCount[b] || 0, color: FS.bandColor(b) }));
      FS.charts.donut($('#donut'), donutItems, { center: FS.int(donutItems.reduce((s, i) => s + i.value, 0)), sub: 'flagged', onClick: () => { location.hash = '#/alerts'; } });
      $('#donut-legend').innerHTML = [...donutItems, { label: 'LOW', value: bandCount.LOW || 0, color: FS.bandColor('LOW') }].map((i) => `<span><i style="background:${i.color}"></i>${i.label} <b class="num">${FS.compact(i.value)}</b></span>`).join('');

      /* hourly: bars + fraud-rate line */
      const hrs = Array.from({ length: 24 }, (_, h) => hourly.find((x) => x.hour === h) || { hour: h, txn_count: 0, fraud_count: 0 });
      FS.charts.bars($('#hourly'), {
        labels: hrs.map((h) => String(h.hour).padStart(2, '0')), values: hrs.map((h) => h.txn_count), name: 'Transactions', height: 230,
        overlay: { values: hrs.map((h) => (h.txn_count ? h.fraud_count / h.txn_count : 0)), color: 'var(--critical)', name: 'Fraud rate', fmt: (v) => FS.pct(v, 1) },
      });

      /* by type */
      const mx = Math.max(...bytype.map((t) => t.txn_count), 1);
      $('#bytype').innerHTML = FS.charts.hbars(bytype.map((t) => ({ label: t.type.replace('_', ' '), value: t.txn_count, f: t.fraud_count })), { extra: (r) => (r.f ? `· <span style="color:var(--critical)">${FS.int(r.f)} fraud</span>` : '· 0 fraud') });

      /* performance */
      const mAlert = ov.high_risk_precision, rec = ov.fraud_recall_high_risk;
      $('#perf').innerHTML = `<div class="grid g2" style="gap:12px">
        <div class="stat"><small>Precision (high+)</small><b>${FS.pct(mAlert)}</b></div><div class="stat"><small>Recall (high+)</small><b>${FS.pct(rec)}</b></div>
        <div class="stat"><small>High-risk alerts</small><b>${FS.int(ov.high_risk_alerts)}</b></div><div class="stat"><small>Total alerts</small><b>${FS.int(ov.total_alerts)}</b></div></div>
        <p class="muted" style="font-size:12px;margin:12px 0 0">Includes the training period, so slightly optimistic. See <a href="#/model" style="color:var(--brand-3)">Model</a> for held-out results.</p>`;

      /* alert feed */
      const feed = alerts.items; feed.forEach((a) => { FS.alertCache[a.alert_id] = a; });
      $('#feed').innerHTML = feed.length ? feed.map((a) => `<div class="feed-row" data-a="${a.alert_id}"><span>${FS.pill(a.risk_band)}</span><span><b class="num">${FS.money(a.amount)}</b> <span style="margin-left:6px">${FS.typeTag(a.type)}</span> <span class="mono muted" style="margin-left:6px;font-size:12px">${esc(a.name_orig)}</span></span><span>${FS.riskBar(a.risk_score, a.risk_band)}</span><span class="why">${esc((a.reason_codes[0] || 'Flagged by model').replace(/^(RULE|MODEL):/, '').replace(/_/g, ' ').toLowerCase())}</span></div>`).join('') : FS.empty('No alerts yet — run the pipeline to score transactions.');
      FS.$$('#feed [data-a]').forEach((tr) => tr.onclick = () => FS.openAlert(+tr.dataset.a));

      /* top customers */
      $('#topc').innerHTML = top.length ? top.map((c, i) => `<div class="list-item" data-c="${esc(c.customer_id)}"><span class="avatar" style="width:30px;height:30px;font-size:11px;background:${FS.bandColor(FS.bandOf(c.max_risk))}">${i + 1}</span><div style="flex:1;min-width:0"><b class="mono">${esc(c.customer_id)}</b><div class="muted" style="font-size:12px">${FS.int(c.flagged_txns)} flagged · ${FS.int(c.labelled_fraud)} confirmed in data</div></div>${FS.riskBar(c.max_risk)}</div>`).join('') : FS.empty('No high-risk customers.');
      FS.$$('#topc [data-c]').forEach((el) => el.onclick = () => { location.hash = `#/customers/${encodeURIComponent(el.dataset.c)}`; });

      /* geography (only when the data carries IP countries) */
      const g = (geo || []).filter((x) => x.txn_count > 0).slice(0, 6);
      if (g.length) {
        $('#geo-h').hidden = false;
        $('#geo').innerHTML = FS.charts.hbars(g.map((x) => ({ label: x.country_code, value: x.txn_count, r: x.fraud_rate })), { extra: (r) => `· ${FS.pct(r.r, 1)} fraud` });
      }
    },
  };
})();
