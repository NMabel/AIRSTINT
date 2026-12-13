'use strict';
/* Menus and dialogs: the profile menu, the preview (pretend states) menu, the Ctrl K search, first-time setup and the recenter countdown.
   Every one of them only sends the same action strings the pages do. */
const Dialogs = (() => {
  const app = $('#app');
  let demoOpen = false, palette = null, palEntries = [];

  /* Focus: a dialog or menu remembers the element that opened it, keeps Tab inside itself, and gives focus back when it goes away. */
  const openers = new WeakMap();
  const FOCUSABLE = 'button:not([disabled]),a[href],input:not([disabled]),select,textarea,[tabindex]:not([tabindex="-1"])';
  const remember = el => { const a = document.activeElement; if (a && a !== document.body) openers.set(el, a); };
  new MutationObserver(list => list.forEach(r => r.removedNodes.forEach(n => {
    const o = openers.get(n);
    if (o && o.isConnected && !$$('.scrim,.menu').length) o.focus();
  }))).observe(app, { childList: true });
  document.addEventListener('keydown', e => {
    if (e.key !== 'Tab') return;
    const layers = $$('.scrim .dialog,.menu');
    const box = layers[layers.length - 1];
    if (!box) return;
    const items = $$(FOCUSABLE, box).filter(x => x.offsetParent !== null);
    if (!items.length) { e.preventDefault(); return; }
    const first = items[0], last = items[items.length - 1];
    if (!box.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
    else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }, true);

  function closeMenus() { $$('.menu').forEach(m => m.remove()); demoOpen = false; }
  function openMenu(anchor, html, id) {
    closeMenus();
    const m = document.createElement('div'); m.className = 'menu'; m.setAttribute('role', 'menu'); m.id = id || ''; m.innerHTML = html;
    remember(m);
    app.appendChild(m);
    const r = anchor.getBoundingClientRect(), a = app.getBoundingClientRect();
    m.style.left = Math.max(8, Math.min(r.right - a.left - m.offsetWidth, a.width - m.offsetWidth - 8)) + 'px';
    if (anchor.id === 'profileBtn') m.style.left = Math.max(8, r.left - a.left) + 'px';
    m.style.top = (r.bottom - a.top + 6) + 'px';
    /* ArrowUp / ArrowDown move through the items of a menu (Home and End jump to the ends); Tab is kept inside by the trap above */
    m.addEventListener('keydown', e => {
      if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
      const items = $$(FOCUSABLE, m).filter(x => x.offsetParent !== null);
      if (!items.length) return;
      e.preventDefault();
      const at = items.indexOf(document.activeElement);
      const next = e.key === 'Home' ? 0 : e.key === 'End' ? items.length - 1
        : e.key === 'ArrowDown' ? (at + 1) % items.length : (at <= 0 ? items.length - 1 : at - 1);
      items[next].focus();
    });
    const f0 = $('button', m); if (f0) f0.focus();
    return m;
  }

  /* ---------- profile menu ---------- */
  $('#profileBtn').addEventListener('click', e => {
    e.stopPropagation();
    if (!S) return;
    const m = openMenu($('#profileBtn'), S.profiles.list.map(p => `<button role="menuitem" data-act="profile:use:${p.i}"><span>${esc(p.name)}</span><small>${p.active ? 'In use' : p.lock ? p.lock + '°' : ''}</small></button>`).join('') +
      '<hr><button role="menuitem" data-act="profile:new">New from current</button><button role="menuitem" data-act="profiles:0">Manage profiles</button>', 'profMenu');
    m.addEventListener('click', () => closeMenus());
  });

  /* ---------- preview menu ---------- */
  const DEMO = [['run', 'Controls running'], ['left', 'Left hand tracked'], ['right', 'Right hand tracked'], ['menu', 'VR menu open'], ['paused', 'Output paused'], ['driving', 'Simulated driving']];
  function demoHTML(d) {
    return `<div class="mrow"><span class="mock-note">Preview · nothing real changes</span></div>` +
      DEMO.map(([k, l]) => `<div class="mrow"><span>${l}</span><button class="sw" role="switch" aria-checked="${!!d[k]}" data-act="demo:${k}" aria-label="${l}"></button></div>`).join('') +
      '<hr><button role="menuitem" data-act="demo:close">End preview</button>';
  }
  $('#demoBtn').addEventListener('click', e => {
    e.stopPropagation();
    if (!S) return;
    if (demoOpen) { closeMenus(); return; }
    if (!S.demo) send('demo:open');
    const m = openMenu($('#demoBtn'), demoHTML(S.demo || {}), 'demoMenu');
    demoOpen = true;
    m.addEventListener('click', ev => { if (ev.target.closest('[data-act="demo:close"]')) closeMenus(); });
  });
  document.addEventListener('click', e => { if (!e.target.closest('.menu') && !e.target.closest('#profileBtn') && !e.target.closest('#demoBtn')) closeMenus(); });

  /* ---------- search palette ---------- */
  fetch(base + '/api/palette').then(r => r.json()).then(list => { palEntries = list; }).catch(() => {});
  function openPalette() {
    if (palette) return;
    const scrim = document.createElement('div'); scrim.className = 'scrim';
    scrim.innerHTML = '<div class="dialog pal" role="dialog" aria-modal="true" aria-label="Search actions"><input id="palIn" placeholder="Search pages, actions and settings" autocomplete="off" aria-label="Search"><ul role="listbox"></ul></div>';
    remember(scrim); app.appendChild(scrim); palette = scrim;
    const inp = $('#palIn', scrim), ul = $('ul', scrim); let act = 0, list = [];
    const close = () => { scrim.remove(); palette = null; };
    const draw = () => {
      const words = inp.value.toLowerCase().split(/\s+/).filter(Boolean);
      list = palEntries.filter(([, label, group]) => words.every(w => (group + ' ' + label).toLowerCase().includes(w))).slice(0, 8);
      act = Math.min(act, Math.max(0, list.length - 1));
      ul.innerHTML = list.length ? list.map((c, i) => `<li role="option" class="${i === act ? 'act' : ''}" data-i="${i}"><span>${esc(c[1])}</span><small>${esc(c[2])}</small></li>`).join('') : '<li><span class="hint">Nothing matches</span></li>';
    };
    const run = i => { if (list[i]) { send(`palette:go:${list[i][0]}`); close(); } };
    ul.addEventListener('click', e => { const li = e.target.closest('li[data-i]'); if (li) run(+li.dataset.i); });
    ul.addEventListener('mousemove', e => { const li = e.target.closest('li[data-i]'); if (li && act !== +li.dataset.i) { act = +li.dataset.i; draw(); } });
    inp.addEventListener('input', () => { act = 0; draw(); });
    inp.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown') { act = Math.min(list.length - 1, act + 1); draw(); e.preventDefault(); }
      if (e.key === 'ArrowUp') { act = Math.max(0, act - 1); draw(); e.preventDefault(); }
      if (e.key === 'Enter') run(act);
      if (e.key === 'Escape') close();
    });
    scrim.addEventListener('click', e => { if (e.target === scrim) close(); });
    draw(); inp.focus();
  }
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); if (palette) palette.remove(), palette = null; else openPalette(); }
    if (e.key === 'Escape') closeMenus();
  });

  /* ---------- first-time setup ---------- */
  let wiz = null, wizSig = '';
  function wizardBody(s) {
    const w = s.welcome, i = w.step;
    let ctl = '';
    if (i === 0) ctl = '<button class="btn primary" data-act="check">Check SteamVR</button>';
    else if (i === 1) ctl = `<div class="seg" style="--n:4;width:min(520px,100%)">${[['wheel', 'Wheel'], ['pad', 'Xbox pad'], ['both', 'Both'], ['off', 'None']].map(([k, l]) => `<button data-act="out:${k}" aria-pressed="${s.s.output === k}">${l}</button>`).join('')}</div><p class="hint" style="margin:0">Output changes apply when controls start.</p>`;
    else if (i === 2) ctl = s.run ? '<button class="btn primary" data-act="bindings">Open SteamVR bindings</button>' : '<button class="btn primary" data-act="start">Start controls</button>';
    else if (i === 3) ctl = ['Throttle', 'Brake'].map(n => `<div class="row" style="gap:14px"><span style="width:80px">${n}</span><div class="lv wide" style="flex:1"><i data-wiz="${n.toLowerCase()}" style="background:var(--${n === 'Throttle' ? 'go' : 'stop'})"></i></div></div>`).join('');
    else ctl = s.run ? (s.recenter ? '<button class="btn primary" data-act="cancel_recenter">Cancel recenter</button>' : '<button class="btn primary" data-act="recenter">Recenter</button>') : '<button class="btn primary" data-act="start">Start controls</button>';
    return `<div class="eyebrow">Step ${i + 1} of 5</div><h2 id="wizH">${esc(w.titles[i])}</h2><p class="hint" style="font-size:15px;margin:0;max-width:56ch">${esc(w.hints[i])}</p><div style="display:flex;flex-direction:column;gap:12px;margin-top:8px">${ctl}</div>`;
  }
  function renderWizard(s) {
    if (!s.welcome) { if (wiz) { wiz.remove(); wiz = null; wizSig = ''; } return; }
    const w = s.welcome, i = w.step;
    const sig = JSON.stringify([i, s.run, s.s.output, s.recenter]);
    if (!wiz) {
      wiz = document.createElement('div'); wiz.className = 'scrim';
      wiz.innerHTML = '<div class="dialog wiz" role="dialog" aria-modal="true" aria-labelledby="wizH"><aside></aside><div class="body"><div class="prog"><i></i></div><div class="content"></div><div class="row" style="justify-content:space-between"><button class="btn ghost" data-back>Back</button><button class="btn primary" data-next>Next</button></div></div></div>';
      remember(wiz); app.appendChild(wiz);
    }
    if (sig !== wizSig) {
      wizSig = sig;
      $('aside', wiz).innerHTML = '<div class="eyebrow" style="padding:6px 10px 12px">First-time setup</div>' + w.steps.map((n, k) => `<div class="st${k === i ? ' now' : k < i ? ' done' : ''}"><i>${k < i ? '✓' : k + 1}</i>${esc(n)}</div>`).join('') + '<div style="flex:1"></div><button class="btn ghost sm" data-act="welcome_finish">Skip for now</button>';
      $('.prog i', wiz).style.width = ((i + 1) / 5 * 100) + '%';
      const c = $('.content', wiz); c.style.animation = 'none'; void c.offsetWidth; c.style.animation = ''; c.innerHTML = wizardBody(s);
      const back = $('[data-back]', wiz), next = $('[data-next]', wiz);
      back.style.visibility = i ? 'visible' : 'hidden'; back.dataset.act = `welcome:${i - 1}`;
      next.textContent = i === 4 ? 'Done' : 'Next'; next.dataset.act = i === 4 ? 'welcome_finish' : `welcome:${i + 1}`;
    }
    $$('[data-wiz]', wiz).forEach(b => { b.style.width = Math.round(clamp(s[b.dataset.wiz] || 0, 0, 1) * 100) + '%'; });
  }

  /* ---------- the recenter countdown ---------- */
  let rec = null, recTimers = [];
  function renderRecenter(s) {
    const want = s.recenter && !s.welcome;
    if (want && !rec) {
      rec = document.createElement('div'); rec.className = 'scrim';
      rec.innerHTML = '<div class="dialog" role="dialog" aria-modal="true" aria-labelledby="recT"><div class="eyebrow" style="color:var(--stop)">Recentering</div><h2 id="recT" style="margin-top:10px">Hold the wheel there</h2><div class="lamps"><i class="lamp"></i><i class="lamp"></i><i class="lamp"></i><i class="lamp"></i><i class="lamp"></i></div><p class="hint" style="font-size:15px;margin:0">Keep both hands where you want the wheel. Lights out sets it.</p><div class="row" style="justify-content:flex-end;margin-top:20px"><button class="btn" data-act="cancel_recenter">Cancel</button></div></div>';
      remember(rec); app.appendChild(rec);
      $$('.lamp', rec).forEach((l, k) => recTimers.push(setTimeout(() => l.classList.add('on'), 450 + k * 550)));
    } else if (!want && rec) { recTimers.forEach(clearTimeout); recTimers = []; rec.remove(); rec = null; }
  }

  hooks.push(s => {
    renderWizard(s); renderRecenter(s);
    const m = $('#demoMenu');
    if (m && s.demo) { const h = demoHTML(s.demo); if (m.__h !== h) { m.__h = h; m.innerHTML = h; } }
  });
  /* ---------- a plain question: what will happen, then Cancel or OK. It never does anything by itself ---------- */
  function ask({ eyebrow, title, body, ok, onOk }) {
    const scrim = document.createElement('div'); scrim.className = 'scrim';
    scrim.innerHTML = `<div class="dialog" role="dialog" aria-modal="true" aria-labelledby="askT"><div class="eyebrow">${esc(eyebrow || 'Before you go on')}</div><h2 id="askT" style="margin-top:10px">${esc(title)}</h2><div class="ask-body">${body}</div><div class="row" style="justify-content:flex-end;gap:8px;margin-top:20px"><button class="btn" data-no>Cancel</button><button class="btn primary" data-yes>${esc(ok || 'OK')}</button></div></div>`;
    const done = yes => { document.removeEventListener('keydown', key, true); if (yes && onOk) onOk(scrim); scrim.remove(); };   /* onOk gets the dialog, so a text box in the body can be read */
    const key = e => {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); done(false); }
      else if (e.key === 'Enter' && e.target.tagName === 'INPUT') { e.preventDefault(); e.stopPropagation(); done(true); }
    };
    scrim.addEventListener('click', e => { if (e.target === scrim) done(false); });
    $('[data-no]', scrim).addEventListener('click', () => done(false));
    $('[data-yes]', scrim).addEventListener('click', () => done(true));
    document.addEventListener('keydown', key, true);
    remember(scrim); app.appendChild(scrim);
    const box = $('input', scrim);
    if (box) { box.focus(); box.select(); } else $('[data-no]', scrim).focus();
  }
  return { closeMenus, openPalette, ask };
})();
