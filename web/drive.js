'use strict';
/* The Drive page: the steering ring, pedals, quick settings and what the game sees. Values ease toward the newest state at the screen's own
   rate, and the page only repaints while something is still moving (an idle window costs next to nothing). */
(() => {
  const target = { angle: 0, throttle: 0, brake: 0, steer: 0, gThrottle: 0, gBrake: 0 };
  const shown = { ...target };
  let settle = true;
  let lastLiveAt = 0, liveMask = 0, capMs = 0;                  // the raw channel (see below): when its last frame came, its button mask, and how often a sample is taken (0 = every frame)
  const liveFresh = () => performance.now() - lastLiveAt < 400;

  /* the steering ring (40 segments, as in the mockup) */
  const SEGS = 40, ringEl = $('#ring'), segEls = [];
  const pt = (a, r) => { const t = (a - 90) * Math.PI / 180; return [200 + r * Math.cos(t), 200 + r * Math.sin(t)]; };
  for (let i = 0; i < SEGS; i++) {
    const a0 = -135 + i * (270 / SEGS) + 0.8, a1 = -135 + (i + 1) * (270 / SEGS) - 0.8;
    const [x0, y0] = pt(a0, 176), [x1, y1] = pt(a1, 176);
    const p = document.createElementNS(NS, 'path');
    p.setAttribute('d', `M${x0.toFixed(2)} ${y0.toFixed(2)} A176 176 0 0 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`);
    p.setAttribute('class', 'seg-a'); ringEl.appendChild(p); segEls.push(p);
  }
  const notch = document.createElementNS(NS, 'rect');
  Object.entries({ x: 197, y: 10, width: 6, height: 26, rx: 2, fill: '#AEB7C4' }).forEach(([k, v]) => notch.setAttribute(k, v));
  ringEl.appendChild(notch);
  function drawRing(angle, half) {
    const f = clamp(angle / half, -1, 1), mid = SEGS / 2, n = Math.round(Math.abs(f) * mid);
    segEls.forEach((s, i) => {
      const right = i >= mid, k = right ? i - mid : mid - 1 - i, lit = (f > 0 && right && k < n) || (f < 0 && !right && k < n);
      const c = 'seg-a' + (lit ? (k >= mid - 1 ? ' on r' : k >= mid - 3 ? ' on a' : ' on') : '');
      if (s.getAttribute('class') !== c) s.setAttribute('class', c);
    });
  }

  const grid = $('#btngrid');
  for (let i = 1; i <= 32; i++) { const c = document.createElement('i'); c.textContent = i; grid.appendChild(c); }
  const cells = [...grid.children];

  $('#pauseBtn').addEventListener('click', () => send('pause'));
  $('#stopBtn').addEventListener('click', () => {
    if (S && S.tele && S.tele.forces === 'go') Dialogs.ask({ eyebrow: 'Stop controls', title: 'Stop the controls?', body: '<p class="hint">A game is using the wheel. Stopping removes it from the game a few seconds later.</p>', ok: 'Stop', onOk: () => send('stop_all') });
    else send('stop_all');
  });
  $('#recenterBtn').addEventListener('click', () => send(S && S.run ? 'recenter' : 'start'));

  function render(s) {
    settle = true;
    const hero = $('#hero');
    hero.dataset.state = s.hero.tone === 'warn' ? (s.paused ? 'paused' : 'released') : s.hero.tone === 'go' ? 'live' : 'stopped';
    setText($('#heroEye'), s.hero.eyebrow); setText($('#heroTitle'), s.hero.title); setText($('#heroSub'), s.hero.sub);
    const hl = $('#heroHands');
    if (hl) {
      const hands = [s.tele.l === 'go' ? 'L' : '', s.tele.r === 'go' ? 'R' : ''].filter(Boolean);
      setText(hl, !s.run ? '' : `Hands tracked: ${hands.length ? hands.join(' + ') : 'none'}`);
      hl.hidden = !s.run;
    }
    $('#pauseBtn').hidden = !s.run; $('#stopBtn').hidden = !s.run; $('#actsSep').hidden = !s.run;
    $('#noCtl').hidden = !(s.run && s.tele.l !== 'go' && s.tele.r !== 'go');      // both hands 'not tracked' (same test as the title-bar dots in core.js)
    setText($('#pauseBtn span'), s.paused ? 'Resume' : 'Pause');
    $('#pauseBtn').classList.toggle('warn', !!s.paused);
    const rec = $('#recenterBtn').lastChild;
    if (rec.nodeValue !== (s.run ? 'Recenter' : 'Start controls')) rec.nodeValue = s.run ? 'Recenter' : 'Start controls';
    if (s.s.meters && s.s.meters.vib) setText($('#vibVal'), `${s.s.meters.vib.lit} of ${s.s.meters.vib.count}`);
    setText($('#chipLock'), `${s.lock}° lock`); setText($('#chipDz'), `${s.deadzone}% dead zone`); setText($('#chipCurve'), s.curve);
    if (!liveFresh()) Object.assign(target, { angle: s.angle, throttle: s.throttle, brake: s.brake, steer: s.game.steer, gThrottle: s.game.throttle, gBrake: s.game.brake });
    $('#monitor').classList.toggle('off', !!s.game.held);
    paintButtons();
  }
  function paintButtons() {                                          // the used outlines from the state, the pressed ones from the newest raw frame when there is one
    if (!S) return;
    const fresh = liveFresh();
    cells.forEach((c, i) => {
      const n = i + 1, on = !S.game.held && (fresh ? (liveMask >>> i) & 1 : S.buttons.pressed.includes(n));
      const cls = (S.buttons.used.includes(n) ? 'used' : '') + (on ? ' on' : '');
      if (c.className !== cls) c.className = cls;
    });
  }

  function paint() {
    const a = shown.angle, half = Math.max(1, S.half);
    $('#angle').innerHTML = `${a > .5 ? '+' : ''}${Math.round(a)}<small>°</small>`;
    setText($('#angleDir'), Math.abs(a) < 1.5 ? 'Centre' : a > 0 ? 'Right' : 'Left');
    $('#gWheel').style.transform = `rotate(${a}deg)`;
    drawRing(a, half);
  }

  /* ---------- the input log: what the game gets (and where your hands are) over the last seconds ----------
     A ring of samples taken ~30 times a second while the controls run, kept for 3 minutes whichever page is showing; the graph draws the last 10, 30 or 60
     seconds of it. Pause freezes the picture and lets you drag back through what just happened. */
  const RATE = 30, KEEP = 180, CAP = 250 * KEEP + 8;                         // up to 250 samples a second for 3 minutes
  const ring = { t: new Float64Array(CAP), hand: new Float32Array(CAP), steer: new Float32Array(CAP), thr: new Float32Array(CAP), brk: new Float32Array(CAP), btn: new Uint32Array(CAP), n: 0, head: 0 };
  const live = { hand: 0, steer: 0, thr: 0, brk: 0, btn: 0, run: false };
  const at = i => (ring.head - ring.n + i + CAP) % CAP;                      // i-th oldest sample
  const store = (k, d) => { try { return localStorage.getItem('airstint.' + k) || d; } catch (e) { return d; } };
  const keep = (k, v) => { try { localStorage.setItem('airstint.' + k, v); } catch (e) { /* not remembered */ } };
  let winSec = +store('logWindow', '30'); if (![10, 30, 60].includes(winSec)) winSec = 30;
  let showHands = store('logHands', '1') !== '0';
  let lastSampleAt = 0, frozen = false, viewEnd = 0, hoverX = null, dirty = true, lastDraw = 0, drag = null;

  hooks.push(s => {
    const half = Math.max(1, s.half);
    live.run = !!s.run;
    live.hand = clamp(s.angle / half, -1, 1);
    live.steer = s.game.steer; live.thr = s.game.throttle; live.brk = s.game.brake;
    let m = 0; if (!s.game.held) s.buttons.pressed.forEach(n => { if (n >= 1 && n <= 32) m |= (1 << (n - 1)); });
    live.btn = m >>> 0;
  });
  function sample() {
    if (!live.run || liveFresh()) return;                                    // the raw channel does the sampling while it is delivering
    const t = performance.now();
    if (t - lastSampleAt < 25) return;
    lastSampleAt = t;
    const i = ring.head;
    ring.t[i] = t; ring.hand[i] = live.hand; ring.steer[i] = live.steer; ring.thr[i] = live.thr; ring.brk[i] = live.brk; ring.btn[i] = live.btn;
    ring.head = (i + 1) % CAP; if (ring.n < CAP) ring.n++;
    dirty = true;
  }
  setInterval(sample, 1000 / RATE);

  /* ---- raw capture: every frame the wheel makes comes down its own channel (/api/live) with the time it was made, and goes into the log as it is,
     so the lines are not stairs. Settings > Display > Drive capture only limits how often a sample is taken (0 = every frame, else 50-500 ms). */
  const CAPTURE = [0, 50, 100, 300, 500];
  capMs = +store('driveCapture', '0'); if (!CAPTURE.includes(capMs)) capMs = 0;
  const gapMs = () => Math.max(250, capMs * 2.5);                              // a longer silence than this breaks the line (the controls were stopped)
  let es = null;
  function onLive(msg) {
    const rows = msg.s; if (!rows || !rows.length) return;
    const now = performance.now(), half = Math.max(1, S ? S.half : 90);
    lastLiveAt = now; live.run = true;
    let prev = ring.n ? ring.t[at(ring.n - 1)] : -1e9;
    // the wheel's own angle has the opposite sign to what the panel draws (carbon_dashboard.shown_angle negates it too), so it is flipped here
    for (const r of rows) {                                                   // [time ms, angle, throttle, brake, button mask, game steering, game throttle, game brake]
      let t = now - (msg.n - r[0]); if (t <= prev) t = prev + .01; prev = t;
      const i = ring.head;
      ring.t[i] = t; ring.hand[i] = clamp(-r[1] / half, -1, 1); ring.steer[i] = r[5]; ring.thr[i] = r[6]; ring.brk[i] = r[7]; ring.btn[i] = r[4] >>> 0;
      ring.head = (i + 1) % CAP; if (ring.n < CAP) ring.n++;
    }
    const r = rows[rows.length - 1];
    Object.assign(target, { angle: -r[1], throttle: r[2], brake: r[3], steer: r[5], gThrottle: r[6], gBrake: r[7] });
    liveMask = r[4] >>> 0; paintButtons();
    dirty = true; settle = true;
  }
  function openLive() {
    if (es) es.close();
    es = new EventSource(base + '/api/live?ms=' + capMs);                       // the browser reconnects by itself if it drops
    es.onmessage = e => { try { onLive(JSON.parse(e.data)); } catch (err) { console.error(err); } };
  }
  window.setDriveCapture = v => { capMs = +v; keep('driveCapture', String(capMs)); dirty = true; openLive(); };
  window.driveCapture = () => capMs;
  openLive();

  const cv = $('#logCanvas'), g = cv.getContext('2d');
  let cw = 0, ch = 0, dpr = 1;
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || '#999';
  function fit() {
    const r = cv.getBoundingClientRect();
    dpr = window.devicePixelRatio || 1;
    cw = Math.max(1, Math.round(r.width)); ch = Math.max(1, Math.round(r.height));
    if (cv.width !== Math.round(cw * dpr) || cv.height !== Math.round(ch * dpr)) { cv.width = Math.round(cw * dpr); cv.height = Math.round(ch * dpr); }
    dirty = true;
  }
  if (window.ResizeObserver) new ResizeObserver(fit).observe(cv); else window.addEventListener('resize', fit);

  const setWin = v => { winSec = v; keep('logWindow', v); setSeg($('#logWin'), String(v)); dirty = true; };
  setSeg($('#logWin'), String(winSec));
  $('#logWin').addEventListener('click', e => { const b = e.target.closest('button[data-v]'); if (b) setWin(+b.dataset.v); });
  setSw($('#logHands'), showHands);
  $('#logHands').addEventListener('click', () => { showHands = !showHands; keep('logHands', showHands ? '1' : '0'); setSw($('#logHands'), showHands); dirty = true; });
  $('#logPause').addEventListener('click', () => {
    frozen = !frozen; if (frozen) viewEnd = performance.now();
    setText($('#logPause'), frozen ? 'Resume graph' : 'Pause graph'); $('#logPause').classList.toggle('warn', frozen); dirty = true;
  });
  /* Decoupled: steering has its own lane above the pedals. Coupled: one graph, the steering line drawn inside the pedals' lane, its scale on the right. */
  let coupled = store('logLayout', 'decoupled') === 'coupled';
  window.setLogLayout = v => { coupled = v === 'coupled'; dirty = true; };
  const plotBox = () => { const l = 46, r = coupled ? 46 : 14; return { x0: l, x1: cw - r, wpx: Math.max(10, cw - l - r) }; };
  cv.addEventListener('pointermove', e => {
    const b = cv.getBoundingClientRect(); hoverX = e.clientX - b.left; dirty = true;
    if (drag) { const px = plotBox(); viewEnd = clamp(drag.end - (hoverX - drag.x) / px.wpx * winSec * 1000, minEnd(), drag.live); }
  });
  cv.addEventListener('pointerleave', () => { hoverX = null; dirty = true; });
  cv.addEventListener('pointerdown', e => { if (!frozen) return; cv.setPointerCapture(e.pointerId); drag = { x: e.clientX - cv.getBoundingClientRect().left, end: viewEnd, live: performance.now() }; cv.style.cursor = 'grabbing'; });
  cv.addEventListener('pointerup', () => { drag = null; cv.style.cursor = ''; });
  function minEnd() { return ring.n ? ring.t[at(0)] + winSec * 1000 * .5 : performance.now(); }

  function nearest(ts) {                                                       // the sample closest to a time, or -1
    let lo = 0, hi = ring.n - 1;
    if (hi < 0) return -1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (ring.t[at(mid)] < ts) lo = mid + 1; else hi = mid; }
    if (lo > 0 && Math.abs(ring.t[at(lo - 1)] - ts) < Math.abs(ring.t[at(lo)] - ts)) lo--;
    return Math.abs(ring.t[at(lo)] - ts) < 400 ? at(lo) : -1;
  }
  const pctTxt = v => Math.round(clamp(v, 0, 1) * 100) + '%';
  const sgn = v => (v > 0.005 ? '+' : '') + Math.round(v * 100);

  function draw() {
    const now = frozen ? viewEnd : performance.now(), span = winSec * 1000, t0 = now - span;
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, cw, ch);
    const { x0, x1, wpx } = plotBox(), top = 10, axisH = 22, stripH = 20, gap = 18, laneGap = 32;               // laneGap: room for the steering "-100" and pedals "100" labels between the lanes
    const usable = ch - top - axisH - stripH - gap - (coupled ? 0 : laneGap);
    const sH = coupled ? Math.max(70, usable) : Math.max(40, usable * .58), pH = coupled ? sH : Math.max(30, usable - sH);
    const sY0 = top, sY1 = top + sH, pY0 = coupled ? sY0 : sY1 + laneGap, pY1 = pY0 + pH, bY0 = pY1 + gap, bY1 = bY0 + stripH;
    const xOf = ts => x0 + (ts - t0) / span * wpx;
    const line = css('--line2'), dim = css('--dim'), white = css('--white'), silver = css('--silver'), go = css('--go'), stop = css('--stop');
    g.font = '600 10px ' + (css('--f-semi') || 'sans-serif'); g.textBaseline = 'middle';
    // lane frames and grid
    const lane = (y0, y1, rows, labels, side) => {
      if (side !== 'right') { g.fillStyle = 'rgba(255,255,255,.015)'; g.fillRect(x0, y0, wpx, y1 - y0); }
      g.lineWidth = 1;
      rows.forEach((f, i) => {
        const y = Math.round(y0 + (y1 - y0) * f) + .5;
        if (side !== 'right') {
          g.strokeStyle = (f === .5 && labels.centre) || f === 1 && !labels.centre ? 'rgba(174,183,196,.28)' : 'rgba(174,183,196,.1)';
          g.setLineDash(f === .5 && labels.centre ? [4, 5] : []); g.beginPath(); g.moveTo(x0, y); g.lineTo(x1, y); g.stroke(); g.setLineDash([]);
        }
        g.fillStyle = dim; g.textAlign = side === 'right' ? 'left' : 'right'; g.fillText(labels.text[i], side === 'right' ? x1 + 8 : x0 - 8, y + (labels.nudge ? labels.nudge[i] : 0));
      });
    };
    if (coupled) {
      lane(sY0, sY1, [0, .5, 1], { centre: true, text: ['100', '50', '0'] });                      // pedals, left
      lane(sY0, sY1, [0, .5, 1], { centre: true, text: ['+100', '0', '−100'] }, 'right');         // steering, right
    } else {
      lane(sY0, sY1, [0, .5, 1], { centre: true, text: ['+100', '0', '−100'], nudge: [0, 0, -7] });       // inner end labels nudged away from the gap so they never touch
      lane(pY0, pY1, [0, .5, 1], { centre: false, text: ['100', '50', '0'], nudge: [7, 0, 0] });
    }
    // time grid
    const step = winSec <= 10 ? 1 : winSec <= 30 ? 5 : 10;
    g.textAlign = 'center';
    for (let k = 0; k * step <= winSec; k++) {
      const x = Math.round(x1 - k * step / winSec * wpx) + .5;
      g.strokeStyle = 'rgba(174,183,196,.08)'; g.beginPath(); g.moveTo(x, sY0); g.lineTo(x, pY1); g.stroke();
      g.fillStyle = dim; g.fillText(k === 0 ? (frozen ? 'end' : 'now') : '−' + k * step + ' s', x, bY1 + 12);
    }
    // the traces
    const ys = v => sY0 + (1 - (clamp(v, -1, 1) + 1) / 2) * (sY1 - sY0), yp = v => pY1 - clamp(v, 0, 1) * (pY1 - pY0);
    let first = 0; { let lo = 0, hi = ring.n; while (lo < hi) { const m = (lo + hi) >> 1; if (ring.t[at(m)] < t0 - 200) lo = m + 1; else hi = m; } first = lo; }
    const runs = (key, yOf) => {                                               // the samples in view as runs of points (a gap in the recording breaks the line)
      const out = []; let cur = null, prevT = 0;
      for (let i = first; i < ring.n; i++) {
        const k = at(i), ts = ring.t[k]; if (ts > now + 50) break;
        const pt = [clamp(xOf(ts), x0 - 2, x1 + 2), yOf(ring[key][k])];
        if (!cur || ts - prevT > gapMs()) { cur = [pt]; out.push(cur); } else cur.push(pt);
        prevT = ts;
      }
      return out;
    };
    const series = (key, yOf, color, width, dash, fillTo) => {
      runs(key, yOf).forEach(run => {
        const trace = () => { g.beginPath(); run.forEach((p, i) => (i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); };
        if (fillTo != null) {
          trace(); g.lineTo(run[run.length - 1][0], fillTo); g.lineTo(run[0][0], fillTo); g.closePath();
          g.save(); g.globalAlpha = .18; g.fillStyle = color; g.fill(); g.restore();
        }
        trace(); g.strokeStyle = color; g.lineWidth = width; g.lineJoin = 'round'; g.setLineDash(dash || []); g.stroke(); g.setLineDash([]);
      });
    };
    g.save(); g.beginPath(); g.rect(x0, sY0 - 2, wpx + 2, pY1 - sY0 + 4); g.clip();
    series('brk', yp, stop, 2, null, coupled ? null : pY1); series('thr', yp, go, 2, null, coupled ? null : pY1);
    if (showHands) series('hand', ys, silver, 1.6, [5, 5]);
    series('steer', ys, white, 2.4);
    g.restore();
    // button presses: a pill from press to release, with its number when it fits
    g.fillStyle = 'rgba(255,255,255,.02)'; g.fillRect(x0, bY0, wpx, stripH);
    const open = new Array(32).fill(-1); let row = 0;
    const pill = (n, ta, tb) => {
      const xa = clamp(xOf(ta), x0, x1), xb = clamp(xOf(tb), x0, x1); if (xb < x0 || xa > x1) return;
      const w = Math.max(3, xb - xa), y = bY0 + 2 + (n % 2) * 0 , h = stripH - 4;
      g.fillStyle = 'rgba(241,243,246,.85)'; g.beginPath(); g.roundRect ? g.roundRect(xa, y, w, h, 4) : g.rect(xa, y, w, h); g.fill();
      if (w > 17) { g.fillStyle = '#0A0B0D'; g.textAlign = 'center'; g.fillText(String(n + 1), xa + w / 2, y + h / 2 + .5); }
    };
    let lastBtn = 0, lastTs = 0;
    for (let i = first; i < ring.n; i++) {
      const k = at(i), ts = ring.t[k]; if (ts > now + 50) break;
      const m = ring.btn[k], gapBreak = ts - lastTs > gapMs() && i > first;
      if (m === lastBtn && !gapBreak && i > first) { lastTs = ts; continue; }       // nothing changed since the last sample
      for (let b = 0; b < 32; b++) {
        const on = (m >>> b) & 1;
        if (gapBreak && open[b] >= 0) { pill(b, open[b], lastTs); open[b] = -1; }
        if (on && open[b] < 0) open[b] = ts; else if (!on && open[b] >= 0) { pill(b, open[b], ts); open[b] = -1; }
      }
      lastBtn = m; lastTs = ts;
    }
    for (let b = 0; b < 32; b++) if (open[b] >= 0) pill(b, open[b], Math.min(now, lastTs + 40));
    g.fillStyle = dim; g.textAlign = 'right'; g.fillText('BTN', x0 - 8, bY0 + stripH / 2);
    // the cursor and the numbers: at the pointer when there is one, else now
    let idx = -1, when = '';
    if (hoverX != null && hoverX >= x0 && hoverX <= x1) {
      const ts = t0 + (hoverX - x0) / wpx * span; idx = nearest(ts);
      g.strokeStyle = 'rgba(241,243,246,.45)'; g.lineWidth = 1; g.beginPath(); g.moveTo(Math.round(hoverX) + .5, sY0); g.lineTo(Math.round(hoverX) + .5, bY1); g.stroke();
      when = `at −${Math.max(0, (now - ts) / 1000).toFixed(1)} s`;
    } else if (ring.n) { idx = frozen ? nearest(now) : at(ring.n - 1); when = frozen ? 'frozen' : ''; }
    const v = idx >= 0 ? { hand: ring.hand[idx], steer: ring.steer[idx], thr: ring.thr[idx], brk: ring.brk[idx] } : { hand: 0, steer: 0, thr: 0, brk: 0 };
    setText($('#lgSteer'), sgn(v.steer)); setText($('#lgThr'), pctTxt(v.thr)); setText($('#lgBrk'), pctTxt(v.brk)); setText($('#lgHands'), sgn(v.hand));
    $('#lgHandsWrap').hidden = !showHands; setText($('#lgWhen'), when);
    const recent = ring.n && performance.now() - ring.t[at(ring.n - 1)] < 2500;
    $('#logEmpty').hidden = !!(live.run || recent || frozen);
    if (frozen) { g.fillStyle = 'rgba(255,178,36,.9)'; g.textAlign = 'left'; g.fillText('FROZEN · drag to look back', x0 + 8, sY0 + 10); }
  }
  function logTick(t) {
    if (!(dirty || live.run) || t - lastDraw < 14) return;
    lastDraw = t; dirty = false; if (!cw) fit(); draw();
  }

  /* everything eases toward the newest state at the screen's own rate, and paints only while it is still moving */
  let last = performance.now();
  function frame(t) {
    const dt = Math.min(.1, (t - last) / 1000); last = t;
    const k = liveFresh() && capMs === 0 ? 1 : 1 - Math.exp(-dt * 24);          // raw capture: no easing, the gauge shows each frame as it is
    let moving = false;
    for (const key of Object.keys(target)) {
      const d = target[key] - shown[key];
      if (Math.abs(d) > 1e-3) { shown[key] += d * k; moving = true; if (Math.abs(target[key] - shown[key]) <= 1e-3) shown[key] = target[key]; }
    }
    if (S && currentPage === 'drive' && (moving || settle)) { paint(); settle = moving; }
    if (S && currentPage === 'drive') logTick(t);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  /* the Feel page and the Wheel page read the eased angle too */
  window.easedAngle = () => shown.angle;

  Pages.drive = { render, enter() { settle = true; dirty = true; setTimeout(fit, 0); } };
})();
