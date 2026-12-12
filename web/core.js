'use strict';
/* The shared part of the web window. The Python app owns every value; the page draws what it is told and sends clicks back as the same
   action strings the panel always used ('recenter', 'set:wheel_visible:0', 'inc:tilt:1', 'nav:feel'). State arrives over server-sent events.

   Markup conventions (so a page needs no wiring of its own for ordinary controls):
     data-act="<action>"           any element: a click sends that action
     data-tog="<key>"              a switch for a true/false setting      (sends tog:<key>)
     data-set="<key>" + buttons    a segmented choice                     (sends set:<key>:<value of the button's data-v>)
     data-inc="<key>"              a [-] value [+] stepper                (sends inc:<key>:-1 / 1)
     data-meter="<name>"           a [-] ticks [+] meter                  (sends seg:<name>:<i> / inc:<key>:-1 / 1)
     data-move="x:1"               a position key                         (sends off:x:<1 or 5 cm>)
     data-en="<key>"               a row that dims while that setting is switched off                                               */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const NS = 'http://www.w3.org/2000/svg';
const base = location.pathname.replace(/\/+$/, '');
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
let S = null;                                           // the newest state from the app
const Pages = {};                                       // page name -> { enter(), render(s) }
const hooks = [];                                       // functions called with every new state, after the page's own

const send = action => fetch(base + '/api/action', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action }) }).catch(() => {});
const go = (page) => send('nav:' + page);               // the app owns which page is open; the state that comes back shows it

/* what each stepper shows for a setting (the app stores metres, fractions and half-ranges; people read cm, % and lock-to-lock) */
const FMT = {
  wheel_width: v => Math.round(v * 100), spawn_distance: v => Math.round(v * 100), spawn_drop: v => Math.round(v * 100),
  wheel_opacity: v => Math.round(v * 100), steering_range: v => Math.round(v * 2), model_scale: v => Math.round(v), rev_glow: v => Math.round(v), rev_bloom: v => Math.round(v),
  tilt: v => +(+v).toFixed(1), yaw: v => +(+v).toFixed(1), model_roll: v => +(+v).toFixed(1), wheel_damping: v => Math.round(v)
};
const showValue = (key, v) => (FMT[key] || (x => x))(v);

/* ---------- small builders ---------- */
function led(el, state) { const c = 'led' + (state ? ' ' + state : ''); if (el && el.className !== c) el.className = c; }
function setText(el, t) { if (el && el.textContent !== t) el.textContent = t; }
function setHTML(el, h) { if (el && el.__h !== h) { el.__h = h; el.innerHTML = h; } }
function setSeg(el, value) {
  const btns = $$('button', el);
  el.style.setProperty('--n', btns.length);
  btns.forEach((b, i) => {
    const on = b.dataset.v === String(value);
    if (b.getAttribute('aria-pressed') !== String(on)) b.setAttribute('aria-pressed', on);
    if (on) el.style.setProperty('--i', i);
  });
}
function setSw(el, on) { const v = String(!!on); if (el.getAttribute('aria-checked') !== v) el.setAttribute('aria-checked', v); }
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/* ---------- toasts ---------- */
function toast(msg, state = 'go') {
  const t = document.createElement('div');
  t.className = 'toast';
  t.innerHTML = `<i class="led ${state}"></i><span></span>`;
  t.querySelector('span').textContent = msg;
  $('#toasts').appendChild(t);
  while ($('#toasts').children.length > 4) $('#toasts').firstChild.remove();
  setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 320); }, 2600);
}

