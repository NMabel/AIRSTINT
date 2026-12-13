'use strict';
/* The startup intro, ported from src/brand_motion.py: same curves, timings and proportions (1280x720 design space).
   Plays once per app start. Never blocks loading. Click, Esc or Space skips. ?splash=<seconds> freezes it at that time (debug). */
const Splash = (() => {
  const DURATION = 3.0, SHEAR = 0.22, WORD_W = 528, WORD_H = 528 * 457 / 2048;
  const progress = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));
  const smooth = p => p * p * p * (p * (p * 6 - 15) + 10);
  const root = () => document.getElementById('splash');
  let raf = 0, t0 = 0, done = false, reduced = false;

  function stateAt(elapsed) {
    const t = Math.min(DURATION, Math.max(0, elapsed)), leaving = smooth(progress(t, 2.10, DURATION));
    return { opacity: 1 - leaving, scale: 1 - 0.018 * leaving, badge: smooth(progress(t, 0.04, 0.78)),
             word: smooth(progress(t, 0.30, 1.03)), sweep: smooth(progress(t, 0.78, 1.55)) };
  }
  function draw(elapsed) {
    const el = root(); if (!el) return;
    const st = stateAt(elapsed), stage = $('#spStage'), badge = $('#spBadge'), word = $('#spWord');
    const s = Math.min(innerWidth / 1280, innerHeight / 720), w = WORD_W, h = WORD_H;
    stage.style.transform = `scale(${s * st.scale})`;
    stage.style.opacity = elapsed <= 0 ? 0 : st.opacity;
    const e = st.badge;
    badge.style.opacity = e;
    badge.style.transform = `translateY(${12 * (1 - e)}px) scale(${0.95 + 0.05 * e})`;
    const r = st.word, edge = (w + h * SHEAR) * r;
    word.style.opacity = r > 0 ? 1 : 0;
    word.style.left = (512 + 16 * (1 - r)) + 'px';
    word.style.clipPath = `polygon(0 0,${edge}px 0,${edge - h * SHEAR}px ${h}px,0 ${h}px)`;
    const bar = $('#spBar'), sw = st.sweep;
    if (sw > 0 && sw < 1) {
      const x = -w * 0.3 + w * 1.6 * sw, band = Math.max(2, w * 0.065);
      bar.style.clipPath = `polygon(${x}px 0,${x + band}px 0,${x + band - h * SHEAR}px ${h}px,${x - h * SHEAR}px ${h}px)`;
    } else bar.style.clipPath = 'polygon(0 0,0 0,0 0)';
  }
  function finish(quick) {
    if (done) return; done = true; cancelAnimationFrame(raf);
    const el = root(); if (!el) return;
    document.removeEventListener('keydown', onKey, true);
    if (quick) { el.classList.add('sp-skip'); setTimeout(() => el.classList.add('sp-done'), 280); } else el.classList.add('sp-done');
  }
  const onKey = e => { if (e.key === 'Escape' || e.key === ' ' || e.key === 'Spacebar') { e.preventDefault(); e.stopPropagation(); finish(true); } };
  function tick(now) {
    if (done) return;
    const t = (now - t0) / 1000;
    if (reduced) {                                              // Reduce motion: a short static emblem fade, 0.5 s
      const k = Math.min(1, t / 0.5);
      draw(2.0); root().style.opacity = 1 - k * k; if (t >= 0.5) return finish(false);
    } else { draw(t); if (t >= DURATION) return finish(false); }
    raf = requestAnimationFrame(tick);
  }
  function start() {
    const el = root();
    if (!el || document.documentElement.classList.contains('vr') || !document.documentElement.classList.contains('splash-on')) return;   // the headset panel (?vr=1) has its own start-up animation
    reduced = calm();
    const m = /[?&]splash=([0-9.]+)/.exec(location.search);
    if (m) { draw(parseFloat(m[1])); return; }                  // debug: freeze at this time, no click-to-skip needed
    el.addEventListener('pointerdown', () => finish(true));
    document.addEventListener('keydown', onKey, true);
    draw(0); t0 = performance.now(); raf = requestAnimationFrame(tick);
  }
  /* each state tells us the saved choice: keep the early-paint mirror current, and cut the intro if it was switched off */
  let synced = false;
  function sync(s) {
    const on = !(s && s.s && s.s.intro === false);
    if (!synced) { synced = true; if (!on) finish(false); }
    try { localStorage.setItem('airstint.intro', on ? '1' : '0'); } catch (e) { /* mirror is only an optimisation */ }
  }
  return { start, sync, stateAt };
})();
hooks.push(Splash.sync);
