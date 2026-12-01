/* Dependency-free SVG charts: area/line, bars, donut, gauge, sparkline. Responsive and theme-aware via CSS variables. */
(function () {
  'use strict';
  const FS = window.FS;
  const NS = 'http://www.w3.org/2000/svg';
  const C = (FS.charts = {});
  let uid = 0;

  // Run draw(width) now and again whenever the container is resized.
  function mount(el, draw) {
    el.classList.add('chart');
    const run = () => { const w = Math.max(240, el.clientWidth || 600); draw(w); };
    run();
    if (window.ResizeObserver) {
      let last = el.clientWidth;
      const ro = new ResizeObserver(() => { if (Math.abs(el.clientWidth - last) > 4) { last = el.clientWidth; run(); } });
      ro.observe(el);
    }
  }
  function niceMax(v) {
    if (v <= 0) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p;
    return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p;
  }
  function tipBox(el) { const t = document.createElement('div'); t.className = 'tip'; el.appendChild(t); return t; }
  function placeTip(tip, el, x, y) {
    const w = el.clientWidth, tw = tip.offsetWidth || 140;
    tip.style.left = Math.min(Math.max(8, x + 14), w - tw - 8) + 'px'; tip.style.top = Math.max(0, y - 10) + 'px';
  }

  /* ---------- area / line ---------- */
  C.area = function (el, { labels, values, color = 'var(--brand-2)', fmt = FS.compact, name = '', height = 250, line2 }) {
    mount(el, (W) => {
      const H = height, m = { t: 14, r: 12, b: 26, l: 46 }, iw = W - m.l - m.r, ih = H - m.t - m.b;
      const max = niceMax(Math.max(...values, ...(line2 ? line2.values : [0]), 1)), n = values.length;
      const X = (i) => m.l + (n === 1 ? iw / 2 : (i / (n - 1)) * iw), Y = (v) => m.t + ih - (v / max) * ih;
      const id = 'a' + ++uid;
      let grid = '';
      for (let k = 0; k <= 4; k++) { const v = (max / 4) * k, y = Y(v); grid += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" stroke="var(--chart-grid)" stroke-dasharray="${k ? '3 4' : ''}"/><text x="${m.l - 8}" y="${y + 3.500}" text-anchor="end">${fmt(v)}</text>`; }
      const step = Math.ceil(n / Math.max(2, Math.floor(iw / 70)));
      let xl = ''; labels.forEach((l, i) => { if (i % step === 0) xl += `<text x="${X(i)}" y="${H - 6}" text-anchor="middle">${FS.esc(l)}</text>`; });
      const pts = values.map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`);
      const lp = pts.length ? `M${pts.join('L')}` : '';
      const ap = pts.length ? `${lp}L${X(n - 1)},${m.t + ih}L${X(0)},${m.t + ih}Z` : '';
      const l2 = line2 ? `<path d="M${line2.values.map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join('L')}" fill="none" stroke="${line2.color}" stroke-width="2" stroke-dasharray="5 4" stroke-linecap="round"/>` : '';
      el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}"><defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${color}" stop-opacity=".38"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs>${grid}${xl}<path d="${ap}" fill="url(#${id})"/><path d="${lp}" fill="none" stroke="${color}" stroke-width="2.600" stroke-linejoin="round" stroke-linecap="round" class="ln"/>${l2}<line class="cx" y1="${m.t}" y2="${m.t + ih}" stroke="var(--border2)" opacity="0"/><circle class="cd" r="5" fill="${color}" stroke="var(--surface)" stroke-width="2.500" opacity="0"/></svg>`;
      const svg = el.querySelector('svg'), ln = svg.querySelector('.ln'), cx = svg.querySelector('.cx'), cd = svg.querySelector('.cd');
      if (ln.getTotalLength && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        const L = ln.getTotalLength(); ln.style.strokeDasharray = L; ln.style.strokeDashoffset = L; ln.getBoundingClientRect(); ln.style.transition = 'stroke-dashoffset 1.1s cubic-bezier(.2,.8,.2,1)'; ln.style.strokeDashoffset = 0;
      }
      const tip = tipBox(el);
      svg.addEventListener('pointermove', (e) => {
        const r = svg.getBoundingClientRect(), px = ((e.clientX - r.left) / r.width) * W;
        const i = Math.max(0, Math.min(n - 1, Math.round(((px - m.l) / iw) * (n - 1))));
        cx.setAttribute('x1', X(i)); cx.setAttribute('x2', X(i)); cx.setAttribute('opacity', 1);
        cd.setAttribute('cx', X(i)); cd.setAttribute('cy', Y(values[i])); cd.setAttribute('opacity', 1);
        tip.innerHTML = `<b>${FS.esc(labels[i])}</b><div class="r"><span>${FS.esc(name)}</span><span class="num">${fmt(values[i])}</span></div>${line2 ? `<div class="r"><span style="color:${line2.color}">${FS.esc(line2.name)}</span><span class="num">${line2.fmt ? line2.fmt(line2.values[i]) : fmt(line2.values[i])}</span></div>` : ''}`;
        tip.classList.add('show'); placeTip(tip, el, (X(i) / W) * el.clientWidth, Y(values[i]));
      });
      svg.addEventListener('pointerleave', () => { tip.classList.remove('show'); cx.setAttribute('opacity', 0); cd.setAttribute('opacity', 0); });
    });
  };

  /* ---------- vertical bars (+ optional overlay line on its own axis) ---------- */
  C.bars = function (el, { labels, values, color = 'var(--brand-2)', fmt = FS.compact, name = '', height = 230, overlay, onClick, colors }) {
    mount(el, (W) => {
      const H = height, m = { t: 12, r: overlay ? 40 : 10, b: 24, l: 44 }, iw = W - m.l - m.r, ih = H - m.t - m.b;
      const max = niceMax(Math.max(...values, 1)), n = values.length, bw = iw / n;
      const Y = (v) => m.t + ih - (v / max) * ih;
      let g = ''; for (let k = 0; k <= 4; k++) { const v = (max / 4) * k, y = Y(v); g += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" stroke="var(--chart-grid)" stroke-dasharray="${k ? '3 4' : ''}"/><text x="${m.l - 8}" y="${y + 3.500}" text-anchor="end">${fmt(v)}</text>`; }
      const step = Math.ceil(n / Math.max(2, Math.floor(iw / 38)));
      let bars = '', xl = '';
      values.forEach((v, i) => {
        const h = Math.max(0, (v / max) * ih), x = m.l + i * bw + bw * 0.16, w = bw * 0.68, col = colors ? colors[i] : color;
        bars += `<rect class="b" data-i="${i}" x="${x}" y="${m.t + ih - h}" width="${w}" height="${h}" rx="${Math.min(5, w / 2)}" fill="${col}" opacity=".9" style="transform-origin:${x + w / 2}px ${m.t + ih}px;animation:grow2 .7s ${i * 18}ms cubic-bezier(.2,.8,.2,1) both"/>`;
        if (i % step === 0) xl += `<text x="${x + w / 2}" y="${H - 6}" text-anchor="middle">${FS.esc(labels[i])}</text>`;
      });
      let ov = '', oMax = 1;
      if (overlay) {
        oMax = niceMax(Math.max(...overlay.values, 0.0001));
        const OY = (v) => m.t + ih - (v / oMax) * ih;
        ov = `<path d="M${overlay.values.map((v, i) => `${(m.l + i * bw + bw / 2).toFixed(1)},${OY(v).toFixed(1)}`).join('L')}" fill="none" stroke="${overlay.color}" stroke-width="2.200" stroke-linecap="round" stroke-linejoin="round"/>`;
        ov += [0, 2, 4].map((k) => `<text x="${W - m.r + 6}" y="${OY((oMax / 4) * k) + 3.500}" fill="${overlay.color}" style="fill:${overlay.color}">${overlay.fmt((oMax / 4) * k)}</text>`).join('');
      }
      el.innerHTML = `<style>@keyframes grow2{from{transform:scaleY(0)}}</style><svg viewBox="0 0 ${W} ${H}" height="${H}">${g}${bars}${ov}${xl}</svg>`;
      const tip = tipBox(el);
      el.querySelectorAll('.b').forEach((r) => {
        const i = +r.dataset.i;
        r.style.cursor = onClick ? 'pointer' : 'default';
        r.addEventListener('pointermove', (e) => {
          r.setAttribute('opacity', 1);
          const b = el.getBoundingClientRect();
          tip.innerHTML = `<b>${FS.esc(labels[i])}</b><div class="r"><span>${FS.esc(name)}</span><span class="num">${fmt(values[i])}</span></div>${overlay ? `<div class="r"><span style="color:${overlay.color}">${FS.esc(overlay.name)}</span><span class="num">${overlay.fmt(overlay.values[i])}</span></div>` : ''}`;
          tip.classList.add('show'); placeTip(tip, el, e.clientX - b.left, e.clientY - b.top);
        });
        r.addEventListener('pointerleave', () => { r.setAttribute('opacity', .9); tip.classList.remove('show'); });
        if (onClick) r.addEventListener('click', () => onClick(i));
      });
    });
  };

  /* ---------- donut ---------- */
  C.donut = function (el, items, { center = '', sub = '', size = 190, onClick } = {}) {
    const total = items.reduce((s, i) => s + i.value, 0) || 1, R = size / 2 - 14, r = R - 22, cx = size / 2;
    let a0 = -Math.PI / 2, paths = '';
    items.forEach((it, idx) => {
      const frac = it.value / total; if (frac <= 0) return;
      const a1 = a0 + Math.min(frac, 0.9999) * Math.PI * 2, large = a1 - a0 > Math.PI ? 1 : 0, gap = items.filter((x) => x.value > 0).length > 1 ? 0.025 : 0;
      const s = a0 + gap, e = a1 - gap, p = (rad, a) => `${(cx + rad * Math.cos(a)).toFixed(2)} ${(cx + rad * Math.sin(a)).toFixed(2)}`;
      paths += `<path class="seg" data-i="${idx}" d="M${p(R, s)}A${R} ${R} 0 ${large} 1 ${p(R, e)}L${p(r, e)}A${r} ${r} 0 ${large} 0 ${p(r, s)}Z" fill="${it.color}" style="transform-origin:${cx}px ${cx}px;animation:pop .6s ${idx * 90}ms cubic-bezier(.2,.8,.2,1) both;cursor:${onClick ? 'pointer' : 'default'}"/>`;
      a0 = a1;
    });
    el.classList.add('chart'); el.style.position = 'relative';
    el.innerHTML = `<style>@keyframes pop{from{opacity:0;transform:scale(.85)}}</style><svg viewBox="0 0 ${size} ${size}" style="max-width:${size}px;margin:0 auto">${paths}</svg><div style="position:absolute;inset:0;display:grid;place-content:center;text-align:center;pointer-events:none"><b style="font-size:26px;letter-spacing:-.03em">${center}</b><span class="muted" style="font-size:11.5px">${FS.esc(sub)}</span></div>`;
    const tip = tipBox(el);
    el.querySelectorAll('.seg').forEach((s) => {
      const it = items[+s.dataset.i];
      s.addEventListener('pointermove', (e) => { const b = el.getBoundingClientRect(); s.style.filter = 'brightness(1.15)'; tip.innerHTML = `<b>${FS.esc(it.label)}</b><div class="r"><span>Count</span><span class="num">${FS.int(it.value)}</span></div><div class="r"><span>Share</span><span class="num">${FS.pct(it.value / total)}</span></div>`; tip.classList.add('show'); placeTip(tip, el, e.clientX - b.left, e.clientY - b.top); });
      s.addEventListener('pointerleave', () => { s.style.filter = ''; tip.classList.remove('show'); });
      if (onClick) s.addEventListener('click', () => onClick(it));
    });
  };

  /* ---------- risk gauge (0-100, semicircle) ---------- */
  C.gauge = function (el, score, band, { animate = true } = {}) {
    const W = 260, cx = 130, cy = 130, R = 108, sw = 18, id = 'g' + ++uid;
    const pt = (v, rad = R) => { const a = Math.PI * (1 - v / 100); return [cx + rad * Math.cos(a), cy - rad * Math.sin(a)]; };
    const arc = (v0, v1) => { const [x0, y0] = pt(v0), [x1, y1] = pt(v1); return `M${x0.toFixed(2)} ${y0.toFixed(2)}A${R} ${R} 0 ${v1 - v0 > 50 ? 1 : 0} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`; };
    const zones = [[0, 30, 'var(--low)'], [30, 55, 'var(--medium)'], [55, 80, 'var(--high)'], [80, 100, 'var(--critical)']];
    const track = zones.map(([a, b, c]) => `<path d="${arc(a + .6, b - .6)}" stroke="${c}" stroke-width="${sw}" fill="none" opacity=".22" stroke-linecap="butt"/>`).join('');
    const col = FS.bandColor(band);
    el.classList.add('gauge');
    el.innerHTML = `<svg viewBox="0 0 ${W} 146"><defs><filter id="${id}"><feGaussianBlur stdDeviation="3.500"/></filter></defs>${track}<path class="fill" d="${arc(0, Math.max(.01, Math.min(score, 99.99)))}" stroke="${col}" stroke-width="${sw}" fill="none" stroke-linecap="round"/><g class="needle"><line x1="${cx}" y1="${cy}" x2="${cx + R - 26}" y2="${cy}" stroke="var(--text)" stroke-width="3" stroke-linecap="round"/><circle cx="${cx}" cy="${cy}" r="8" fill="var(--text)"/><circle cx="${cx}" cy="${cy}" r="3.500" fill="var(--surface)"/></g></svg><div class="center"><div class="score" style="color:${col}">0</div><div class="band">${FS.pill(band)}</div></div>`;
    const fill = el.querySelector('.fill'), needle = el.querySelector('.needle'), num = el.querySelector('.score');
    const angle = (v) => -180 + (v / 100) * 180 + 180;
    const set = (v) => { needle.setAttribute('transform', `rotate(${-(180 - (v / 100) * 180)} ${cx} ${cy})`); };
    if (!animate || window.matchMedia('(prefers-reduced-motion: reduce)').matches) { set(score); num.textContent = FS.score(score); return; }
    const t0 = performance.now(), dur = 900;
    const L = fill.getTotalLength ? fill.getTotalLength() : 0;
    if (L) { fill.style.strokeDasharray = L; fill.style.strokeDashoffset = L; }
    const tick = (t) => {
      const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3), v = score * e;
      set(v); num.textContent = FS.score(v); if (L) fill.style.strokeDashoffset = L * (1 - e);
      if (k < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  };
  C.gaugeUpdate = function (el, score, band) { C.gauge(el, score, band, { animate: true }); };

  /* ---------- sparkline (returns SVG string) ---------- */
  C.spark = function (values, color = 'var(--brand-2)') {
    if (!values || values.length < 2) return '';
    const W = 200, H = 46, max = Math.max(...values), min = Math.min(...values), rng = max - min || 1, id = 's' + ++uid;
    const pts = values.map((v, i) => [(i / (values.length - 1)) * W, H - 6 - ((v - min) / rng) * (H - 14)]);
    const d = 'M' + pts.map((p) => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join('L');
    return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" width="100%" height="${H}"><defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${color}" stop-opacity=".28"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs><path d="${d}L${W},${H}L0,${H}Z" fill="url(#${id})"/><path d="${d}" fill="none" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
  };

  /* ---------- horizontal bar rows (HTML) ---------- */
  C.hbars = function (rows, { fmt = FS.compact, extra, lw = 92 } = {}) {
    const max = Math.max(...rows.map((r) => r.value), 1);
    return rows.map((r, i) => `<div class="hbar" style="grid-template-columns:${lw}px 1fr auto"><span class="text2">${FS.esc(r.label)}</span><div class="track"><i style="width:${(r.value / max) * 100}%;animation-delay:${i * 60}ms${r.color ? `;background:${r.color}` : ''}"></i></div><span class="num"><b>${fmt(r.value)}</b>${extra ? ` <span class="muted" style="font-size:11.5px">${extra(r)}</span>` : ''}</span></div>`).join('');
  };
})();
