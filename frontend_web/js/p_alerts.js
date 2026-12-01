/* Alerts: Kanban board (drag cards between columns) + alert drawer with the investigation workflow. */
(function () {
  'use strict';
  const FS = window.FS, $ = FS.$, esc = FS.esc;
  FS.alertCache = {};
  const COLS = [
    ['OPEN', 'Open', 'var(--high)'], ['UNDER_INVESTIGATION', 'Under investigation', 'var(--brand-2)'],
    ['CLOSED_FRAUD', 'Confirmed fraud', 'var(--critical)'], ['CLOSED_FALSE_POSITIVE', 'False positive', 'var(--low)'],
  ];
  let reload = null;

  async function investigationFor(alert) {
    const d = await FS.get(`/transactions/${alert.txn_id}`);
    return { detail: d, inv: d.alert && d.alert.investigation };
  }

  /* Move an alert along the workflow; returns a short success message. */
  async function transition(alert, target, notes) {
    const status = alert.status;
    if (status === target) return null;
    if (status.startsWith('CLOSED')) throw new Error('Closed alerts cannot be reopened.');
    if (target === 'OPEN') throw new Error('An alert under investigation cannot go back to Open.');
    let inv = null;
    if (status === 'OPEN') inv = await FS.post('/investigations', { alert_id: alert.alert_id, notes: notes || undefined });
    else inv = (await investigationFor(alert)).inv;
    if (target === 'UNDER_INVESTIGATION') return 'Investigation started.';
    const decision = target === 'CLOSED_FRAUD' ? 'CONFIRMED_FRAUD' : 'FALSE_POSITIVE';
    await FS.patch(`/investigations/${inv.investigation_id}`, { decision, notes: notes || undefined });
    return target === 'CLOSED_FRAUD' ? 'Marked as confirmed fraud.' : 'Marked as false positive.';
  }

  FS.openAlert = async function (ref) {
    let alert = typeof ref === 'object' ? ref : FS.alertCache[ref];
    if (!alert) {
      const list = await FS.get('/fraud-alerts', { limit: 500 }).catch(() => ({ items: [] }));
      alert = list.items.find((a) => a.alert_id === ref);
      if (!alert) { FS.toast('Alert not found', 'error'); return; }
    }
    FS.alertCache[alert.alert_id] = alert;
    const body = FS.drawer.open(`Alert <span class="mono muted">#${alert.alert_id}</span>`, FS.skeleton(300));
    try {
      const { detail, inv } = await investigationFor(alert);
      const t = detail.transaction, a = detail.alert || alert, r = detail.risk || {};
      const status = a.status, closed = status.startsWith('CLOSED'), can = FS.canWrite();
      body.innerHTML = `
        <div id="ag"></div>
        <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap"><span class="pill neutral">${esc(FS.STATUS[status] || status)}</span>${FS.typeTag(t.type)}<b class="num">${FS.money(t.amount)}</b><span class="muted">${FS.when(t.txn_ts)}</span></div>
        <div class="kv"><div><small>Sender</small><b class="mono">${esc(t.name_orig)}</b></div><div><small>Receiver</small><b class="mono">${esc(t.name_dest)}</b></div>
          <div><small>Fraud probability</small><b class="num">${FS.pct(r.fraud_probability, 2)}</b></div><div><small>Dataset label</small><b>${t.is_fraud ? '<span class="pill fraud">Fraud</span>' : 'Legitimate'}</b></div></div>
        <div><div class="sect-t">Why this alert fired</div>${FS.reasonHtml(a.reason_codes)}</div>
        <div><div class="sect-t">Investigation</div>
          ${inv ? `<div class="kv" style="margin-bottom:12px"><div><small>Case</small><b>#${inv.investigation_id}</b></div><div><small>Status</small><b>${esc(inv.status)}</b></div><div><small>Decision</small><b>${esc(inv.decision || '—')}</b></div><div><small>Opened by</small><b>${esc(inv.created_by || '—')}</b></div></div>` : '<div class="muted" style="margin-bottom:12px">No investigation yet.</div>'}
          ${closed ? '' : `<textarea class="input" id="notes" placeholder="Analyst notes (optional)…" ${can ? '' : 'disabled'}>${esc((inv && inv.notes) || '')}</textarea>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">
              ${status === 'OPEN' ? `<button class="btn primary" data-go="UNDER_INVESTIGATION" ${can ? '' : 'disabled'}>${FS.icon('play')} Start investigation</button>` : ''}
              <button class="btn danger" data-go="CLOSED_FRAUD" ${can ? '' : 'disabled'}>${FS.icon('shield')} Confirm fraud</button>
              <button class="btn good" data-go="CLOSED_FALSE_POSITIVE" ${can ? '' : 'disabled'}>${FS.icon('check')} False positive</button>
              ${status === 'UNDER_INVESTIGATION' ? `<button class="btn warn" id="esc" ${can ? '' : 'disabled'}>Escalate</button><button class="btn" id="save" ${can ? '' : 'disabled'}>Save notes</button>` : ''}
            </div>${can ? '' : '<div class="hint" style="margin-top:10px">Read-only role: sign in as analyst or admin to act on alerts.</div>'}`}
        </div>
        <div><button class="btn" id="open-tx">${FS.icon('list')} Full transaction</button></div>`;
      FS.charts.gauge($('#ag', body), a.risk_score, a.risk_band);
      const act = async (fn, msg) => {
        FS.$$('button', body).forEach((b) => { b.disabled = true; });
        try { const m = await fn(); FS.toast(m || msg, 'ok'); FS.drawer.close(true); if (reload) reload(); }
        catch (e) { FS.toast(e.message, 'error'); FS.$$('button', body).forEach((b) => { b.disabled = !can; }); }
      };
      FS.$$('[data-go]', body).forEach((b) => b.onclick = () => act(() => transition({ ...alert, status }, b.dataset.go, ($('#notes', body) || {}).value), 'Updated'));
      const es = $('#esc', body); if (es) es.onclick = () => act(async () => { await FS.patch(`/investigations/${inv.investigation_id}`, { decision: 'ESCALATED', notes: ($('#notes', body) || {}).value || undefined }); return 'Escalated for senior review.'; });
      const sv = $('#save', body); if (sv) sv.onclick = () => act(async () => { await FS.patch(`/investigations/${inv.investigation_id}`, { notes: $('#notes', body).value || 'note' }); return 'Notes saved.'; });
      $('#open-tx', body).onclick = () => FS.openTransaction(alert.txn_id);
    } catch (e) { body.innerHTML = FS.empty(e.message, 'alert'); }
  };

  FS.pages.alerts = {
    render(root) {
      let band = '';
      root.innerHTML = `
        <div style="display:flex;gap:14px;align-items:center;margin-bottom:16px;flex-wrap:wrap">
          <div class="chips" id="bf"><span class="chip on" data-v="">All risk levels</span>${['MEDIUM', 'HIGH', 'CRITICAL'].map((b) => `<span class="chip" data-v="${b}">${b}</span>`).join('')}</div>
          <span class="muted" style="font-size:12.5px">${FS.canWrite() ? 'Drag a card to another column to move it through the workflow.' : 'Read-only view.'}</span>
          <button class="btn sm" id="rf" style="margin-left:auto">${FS.icon('refresh')} Refresh</button></div>
        <div class="board" id="board">${COLS.map(([id, label, color]) => `<div class="col" data-col="${id}"><div class="col-h"><span class="dot" style="background:${color};animation:none"></span>${label}<span class="n" id="n-${id}">…</span></div><div class="cards" id="c-${id}">${FS.skeleton(90)}</div></div>`).join('')}</div>`;
      const card = (a) => `<div class="acard" draggable="${FS.canWrite()}" data-id="${a.alert_id}" style="--c:${FS.bandColor(a.risk_band)}">
        <div class="ctop">${FS.pill(a.risk_band)}${FS.typeTag(a.type)}</div>
        <div class="row1"><div class="amt num">${FS.money(a.amount)}</div><b class="num" style="color:${FS.bandColor(a.risk_band)}">${FS.score(a.risk_score)}</b></div>
        <div class="why">${esc(((a.reason_codes || [])[0] || 'Flagged by model').replace(/^(RULE|MODEL):/, '').replace(/_/g, ' ').toLowerCase())}</div>
        <div class="meta"><span class="mono">${esc(a.name_orig)}</span><span>#${a.alert_id}</span></div></div>`;
      const load = async () => {
        await Promise.all(COLS.map(async ([id]) => {
          try {
            const d = await FS.get('/fraud-alerts', { status: id, risk_band: band, limit: 25 });
            d.items.forEach((a) => { FS.alertCache[a.alert_id] = a; });
            $('#n-' + id).textContent = FS.int(d.total);
            $('#c-' + id).innerHTML = d.items.map(card).join('') + (d.total > d.items.length ? `<div class="muted" style="text-align:center;font-size:12px;padding:6px">+ ${FS.int(d.total - d.items.length)} more (highest risk shown first)</div>` : '') || `<div class="muted" style="text-align:center;padding:26px 8px;font-size:12.5px">Nothing here</div>`;
          } catch (e) { $('#c-' + id).innerHTML = FS.empty(e.message, 'alert'); }
        }));
        FS.$$('.acard').forEach((el) => {
          el.onclick = () => FS.openAlert(+el.dataset.id);
          el.ondragstart = (e) => { e.dataTransfer.setData('text/plain', el.dataset.id); el.classList.add('drag'); };
          el.ondragend = () => el.classList.remove('drag');
        });
      };
      reload = load;
      FS.$$('.col').forEach((col) => {
        col.ondragover = (e) => { e.preventDefault(); col.classList.add('over'); };
        col.ondragleave = () => col.classList.remove('over');
        col.ondrop = async (e) => {
          e.preventDefault(); col.classList.remove('over');
          const a = FS.alertCache[+e.dataTransfer.getData('text/plain')]; if (!a) return;
          const target = col.dataset.col;
          if (target.startsWith('CLOSED') && !window.confirm(`Mark alert #${a.alert_id} as ${FS.STATUS[target].toLowerCase()}? This closes the case.`)) return;
          try { const m = await transition(a, target); if (m) FS.toast(m, 'ok'); await load(); } catch (err) { FS.toast(err.message, 'error'); }
        };
      });
      FS.$$('#bf .chip').forEach((c) => c.onclick = () => { band = c.dataset.v; FS.$$('#bf .chip').forEach((x) => x.classList.toggle('on', x === c)); load(); });
      $('#rf').onclick = load;
      load();
      return () => { reload = null; };
    },
  };
})();
