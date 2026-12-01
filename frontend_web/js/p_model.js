/* Model: held-out performance, comparison against baselines, confusion matrix, drivers, behaviour clusters. */
(function () {
  'use strict';
  const FS = window.FS, $ = FS.$, esc = FS.esc;
  const NAMES = { ensemble_calibrated: 'Ensemble (used)', random_forest: 'Random Forest', hist_gradient_boosting: 'Boosted trees', xgboost: 'XGBoost', isolation_forest: 'Isolation Forest', rules_only_baseline: 'Rules only' };

  FS.pages.model = {
    async render(root) {
      root.innerHTML = `<div class="grid g4">${[0, 1, 2, 3].map(() => `<div class="card">${FS.skeleton(80)}</div>`).join('')}</div>`;
      let d; try { d = await FS.get('/model/metrics'); } catch (e) { root.innerHTML = `<div class="card">${FS.empty(e.status === 503 ? 'No trained model found. Run: python -m src.ml.train_paysim' : e.message, 'alert')}</div>`; return; }
      const m = d.metrics || d, test = m.test || {}, ens = test.ensemble_calibrated || {}, sp = m.split || {};
      const cm = ens.confusion_matrix || {};
      const kp = (label, value, sub, ico = 'target', cls = '') => `<div class="card kpi hover"><div class="label"><span class="ico ${cls}">${FS.icon(ico)}</span>${label}</div><div class="value">${value}</div><div class="delta">${sub}</div></div>`;
      const order = ['ensemble_calibrated', 'random_forest', 'hist_gradient_boosting', 'xgboost', 'isolation_forest', 'rules_only_baseline'].filter((k) => test[k]);
      root.innerHTML = `
        <div class="card" style="margin-bottom:18px;display:flex;gap:14px;align-items:center;flex-wrap:wrap"><span class="ico" style="width:34px;height:34px;border-radius:10px;background:rgba(99,102,241,.16);color:#9aa5ff;display:grid;place-items:center">${FS.icon('brain')}</span>
          <div style="flex:1;min-width:240px"><b>Data source:</b> <span class="text2">${esc(m.data_source || 'not recorded')}</span><div class="muted" style="font-size:12.5px">${esc(m.note || '')}</div></div>
          <span class="pill neutral">time-based split · ${FS.int(sp.train_rows)} / ${FS.int(sp.validation_rows)} / ${FS.int(sp.test_rows)} rows</span></div>
        <div class="grid g4">
          ${kp('PR-AUC (headline)', (ens.average_precision ?? 0).toFixed(3), 'on the held-out final period', 'target')}
          ${kp('ROC-AUC', (ens.roc_auc ?? 0).toFixed(3), 'ranking quality', 'arrows', 'green')}
          ${kp('Precision', FS.pct(ens.precision, 1), `${FS.int(cm.fp)} false alarms in ${FS.int(sp.test_rows)} rows`, 'shield', 'green')}
          ${kp('Recall at threshold', FS.pct(ens.recall, 1), `top-2K ranking recall ${FS.pct(ens.recall_top_2k, 1)}`, 'bell', 'amber')}
        </div>
        <div class="grid g-main mt">
          <div class="card"><div class="card-h"><h3>Model comparison</h3><span class="sub">PR-AUC on unseen data — higher is better</span></div>
            <div id="cmp"></div><p class="muted" style="font-size:12.5px;margin:10px 0 0">PR-AUC is used because fraud is rare (${FS.pct(sp.test_fraud_rate, 2)} of test rows); a model that predicts “never fraud” would still score 99.8% accuracy.</p></div>
          <div class="card"><div class="card-h"><h3>Confusion matrix</h3><span class="sub">test period · threshold ${(ens.threshold ?? 0).toFixed(3)}</span></div>
            <div class="cm"><div style="background:rgba(34,197,94,.1)"><b class="num">${FS.int(cm.tn)}</b><small>True negatives</small></div><div style="background:rgba(251,122,44,.1)"><b class="num">${FS.int(cm.fp)}</b><small>False positives</small></div>
              <div style="background:rgba(245,179,1,.1)"><b class="num">${FS.int(cm.fn)}</b><small>Missed fraud</small></div><div style="background:rgba(99,102,241,.14)"><b class="num">${FS.int(cm.tp)}</b><small>Fraud caught</small></div></div>
            <div class="grid g2" style="gap:10px;margin-top:14px"><div class="stat"><small>Fraud value caught</small><b>${FS.pct(ens.fraud_value_caught, 1)}</b></div><div class="stat"><small>Alerts per true fraud</small><b>${(ens.alerts_per_true_fraud ?? 0).toFixed(2)}</b></div></div></div>
        </div>
        <div class="grid g-split mt">
          <div class="card"><div class="card-h"><h3>What drives the model</h3><span class="sub">feature importance</span></div><div id="imp"></div></div>
          <div class="card"><div class="card-h"><h3>Behaviour clusters</h3><span class="sub">K-Means · silhouette ${(m.kmeans && m.kmeans.silhouette || 0).toFixed(2)}</span></div><div id="clu"></div></div>
        </div>`;
      FS.charts.bars($('#cmp'), {
        labels: order.map((k) => NAMES[k] || k), values: order.map((k) => test[k].average_precision || 0), fmt: (v) => v.toFixed(2), name: 'PR-AUC', height: 260,
        colors: order.map((k) => (k === 'ensemble_calibrated' ? 'var(--brand-3)' : k === 'rules_only_baseline' ? 'var(--muted)' : 'var(--brand-2)')),
      });
      const imp = (m.top_features || []).slice(0, 8);
      $('#imp').innerHTML = imp.length ? FS.charts.hbars(imp.map((f) => ({ label: FS.label(f.feature), value: f.importance })), { fmt: (v) => (v * 100).toFixed(1) + '%', lw: 220 }) : FS.empty('Not recorded.');
      const cl = (m.kmeans && m.kmeans.clusters) || [];
      $('#clu').innerHTML = cl.length ? `<div class="tbl-wrap" style="border:0"><table><thead><tr><th>Cluster</th><th class="r">Size</th><th class="r">Fraud rate</th><th>Risk</th></tr></thead><tbody>${cl.map((c) => `<tr><td><b>Group ${c.cluster + 1}</b></td><td class="r num">${FS.int(c.size)}</td><td class="r num">${FS.pct(c.fraud_rate, 2)}</td><td>${c.fraud_rate > 0.004 ? '<span class="pill HIGH">Elevated</span>' : c.fraud_rate > 0 ? '<span class="pill MEDIUM">Watch</span>' : '<span class="pill LOW">Normal</span>'}</td></tr>`).join('')}</tbody></table></div><p class="muted" style="font-size:12.5px;margin:12px 0 0">Unsupervised grouping of transaction behaviour; clusters with a higher fraud rate are used as an extra risk signal.</p>` : FS.empty('Not recorded.');
    },
  };
})();
