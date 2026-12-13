'use strict';
/* The Settings page. Most of it is ordinary controls (see core.js); this adds the live status bits. */
(() => {
  $('#swCalm').addEventListener('click', () => {
    const on = !calm();
    try { localStorage.setItem('airstint.calm', on ? '1' : '0'); } catch (e) { /* the choice just will not be remembered */ }
    setSw($('#swCalm'), on); $('#app').classList.toggle('calm', on);
  });

  const logLayout = () => { try { return localStorage.getItem('airstint.logLayout') === 'coupled' ? 'coupled' : 'decoupled'; } catch (e) { return 'decoupled'; } };
  $('#logLayoutSeg').addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    try { localStorage.setItem('airstint.logLayout', b.dataset.v); } catch (err) { /* the choice just will not be remembered */ }
    setSeg($('#logLayoutSeg'), b.dataset.v); if (window.setLogLayout) window.setLogLayout(b.dataset.v);
  });

  $('#testerBtn').addEventListener('click', () => Dialogs.ask({
    eyebrow: 'A page will open', title: 'Open the gamepad tester?',
    body: '<p class="hint" style="font-size:15px;margin:0 0 10px">This opens <b>hardwaretester.com/gamepad</b> in your default web browser. It is a website outside AIRSTINT.</p>' +
          '<p class="hint" style="font-size:15px;margin:0">Keep AIRSTINT open with the controls started, then press a button or move a stick on the wheel: the page only sees a controller after it has been used once. It shows every axis and both hats, which the Game Controllers window (joy.cpl) cannot.</p>',
    ok: 'Open the page', onOk: () => send('open_tester')
  }));

  /* Ko-fi: the page only presses 'open_kofi'; the address itself is fixed in the app (launcher.SUPPORT_URL) */
  document.querySelectorAll('.kofi-link').forEach(b => b.addEventListener('click', () => Dialogs.ask({
    eyebrow: 'A page will open', title: 'Support AIRSTINT on Ko-fi?',
    body: '<p class="hint" style="font-size:15px;margin:0 0 10px">This opens <b>ko-fi.com/nmabel</b> in your default web browser. It is a website outside AIRSTINT.</p>' +
          '<p class="hint" style="font-size:15px;margin:0">Support is optional. Thank you for thinking of it.</p>',
    ok: 'Open Ko-fi', onOk: () => send('open_kofi')
  })));

  /* diagnostics: the page only presses 'diag_copy' or 'diag_issue'; the report is built, scrubbed and the address fixed in the app */
  $('#diagCopy').addEventListener('click', () => send('diag_copy'));
  $('#diagIssue').addEventListener('click', () => Dialogs.ask({
    eyebrow: 'A page will open', title: 'Report a problem on GitHub?',
    body: '<p class="hint" style="font-size:15px;margin:0 0 10px">AIRSTINT copies an <b>anonymous</b> diagnostics report (no user name, computer name, folders or addresses) and opens a new bug report on <b>github.com</b> in your browser. You need a GitHub account.</p>' +
          '<p class="hint" style="font-size:15px;margin:0">Nothing is sent until you press <b>Submit</b> there. Paste the report where it says, read it, and write what happened.</p>',
    ok: 'Copy and open GitHub', onOk: () => send('diag_issue')
  }));

  /* flip axes: each output the game reads can be mirrored (stored with the profile's tuning, so it applies at once) */
  const FLIPS = [['steer', 'Steering', 'Windows calls it the Z axis. Turning right should fill the bar'], ['throttle', 'Throttle', 'Windows calls it the Slider'], ['brake', 'Brake', 'Windows calls it the Z rotation'],
                 ['lx', 'Left thumbstick X', 'X axis'], ['ly', 'Left thumbstick Y', 'Y axis: up should read up'], ['rx', 'Right thumbstick X', 'X rotation'], ['ry', 'Right thumbstick Y', 'Y rotation']];
  $('#flipList').addEventListener('click', e => {
    const b = e.target.closest('button[data-flip]'); if (!b) return;
    send(`bind:tune:flip_${b.dataset.flip}:${b.getAttribute('aria-checked') === 'true' ? 'down' : 'up'}`);
  });
  const FLIP_DEFAULTS = { ly: true, ry: true };    /* the thumbstick Y axes are mirrored out of the box (src/input_map.py), so only a difference from that counts as 'changed' */
  const renderFlips = f => { const any = FLIPS.some(([k]) => !!f[k] !== !!FLIP_DEFAULTS[k]); const bd = $('#flipBadge'); if (bd) bd.hidden = !any; renderFlipRows(f); };
  const renderFlipRows = f => setHTML($('#flipList'), FLIPS.map(([k, name, note]) =>
    `<div class="set"><div class="lab">${name}<small>${note}</small></div><button class="sw" role="switch" aria-checked="${!!f[k]}" data-flip="${k}" aria-label="Flip ${name}"></button></div>`).join(''));

  /* Power saving: one choice that sets the three speed rows together (they stay under Advanced for mixing) */
  const RATE_KEYS = ['wheel_rate', 'panel_rate', 'desktop_rate'];
  $('#powerSeg').addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    RATE_KEYS.forEach(k => send(`set:${k}:${b.dataset.v}`));
  });

  const CAP_VALUES = ['0', '50', '100', '300', '500'];
  const capture = () => { try { const v = localStorage.getItem('airstint.driveCapture'); return CAP_VALUES.includes(v) ? v : '0'; } catch (e) { return '0'; } };
  $('#capSeg').addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    setSeg($('#capSeg'), b.dataset.v); if (window.setDriveCapture) window.setDriveCapture(b.dataset.v);
  });

  /* the wheel service: where it stands and what to do about it (the app starts and stops it by itself; these are for when it needs a hand) */
  const SVC = { running: ['go', 'Running'], starting: ['warn', 'Starting'], stopping: ['warn', 'Stopping'], stopped: [null, 'Stopped'], missing: ['stop', 'Not installed'], unknown: [null, 'Checking'] };
  /* stopping the service pulls the wheel out from under a running game, so Stop and Restart ask first */
  for (const [id, verb] of [['svcStop', 'Stop'], ['svcRestart', 'Restart']]) {
    const b = $('#' + id); if (!b) continue;
    b.addEventListener('click', e => {
      e.stopImmediatePropagation(); e.preventDefault();
      Dialogs.ask({ eyebrow: 'Before you go on', title: `${verb} the wheel service?`, body: '<p class="hint" style="font-size:15px;margin:0">Stopping removes the wheel from any running game.</p>', ok: verb, onOk: () => send('svc:' + verb.toLowerCase()) });
    }, true);
  }
  function renderService(v) {
    const [tone, text] = SVC[v.state] || SVC.unknown;
    led($('#svcLed'), tone); setText($('#svcTxt'), text); setText($('#svcNote'), v.note || '');
    setSw($('#svcAuto'), v.auto); setSw($('#svcFollow'), v.follow);
    $('#svcStart').disabled = v.state === 'running' || v.state === 'missing';
    $('#svcStop').disabled = v.state === 'stopped' || v.state === 'missing';
  }

  function render(s) {
    setSw($('#swCalm'), calm());
    setSeg($('#capSeg'), capture());
    { const r = RATE_KEYS.map(k => s.s[k]); setSeg($('#powerSeg'), r.every(x => x === r[0]) ? r[0] : ''); }   /* mixed: neither button lit */
    renderService(s.set.svc);
    renderFlips(s.set.flips);
    setSeg($('#logLayoutSeg'), logLayout());
    led($('#runLed'), s.run ? 'go' : null);
    setText($('#runTxt'), s.run ? 'Running' : 'Stopped');
    setText($('#runHint'), s.run ? 'Started automatically when the window opened.' : 'Press Start controls on Drive, or in the title bar.');
    setSeg($('#outSeg'), s.s.output);
    $('#bindBtn').disabled = !s.run;
    setHTML($('#slotList'), s.set.slots.map((x, i) => `<div><i class="led ${x.ok ? 'go' : ''}"></i>Slot ${i + 1}<small>${esc(x.text)}</small></div>`).join(''));
  }
  Pages.setup = { render };
})();
