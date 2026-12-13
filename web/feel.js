'use strict';
/* The Feel page: the response curve (drawn from the same function the bridge uses, sent by the app) and the controls around it.
   Custom curve: a cubic Bezier, edited like the Pen tool. It starts at the centre and ends at full lock; each end has a handle (a stem with a round knob)
   that is dragged out to bend the curve. The two knobs are the control points, kept inside the box, so the curve can never turn back. The left side
   mirrors the right. Undo steps back through the changes made on this page; Reset puts the straight line back. */
(() => {
  let X0 = 40, W = 440, CX = 260, CY = 170, H = 150;             // the curve's box inside the drawing; layout() sizes it so the box fills the whole block, whatever its shape
  const STRAIGHT = [0.333, 0.333, 0.667, 0.667];                 // x1, y1, x2, y2: the two control points
  const PRESETS = { linear: STRAIGHT, soft: [0.477, 0.04, 0.994, 1], sharp: [0, 0.064, 0.092, 0.411] };   // Bezier fits of the three ready-made curves
  const NSAMPLES = 121;
  const path = pts => pts.map((v, i) => `${i ? 'L' : 'M'}${(X0 + W * i / (pts.length - 1)).toFixed(1)} ${(CY - v * H).toFixed(1)}`).join('');
  let lastNow = '', lastSaved = '';
  let drag = null;                                               // { k, side, before, p0, h0 } while a handle is held
  let history = [];                                              // earlier control points, newest last (undo)
  let serverPts = STRAIGHT.slice(), local = null;                // local: the points shown while dragging, before the app echoes them

  /* ---- the custom curve: a Bezier from (0,0) to (1,1) through two control points, as controls.custom_shape ---- */
  function customShape(x, p) {
    x = clamp(x, 0, 1);
    let lo = 0, hi = 1;
    for (let i = 0; i < 40; i++) { const t = (lo + hi) / 2, u = 1 - t; if (3 * u * u * t * p[0] + 3 * u * t * t * p[2] + t * t * t < x) lo = t; else hi = t; }
    const t = (lo + hi) / 2, u = 1 - t;
    return clamp(3 * u * u * t * p[1] + 3 * u * t * t * p[3] + t * t * t, 0, 1);
  }
  function curveOf(p, dead) {                                     // the 121 samples the page draws, hands -1..1
    const out = [];
    for (let i = 0; i < NSAMPLES; i++) {
      const hands = i / 60 - 1, a = Math.abs(hands);
      out.push(a <= dead ? 0 : Math.sign(hands) * customShape((a - dead) / (1 - dead), p));
    }
    return out;
  }
  const clean = p => p.map(n => Math.round(clamp(n, 0, 1) * 1000) / 1000);
  const text = p => clean(p).join(',');

  /* ---- sending ---- */
  const sendPoints = p => send('set:curve_points:' + text(p));
  let throttle = 0;
  function sendSoon(p) { const now = performance.now(); if (now - throttle > 60) { throttle = now; sendPoints(p); } }
  function remember(p) { if (!history.length || text(history[history.length - 1]) !== text(p)) history.push(clean(p)); if (history.length > 50) history.shift(); }

  /* ---- the handles: two anchors (centre, full lock), a stem from each to its knob ---- */
  const svg = $('#curve'), gz = $('#gizmos'), NS = 'http://www.w3.org/2000/svg';
  const sx = (x, side, dead) => CX + side * (dead + x * (1 - dead)) * W / 2;
  const sy = (y, side) => CY - side * y * H;
  function toCurve(evt, side, dead) {                              // pointer -> a place in the curve's own 0..1 box (unclamped)
    const p = svg.createSVGPoint(); p.x = evt.clientX; p.y = evt.clientY;
    const q = p.matrixTransform(svg.getScreenCTM().inverse());
    return { x: ((q.x - CX) * side / (W / 2) - dead) / (1 - dead), y: ((CY - q.y) * side) / H };
  }
  function el(tag, cls, attrs) { const e = document.createElementNS(NS, tag); e.setAttribute('class', cls); Object.entries(attrs || {}).forEach(([k, v]) => e.setAttribute(k, v)); return e; }
  function renderGizmos(show, p, dead) {
    if (!show) { if (gz.firstChild) gz.innerHTML = ''; return; }
    if (!gz.children.length) {                                     // built once; after that the same elements only move, so a drag is never interrupted
      [1, -1].forEach(side => [0, 1].forEach(k => {
        const g = el('g', 'handle' + (side < 0 ? ' mirror' : ''), { 'data-k': k, 'data-side': side });
        g.append(el('line', 'stem'), el('rect', 'anchor', { x: -5.5, y: -5.5, width: 11, height: 11, rx: 2.5 }), el('circle', 'hit', { r: 18 }), el('circle', 'ring', { r: 8.5 }), el('circle', 'core', { r: 3.8 }));
        gz.append(g);
      }));
    }
    [...gz.children].forEach(g => {
      const k = +g.dataset.k, side = +g.dataset.side;
      const ax = sx(k, side, dead), ay = sy(k, side), kx = sx(p[2 * k], side, dead), ky = sy(p[2 * k + 1], side);
      g.setAttribute('transform', `translate(${kx.toFixed(1)} ${ky.toFixed(1)})`);
      const stem = g.querySelector('.stem'), anchor = g.querySelector('.anchor');
      stem.setAttribute('x1', 0); stem.setAttribute('y1', 0); stem.setAttribute('x2', (ax - kx).toFixed(1)); stem.setAttribute('y2', (ay - ky).toFixed(1));
      anchor.setAttribute('transform', `translate(${(ax - kx).toFixed(1)} ${(ay - ky).toFixed(1)})`);
      g.classList.toggle('on', !!drag && drag.k === k);
    });
  }
  function onMove(e) {
    if (!drag) return;
    const q = toCurve(e, drag.side, S.s.deadzone), p = local.slice(), k = drag.k;
    p[2 * k] = Math.round(clamp(drag.h0.x + q.x - drag.p0.x, 0, 1) * 1000) / 1000;      // the handle moves by how far the pointer moved, so it never jumps
    p[2 * k + 1] = Math.round(clamp(drag.h0.y + q.y - drag.p0.y, 0, 1) * 1000) / 1000;
    local = p; render(S); sendSoon(p);
  }
  function release() {
    if (!drag) return;
    window.removeEventListener('pointermove', onMove); window.removeEventListener('pointerup', release); window.removeEventListener('pointercancel', release);
    if (text(local) !== text(drag.before)) { remember(drag.before); sendPoints(local); }
    drag = null; setTimeout(() => { local = null; if (S) render(S); }, 250);   // keep showing ours until the app has echoed it
    if (S) render(S);
  }
  gz.addEventListener('pointerdown', e => {                        // the knob or the anchor square at the end of the stem: either one pulls that handle
    const g = e.target.closest('.handle'); if (!g || !S) return;
    e.preventDefault();
    const k = +g.dataset.k, side = +g.dataset.side;
    drag = { k, side, before: serverPts.slice(), p0: toCurve(e, side, S.s.deadzone), h0: { x: serverPts[2 * k], y: serverPts[2 * k + 1] } };
    local = serverPts.slice();
    window.addEventListener('pointermove', onMove); window.addEventListener('pointerup', release); window.addEventListener('pointercancel', release);
    render(S);
  });
  $('#curveUndo').addEventListener('click', () => { const prev = history.pop(); if (prev) { local = prev; sendPoints(prev); setTimeout(() => { local = null; }, 250); } });
  $('#curveReset').addEventListener('click', () => { if (text(serverPts) === text(STRAIGHT)) return; remember(serverPts); local = STRAIGHT.slice(); sendPoints(STRAIGHT); setTimeout(() => { local = null; }, 250); });

  /* Custom starts from the curve that is on now, so choosing it changes nothing until a handle is moved */
  $('.seg[data-set="steer_curve"] button[data-v="custom"]').addEventListener('click', e => {
    e.stopPropagation();
    if (!S || S.s.steer_curve === 'custom') return;
    sendPoints(PRESETS[S.s.steer_curve] || STRAIGHT); send('set:steer_curve:custom');
  });

  /* The drawing takes the shape of its block: the height stays 350 units (the width follows) on a wide block, the width stays 520 (the height follows)
     on a tall one, and the curve's box fills what is left after the margins for the labels. */
  const q = id => document.getElementById(id), setA = (e, o) => Object.entries(o).forEach(([k, v]) => e.setAttribute(k, v));
  function layout() {
    const bw = svg.clientWidth, bh = svg.clientHeight;
    if (!bw || !bh) return;
    const aspect = bw / bh, vh = aspect >= 520 / 350 ? 350 : 520 / aspect, vw = vh * aspect;
    svg.setAttribute('viewBox', `0 0 ${vw.toFixed(1)} ${vh.toFixed(1)}`);
    const top = 16, bottom = vh - 30, MX = 26;
    X0 = MX; W = vw - 2 * MX; CX = vw / 2; CY = (top + bottom) / 2; H = (bottom - top) / 2;
    const xs = [0, 1, 2, 3, 4].map(i => (X0 + W * i / 4).toFixed(1)), ys = [0, 1, 2, 3, 4].map(i => (top + (bottom - top) * i / 4).toFixed(1));
    q('gridPath').setAttribute('d', ys.map(y => `M${X0} ${y}H${X0 + W}`).join('') + xs.map(x => `M${x} ${top}V${bottom}`).join(''));
    q('axisPath').setAttribute('d', `M${CX} ${top}V${bottom}M${X0} ${CY}H${X0 + W}`);
    const ty = (vh - 8).toFixed(1);
    setA(q('tLeft'), { x: X0, y: ty }); setA(q('tRight'), { x: X0 + W, y: ty }); setA(q('tHands'), { x: CX, y: ty });
    setA(q('fGame'), { x: CX + 8, y: top + 16 });
    setA(q('dzRect'), { y: top, height: bottom - top });
    lastNow = lastSaved = '';
    if (S) render(S);
  }
  if (window.ResizeObserver) new ResizeObserver(layout).observe(svg); else window.addEventListener('resize', layout);

  /* The dashed line is the curve as it was before your latest change. A change is a run of edits: while they keep coming (a handle being dragged, a
     stepper held) the dashed line stays, and once they pause for two seconds the next edit starts a new change. Undo goes back to it, and again to return. */
  let prev = null, last = null, lastChangeAt = 0, forceNew = false;
  const sigOf = (v, shown) => [v.steering_range, v.deadzone, v.smoothing, v.steer_curve, text(shown)].join('|');

  /* a disabled row (.set.dis) shows this one-line reason under its label; the .why CSS class hides it while the row is enabled */
  function setWhy(row, txt) {
    let el = row.querySelector('.why');
    if (!el) { const lab = row.querySelector('.lab'); if (!lab) return; el = document.createElement('em'); el.className = 'why'; lab.appendChild(el); }
    setText(el, txt);
  }

  function render(s) {
    const f = s.feel, v = s.s, custom = v.steer_curve === 'custom';
    serverPts = f.points.slice();
    const shown = drag || local ? local : serverPts;
    const pts = custom && (drag || local) ? curveOf(shown, v.deadzone) : f.now;
    const now = path(pts);
    if (now !== lastNow) { lastNow = now; $('#nowPath').setAttribute('d', now); }
    const cur = { sig: sigOf(v, shown), pts, set: { steering_range: v.steering_range, deadzone: v.deadzone, smoothing: v.smoothing, steer_curve: v.steer_curve, points: clean(shown) } };
    if (last && cur.sig !== last.sig) {
      const t = performance.now();
      if (forceNew || !prev || t - lastChangeAt > 2000) prev = last;
      lastChangeAt = t; forceNew = false;
    }
    last = cur;
    const differs = !!prev && prev.sig !== cur.sig;
    const saved = differs ? path(prev.pts) : '';
    if (saved !== lastSaved) { lastSaved = saved; $('#savedPath').setAttribute('d', saved); }
    $('#savedPath').style.opacity = saved && saved !== now ? 1 : 0;
    const dz = v.deadzone * W / 2;
    const rect = $('#dzRect');
    rect.setAttribute('x', (CX - dz).toFixed(1)); rect.setAttribute('width', (dz * 2).toFixed(1)); rect.style.opacity = dz > 0.5 ? 1 : 0;
    const hand = f.hand, a = Math.abs(hand), dot = custom && (drag || local) ? Math.sign(hand) * (a <= v.deadzone ? 0 : customShape((a - v.deadzone) / (1 - v.deadzone), shown)) : f.dot;
    const dx = CX + hand * W / 2, dy = CY - dot * H;
    ['#dot', '#dotRing'].forEach(id => { const c = $(id); c.setAttribute('cx', dx.toFixed(1)); c.setAttribute('cy', dy.toFixed(1)); });
    $('#dzLbl').style.opacity = dz > 0.5 ? 1 : 0;
    const why = {
      held_response: !f.forces && 'Needs Game forces on', reverse_force: !f.forces && 'Needs Game forces on',
      resistance_strength: !f.forces && 'Needs Game forces on', wheel_damping: !f.forces && 'Needs Game forces on',
      wheel_inertia: !f.forces ? 'Needs Game forces on' : !f.resist && 'Used in Resistance mode',
      smoothing: !v.en.smoothing && 'Not used with Game resistance'
    };
    $$('[data-en]').forEach(row => setWhy(row, why[row.dataset.en] || ''));
    renderGizmos(custom, shown, v.deadzone);
    $('#curveTools').hidden = !custom;
    $('#curveUndo').disabled = !history.length;
    $('#curveReset').disabled = text(shown) === text(STRAIGHT);
    setText($('#curveHint'), custom ? 'Drag the two handles to bend the curve' : 'How fast the wheel responds near the centre');
    const lock = Math.round(v.steering_range * 2);
    $$('#rangePresets .chip').forEach(c => { const on = +c.dataset.lock === lock; c.style.color = on ? 'var(--white)' : ''; c.style.borderColor = on ? '#4A515C' : ''; });
    setText($('#smoothHint'), v.en.smoothing ? 'Calms shaky hands, adds a little delay' : 'Calms shaky hands; off with Game resistance');
    setText($('#heldHint'), !f.forces ? 'Game forces are off. The wheel only follows your hands.' : f.resist ? 'Game forces push back on the wheel while you hold it.' : 'The wheel follows your hands. Game forces move it after you let go.');
    setText($('#swapTxt'), v.swap_pedals ? 'Left trigger is throttle, right is brake' : 'Right trigger is throttle, left is brake');
  }
  Pages.feel = { render };
})();
