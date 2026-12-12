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
          '<p class="hint" style="font-size:15px;margin:0">Keep AIRSTINT open with the controls started, then press a button or move a stick on the wheel: the page only sees a controller after it has been used once. It shows every axis and both hats, which joy.cpl cannot.</p>',
    ok: 'Open the page', onOk: () => send('open_tester')
  }));

  /* Ko-fi: the page only presses 'open_kofi'; the address itself is fixed in the app (launcher.SUPPORT_URL) */
  document.querySelectorAll('.kofi-link').forEach(b => b.addEventListener('click', () => Dialogs.ask({
    eyebrow: 'A page will open', title: 'Support AIRSTINT on Ko-fi?',
    body: '<p class="hint" style="font-size:15px;margin:0 0 10px">This opens <b>ko-fi.com/nmabel</b> in your default web browser. It is a website outside AIRSTINT.</p>' +
          '<p class="hint" style="font-size:15px;margin:0">AIRSTINT stays free either way. Thank you for thinking of it.</p>',
    ok: 'Open Ko-fi', onOk: () => send('open_kofi')
  })));

  /* flip axes: each output the game reads can be mirrored (stored with the profile's tuning, so it applies at once) */
  const FLIPS = [['steer', 'Steering', 'The Z axis. Turning right should fill the bar'], ['throttle', 'Throttle', 'The Slider'], ['brake', 'Brake', 'The Z rotation'],
                 ['lx', 'Left thumbstick X', 'X axis'], ['ly', 'Left thumbstick Y', 'Y axis: up should read up'], ['rx', 'Right thumbstick X', 'X rotation'], ['ry', 'Right thumbstick Y', 'Y rotation']];
  $('#flipList').addEventListener('click', e => {
    const b = e.target.closest('button[data-flip]'); if (!b) return;
    send(`bind:tune:flip_${b.dataset.flip}:${b.getAttribute('aria-checked') === 'true' ? 'down' : 'up'}`);
  });
  const renderFlips = f => { const any = FLIPS.some(([k]) => f[k]); const bd = $('#flipBadge'); if (bd) bd.hidden = !any; renderFlipRows(f); };
  const renderFlipRows = f => setHTML($('#flipList'), FLIPS.map(([k, name, note]) =>
    `<div class="set"><div class="lab">${name}<small>${note}</small></div><button class="sw" role="switch" aria-checked="${!!f[k]}" data-flip="${k}" aria-label="Flip ${name}"></button></div>`).join(''));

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
