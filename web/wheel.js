'use strict';
/* The Wheel page: your wheel model in 3D (three.js, from the same .glb the headset shows), its parts, and size / position / angle. */
(() => {
  const TYPE_ICON = {
    button: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="10" cy="10" r="6"/><circle cx="10" cy="10" r="2.5" fill="currentColor"/></svg>',
    encoder: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="10" cy="10" r="6.5"/><path d="M10 3.5V7"/></svg>',
    paddle: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="M6 3h6l3 6-3 8H7l-1-5z"/></svg>',
    dpad: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="M8 3h4v5h5v4h-5v5H8v-5H3V8h5z"/></svg>',
    rev_led: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="3" y="8" width="14" height="4" rx="1"/><path d="M6 8v4M9 8v4M12 8v4" stroke-width="1"/></svg>',
    part: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="M10 3l6 3.5v7L10 17l-6-3.5v-7z"/></svg>'
  };
  const TYPE_NAME = { button: 'Button', encoder: 'Dial', paddle: 'Paddle', dpad: 'D-pad', rev_led: 'RPM light', status_led: 'Status light' };
  const PART_HINT = { encoder: 'Turn right, turn left and push each send their own button.', paddle: 'Swings towards you on its hinge when pressed.',
    dpad: 'Sends the D-pad hat. Directions press like a button.', rev_led: 'Follows the engine.', button: 'Pushes into the face when pressed.' };

  const vp = $('#viewport'), flat = $('#flatView'), flatImg = $('#flatImg');
  const V = WheelView;                                  // the shared 3D viewer (viewer.js)
  let model = null;                                     // what the page last knew about the model (S.wheel)
  let hoverId = null, following = false;

  /* ========================= parts ========================= */
  const partOf = id => model && model.parts.find(p => p.id === id);
  const partLabel = id => { const p = partOf(id); return p ? p.label + (p.numbers.length ? ' · wheel ' + p.numbers.join(', ') : '') : id; };
  function choosePart(id) { send(`rig:part:${id}`); V.play(id); }
  function hoverTag(id) { const tag = $('#vpHover'); tag.hidden = !id; if (id) tag.innerHTML = `<b>${esc(partLabel(id))}</b>`; }
  const viewOptions = () => ({ active: () => currentPage === 'wheel', onPick: choosePart, onHover: hoverTag, follow: following });
  const numText = p => p.numbers.length ? `Wheel ${p.numbers.join(', ')}` : 'No button';

  function renderParts(s) {
    const w = s.wheel, sel = s.ui.wpart;
    setText($('#partsCount'), w.parts.length ? `${w.parts.length} found` : 'none found');
    if (!w.custom) { setHTML($('#plist'), ''); setHTML($('#pdetail'), ''); return; }
    if (!w.parts.length) {
      setHTML($('#plist'), '<div class="empty"><b style="color:var(--white);font:600 15px var(--f-semi)">No named parts</b><span>The model shows, but nothing in it is named as a button, dial or paddle. Name objects like “Left X | cap” or “Right paddle | blade”.</span></div>');
      setHTML($('#pdetail'), ''); return;
    }
    setHTML($('#plist'), w.parts.map(p => `<button class="${p.id === sel ? 'sel' : ''}" data-id="${esc(p.id)}">${TYPE_ICON[p.kind] || TYPE_ICON.part}<b>${esc(p.label)}</b><span>${esc(numText(p))}</span></button>`).join(''));
    const p = partOf(sel);
    if (!p) { setHTML($('#pdetail'), '<p class="hint" style="margin:0">Pick a part in the list or in the view to see what it is and test it. Playing a part also plays it on the wheel in the headset.</p>'); return; }
    setHTML($('#pdetail'), `<div class="row" style="justify-content:space-between;align-items:flex-end"><div><div class="eyebrow">${esc(TYPE_NAME[p.kind] || 'Part')}</div><h3 style="margin-top:6px">${esc(p.label)}</h3></div><span class="num" style="font-size:20px">${esc(numText(p))}</span></div>
      <div class="hint">${esc(PART_HINT[p.kind] || 'Read from the object names in your file.')}${p.numbers.length ? '' : '<br><span style="color:var(--warn)">Nothing presses it yet.</span>'}</div>
      <div class="row" style="gap:8px;flex-wrap:wrap"><button class="btn sm" id="pdPlay">Play</button><button class="btn sm" id="pdAssign">Assign an input</button></div>`);
  }
  $('#plist').addEventListener('click', e => { const b = e.target.closest('button[data-id]'); if (b) choosePart(b.dataset.id); });
  $('#plist').addEventListener('mouseover', e => { const b = e.target.closest('button[data-id]'); const id = b ? b.dataset.id : null; if (id !== hoverId) { hoverId = id; V.hover(id); } });
  $('#plist').addEventListener('mouseleave', () => { hoverId = null; V.hover(null); });
  $('#pdetail').addEventListener('click', e => {
    const id = S && S.ui.wpart;
    if (e.target.closest('#pdPlay') && id) V.play(id);
    if (e.target.closest('#pdAssign') && id) { send('nav:buttons'); send('asg:sub:assign'); send(`asg:w:${id}:`); }
  });

  /* ========================= the page ========================= */
  $('#viewSeg').addEventListener('click', e => { const b = e.target.closest('button[data-v]'); if (b) { setSeg($('#viewSeg'), b.dataset.v); V.view(b.dataset.v); } });
  $('#playParts').addEventListener('click', () => { const n = V.playAll(); if (n) toast(`Playing ${n} parts`, ''); });
  $('#swFollow').addEventListener('click', () => { const on = $('#swFollow').getAttribute('aria-checked') !== 'true'; setSw($('#swFollow'), on); following = on; V.setFollow(on); });
  setSeg($('#viewSeg'), 'front');

  function showModel(w) {
    const st = V.sync(w);                               // loads the model when the file changed
    const show3d = st === 'ready';
    if (show3d) V.mount(vp, viewOptions()); else V.release(vp);
    flat.hidden = show3d;
    $('#vpTools').hidden = !show3d || !w.custom;
    $('#followRow').hidden = !w.custom;
    $('#vpCta').hidden = !!w.custom;
    $('#loadModel').hidden = !w.custom;
    $('#vpLoading').hidden = st !== 'loading';
    const picture = w.custom ? `img/model.png?k=${w.rev}` : `img/builtin-wheel.png?style=${encodeURIComponent(w.style)}`;
    if (!show3d && picture && flatImg.getAttribute('src') !== picture) flatImg.setAttribute('src', picture);
    $('#vpTip').hidden = !w.custom;
    setText($('#vpTip'), show3d ? 'Drag to turn · click, then scroll to zoom · click a part' : !w.custom ? '' : st === 'loading' ? 'Loading your model...' : w.glb ? '3D view unavailable here · showing the picture' : 'A picture of your model · 3D view needs a .glb');
  }
  V.onStatus(st => {
    if (currentPage !== 'wheel' || !S || !S.wheel) return;
    if (st === 'failed') toast('The 3D view could not read this model. Showing its picture.', 'warn');
    showModel(S.wheel);
  });
  function onModel(s) { model = s.wheel; showModel(s.wheel); }

  /* the bottom of Options: how many of the model's parts something presses, which ones nothing does yet, and the way to Controls to fix that */
  function renderMapping(w) {
    const box = $('#mapSum'), parts = w.custom ? w.parts : [];
    box.hidden = !parts.length;
    if (!parts.length) return;
    const open = parts.filter(p => !p.numbers.length), done = parts.length - open.length;
    setHTML(box, `<div class="row" style="justify-content:space-between;align-items:flex-end"><div><div class="eyebrow">Mapping</div><div class="num" style="font-size:30px;margin-top:6px">${done}<small>of ${parts.length} parts have a wheel button</small></div></div>
      <button class="btn sm" data-act="nav:buttons">${open.length ? 'Map them' : 'Open Controls'}</button></div>
      <div class="mbar"><i style="width:${Math.round(100 * done / parts.length)}%"></i></div>
      ${open.length ? `<div class="hint" style="margin:2px 0 0">Nothing presses these yet. Click one to see it on the wheel.</div><div class="mchips">${open.map(p => `<button class="chip" data-part="${esc(p.id)}">${esc(p.label)}</button>`).join('')}</div>` : '<div class="hint" style="margin:2px 0 0">Every part of this model is mapped.</div>'}`);
  }
  $('#mapSum').addEventListener('click', e => { const b = e.target.closest('button[data-part]'); if (b) choosePart(b.dataset.part); });

  /* the RPM lights: their options when the model has a row of them, and how to make one when it has not */
  let revSeen = null;
  function renderRevLights(w, v) {
    const has = w.custom && w.rev_leds > 0, none = w.custom && !w.rev_leds;
    $('#revBlock').hidden = !has;
    $('#revHelp').hidden = !none;
    V.ledLook(v.rev_lights, v.rev_glow / 100, v.rev_bloom / 100);
    if (has) {
      setText($('#revHint'), `${w.rev_leds} lights · ${v.rev_lights ? 'on' : 'off, turn on to change glow'}`);
      $('#revBlock .revpair').classList.toggle('dis', !v.rev_lights);
    }
    if (none) {
      const near = $('#revNear');
      near.hidden = !(w.rev_near && w.rev_near.length);
      if (!near.hidden) setHTML(near, `These objects look like lights but are not named by the rule, so they are not RPM lights yet: ${w.rev_near.map(n => `<code>${esc(n)}</code>`).join(', ')}.`);
    }
    // changing an RPM light setting runs the row once so the change can be seen
    const key = has ? `${v.rev_lights}|${v.rev_glow}|${v.rev_bloom}` : null;
    if (revSeen !== null && key !== null && key !== revSeen) V.sweepLeds();
    revSeen = key === null ? revSeen : key;
  }
  $('#revTest').addEventListener('click', () => V.sweepLeds());

  function render(s) {
    const w = s.wheel, v = s.s;
    model = w;
    showModel(w);
    V.look(v.wheel_shading, v.wheel_opacity);
    V.select(s.ui.wpart || null);
    setText($('#mName'), w.title);
    setHTML($('#mMeta'), (w.custom ? [['Your model', ''], [w.controls ? `${w.controls} controls found` : 'No named controls', '']] : [['Built-in wheel', '']]).map(c => `<span class="chip">${esc(c[0])}</span>`).join(''));
    setText($('#wDetail'), w.custom || w.bad ? w.detail : '');
    $('#wDetail').hidden = !(w.custom || w.bad);
    $('#wDetail').style.color = w.bad ? 'var(--stop)' : '';
    $('#useFlat').hidden = !(w.custom && w.can_reset);
    // with the built-in wheel there is nothing to inspect: hide the model card (and its tools) and show only the call to action in the viewer
    $('#partsCard').hidden = !w.custom && !w.bad;
    $('.wheel-top').classList.toggle('nomodel', !w.custom && !w.bad);
    $('.page[data-page=wheel]').classList.toggle('nomodel', !w.custom && !w.bad);
    $('#playParts').hidden = !w.controls;
    // the model's own options only make sense with a model loaded
    $('#wtabSeg').hidden = !w.custom;
    const tab = w.custom ? (s.ui.wtab || 'options') : 'options';
    setSeg($('#wtabSeg'), tab);
    renderMapping(w);
    renderRevLights(w, v);
    $('#wParts').hidden = tab !== 'parts' || !w.custom;
    $('#wOptions').hidden = tab === 'parts' && w.custom;
    $$('#wOptions > .set').forEach(row => { row.hidden = !w.custom; });
    if (tab === 'parts') renderParts(s);
    // size: a loaded model is shown at its own size, so Scale changes it; the built-in wheel takes a width
    const sized = w.size_cm != null && v.model_on;
    $('#sizeStp').hidden = sized; $('#scaleStp').hidden = !sized;
    setText($('#sizeHint'), sized ? 'From your wheel model: use Scale' : 'Built-in wheel: width of the rim');
    $$('#presets .preset').forEach(p => { p.disabled = sized; p.setAttribute('aria-pressed', !sized && +p.dataset.size === w.width_cm); });
    setText($('#presetNote'), sized ? 'Presets size the built-in wheel. A loaded model is shown at its real size; use Scale to change it.' : '');
    // position
    setSeg($('#stepSeg'), s.ui.step || 1);
    const sign = n => (n > 0 ? '+' : '') + n;
    setHTML($('#rx'), `${sign(w.x)}<small>cm</small>`); setHTML($('#ry'), `${sign(w.y)}<small>cm</small>`); setHTML($('#rz'), `${sign(w.z)}<small>cm</small>`);
    // angle and look
    const tilt = v.tilt, yaw = v.yaw, op = v.wheel_opacity;
    setText($('#tiltHint'), tilt === 0 ? 'Upright' : tilt > 0 ? 'Top toward you' : 'Top away from you');
    setText($('#yawHint'), yaw === 0 ? 'Faces ahead' : yaw > 0 ? 'Right side toward you' : 'Left side toward you');
    setText($('#opHint'), op < .95 ? 'See-through' : 'Solid');
  }

  Pages.wheel = { render, enter() { if (S && S.wheel) onModel(S); } };
})();