/* ---------- generic controls ---------- */
function buildMeter(el) {
  el.innerHTML = '<button class="mb" data-d="-1" aria-label="Less">−</button><div class="ticks" role="slider" tabindex="0"></div><button class="mb" data-d="1" aria-label="More">+</button><output class="mv"></output>';
}
/* what a meter's value reads as: the settings are fractions (shown as %), except Weight which is already 0-100 */
const METER_VALUE = { wheel_inertia: v => Math.round(v) + '%' };
const meterValue = (key, v) => (METER_VALUE[key] || (x => Math.round(x * 100) + '%'))(v);
function buildStepper(el) {
  el.innerHTML = '<button class="mb" data-d="-1" aria-label="Less">−</button><output></output><button class="mb" data-d="1" aria-label="More">+</button>';
}
function initControls() {
  $$('.meter[data-meter]').forEach(buildMeter);
  $$('.stp[data-inc]').forEach(buildStepper);
  document.addEventListener('click', e => {
    const t = e.target;
    const meter = t.closest('.meter[data-meter]');
    if (meter && S) {
      const info = S.s.meters[meter.dataset.meter], key = info.key;
      const mb = t.closest('.mb');
      if (mb) return send(`inc:${key}:${mb.dataset.d}`);
      const ticks = t.closest('.ticks');
      if (ticks) { const r = ticks.getBoundingClientRect(); return send(`seg:${meter.dataset.meter}:${clamp(Math.floor((e.clientX - r.left) / r.width * info.count), 0, info.count - 1)}`); }
      return;
    }
    const stp = t.closest('.stp[data-inc]');
    if (stp) { const mb = t.closest('.mb'); if (mb) send(`inc:${stp.dataset.inc}:${mb.dataset.d}`); return; }
    const mv = t.closest('[data-move]');
    if (mv && S) { const [axis, dir] = mv.dataset.move.split(':'); return send(`off:${axis}:${(+dir) * (S.ui.step || 1)}`); }
    const tog = t.closest('[data-tog]');
    if (tog) return send('tog:' + tog.dataset.tog);
    const seg = t.closest('.seg[data-set] button[data-v]');
    if (seg) return send(`set:${seg.closest('.seg').dataset.set}:${seg.dataset.v}`);
    const act = t.closest('[data-act]');
    if (act && !act.disabled && act.getAttribute('aria-disabled') !== 'true') {
      const a = act.dataset.act;
      if (a === 'palette:open') return Dialogs.openPalette();
      send(a);
    }
  });
  document.addEventListener('keydown', e => {
    const t = e.target;
    if (t.matches && t.matches('.meter .ticks') && S) {
      const meter = t.closest('.meter'), info = S.s.meters[meter.dataset.meter];
      const d = (e.key === 'ArrowRight' || e.key === 'ArrowUp') ? 1 : (e.key === 'ArrowLeft' || e.key === 'ArrowDown') ? -1 : 0;
      if (d) { send(`inc:${info.key}:${d}`); e.preventDefault(); }
    }
  });
}

function syncControls(s) {
  const v = s.s;
  $$('.sw[data-tog]').forEach(el => setSw(el, v[el.dataset.tog]));
  $$('.seg[data-set]').forEach(el => { const val = v[el.dataset.set]; setSeg(el, typeof val === 'boolean' ? (val ? '1' : '0') : val); });
  $$('.stp[data-inc]').forEach(el => {
    const key = el.dataset.inc, out = $('output', el);
    const h = `${showValue(key, v[key])}<small>${el.dataset.unit || ''}</small>`;
    if (out.__h !== h) { out.__h = h; out.innerHTML = h; }
  });
  $$('.meter[data-meter]').forEach(el => {
    const info = v.meters[el.dataset.meter], ticks = $('.ticks', el);
    if (ticks.children.length !== info.count) { ticks.innerHTML = ''; for (let i = 0; i < info.count; i++) ticks.appendChild(document.createElement('i')); }
    [...ticks.children].forEach((t, i) => { const c = (i < info.lit ? 'on' : '') + (i === info.lit - 1 ? ' last' : ''); if (t.className !== c) t.className = c; });
    const mv = $('.mv', el);
    if (mv && info.key in v) setText(mv, meterValue(info.key, v[info.key]));
  });
  $$('[data-en]').forEach(el => el.classList.toggle('dis', v.en[el.dataset.en] === false));
}

