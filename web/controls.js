'use strict';
/* The Controls page: Assign (pick a wheel control, then the controller input that presses it), Touch & press, Fingers, Hold the wheel, the
   Current list and Profiles. The app works out what every key does and sends it ready to draw (web_views.py); a key here only draws it and sends
   its action back. Live sensor bars are updated in place, so the page is not rebuilt 25 times a second. */
(() => {
  const TABS = [['assign', 'Assign', 'asg:sub:assign'], ['touch', 'Touch & press', 'asg:tunetab:general'], ['fingers', 'Fingers', 'asg:tunetab:fingers'], ['hold', 'Hold the wheel', 'asg:sub:hold']];
  const PANES = ['assign', 'touch', 'fingers', 'hold', 'list', 'profiles', 'ess'];
  const FINGERS = ['thumb', 'index', 'middle', 'ring', 'pinky'];
  const CONDITIONS = { squeeze: 'Squeeze', grip_touch: 'Grip', pad_touch: 'Pad', stick_touch: 'Stick', a_touch: 'A', b_touch: 'B', trigger_touch: 'Trigger' };
  const pct = v => Math.round(v * 100);

  function activeTab(ui, s) {
    if (ui.profiles_view != null) return 'profiles';
    if (s && s.ctl && s.ctl.ess) return 'ess';
    if (ui.sub === 'list') return 'list';
    if (ui.sub === 'hold') return 'hold';
    if (ui.sub === 'tune') return ui.tune_tab === 'fingers' ? 'fingers' : 'touch';
    return 'assign';
  }

  /* ---------- the tab bar ---------- */
  function renderTabs(s, tab) {
    const tabs = tab === 'list' ? TABS.concat([['list', 'Current list', 'asg:sub:list']]) : TABS;
    const bar = $('#ctlTabs');
    setHTML(bar, tabs.map(t => `<button data-v="${t[0]}" data-go="${t[2]}">${esc(t[1])}</button>`).join(''));
    bar.classList.toggle('five', tab === 'list'); bar.style.setProperty('--n', tabs.length);
    setSeg(bar, tab === 'profiles' ? '' : tab);
  }
  $('#ctl-fingers').addEventListener('click', e => {
    const b = e.target.closest('button[data-go]');
    if (!b) return;
    if (S && S.ui.profiles_view != null) send('nav:buttons');
    send(b.dataset.go);
  });
  $('#ctlTabs').addEventListener('click', e => {
    const b = e.target.closest('button[data-go]');
    if (!b) return;
    if (S && S.ui.profiles_view != null) send('nav:buttons');
    send(b.dataset.go);
  });

  /* ---------- Assign ---------- */
  /* The wheel in 3D (viewer.js, shared with the Wheel page): a badge on every control that follows it as the wheel is turned, the picked one glowing
     white. Picking plays what it does. When the model cannot be shown in 3D (no .glb, or no WebGL) the picture with its badges is used instead. */
  const WHITE_GLOW = [0.5, 0.52, 0.56];
  const TIP = 'Drag to turn · click a control';
  let items = [];
  function pickControl(id) {
    const it = items.find(x => x.id === id); if (!it) return;
    send(it.action); WheelView.play(id);
  }
  const labelMode = () => { try { return localStorage.getItem('airstint.assignLabels') || 'all'; } catch (e) { return 'all'; } };
  const viewOptions = () => ({ active: () => currentPage === 'buttons' && !$('#ctl-assign').hidden, onPick: pickControl, glow: WHITE_GLOW, follow: false, frame: 0.19,
    onHover: id => { const it = items.find(x => x.id === id); setText($('#aTip'), it ? it.label : TIP); } });
  WheelView.onStatus(() => { if (S && S.ctl && S.ctl.wheel && currentPage === 'buttons' && !$('#ctl-assign').hidden) renderWheelPick(S.ctl, S.s); });
  $('#aFront').addEventListener('click', () => WheelView.view('front'));
  $('#aLabels').addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    try { localStorage.setItem('airstint.assignLabels', b.dataset.v); } catch (err) { /* the choice just is not remembered */ }
    setSeg($('#aLabels'), b.dataset.v); WheelView.setTagMode(b.dataset.v);
  });

  function renderWheelPick(a, settings) {
    const w = a.wheel;
    items = w.items || [];
    const st = items.length ? WheelView.sync(w.model) : 'none';
    const use3d = st === 'ready';
    $('#aView').hidden = !use3d; $('#aPick').hidden = use3d;
    $('#aLoading').hidden = st !== 'loading';
    if (use3d) {
      WheelView.mount($('#aView'), viewOptions());
      WheelView.look(settings && settings.wheel_shading, 1);
      setSeg($('#aLabels'), labelMode()); WheelView.setTagMode(labelMode());
      WheelView.setTags(items.map(i => ({ id: i.id, text: i.short, title: i.label, kind: i.kind, state: i.state })));
      const sel = items.find(i => i.state === 'sel');
      WheelView.select(sel ? sel.id : null);
    } else {
      WheelView.release($('#aView'));
    }
    let html = '';
    if (use3d) { drawFuncs(w); return; }
    if (w.image) {
      html += `<img src="${esc(w.image)}" alt="Your wheel; pick a control">`;
      html += w.spots.map(p => `<button class="hs ${p.kind} ${p.state}" style="left:${(p.x * 100).toFixed(2)}%;top:${(p.y * 100).toFixed(2)}%;width:${(p.w * 100).toFixed(2)}%;height:${(p.h * 100).toFixed(2)}%" data-act="${esc(p.action)}" title="${esc(p.label)}" aria-label="${esc(p.label)}"><span>${esc(p.short)}</span></button>`).join('');
    } else {
      html += `<p class="hint">${esc(w.note)}</p><div class="numgrid">` + w.buttons.map(b => `<button class="btn${b.on ? ' on' : ''}" data-act="${esc(b.action)}">${esc(b.label)}</button>`).join('') + '</div>';
    }
    const box = $('#aPick');
    box.classList.toggle('plain', !w.image);
    box.style.aspectRatio = w.image ? String(w.aspect || 1) : '';
    setHTML(box, html);
    drawFuncs(w);
  }

  /* the functions under the wheel, and the extra Windows buttons (for grip, curl and hard inputs) in a fold-out of their own */
  function drawFuncs(w) {
    const chip = f => `<button class="chip fn${f.on ? ' on' : ''}${f.sel ? ' sel' : ''}" data-act="${esc(f.action)}">${esc(f.label)}</button>`;
    setHTML($('#aFuncs'), w.functions.map(chip).join(''));
    const ex = w.extras || [], hats = w.hats || [], box = $('#aExtras');
    box.hidden = !ex.length && !hats.length;
    const used = ex.concat(hats).filter(f => f.on).length;
    setText($('#aExtrasN'), `${used} in use`);
    setHTML($('#aExtraList'), ex.map(chip).join(''));
    setHTML($('#aHatList'), hats.map(chip).join(''));
  }

  function polyPoints(poly) { return poly.map(p => p.join(',')).join(' '); }
  function centroid(poly) { const n = poly.length; return [poly.reduce((a, p) => a + p[0], 0) / n, poly.reduce((a, p) => a + p[1], 0) / n]; }
  function bounds(poly) { const xs = poly.map(p => p[0]), ys = poly.map(p => p[1]); return [Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)]; }
  function renderController(c, box) {
    const [W, H] = c.box;
    let svg = `<svg class="cpick" viewBox="0 0 ${W} ${H}" role="group" aria-label="Controller inputs"><image href="${esc(c.image)}" x="0" y="0" width="${W}" height="${H}"/>`;
    for (const p of c.parts) {
      const [cx, cy] = centroid(p.poly), [bw, bh] = bounds(p.poly);
      const roomy = bw >= W * .13 && bh >= H * .05;
      const label = p.label + (p.sub ? ' · ' + p.sub : '');
      svg += `<g class="cp ${p.state}${p.action ? ' act' : ''}"${p.action ? ` data-act="${esc(p.action)}"` : ''}><polygon points="${polyPoints(p.poly)}"><title>${esc(label)}</title></polygon>`;
      if (p.label && roomy && ['set', 'sel', 'link', 'res', 'cand'].includes(p.state)) svg += `<text x="${cx.toFixed(1)}" y="${(cy + (p.sub ? -4 : 0)).toFixed(1)}">${esc(p.label)}</text>` + (p.sub ? `<text class="sub" x="${cx.toFixed(1)}" y="${(cy + 10).toFixed(1)}">${esc(p.sub)}</text>` : '');
      svg += '</g>';
    }
    for (const p of c.pills) {
      svg += `<g class="pill ${p.state}${p.action ? ' act' : ''}"${p.action ? ` data-act="${esc(p.action)}"` : ''}><line x1="${p.x}" y1="${p.y}" x2="${p.ax}" y2="${p.ay}"/><circle cx="${p.ax}" cy="${p.ay}" r="3"/><rect x="${p.x - 36}" y="${p.y - 13}" width="72" height="26" rx="13"/><text x="${p.x}" y="${p.y + 1}">${esc(p.label + (p.sub ? ' · ' + p.sub : ''))}</text></g>`;
    }
    const leftHand = c.hand === 'left';            // the label goes in the empty bottom corner on the side away from the trigger
    svg += `<text class="pull" x="${leftHand ? W - 4 : 4}" y="${H - 6}" style="text-anchor:${leftHand ? 'end' : 'start'}">TRIGGER PULL = ${esc(c.pedal)}</text>`;
    svg += '</svg>';
    setHTML($(box), svg);
  }
  function renderLive(c) {
    const live = $('#aLive');
    live.className = 'eyebrow ' + ({ active: 'ok', inactive: 'warn' }[c.live] || '');
    setText(live, { stopped: 'Start controls to see whether these choices are active', active: 'Active · these choices control the wheel now', inactive: 'Not active · SteamVR still uses the older binding' }[c.live]);
  }

  function stepper(label, shown, key, row) {
    return `<div class="tstep"><div class="eyebrow">${esc(label)}</div><div class="stp"><button class="mb" data-act="bind:tune:${key}:down"${row.down ? '' : ' disabled'} aria-label="Less">−</button><output>${esc(shown)}</output><button class="mb" data-act="bind:tune:${key}:up"${row.up ? '' : ' disabled'} aria-label="More">+</button></div></div>`;
  }
  function renderTune(a) {
    const t = a.tune;
    setText($('#aTuneTitle'), '3 · Tune ' + (t.empty ? 'the input' : t.title));
    let html = '';
    if (t.empty) html = `<div class="tname">${esc(t.name)}</div><p class="hint">${esc(t.hint)}</p>`;
    else {
      if (t.sensor) html += `<div class="sensor"><div class="row" style="justify-content:space-between"><span class="eyebrow">${esc(t.sensor.label)}</span><b class="num" data-levelnum="${t.sensor.index}">—</b></div><div class="lv wide" data-level="${t.sensor.index}">${t.sensor.marks.map(m => `<u class="mk ${m.color}" style="left:${pct(m.at)}%"></u>`).join('')}<i></i></div><p class="hint" style="margin:6px 0 0">The marker shows the current threshold.</p></div>`;
      html += t.rows.map(r => stepper(r.label, r.shown, r.key, r)).join('');
    }
    setHTML($('#aTuneBody'), html);
    setText($('#aBoundTitle'), 'Bound on ' + t.layer_name);
    setHTML($('#aBound'), t.bound.length ? t.bound.map(b => `<div class="bs"><i class="led ${b.on ? 'go' : ''}"></i><span>${esc(b.label)}</span><em>${esc(b.source)}</em></div>`).join('') : '<p class="hint" style="margin:6px 0 0">No assignments on this layer</p>');
  }

  const dk = b => `<button class="btn dk${b.on ? ' on' : ''}${b.primary ? ' primary' : ''}"${b.action ? ` data-act="${esc(b.action)}"` : ''}${b.disabled ? ' disabled' : ''}><b>${esc(b.label)}</b>${b.sub ? `<small>${esc(b.sub)}</small>` : ''}</button>`;
  function renderDrawer(a) {
    const d = a.drawer;
    let keys = '', note = '';
    if (d.kind === 'shift') { keys = d.keys.map(dk).join(''); note = d.note; }
    else if (d.kind === 'group') { keys = d.keys.map(dk).join('') + `<span class="gap"></span>` + dk(d.back); }
    else if (d.kind === 'wheel' || d.kind === 'function') {
      if (d.slots) keys += d.slots.map(dk).join('');
      else note = d.kind === 'function' ? `${d.note || ''}${d.mine ? ' · ' + d.mine : ' · Pick an input on a controller'}` : `${d.number || ''} · ${d.mine || 'Pick an input on a controller'}`;
      keys += d.extra.map(dk).join('');
      if (d.xbox) keys += dk(d.xbox);
      keys += `<span class="gap"></span>` + dk(d.clear) + dk(d.done);
    } else keys = d.keys.map(dk).join('');
    setHTML($('#aDrawer'), `<div class="d-head"><div class="eyebrow">${esc(d.eyebrow)}</div><h3>${esc(d.title)}</h3>${note ? `<p class="hint">${esc(note)}</p>` : ''}</div><div class="d-keys">${keys}</div>`);
  }

  /* The side panel (Tune, and what the picked control sends) opens when something is picked and closes when it is done; with nothing picked it
     shows the binding profile, from the chip in the header. Windows wide enough keep it docked all the time (CSS). */
  let profileOpen = false, profileName = '';
  function renderDock(a, s) {
    const d = a.drawer, profileKind = d.kind === 'profile';
    if (profileKind) profileName = d.title; else profileOpen = false;
    const open = !profileKind || profileOpen;
    const dock = $('#ctl-assign');
    dock.classList.toggle('dock-open', open);
    $('#aDock').classList.toggle('dock-prof', profileKind);
    const chip = $('#profChip');
    const cur = s.profiles && s.profiles.list && s.profiles.list.find(p => p.active);
    const pname = (cur && cur.name) || profileName.replace(/ · default$/, '') || 'Profile';
    setText(chip, pname + ' ▾'); chip.title = 'Profile: ' + pname + ' — switch, new, default, start over, shift, manage';
    $('#aDock').classList.toggle('dock-empty', profileKind && !profileOpen && !!a.tune.empty);
    $('#aDockEmpty').hidden = !(profileKind && !profileOpen && a.tune.empty);
    chip.classList.toggle('on', open && profileKind);
  }
  function closeDock() {
    if (!S || !S.ctl) return;
    if (S.ctl.drawer.kind === 'profile') { profileOpen = false; renderAssign(S); } else send('asg:done');
  }
  $('#profChip').addEventListener('click', () => {
    if (!S || !S.ctl) return;
    if (S.ctl.drawer.kind !== 'profile') send('asg:done');
    profileOpen = S.ctl.drawer.kind === 'profile' ? !profileOpen : true;
    renderAssign(S);
  });
  $('#dockX').addEventListener('click', closeDock);
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && currentPage === 'buttons' && !$('#ctl-assign').hidden && $('#ctl-assign').classList.contains('dock-open')) closeDock();
  });

  /* the line above the page: what is waiting for a press on the controller, the guided run's place, and what was bound last */
  function renderCapture(c, inactive) {
    if (!c) return;
    const g = c.guide;
    $('#aCapWarn').hidden = !inactive;
    led($('#aCapLed'), c.waiting ? (c.live ? 'go' : 'warn') : inactive ? 'warn' : null);
    setText($('#aCapMain'), c.waiting || 'Pick a wheel control, then press its input on the controller');
    setText($('#aCapSub'), c.waiting && !c.live ? 'Start the controls to bind by pressing, or click the controller drawing' : (c.last || ''));
    $('#aCapSub').classList.toggle('ok', !!c.last && (!c.waiting || c.live));
    setText($('#aGuideN'), g ? `Control ${g.at} of ${g.of} · ${g.done} done` : '');
    $('#aGuideBack').hidden = $('#aGuideSkip').hidden = $('#aGuideStop').hidden = !g;
    $('#aGuideStart').hidden = !!g;
  }
  function renderAssign(s) {
    const a = s.ctl, ui = s.ui;
    setSeg($('#aLayer'), a.layer);
    renderCapture(a.capture, a.ctl && a.ctl.live === 'inactive');
    renderDock(a, s);
    renderWheelPick(a, s.s); renderController(a.ctls.left, '#aCtlBoxL'); renderController(a.ctls.right, '#aCtlBoxR'); renderLive(a.ctl); renderTune(a); renderDrawer(a);
  }

  /* ---------- live sensor bars (updated in place) ---------- */
  function levelOf(s, i) { const v = s.ctl.levels[i]; return v == null ? null : v; }
  function paintLevels(s) {
    const root = $('#ctl-' + paneShown);
    if (!root || !s.ctl) return;
    $$('[data-level]', root).forEach(el => {
      const v = levelOf(s, +el.dataset.level), fill = $('i', el);
      fill.style.width = pct(v || 0) + '%';
      const marks = $$('.mk', el);
      let color = 'var(--white)';
      marks.forEach(m => { if ((v || 0) >= parseFloat(m.style.left) / 100) color = m.classList.contains('stop') ? 'var(--go)' : m.classList.contains('warn') ? 'var(--warn)' : color; });
      fill.style.background = color;
    });
    $$('[data-levelnum]', root).forEach(el => setText(el, levelOf(s, +el.dataset.levelnum) == null ? '—' : pct(levelOf(s, +el.dataset.levelnum)) + ' %'));
    $$('[data-lamp]', root).forEach(el => led(el, levelOf(s, +el.dataset.lamp) ? 'go' : null));
    $$('[data-hold]', root).forEach(el => { const v = levelOf(s, +el.dataset.hold); led($('i', el), v ? 'go' : null); setText($('span', el), v ? 'Holding' : v === 0 ? 'Free' : 'No reading'); });
  }

  /* ---------- Touch & press ---------- */
  const bars = (idx, key, t) => idx.map((i, h) => `<div class="row"><span>${h ? 'R' : 'L'}</span><div class="lv wide" data-level="${i}"><u class="mk warn" style="left:${pct(t[key])}%"></u><i></i></div><em data-levelnum="${i}">—</em></div>`).join('');
  function tstepper(c, key, shown) {
    const st = c.step[key];
    return `<div class="stp"><button class="mb" data-act="bind:tune:${key}:down"${st.down ? '' : ' disabled'} aria-label="Less">−</button><output>${esc(shown)}</output><button class="mb" data-act="bind:tune:${key}:up"${st.up ? '' : ' disabled'} aria-label="More">+</button></div>`;
  }
  function renderTouch(s) {
    const c = s.ctl, t = c.tuning;
    const dots = ['Pad', 'Grip', 'A', 'B', 'Stick', 'Trig'];
    const dotGrid = '<div class="dots"><span></span>' + dots.map(d => `<span>${d}</span>`).join('') + [0, 1].map(h => `<span>${h ? 'R' : 'L'}</span>` + dots.map((_, j) => `<i class="led" data-lamp="${4 + h * 6 + j}"></i>`).join('')).join('') + '</div>';
    const rows = [
      ['Touch delay', 'How long a finger rests before a touch counts. 0 is instant.', dotGrid, tstepper(c, 'touch_delay_ms', `${t.touch_delay_ms} ms`)],
      ['Trackpad hard press', 'How hard the trackpad is pushed to count as a hard press.', `<div class="bars">${bars([0, 2], 'pad_hard', t)}</div>`, tstepper(c, 'pad_hard', `${pct(t.pad_hard)} %`)],
      ['Grip hard squeeze', 'How hard the grip is squeezed to count as a hard squeeze.', `<div class="bars">${bars([1, 3], 'grip_hard', t)}</div>`, tstepper(c, 'grip_hard', `${pct(t.grip_hard)} %`)],
      ['Squeeze tap time', 'Release a hard squeeze within this time to fire the tap input.', '<div class="hint">Used by Grip tap, often set to the gear paddles</div>', tstepper(c, 'tap_ms', `${t.tap_ms} ms`)],
      ['Light vs hard wait', 'For pad clicks and finger curls: wait this long before the light input fires.', '<div class="hint">Off fires the light input at once</div>', tstepper(c, 'hard_settle_ms', t.hard_settle_ms ? `${t.hard_settle_ms} ms` : 'Off')],
      ['Thumbstick dead zone (ignores drift)', 'How far an analog thumbstick must move before the game sees it. Stops a stick resting a little off centre from drifting.', '<div class="hint">Applies to sticks set to analog axes</div>', tstepper(c, 'stick_dead', t.stick_dead ? `${pct(t.stick_dead)} %` : 'Off')],
      ['Pad slide step', 'How far a thumb slides on the pad for one step.', '<div class="hint">Turns a dial like a scroll wheel</div>', tstepper(c, 'slide_step', `${Math.round(2 / t.slide_step)} / pad`)]
    ];
    setHTML($('#ctl-touch'), rows.map(r => `<div class="r"><div><div class="lab">${esc(r[0])}</div><div class="hint">${esc(r[1])}</div></div>${r[2]}${r[3]}</div>`).join(''));
  }

  /* ---------- Fingers ---------- */
  function renderFingers(s) {
    const c = s.ctl, t = c.tuning;
    let html = '<div class="card sens"><div class="fingers-h"><div><div class="lab">Fingers</div><div class="hint">Amber line: curl. Red line: hard curl. Each is its own input on the Assign tab.</div></div><div class="row" style="gap:16px"><span class="row hint" style="gap:6px"><i class="led warn"></i>Curl</span><span class="row hint" style="gap:6px"><i class="led stop"></i>Hard curl</span></div><button class="btn" data-go="asg:sub:assign">Open Assign</button></div>';
    FINGERS.forEach((f, i) => {
      const curl = `${f}_curl`, hard = `${f}_hard`;
      const row = [0, 1].map(h => `<div class="row"><span>${h ? 'R' : 'L'}</span><div class="lv wide" data-level="${18 + h * 5 + i}"><u class="mk warn" style="left:${pct(t[curl])}%"></u><u class="mk stop" style="left:${pct(t[hard])}%"></u><i></i></div><em data-levelnum="${18 + h * 5 + i}">—</em></div>`).join('');
      html += `<div class="r"><div><div class="lab" style="text-transform:capitalize">${f}</div></div><div class="bars">${row}</div><div class="fsteps">${tstepperLab(c, curl, 'Curl level', `${pct(t[curl])}%`)}${tstepperLab(c, hard, 'Hard curl', `${pct(t[hard])}%`)}</div></div>`;
    });
    html += '</div>';
    setHTML($('#ctl-fingers'), html);
  }
  function tstepperLab(c, key, label, shown) { return `<div class="tstep"><div class="eyebrow">${label}</div>${tstepper(c, key, shown)}</div>`; }

  /* ---------- Hold the wheel ---------- */
  function renderHold(s) {
    const c = s.ctl;
    let html = '<p class="hint" style="margin:0 0 12px">A hand holds the wheel when any one of its ways is true. Everything inside one way has to be true together.</p><div class="hold-grid">';
    ['left', 'right'].forEach((side, h) => {
      const hs = c.hold[side], combos = hs.combos;
      html += `<div class="card"><div class="card-h"><h2>${side === 'left' ? 'Left' : 'Right'} hand</h2><span class="row hint" style="gap:8px" data-hold="${16 + h}"><i class="led"></i><span>No reading</span></span></div><div class="eyebrow" style="margin-bottom:8px">Any of · ${combos.length} combo${combos.length === 1 ? '' : 's'}</div>`;
      combos.forEach((combo, i) => {
        html += `<div class="combo"><div class="hint">Combo ${i + 1}${combo.length > 1 ? ' · all of these together' : ''}</div><div class="row" style="flex-wrap:wrap;gap:6px">` +
          c.hold_conditions.map(k => `<button class="chip" aria-pressed="${combo.includes(k)}" data-act="bind:hold:${side}:${i}:${k}">${esc(CONDITIONS[k])}${k === 'squeeze' ? '' : ' · touch'}</button>`).join('') +
          `<button class="chip" data-act="bind:holddel:${side}:${i}"${combos.length < 2 ? ' disabled' : ''} aria-label="Remove this combo">×</button></div></div>`;
      });
      html += `<div class="row" style="gap:8px;margin-top:12px"><button class="btn" data-act="bind:holdadd:${side}"${combos.length >= c.hold_max ? ' disabled' : ''}>Add a combo</button><button class="btn ghost" data-act="bind:holdreset:${side}">Reset</button></div><p class="hint" style="margin:12px 0 0">${esc(hs.words)}</p></div>`;
    });
    html += '</div><div class="hold-grid" style="margin-top:16px">';
    const sq = c.hold_squeeze, rl = c.hold_release, t = c.tuning;
    html += `<div class="card"><div class="set wide"><div class="lab">Squeeze level<small>How hard the grip must be squeezed to hold the wheel.</small></div>${tstepper(c, 'hold_squeeze', pct(t.hold_squeeze) + '%')}</div>
      <div class="bars" style="margin-top:6px">${[1, 3].map((i, h) => `<div class="row"><span>${h ? 'R' : 'L'}</span><div class="lv wide" data-level="${i}"><u class="mk warn" style="left:${pct(t.hold_squeeze)}%"></u><i></i></div><em data-levelnum="${i}">—</em></div>`).join('')}</div></div>
      <div class="card"><div class="set wide"><div class="lab">Let go delay<small>Keeps holding briefly after the rule stops being true.</small></div>${tstepper(c, 'hold_release_ms', t.hold_release_ms ? t.hold_release_ms + ' ms' : 'Instant')}</div></div></div>`;
    setHTML($('#ctl-hold'), html);
  }

  /* ---------- Current list ---------- */
  function renderList(s) {
    const L = s.ctl.list;
    const grp = `<div class="row" style="justify-content:space-between;flex-wrap:wrap;gap:12px;margin-bottom:12px"><div class="seg" style="--n:2;width:420px"><button data-act="grp:0" aria-pressed="${L.page === 0}">Controls · gears · 1-6</button><button data-act="grp:1" aria-pressed="${L.page === 1}">Game buttons 7-16</button></div><span class="hint">SteamVR actions. Pick one to choose what it sends to the game.</span></div>`;
    const rows = `<div class="bound list">` + L.items.map(it => `<button class="${it.selected ? 'sel' : ''}"${it.info ? ' disabled' : ` data-act="${esc(it.action)}"`}><b>${esc(it.label)}</b><span>${esc(it.where)}</span><span class="np">${esc(it.value)}</span></button>`).join('') + '</div>';
    let foot;
    if (!L.sel) foot = `<div class="card" style="margin-top:16px"><p class="hint" style="margin:0 0 12px">Bind any control to these in SteamVR, on either hand. Place wheel: hold on the wheel's side (9 or 3 o'clock) to move it, on its top or bottom (12 or 6) to tilt it, both sides at once to carry it. Flip the pedals on the Feel page.</p><button class="btn" data-act="bindings"${s.run ? '' : ' disabled'}>SteamVR bindings</button></div>`;
    else {
      const x = L.sel;
      foot = `<div class="card drawer" style="margin-top:16px"><div class="d-head"><div class="eyebrow">${esc(x.label)}</div><h3>Sends</h3></div><div class="d-keys"><button class="btn dk" data-act="btn:${x.id}:wheel:-1"><b>−</b></button><span class="dkv">${x.wheel ? 'Wheel button ' + x.wheel : 'Off'}</span><button class="btn dk" data-act="btn:${x.id}:wheel:1"><b>+</b></button>
        <button class="btn dk" data-act="btn:${x.id}:pad:next"${x.gamepad ? '' : ' disabled'}><b>Xbox · ${esc(x.pad)}</b><small>${x.gamepad ? 'Press to change' : 'Xbox pad output is off'}</small></button>
        <button class="btn dk" data-act="btn:${x.id}:part:1"${x.has_parts ? '' : ' disabled'}><b>${esc(x.part)}</b><small>${x.has_parts ? 'Moves on the 3D wheel' : 'Needs a model with parts'}</small></button><span class="gap"></span><button class="btn dk primary" data-act="pick:"><b>Done</b></button></div></div>`;
    }
    setHTML($('#ctl-list'), grp + rows + foot);
  }

  /* ---------- Essentials: the first setup, one question at a time (essentials.py decides every answer and sends it ready to draw) ---------- */
  const ESS_TEXT = {
    pedals: ['Throttle and brake', 'Pull the trigger to drive. Which trigger is the gas? You can swap them later in Settings.'],
    shift: ['Shifting gears', 'AIRSTINT shifts one gear at a time, up or down (sequential). A stick you pick here sends buttons instead of analog movement.'],
    menu: ['Menus: Confirm and Back', 'Each one sends a wheel button and an Xbox button together, so a game that reads either device can use them. Pick the layout your games use.'],
    dpad: ['Moving around menus', "The D-pad is the wheel's Hat 1, and AIRSTINT also sends it as the Xbox pad's D-pad. The stick that is shifting is not offered here."],
    review: ['Review', 'Nothing has been saved yet. Apply writes these into your active profile.'],
  };
  const ESS_STEP_NAMES = { pedals: 'Pedals', shift: 'Shifting', menu: 'Menus', dpad: 'D-pad', review: 'Review' };
  const ESS_GROUPS = { confirm: 'Confirm', back: 'Back', layout: 'Layout', shift: 'Shifting', pedals: 'Triggers', dpad: 'Menu D-pad' };
  function essArt(e) {
    const sides = Object.keys(e.art || {});
    if (!sides.length) return '<p class="hint">No controller drawing is available for this controller yet.</p>';
    return sides.map(side => {
      const c = e.art[side], hl = (e.highlight && e.highlight[side]) || [];
      const polys = c.parts.map(p => `<polygon class="${hl.includes(p.part) ? 'hl' : ''}" points="${polyPoints(p.poly)}"></polygon>`).join('');
      return `<figure><svg viewBox="0 0 ${c.box[0]} ${c.box[1]}" role="img" aria-label="${side} controller"><image href="${esc(c.image)}" x="0" y="0" width="${c.box[0]}" height="${c.box[1]}"/>${polys}</svg><figcaption>${side === 'left' ? 'Left' : 'Right'}</figcaption></figure>`;
    }).join('');
  }
  function essOptions(e) {
    const groups = [];
    for (const o of e.options) { let g = groups.find(x => x.field === o.field); if (!g) groups.push(g = { field: o.field, items: [] }); g.items.push(o); }
    return groups.map(g => `<div class="ess-group"><div class="eyebrow">${esc(ESS_GROUPS[g.field] || '')}</div><div class="ess-opts${g.field === 'confirm' || g.field === 'back' ? ' row' : ''}">` + g.items.map(o =>
      `<button class="ess-opt${o.on ? ' on' : ''}" data-act="ess:set:${o.field}:${o.value}" aria-pressed="${o.on}"${o.off ? ' disabled' : ''}><b>${esc(o.label)}</b>${(o.off || o.note) ? `<span>${esc(o.off || o.note)}</span>` : ''}</button>`).join('') + '</div></div>').join('');
  }
  function essReview(e) {
    const rows = (e.report || []).map(r => `<div class="ess-row ${r.state}"><i class="led ${r.state === 'ok' ? 'go' : 'warn'}"></i><div><b>${esc(r.what)}</b><span>${esc(r.how)}</span>${r.note ? `<small>${esc(r.note)}</small>` : ''}</div></div>`).join('');
    return `<div class="ess-review">${rows}</div>`;
  }
  function renderEss(s) {
    const e = s.ctl.ess, box = $('#ctl-ess');
    if (e.mode === 'gate') {
      setHTML(box, `<div class="ess-gate"><h2>How do you want to start?</h2><p class="hint">${esc(e.controller.name)} found. Essentials takes about a minute and sets up the things every driver needs.</p>
        <div class="ess-cards"><button class="ess-card rec" data-act="ess:start"><span class="tag">Recommended</span><b>Set up the essentials</b><span>Throttle and brake, shifting gears, menu Confirm and Back, and a menu D-pad. One question at a time, nothing saved until you press Apply.</span></button>
        <button class="ess-card" data-act="bind:ess:skip"><b>Go to Assign</b><span>Pick a wheel control, then press its input on the controller. You can run Essentials later from the Essentials button.</span></button></div></div>`);
      return;
    }
    const [title, body] = ESS_TEXT[e.step];
    const dots = e.steps.map((st, i) => `<button class="ess-dot${i === e.at ? ' on' : i < e.at ? ' done' : ''}" data-act="ess:go:${st}"><i>${i + 1}</i>${esc(ESS_STEP_NAMES[st])}</button>`).join('');
    const probs = (e.problems || []).map(p => `<p class="ess-prob">${esc(p)}</p>`).join('');
    const last = e.step === 'review';
    const replace = e.step === 'pedals' ? `<label class="ess-replace"><input type="checkbox" data-act="ess:set:replace:${e.c.replace === '1' ? '0' : '1'}"${e.c.replace === '1' ? ' checked' : ''}> Replace what these buttons already do <small>Off: buttons that already send something are left alone.</small></label>` : '';
    const pad = e.step === 'menu' && !e.pad_on ? '<p class="hint">The Xbox pad output is off. Applying turns it on; it starts with the controls next time.</p>' : '';
    const gears = e.step === 'shift' && !e.has_gears ? '<p class="ess-prob">This wheel model has no gear controls, so shifting cannot be set up here.</p>' : '';
    setHTML(box, `<div class="ess-steps">${dots}</div><div class="ess-body"><div class="ess-main"><div class="eyebrow">Step ${e.at + 1} of ${e.steps.length}</div><h2>${esc(title)}</h2><p class="hint">${esc(body)}</p>
      ${last ? essReview(e) : essOptions(e)}${replace}${pad}${gears}${probs}</div><div class="ess-art">${essArt(e)}</div></div>
      <div class="ess-foot"><button class="btn" data-act="ess:leave">Leave without saving</button><span class="gap"></span>${e.at > 0 ? '<button class="btn" data-act="ess:back">Back</button>' : ''}${last ? `<button class="btn primary" ${e.action ? `data-act="${esc(e.action)}"` : 'disabled'}>Apply</button>` : `<button class="btn primary" data-act="ess:next"${e.problems && e.problems.length ? ' disabled' : ''}>Next</button>`}</div>`);
  }

  /* ---------- Profiles ---------- */
  function renderProfiles(s) {
    const P = s.profiles;
    const cards = P.list.map(p => `<div class="card prof-card${p.active ? ' on' : ''}"><div class="eyebrow" style="color:${p.active ? 'var(--go)' : ''}">${p.active ? 'Active' : p.default ? 'Default profile' : 'Saved profile'}</div><h3>${esc(p.name)}</h3>
      <p class="hint" style="margin:8px 0 0">${p.size ? `${p.size} cm wheel · ${p.lock}° lock to lock` : ''}</p><p class="hint" style="margin:4px 0 14px">${p.bindings} controls bound</p>
      <div class="row" style="gap:8px"><button class="btn${p.active ? ' on' : ''}" data-act="profile:use:${p.i}"${p.active ? ' disabled' : ''}>${p.active ? 'In use' : 'Use'}</button><button class="btn" data-act="profile:copy:${p.i}"${P.full ? ' disabled' : ''}>Duplicate</button></div>
      <div class="row" style="gap:8px;margin-top:8px"><button class="btn prof-rename" data-prof-ren="${p.i}">Rename</button><button class="btn prof-delete" data-prof-del="${p.i}"${P.list.length < 2 ? ' disabled title="The last profile cannot be deleted"' : ''}>Delete</button></div></div>`).join('');
    const side = `<div class="card"><div class="card-h"><h2>What a profile saves</h2></div>${['Wheel size and position', 'Steering feel', 'Controls', 'Touch, press and hold rules', 'Game output'].map(n => `<div class="row" style="gap:10px;padding:6px 0"><i class="led go"></i><span>${n}</span></div>`).join('')}
      <div class="row" style="gap:8px;margin-top:14px;flex-wrap:wrap"><button class="btn primary" data-act="profile:new"${P.full ? ' disabled' : ''}>New from current</button><button class="btn" data-act="profile_import"${P.full ? ' disabled' : ''}>Import</button><button class="btn" data-act="profile_export">Export active</button></div>
      <p class="hint" style="margin:12px 0 0">Output changes apply when controls restart.</p></div>`;
    setHTML($('#ctl-profiles'), `<div class="profiles"><div class="pgrid">${cards}</div>${side}</div>`);
  }

  /* rename and delete: the page asks for a name or a confirmation, then presses profile:rename:<number>:<name> or profile:delete:<number> */
  $('#ctl-profiles').addEventListener('click', e => {
    const ren = e.target.closest('[data-prof-ren]'), del = e.target.closest('[data-prof-del]');
    const P = S && S.profiles, btn = ren || del;
    if (!btn || !P || btn.disabled) return;
    const p = P.list[+(ren ? btn.dataset.profRen : btn.dataset.profDel)]; if (!p) return;
    if (del) return Dialogs.ask({
      eyebrow: 'This cannot be undone', title: `Delete "${p.name}"?`,
      body: `<p class="hint" style="font-size:15px;margin:0 0 10px">Its saved bindings, feel and wheel settings are removed.${p.active ? ' It is in use now, so the default profile is loaded instead.' : ''}</p><p class="hint" style="font-size:15px;margin:0">Use Export first if you want to keep a copy.</p>`,
      ok: 'Delete profile', onOk: () => send(`profile:delete:${p.i}`)
    });
    Dialogs.ask({
      eyebrow: 'Profile', title: 'Rename profile',
      body: `<input id="profName" type="text" maxlength="40" value="${esc(p.name)}" aria-label="Profile name" style="width:100%;box-sizing:border-box;padding:12px 14px;font:inherit;font-size:16px;color:var(--text,#F1F3F6);background:#0A0B0D;border:1px solid var(--line,#2A2E35);border-radius:10px">`,
      ok: 'Rename', onOk: scrim => {
        const name = $('#profName', scrim).value.trim();
        if (!name || name === p.name) return;
        send(`profile:rename:${p.i}:${name}`);
      }
    });
  });

  /* ---------- the page ---------- */
  let paneShown = null;
  const renderers = { assign: renderAssign, touch: renderTouch, fingers: renderFingers, hold: renderHold, list: renderList, profiles: renderProfiles, ess: renderEss };
  function render(s) {
    const tab = activeTab(s.ui, s);
    if (tab !== paneShown) { paneShown = tab; PANES.forEach(p => { $('#ctl-' + p).hidden = p !== tab; }); $('#aCapture').hidden = tab !== 'assign'; }
    renderTabs(s, tab === 'ess' ? 'assign' : tab);
    const curP = s.profiles && s.profiles.list && s.profiles.list.find(p => p.active);
    $('#essBtn').classList.toggle('primary', !!(curP && !curP.bindings));
    $('#ctlTabs').hidden = $('#essBtn').hidden = tab === 'ess';
    if (s.ctl) { renderers[tab](s); if (tab !== 'ess') paintLevels(s); }
  }
  Pages.buttons = { render, enter() { paneShown = null; } };
})();
