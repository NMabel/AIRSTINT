/* Headset-only helpers: does nothing unless the page was opened with ?vr=1 (html.vr).
   The laser sends only move/down/up (no wheel, no keyboard, no reliable drag), so every drag or key gesture gets a button here.
   Nothing in the other web files is edited: each helper reaches the feature through its public API or synthetic DOM events. */
(function () {
  if (!document.documentElement.classList.contains('vr')) return;
  const $ = (s, r) => (r || document).querySelector(s);
  const shown = el => !!el && !el.hidden && el.getClientRects().length > 0;
  const mk = (cls, id, host, items) => {
    const g = document.createElement('div'); g.className = 'vr-helper ' + cls; g.id = id;
    items.forEach(([label, title, fn, k]) => {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'btn vr-h-btn'; b.textContent = label; b.title = title; b.setAttribute('aria-label', title);
      if (k) b.dataset.k = k;
      b.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); fn(b); });
      g.appendChild(b);
    });
    host.appendChild(g); return g;
  };
  /* a synthetic pointer: type, target, position (the page's own handlers read clientX/Y, buttons, pointerId) */
  const fire = (target, type, x, y, extra) => target.dispatchEvent(new PointerEvent(type, Object.assign({ bubbles: true, cancelable: true, composed: true, pointerId: 77, pointerType: 'mouse', isPrimary: true, button: 0, buttons: type === 'pointerup' ? 0 : 1, clientX: x, clientY: y, view: window }, extra)));
  /* run a press-move-release; setPointerCapture is refused for a pointer that is not real, so it is muted while the drag is sent */
  function drag(target, move, x0, y0, dx, dy, steps) {
    const saved = Object.getOwnPropertyDescriptor(target, 'setPointerCapture');
    target.setPointerCapture = () => {};
    try {
      fire(target, 'pointerdown', x0, y0);
      for (let i = 1; i <= steps; i++) fire(move, 'pointermove', x0 + dx * i / steps, y0 + dy * i / steps);
      fire(move, 'pointerup', x0 + dx, y0 + dy);
    } finally { if (saved) Object.defineProperty(target, 'setPointerCapture', saved); else delete target.setPointerCapture; }
  }
  const centre = el => { const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };

  /* 1. 3D wheel: front and top use WheelView.view (public); turning left/right is a synthetic drag on the canvas, because the OrbitControls instance is private to viewer.js */
  function orbit(dx) {
    const cv = [...document.querySelectorAll('.viewport canvas')].find(c => c.style.visibility === 'visible' && c.getClientRects().length);
    if (!cv) return;
    const r = cv.getBoundingClientRect(), x = r.left + r.width / 2 - dx / 2, y = r.top + r.height * 0.8;   // low on the canvas, away from any part that a click would pick
    drag(cv, cv, x, y, dx, 0, 6);
  }
  function wheelGroup(host) {
    if ($('#vrWheelOrbit', host)) return;
    mk('vr-orbit', 'vrWheelOrbit', host, [
      ['↺', 'Turn the wheel left', () => orbit(-110)],
      ['↻', 'Turn the wheel right', () => orbit(110)],
      ['Front', 'Front view', () => window.WheelView && WheelView.view('front')],
      ['Top', 'Top view', () => window.WheelView && WheelView.view('top')]
    ]);
  }

  /* 2. Response curve handles: the same pointerdown/move/up the drag sends, moved a small step (0.05 of the curve box) */
  function nudge(k, dx, dy) {
    const gz = $('#gizmos'), svg = $('#curve'), g = gz && gz.querySelector('.handle[data-side="1"][data-k="' + k + '"]'); if (!g || !svg) return;
    const m = svg.getScreenCTM(); if (!m) return;
    const vb = svg.viewBox.baseVal, dead = (window.S && S.s && S.s.deadzone) || 0;
    const kx = g.querySelector('.core') || g, [x, y] = centre(kx);
    const W = vb.width - 52, H = (vb.height - 46) / 2;                              // feel.js layout(): W = vw - 2*26, H = (vh - 46) / 2
    const px = dx * 0.05 * (W / 2) * (1 - dead) * m.a, py = -dy * 0.05 * H * m.d;
    drag(kx, window, x, y, px, py, 3);
  }
  function curveGroup(host) {
    if ($('#vrCurveNudge', host)) return;
    const g = mk('vr-nudge', 'vrCurveNudge', host, []);
    [0, 1].forEach(k => {
      const row = document.createElement('div'); row.className = 'vr-row';
      const lab = document.createElement('span'); lab.className = 'vr-lab'; lab.textContent = k ? 'Handle 2 (end)' : 'Handle 1 (centre)'; row.appendChild(lab);
      [['←', 'left', -1, 0], ['→', 'right', 1, 0], ['↓', 'down', 0, -1], ['↑', 'up', 0, 1]].forEach(([t, n, dx, dy]) => {
        const b = document.createElement('button'); b.type = 'button'; b.className = 'btn vr-h-btn'; b.textContent = t; b.setAttribute('aria-label', 'Handle ' + (k + 1) + ' ' + n);
        b.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); nudge(k, dx, dy); });
        row.appendChild(b);
      });
      g.appendChild(row);
    });
  }

  /* 3. Drive graph look-back: the pointer pan drive.js does while the graph is frozen, in one-second steps */
  function look(dir) {
    const cv = $('#logCanvas'); if (!cv || !$('#logPause.warn')) return;
    const w = $('#logWin [aria-pressed="true"]'), win = (w && +w.dataset.v) || 10;
    const wpx = Math.max(10, cv.clientWidth - 60), step = wpx / win;                 // px for one second (plot is about the canvas minus its 46 + 14 px margins)
    const r = cv.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    drag(cv, cv, x, y, dir * step, 0, 2);
  }
  function lookGroup(host) {
    if ($('#vrLookBack', host)) return;
    mk('vr-look', 'vrLookBack', host, [['◀ Back 1 s', 'Look 1 second further back', () => look(1)], ['Forward 1 s ▶', 'Look 1 second forward', () => look(-1)]]);
  }

  /* 4. Ctrl K search: the button opens the palette (the Ctrl K key event) and a pager lists every entry, 6 to a page, reachable by click */
  let entries = null, page = 0, pal = null;
  const PER = 6;
  function paletteEntries() {
    if (entries) return Promise.resolve(entries);
    return fetch(((typeof base !== 'undefined' && base) || '') + '/api/palette').then(r => r.json()).then(l => (entries = l)).catch(() => (entries = []));
  }
  function pager(dialog) {
    if ($('.vr-pager', dialog)) return;
    const inp = $('input', dialog), ul = $('ul', dialog);
    const bar = document.createElement('div'); bar.className = 'vr-helper vr-pager'; bar.id = 'vrPalPager';
    bar.innerHTML = '<button type="button" class="btn vr-h-btn" data-k="prev">Prev</button><span class="vr-lab"></span><button type="button" class="btn vr-h-btn" data-k="next">Next</button>';
    const list = document.createElement('ul'); list.className = 'vr-pal-list'; list.setAttribute('role', 'listbox');
    ul.hidden = true; ul.after(list); list.after(bar);
    const draw = () => paletteEntries().then(all => {
      const words = (inp.value || '').toLowerCase().split(/\s+/).filter(Boolean);
      const hits = all.filter(([, label, group]) => words.every(w => (group + ' ' + label).toLowerCase().includes(w)));
      const pages = Math.max(1, Math.ceil(hits.length / PER)); page = Math.min(Math.max(0, page), pages - 1);
      list.innerHTML = '';
      hits.slice(page * PER, page * PER + PER).forEach(([id, label, group]) => {
        const li = document.createElement('li'); li.setAttribute('role', 'option'); li.dataset.id = id;
        const a = document.createElement('span'); a.textContent = label; const s = document.createElement('small'); s.textContent = group; li.append(a, s); list.appendChild(li);
      });
      if (!hits.length) list.innerHTML = '<li><span class="hint">Nothing matches</span></li>';
      $('.vr-lab', bar).textContent = 'Page ' + (page + 1) + ' of ' + pages;
      $('[data-k="prev"]', bar).disabled = page <= 0; $('[data-k="next"]', bar).disabled = page >= pages - 1;
    });
    list.addEventListener('click', e => { const li = e.target.closest('li[data-id]'); if (!li) return; send('palette:go:' + li.dataset.id); const sc = dialog.closest('.scrim'); if (sc) sc.click(); });
    bar.addEventListener('click', e => { const b = e.target.closest('button[data-k]'); if (!b || b.disabled) return; e.stopPropagation(); page += b.dataset.k === 'next' ? 1 : -1; draw(); });
    inp.addEventListener('input', () => { page = 0; draw(); });
    page = 0; draw();
  }
  function paletteHook() {
    document.addEventListener('click', e => {                                         // capture: runs before core.js sends palette:open, which the page itself cannot show
      const b = e.target.closest && e.target.closest('#searchBtn'); if (!b) return;
      e.stopImmediatePropagation(); e.preventDefault();
      if (!$('.pal')) document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true, cancelable: true }));
    }, true);
    new MutationObserver(() => { const d = $('.dialog.pal'); if (d && d !== pal) { pal = d; pager(d); } else if (!d) pal = null; }).observe(document.body, { childList: true, subtree: true });
  }

  /* where each group lives, and when it shows */
  function place() {
    document.querySelectorAll('.viewport').forEach(h => wheelGroup(h));
    document.querySelectorAll('.vr-orbit').forEach(g => { const c = g.parentElement.querySelector('canvas'); g.hidden = !shown(g.parentElement) || !c || c.style.visibility !== 'visible'; });
    const svg = $('#curve'); if (svg && svg.parentElement) { curveGroup(svg.parentElement); const g = $('#vrCurveNudge'); g.hidden = !shown(svg) || !$('#gizmos').children.length; }
    const cv = $('#logCanvas'); if (cv && cv.parentElement) { lookGroup(cv.parentElement); const g = $('#vrLookBack'); g.hidden = !shown(cv) || !$('#logPause.warn'); }
  }
  function start() { paletteHook(); place(); setInterval(place, 400); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