/* ---------- pages ---------- */
const PAGE_NAMES = ['drive', 'wheel', 'feel', 'buttons', 'setup', 'help'];
let helpOn = false, serverPage = null;                  // Help is only in the window: the app does not know about it, so the window remembers it is open
let currentPage = null;
function showPage(p) {
  if (!PAGE_NAMES.includes(p)) p = 'drive';
  if (p === currentPage) return;
  const prev = currentPage;
  currentPage = p;
  $$('.page').forEach(sec => {
    const on = sec.dataset.page === p;
    if (on && sec.hidden) { sec.hidden = false; sec.style.animation = 'none'; void sec.offsetWidth; sec.style.animation = ''; }
    else if (!on) sec.hidden = true;
  });
  $$('#nav a').forEach(a => { if (a.dataset.p === p) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  placeNav();
  if (prev) $('#main').scrollTop = 0;
  Dialogs.closeMenus();
  if (Pages[p] && Pages[p].enter) Pages[p].enter();
}
function placeNav() { const a = $(`#nav a[data-p="${currentPage}"]`); if (a) $('#navInd').style.transform = `translateY(${a.offsetTop}px)`; }
window.addEventListener('resize', placeNav);

function initNav() {
  $$('#nav a, a.chip[href^="#"]').forEach(a => a.addEventListener('click', e => {
    e.preventDefault();
    const p = a.getAttribute('href').slice(1);
    if (PAGE_NAMES.includes(p)) navTo(p);
  }));
}
/* every way of moving to a page goes through here, so Help (which the app never hears of) is left cleanly */
function navTo(p) {
  if (p === 'help') { helpOn = true; showPage('help'); return; }
  const leaving = helpOn;
  go(p);
  if (leaving && p === serverPage) { helpOn = false; showPage(p); if (S && Pages[p] && Pages[p].render) Pages[p].render(S); }     // the app is already there: no new state will say so
}
window.navTo = navTo;

/* ---------- chrome: the title bar, the rail footer, display options, toasts ---------- */
let lastMsg = '';
function renderChrome(s) {
  led($('#tL'), s.tele.l); led($('#tR'), s.tele.r); led($('#tOut'), s.tele.out); led($('#tGame'), s.tele.forces);
  setText($('#tOutTxt'), s.tele.out_name);
  setText($('#tGameTxt'), 'Forces');
  describeDot($('#tL'), 'Left hand', s.tele.l === 'go' ? 'tracked' : s.run ? 'not tracked' : 'controls stopped');
  describeDot($('#tR'), 'Right hand', s.tele.r === 'go' ? 'tracked' : s.run ? 'not tracked' : 'controls stopped');
  describeDot($('#tOut'), `${s.tele.out_name} output`, s.tele.out === 'go' ? 'on' : s.tele.out === 'warn' ? 'paused' : 'off');
  describeDot($('#tGame'), 'Game forces', s.tele.forces === 'go' ? 'on' : 'off');
  setText($('#profileName'), s.profiles ? s.profiles.active : s.profile);
  noteSaved(s);
  const app = $('#app');
  app.classList.toggle('shapes', s.s.status_style === 'shape');
  app.classList.toggle('large', s.s.desktop_text === 'large');
  app.classList.toggle('extra', s.s.desktop_text === 'extra');
  app.classList.toggle('calm', calm());
  const demo = $('#demoBtn'); demo.classList.toggle('on', !!s.demo); demo.setAttribute('aria-pressed', String(!!s.demo));
  if (s.msg && s.msg !== lastMsg) toast(s.msg, /could not|failed|error|need/i.test(s.msg) ? 'warn' : 'go');
  lastMsg = s.msg;
}
function describeDot(el, what, state) { const t = `${what}: ${state}`; if (el && el.title !== t) { el.title = t; el.setAttribute('aria-label', t); if (el.parentElement) el.parentElement.title = t; } }
/* the rail's plate: only there while a setting is being saved, then it fades out (no fade in calm mode) */
let saveSig = null, saveT1 = 0, saveT2 = 0;
function showSave(text, state, hideAfter) {
  const row = $('#saveRow'); if (!row) return;
  clearTimeout(saveT1); clearTimeout(saveT2);
  setText($('#saveTxt'), text); led($('#saveLed'), state);
  describeDot($('#saveLed'), 'Settings', text.replace('…', ''));
  row.hidden = false; row.classList.remove('fade');
  if (hideAfter) saveT1 = setTimeout(() => {
    if (calm()) { row.hidden = true; return; }
    row.classList.add('fade'); saveT2 = setTimeout(() => { row.hidden = true; row.classList.remove('fade'); }, 400);
  }, hideAfter);
}
function noteSaved(s) {
  const sig = JSON.stringify(s.s);
  if (saveSig !== null && sig !== saveSig) { showSave('Saving…', 'warn', 0); clearTimeout(saveT1); saveT1 = setTimeout(() => showSave('Saved', 'go', 1800), 350); }
  saveSig = sig;
}
const calm = () => { try { return localStorage.getItem('airstint.calm') === '1'; } catch (e) { return false; } };

/* ---------- the state comes in ---------- */
function onState(s) {
  if (!s) return;
  S = s;
  if (helpOn && s.ui.page !== serverPage) helpOn = false;                 // the app moved to another page (a button, Ctrl K): leave Help
  serverPage = s.ui.page;
  showPage(helpOn ? 'help' : s.ui.page);
  renderChrome(s);
  syncControls(s);
  const page = Pages[currentPage];
  if (page && page.render) page.render(s);
  hooks.forEach(h => h(s));
}

function connect() {
  const es = new EventSource(base + '/api/events');
  es.onmessage = e => { try { onState(JSON.parse(e.data)); } catch (err) { console.error(err); } };
  es.onerror = () => showSave('Reconnecting to AIRSTINT...', 'warn', 0);
}
