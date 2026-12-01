/* Transactions explorer: filter chips, sortable table, paging, drawer detail. */
(function () {
  'use strict';
  const FS = window.FS, $ = FS.$, esc = FS.esc;
  const TYPES = ['TRANSFER', 'CASH_OUT', 'PAYMENT', 'CASH_IN', 'DEBIT'], BANDS = ['MEDIUM', 'HIGH', 'CRITICAL'];
  const SIZE = 25;

  FS.pages.transactions = {
    render(root) {
      const q = { type: '', risk_band: '', min_amount: '', customer_id: '', is_fraud: '', order_by: 'risk_score', descending: true, page: 0 };
      const saved = FS.store.get('fs-txn-filters'); if (saved) { try { Object.assign(q, JSON.parse(saved), { page: 0 }); } catch (e) { /* ignore */ } }
      root.innerHTML = `
        <div class="card" style="margin-bottom:18px"><div style="display:grid;gap:14px">
          <div style="display:flex;gap:18px;flex-wrap:wrap;align-items:center">
            <div class="chips" id="f-type"><span class="chip" data-v="">All types</span>${TYPES.map((t) => `<span class="chip" data-v="${t}">${t.replace('_', ' ')}</span>`).join('')}</div>
            <div class="chips" id="f-band"><span class="chip" data-v="">Any risk</span>${BANDS.map((b) => `<span class="chip" data-v="${b}">${b}</span>`).join('')}</div>
            <span class="chip" id="f-fraud">Labelled fraud only</span>
          </div>
          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:end">
            <div class="field" style="width:200px"><label>Customer ID</label><input class="input" id="f-cust" placeholder="e.g. C1000000012" value="${esc(q.customer_id)}"></div>
            <div class="field" style="width:160px"><label>Min amount</label><input class="input" id="f-amt" type="number" min="0" placeholder="0" value="${esc(q.min_amount)}"></div>
            <div class="field" style="width:190px"><label>Sort by</label><select class="input" id="f-sort"><option value="risk_score">Risk score</option><option value="amount">Amount</option><option value="txn_id">Newest (ID)</option><option value="step">Time step</option></select></div>
            <button class="btn" id="f-dir"></button><button class="btn" id="f-reset">Reset</button>
          </div></div></div>
        <div class="tbl-wrap" id="tbl"></div><div class="pager" id="pager"></div>`;
      const sync = () => {
        FS.$$('#f-type .chip').forEach((c) => c.classList.toggle('on', c.dataset.v === q.type));
        FS.$$('#f-band .chip').forEach((c) => c.classList.toggle('on', c.dataset.v === q.risk_band));
        $('#f-fraud').classList.toggle('on', q.is_fraud === 'true'); $('#f-sort').value = q.order_by;
        $('#f-dir').textContent = q.descending ? '↓ Descending' : '↑ Ascending';
        FS.store.set('fs-txn-filters', JSON.stringify({ ...q, page: 0 }));
      };
      let seq = 0;
      const load = async () => {
        sync(); const my = ++seq;
        $('#tbl').innerHTML = `<div style="padding:18px">${[0, 1, 2, 3, 4, 5].map(() => `<div class="skeleton" style="height:38px;margin-bottom:10px"></div>`).join('')}</div>`;
        try {
          const d = await FS.get('/transactions', { type: q.type, risk_band: q.risk_band, min_amount: q.min_amount, customer_id: q.customer_id.trim(), is_fraud: q.is_fraud, order_by: q.order_by, descending: q.descending, limit: SIZE, offset: q.page * SIZE });
          if (my !== seq) return;
          $('#tbl').innerHTML = d.items.length ? `<table><thead><tr><th>ID</th><th>Time</th><th>Type</th><th>Sender</th><th>Receiver</th><th class="r">Amount</th><th>Risk</th><th>Band</th><th>Label</th></tr></thead><tbody>
            ${d.items.map((t) => `<tr class="click" data-id="${t.txn_id}"><td class="mono muted">#${t.txn_id}</td><td class="muted">${FS.when(t.txn_ts)}</td><td>${FS.typeTag(t.type)}</td><td class="mono">${esc(t.name_orig)}</td><td class="mono muted">${esc(t.name_dest)}</td><td class="r num"><b>${FS.money(t.amount)}</b></td><td>${FS.riskBar(t.risk_score, t.risk_band)}</td><td>${FS.pill(t.risk_band)}</td><td>${t.is_fraud ? '<span class="pill fraud">Fraud</span>' : '<span class="muted">—</span>'}</td></tr>`).join('')}</tbody></table>` : FS.empty('No transactions match these filters.', 'search');
          FS.$$('#tbl tr[data-id]').forEach((tr) => tr.onclick = () => FS.openTransaction(tr.dataset.id));
          const from = d.total ? q.page * SIZE + 1 : 0, to = Math.min(d.total, (q.page + 1) * SIZE), pages = Math.ceil(d.total / SIZE);
          $('#pager').innerHTML = `<span>${FS.int(from)}–${FS.int(to)} of <b>${FS.int(d.total)}</b></span><div class="sp"><button class="btn sm" id="pp" ${q.page === 0 ? 'disabled' : ''}>← Prev</button><span style="align-self:center">Page ${q.page + 1} / ${FS.int(Math.max(1, pages))}</span><button class="btn sm" id="pn" ${to >= d.total ? 'disabled' : ''}>Next →</button></div>`;
          $('#pp').onclick = () => { q.page--; load(); }; $('#pn').onclick = () => { q.page++; load(); };
        } catch (e) { $('#tbl').innerHTML = FS.empty(e.message, 'alert'); }
      };
      FS.$$('#f-type .chip').forEach((c) => c.onclick = () => { q.type = c.dataset.v; q.page = 0; load(); });
      FS.$$('#f-band .chip').forEach((c) => c.onclick = () => { q.risk_band = c.dataset.v; q.page = 0; load(); });
      $('#f-fraud').onclick = () => { q.is_fraud = q.is_fraud === 'true' ? '' : 'true'; q.page = 0; load(); };
      $('#f-sort').onchange = (e) => { q.order_by = e.target.value; q.page = 0; load(); };
      $('#f-dir').onclick = () => { q.descending = !q.descending; q.page = 0; load(); };
      $('#f-cust').oninput = FS.debounce((e) => { q.customer_id = e.target.value; q.page = 0; load(); });
      $('#f-amt').oninput = FS.debounce((e) => { q.min_amount = e.target.value; q.page = 0; load(); });
      $('#f-reset').onclick = () => { Object.assign(q, { type: '', risk_band: '', min_amount: '', customer_id: '', is_fraud: '', order_by: 'risk_score', descending: true, page: 0 }); $('#f-cust').value = ''; $('#f-amt').value = ''; load(); };
      load();
    },
  };
})();
