'use strict';
/* Help: a topic list on the left, the article on the right. The text lives here and is plain HTML; the pictures are small drawings
   in the same colours as the app, so they stay sharp at any size and do not go out of date like screenshots.
     data-goto="feel"   inside an article: a button that opens that tab (and leaves Help)
     data-help="feel"   anywhere in the window (the ? on each page): opens Help at that topic                                   */
(() => {
  /* ---------- the drawings ---------- */
  const svg = (vb, body, label) => `<svg class="dg" viewBox="${vb}" role="img" aria-label="${label}">${body}</svg>`;
  const node = (x, y, w, h, text, cls = '') => `<rect class="bx ${cls}" x="${x}" y="${y}" width="${w}" height="${h}" rx="9"/><text class="tx mid" x="${x + w / 2}" y="${y + h / 2 + 4}" text-anchor="middle">${text}</text>`;
  const arrow = (x1, y, x2) => `<path class="ln" d="M${x1} ${y}H${x2 - 5}"/><path class="ln" d="M${x2 - 9} ${y - 4}L${x2 - 4} ${y}L${x2 - 9} ${y + 4}"/>`;

  const D = {};
  D.start = svg('0 0 520 100', ['SteamVR', 'Wheel service', 'Controllers', 'Pedals', 'Recenter'].map((t, i) => {
    const x = i * 108;
    return `<circle class="dot" cx="${x + 44}" cy="16" r="11"/><text class="tx num" x="${x + 44}" y="20.5" text-anchor="middle">${i + 1}</text>` + node(x, 40, 88, 44, t) + (i < 4 ? arrow(x + 88, 62, x + 108) : '');
  }).join(''), 'The five first-time setup steps in order: SteamVR, Wheel service, Controllers, Pedals, Recenter');

  D.bind = svg('0 0 520 176', `
    <circle class="bx" cx="78" cy="64" r="44"/><circle class="ln" cx="78" cy="64" r="14"/><path class="ln" d="M36 52L64 60M120 52L92 60M78 78V106"/>
    <circle class="dot hot" cx="55" cy="40" r="7"/><circle class="dot" cx="101" cy="40" r="5"/><circle class="dot" cx="66" cy="88" r="5"/><circle class="dot" cx="90" cy="88" r="5"/>
    <rect class="bx" x="336" y="30" width="150" height="64" rx="30"/><circle class="dot hot" cx="438" cy="52" r="8"/><circle class="dot" cx="462" cy="66" r="6"/><circle class="dot" cx="372" cy="70" r="8"/><path class="ln" d="M404 48v26M391 61h26"/>
    <path class="ln dash" d="M63 36C140 -2 330 4 428 46"/><path class="ln" d="M421 39L430 47L419 51"/>
    <text class="tx hd2" x="78" y="128" text-anchor="middle">1 · Pick on the wheel</text><text class="tx hd2" x="411" y="128" text-anchor="middle">2 · Pick on the controllers</text>
    <rect class="bx bar" x="20" y="142" width="480" height="28" rx="10"/><text class="tx mid" x="260" y="160" text-anchor="middle">3 · Tune the input (a bar over the bottom of the page)</text>`,
  'A wheel button is picked first, then a controller button, then the input is tuned in a bar at the bottom');

  D.feel = svg('0 0 520 176', `
    <rect class="dz" x="121" y="12" width="18" height="144"/>
    <path class="grid" d="M30 12V156M130 12V156M230 12V156M30 12H230M30 84H230M30 156H230"/>
    <path class="ln dash" d="M30 156L230 12"/>
    <path class="now" d="M30 156C86 152 100 108 130 84C160 60 174 16 230 12"/>
    <circle class="dot hot" cx="176" cy="45" r="6"/>
    <text class="tx small" x="30" y="171">FULL LEFT</text><text class="tx small" x="130" y="171" text-anchor="middle">HANDS</text><text class="tx small" x="230" y="171" text-anchor="end">FULL RIGHT</text>
    <text class="tx small" x="36" y="24">GAME</text>
    <path class="now" d="M290 40h30"/><text class="tx" x="330" y="44">What the game gets</text>
    <path class="ln dash" d="M290 70h30"/><text class="tx" x="330" y="74">Before your last change</text>
    <rect class="dz" x="290" y="92" width="30" height="14"/><text class="tx" x="330" y="103">Dead zone: small moves do nothing</text>
    <circle class="dot hot" cx="305" cy="130" r="6"/><text class="tx" x="330" y="134">Where your hands are now</text>`,
  'The response curve: hands across, game steering up. A soft centre curve is drawn against a straight dashed line, with the dead zone shaded in the middle');

  D.log = svg('0 0 520 176', `
    <path class="grid" d="M10 10H510M10 86H510M10 166H510"/>
    <path class="now" d="M10 48C60 48 70 22 112 26S170 70 222 64S300 22 342 34S420 52 510 44"/>
    <path class="ln dash" d="M10 52C60 52 72 30 112 34S172 66 224 62S300 28 342 38S420 54 510 48"/>
    <path class="gofill" d="M10 166V150H70L90 112H150L170 100H240L262 140H300L322 108H400L420 96H470L490 140H510V166Z"/>
    <path class="gol" d="M10 150H70L90 112H150L170 100H240L262 140"/>
    <path class="stfill" d="M262 166V140L282 110H312L328 140V166Z"/>
    <path class="stl" d="M262 140L282 110H312L328 140"/>
    <path class="ln dash" d="M500 6V170"/>
    <text class="tx small" x="14" y="20">STEERING</text><text class="tx small" x="14" y="100">THROTTLE AND BRAKE</text><text class="tx small" x="496" y="20" text-anchor="end">NOW</text>
    <g class="pills"><rect class="bx" x="120" y="168" width="14" height="6" rx="3"/><rect class="bx" x="352" y="168" width="14" height="6" rx="3"/></g>`,
  'The input log: a steering line with a dashed hands line, throttle in green and brake in red, and the newest moment on the right');

  D.names = svg('0 0 520 176', `
    <text class="tx small" x="0" y="12">GROUP  |  PART</text>
    <rect class="bx" x="0" y="22" width="150" height="26" rx="8"/><text class="tx mono" x="10" y="39">Left X | cap</text><text class="tx go-t" x="160" y="39">moves with the button</text>
    <rect class="bx" x="0" y="56" width="150" height="26" rx="8"/><text class="tx mono" x="10" y="73">Left X | bezel</text><text class="tx" x="160" y="73">stays put</text>
    <rect class="bx" x="0" y="90" width="150" height="26" rx="8"/><text class="tx mono" x="10" y="107">Right paddle | blade</text><text class="tx go-t" x="160" y="107">pulls towards you</text>
    ${[0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map(i => `<circle class="led-${i < 4 ? 'g' : i < 7 ? 'y' : 'r'}" cx="${22 + i * 28}" cy="150" r="9"/><text class="tx small" x="${22 + i * 28}" y="171" text-anchor="middle">${i + 1}</text>`).join('')}
    <text class="tx" x="316" y="154">Rev LED 01 to 10, first to last</text>`,
  'Object names follow the rule group, bar, part. RPM lights are numbered one to ten and come on in that order');

  D.chain = svg('0 0 520 118', ['Controllers', 'AIRSTINT', 'Wheel Service', 'Game'].map((t, i) => node(i * 140, 18, 100, 42, t, i === 1 ? 'hot' : '') + (i < 3 ? arrow(i * 140 + 100, 39, i * 140 + 140) : '')).join('') + `
    <text class="tx small" x="50" y="88" text-anchor="middle">CHECK STEAMVR</text><text class="tx small" x="190" y="88" text-anchor="middle">GAME BUTTONS GRID</text><text class="tx small" x="330" y="88" text-anchor="middle">SERVICE INSTALLED</text><text class="tx small" x="470" y="88" text-anchor="middle">SAME RANGE IN GAME</text>`,
  'The path from your hands to the game, with what to check at each step');

  /* ---------- the articles ---------- */
  const go = (page, label) => `<p><button class="btn sm" data-goto="${page}">${label}</button></p>`;
  const ARTICLES = [
    { id: 'start', title: 'Getting started', blurb: 'From a fresh install to driving.', page: 'setup', keys: 'first time setup steamvr service pedals recenter begin install start controls',
      html: `
        <p>AIRSTINT puts a racing wheel in front of you in VR and sends what you do with it to your game. The first-time setup walks through five steps, and you can run it again any time from the sidebar.</p>
        ${D.start}
        <ol class="steps">
          <li><b>SteamVR.</b> Open SteamVR and switch on your headset and controllers. <b>Check SteamVR</b> (Settings) confirms Windows can see them.</li>
          <li><b>Wheel service.</b> A racing wheel in a game needs the AIRSTINT Wheel Service, installed once by running <b>Install-AIRSTINT-Wheel.cmd</b> from the AIRSTINT folder (Windows asks for permission). Then pick the game output: <b>Wheel</b>, <b>Xbox pad</b>, <b>Both</b> or <b>None</b>. ViGEmBus (a small driver that the Xbox pad output uses; its author has retired it) is optional: only the Xbox pad output needs it.</li>
          <li><b>Controllers.</b> Start the controls (<b>Start controls</b> on Drive, or from the title bar), then open the SteamVR bindings to review the actions for your controllers.</li>
          <li><b>Pedals.</b> Pull the controls you bound to throttle and brake and watch the readings.</li>
          <li><b>Recenter.</b> Close the SteamVR dashboard, look where you want the wheel and press <b>Recenter</b>. It appears after the countdown.</li>
        </ol>
        <h3>What the tabs do</h3>
        <ul>
          <li><b>Drive</b>: what the game is getting right now, plus Start controls (Stop while they run), Pause and Recenter. Vibration is a quick setting here.</li>
          <li><b>Wheel</b>: which wheel model you hold, its size and where it sits.</li>
          <li><b>Feel</b>: how your hands turn into steering and how hard the game pushes back.</li>
          <li><b>Controls</b>: which controller button does which wheel control.</li>
          <li><b>Settings</b>: game output, SteamVR, performance and display.</li>
        </ul>
        <p>AIRSTINT does the rest by itself: when it opens it starts the wheel service and the controls (waiting for SteamVR if needed), so you never have to take the headset off for it. That is the switch <b>Start controls when AIRSTINT opens</b> under <b>Settings, Wheel service</b>. You can also start the controls yourself from <b>Start controls</b> on Drive or from the title bar. When AIRSTINT closes, or you press <b>Stop</b> on Drive, the controls stop and the wheel service removes the wheel about 15 seconds later by itself, even after a crash. The service keeps running; <b>Also stop the wheel service when AIRSTINT closes</b> (off is recommended) and the Start, Stop and Restart buttons in that card control the service itself.</p>
        <p class="note">The first time, press <b>Allow AIRSTINT to manage it</b> there. Windows asks once; after that no prompt is needed. Everything you change is saved by itself. Game output and the SteamVR input mode apply the next time the controls start.</p>
        ${go('setup', 'Open Settings')}` },

    { id: 'binding', title: 'Binding buttons', blurb: 'Wheel controls on controller buttons.', page: 'buttons', keys: 'controls assign bind buttons profile shifted layer tune touch fingers hold the wheel trigger grip stick',
      html: `
        <p><b>Essentials:</b> the first time you open Controls you can start with a short guided setup (the <b>Essentials</b> button runs it again any time). It asks, one step at a time, which trigger is throttle and brake, how you shift (a stick, face buttons or a hard grip squeeze), which buttons are Confirm and Back in menus, and which stick or trackpad is the menu D-pad. Confirm and Back send a wheel button and an Xbox button together, so a game can read either one. Nothing is saved until Apply, and buttons that already do something are left alone unless you tick Replace.</p>
        <p><b>The quick way:</b> click a wheel control, then simply <b>press or touch the input on the controller</b>. It binds by itself and moves on to the next free slot (a D-pad takes its four directions one after the other). Touch up, left, right and down on the pad are separate inputs. <b>Bind everything</b> walks through every wheel control that has no input yet, with Back, Skip and Stop. The controls must be running for this; you can always click the controller drawing instead.</p>
        <p>Binding is three small steps on the <b>Assign</b> tab. You always see the wheel and both controllers; the tuning options come up when you need them.</p>
        ${D.bind}
        <ol class="steps">
          <li><b>Pick on the wheel.</b> Click the wheel control you want to give a button to. <b>Normal</b> and <b>Shifted</b> switch between the two layers, so one button can do two jobs.</li>
          <li><b>Pick on the controllers.</b> Click the controller button that should do it. Trigger pull and grip squeeze are fixed. A stick is either directions or analog axes.</li>
          <li><b>Tune the input.</b> A bar slides up over the bottom of the page with the options for that input and a list of what is bound. Close it with the × or <kbd>Esc</kbd> when you are done. On an ultrawide window it stays docked beside the wheel.</li>
        </ol>
        <h3>Other tabs on this page</h3>
        <ul>
          <li><b>Touch &amp; press</b>: how sensitive the controllers are.</li>
          <li><b>Fingers</b>: the finger settings for the controllers.</li>
          <li><b>Hold the wheel</b>: how you grab the wheel to steer.</li>
        </ul>
        <h3>Grip, finger curls and extra buttons</h3>
        <p>Grip touch, hard squeeze, tap, each finger's curl and each finger's hard curl are inputs of their own. They have no wheel control, so each can send an <b>Extra button</b>: open <b>Extra buttons</b> under the wheel (the Functions row), pick a number, then pick the controller input. Until you bind one, an input sends nothing. A tap goes to whichever control you bind it to, such as a paddle.</p>
        <p class="note">The Windows Game Controllers window (joy.cpl) shows buttons 1 to 32 only. The wheel has 32 buttons, so extra buttons numbered above 32 do not reach the game through it. For squeezes that barely register, the <b>Hard squeeze</b> level goes down to 5%.</p>
        <h3>What Windows sees (the Game Controllers window, joy.cpl)</h3>
        <ul>
          <li><b>Steering</b>, <b>Throttle</b> and <b>Brake</b> each have a bar of their own: Z axis, Slider and Z rotation.</li>
          <li>The wheel has <b>seven axes</b>. The Windows Game Controllers window (joy.cpl) shows only six, so one axis has no bar there.</li>
          <li>The <b>left thumbstick</b> is the X/Y cross box and the <b>right thumbstick</b> is X and Y rotation, once the stick is set to analog axes (new profiles start that way). <b>Controls, Touch &amp; press, Thumbstick dead zone</b> (5% to begin with) stops a stick that rests a little off centre from drifting. <b>Settings, Advanced, Flip axes</b> mirrors any output (steering, throttle, brake or a stick axis) if a game or the Game Controllers window (joy.cpl) shows it the wrong way round. To see every axis and both hats, <b>Settings, Open gamepad tester</b> opens a tester page in your browser (it asks first).</li>
          <li>The wheel has <b>two POV hats</b> (the four-way pads Windows calls hats). Give a trackpad's four directions to H1 or H2 under Extra buttons and hats on Assign. Hat 1 is also what the wheel's own D-pad sends. Windows sees them as POV hat 1 and POV hat 2, each with all eight directions.</li>
        </ul>
        <h3>Profiles</h3>
        <p>A binding profile is a saved set of bindings. On Controls, the chip with the profile's name opens the profile menu: switch, make a new one, set the default or start over. <b>Manage profiles</b> is in that menu and in the title-bar Profile menu.</p>
        <p class="note">If a game does not respond, look at the <b>Game buttons</b> grid on Drive first. A button lights white while it is pressed and is outlined when it has something assigned.</p>
        ${go('buttons', 'Open Controls')}` },

    { id: 'feel', title: 'Feel and curves', blurb: 'Response curve, dead zone, forces.', page: 'feel', keys: 'feel curve response linear soft sharp custom dead zone smoothing steering range lock to lock undo game forces resistance weight vibration damping pedals swap hands',
      html: `
        <p>The <b>Response</b> graph shows how your hands turn into game steering: your hand angle across, what the game gets up. A straight diagonal is one-to-one.</p>
        ${D.feel}
        <h3>Steering</h3>
        <ul>
          <li><b>Curve.</b> <b>Linear</b> is one-to-one. <b>Soft centre</b> is calmer near the middle. <b>Sharp</b> is quicker. <b>Custom</b> lets you drag handles on the graph to draw your own.</li>
          <li><b>Steering range</b> is lock to lock, the way games show it. Set the same number in the game.</li>
          <li><b>Wheel follows your hands.</b> On, the wheel you see turns exactly with your hands while the game still gets the curve. Off, the wheel you see turns with what the game gets.</li>
          <li><b>Centre dead zone</b> ignores tiny moves near the middle. <b>Hand smoothing</b> calms shaky hands at the price of a little delay.</li>
        </ul>
        <h3>Changes save themselves</h3>
        <p>There is nothing to confirm. The dashed line on the graph is how the curve was before your latest change, and the curve's <b>Undo</b> goes back to it (<b>Reset</b> returns it to the straight line). There is no page-level Undo.</p>
        <h3>Game forces</h3>
        <ul>
          <li>The <b>On / Off</b> switch turns the wheel's own physics on. <b>Direct</b> makes the wheel follow your hands. <b>Resistance</b> lets the game push back.</li>
          <li><b>Weight</b>, <b>Resistance</b>, <b>Vibration</b> and <b>Return to centre</b> set how heavy, how hard and how fast the wheel recentres when you let go.</li>
          <li><b>Force direction</b> flips games that push the wrong way. <b>Swap pedals</b> exchanges throttle and brake.</li>
        </ul>
        ${go('feel', 'Open Feel')}` },

    { id: 'drive-log', title: 'The Drive tab and input log', blurb: 'Read the live graph.', page: 'drive', keys: 'drive input log graph steering throttle brake hands pause graph 10 30 60 seconds combined separate game buttons pause recenter',
      html: `
        <p>The Drive tab shows what the game gets right now. The big gauge is the steering wheel; the <b>Input log</b> beside it draws the last few seconds like a data-logger.</p>
        ${D.log}
        <ul>
          <li><b>Steering</b> is the white line, <b>throttle</b> green and <b>brake</b> red. Small pills along the bottom mark button presses.</li>
          <li><b>10 s / 30 s / 60 s</b> picks how much time the graph shows.</li>
          <li><b>Hands</b> adds a dashed line for where your hands are, drawn under what the game gets. The gap between the two lines is your curve at work.</li>
          <li><b>Pause graph</b> stops the graph. Drag it to look back, and hover for the values at that moment.</li>
          <li>The log records <b>every frame</b> the wheel makes. If that is too heavy for your PC, <b>Settings, Display, Drive capture</b> can slow it to one reading every 0.05, 0.1, 0.3 or 0.5 s.</li>
        </ul>
        <h3>Separate or combined</h3>
        <p>In <b>Settings, Display</b>, <b>Input log on Drive</b> chooses the layout. <b>Separate</b> gives steering its own lane above the pedals. <b>Combined</b> draws everything in one graph, with the steering scale on the right and the pedal scale on the left.</p>
        <h3>The rest of the tab</h3>
        <ul>
          <li><b>Pause</b> holds the output to the game until you press Resume. <b>Recenter</b> puts the wheel where you are looking.</li>
          <li><b>Game buttons</b> shows the 32 buttons the game can see: white while pressed, outlined when something is assigned.</li>
        </ul>
        ${go('drive', 'Open Drive')}` },

    { id: 'blender', title: 'Blender wheel setup', blurb: 'Name the parts of your own wheel model.', page: 'wheel', keys: 'blender model glb gltf wheel parts names rev led rpm lights paddle encoder button pivot origin export orientation hub split fused mesh',
      html: `
        <p>A wheel model loads and looks right even if you do nothing. To make buttons press, paddles pull and RPM lights light, name the <b>objects</b> in Blender with one rule: <code>Group | part</code>.</p>
        ${D.names}
        <h3>The rule</h3>
        <ul>
          <li><b>Group</b> names one control: <code>Left X</code>, <code>Right paddle</code>, <code>Left encoder</code>, <code>Rev LED 03</code>, <code>Status LED</code>.</li>
          <li><b>part</b> says what the object is. Name the <i>object</i> (the name in the Outliner), not only its mesh data.</li>
          <li>The <code>|</code> can also be <code>_</code> or <code>.</code>. Upper and lower case do not matter, and <code>L</code> / <code>R</code> mean left / right.</li>
        </ul>
        <table class="tbl"><tr><th>Control</th><th>Group contains</th><th>Moves</th><th>Stays put</th></tr>
          <tr><td>Button</td><td>a <code>cap</code>, <code>button</code> or <code>key</code> part</td><td>cap, mark, legend</td><td>bezel, recess, surround</td></tr>
          <tr><td>Paddle</td><td>the word <code>paddle</code></td><td>shift, blade, lever, legend</td><td>mount, recess</td></tr>
          <tr><td>Rotary encoder</td><td>the word <code>encoder</code></td><td>cap, knurled, flute, indicator</td><td>base, pod, insert, ring, label</td></tr>
          <tr><td>Status light</td><td><code>Status LED</code></td><td>lens</td><td>surround</td></tr></table>
        <h3>RPM lights</h3>
        <p>Each light is its own object with its own material, named <b>Rev</b>, <b>RPM</b> or <b>Shift</b> + <b>LED</b>, <b>Light</b> or <b>Lamp</b> + its number: <code>Rev LED 03</code>, <code>RPM_Light_3</code> and <code>Shift LED 1</code> all work. Number 1 comes on first and the last number at the limit. The colour is the material's <b>Base Color</b>, so make them green, then yellow, then red, or however you like.</p>
        <p>The script <code>tools/blender/make_rev_leds.py</code> in the AIRSTINT folder creates ten numbered lights under an empty called <code>Rev LEDs</code>. Move that empty to where the lights sit on your wheel.</p>
        <h3>Pivots (where each part turns) and orientation</h3>
        <ul>
          <li>Put each object's <b>origin</b> where it turns or presses from: a paddle's hinge, a button's centre. Blender's Set Origin does it.</li>
          <li>Export <b>glTF Binary (.glb)</b> with the wheel's front facing +Z (front towards -Y with +Y Up ticked). The size you model is the size it is shown at: a 30 cm wheel is 0.30 m.</li>
        </ul>
        <h3>My buttons are all inside one mesh</h3>
        <p>Many downloaded wheels fuse every button and paddle into one hub. <code>tools/blender/split_hub_into_controls.py</code> cuts them out and names them for you, with no labelling by hand, and writes a .glb plus a colour-coded preview picture of what it decided.</p>
        <p class="note">Choose the file with <b>Choose model</b> on the Wheel tab. The Parts list there shows what AIRSTINT found. The full reference is <code>docs/wheel-model-naming.md</code>.</p>
        ${go('wheel', 'Open Wheel')}` },

    { id: 'trouble', title: 'Troubleshooting', blurb: 'When the game does not respond.', page: 'setup', keys: 'problem fix not working no wheel detected game does not respond wrong direction backwards pedals swapped steamvr bindings log service vigem xbox',
      html: `
        <p>Work along the path from your hands to the game and stop at the first step that fails.</p>
        ${D.chain}
        <h3>The game does not respond at all</h3>
        <ul>
          <li><b>Check SteamVR</b> (Settings). If it cannot see your headset and controllers, nothing after it will work.</li>
          <li>Press a bound button and watch the <b>Game buttons</b> grid on Drive. If it lights, AIRSTINT is working and the problem is in the game's own controller settings. If it stays dark, the binding or the SteamVR input is the problem.</li>
          <li>The racing wheel needs the <b>AIRSTINT Wheel Service</b> installed. If it is not, run <b>Install-AIRSTINT-Wheel.cmd</b> from the AIRSTINT folder once. ViGEmBus is optional (retired by its author) and only needed for the <b>Xbox pad</b> output. <b>Game output</b> (Settings) applies the next time the controls start.</li>
          <li><b>Open log</b> (Settings) shows what AIRSTINT is doing and any errors.</li>
        </ul>
        <h3>It steers, but wrongly</h3>
        <ul>
          <li><b>Turns too far or not far enough:</b> set the <b>Steering range</b> on Feel to the same number as in the game.</li>
          <li><b>Pushes the wrong way:</b> <b>Force direction</b> on Feel, set to Reversed.</li>
          <li><b>Throttle and brake swapped:</b> <b>Swap pedals</b> on Feel.</li>
        </ul>
        <h3>The wheel is in the wrong place</h3>
        <p>Use <b>Recenter</b>, then adjust <b>Distance in front</b> and <b>Drop below eyes</b> in the Position card on the Wheel page, and <b>Tilt</b> and <b>Turn</b> in the Angle and look card.</p>
        <h3>The input log is empty</h3>
        <p>The log only records while the controls are running. Start them with <b>Start controls</b> on Drive or from the title bar.</p>
        ${go('setup', 'Open Settings')}` }
  ];

  /* ---------- the page ---------- */
  const byId = Object.fromEntries(ARTICLES.map(a => [a.id, a]));
  const plain = {};
  const textOf = a => plain[a.id] || (plain[a.id] = (() => { const d = document.createElement('div'); d.innerHTML = a.html; return (a.title + ' ' + a.blurb + ' ' + a.keys + ' ' + d.textContent).toLowerCase(); })());
  const store = { get() { try { return localStorage.getItem('airstint.helpTopic'); } catch (e) { return null; } }, set(v) { try { localStorage.setItem('airstint.helpTopic', v); } catch (e) {} } };
  let current = byId[store.get()] ? store.get() : 'start', query = '';

  function renderList() {
    const q = query.trim().toLowerCase();
    const words = q.split(/\s+/).filter(Boolean);
    const starts = words.map(w => new RegExp('(^|[^a-z0-9])' + w.replace(/[^a-z0-9]/g, c => '\\' + c)));      // a word has to START with what you typed
    const shown = ARTICLES.filter(a => starts.every(re => re.test(textOf(a))));
    $('#helpList').innerHTML = shown.map(a => `<button class="ht" data-topic="${a.id}" aria-current="${a.id === current}"><b>${esc(a.title)}</b><span>${esc(a.blurb)}</span></button>`).join('')
      || '<p class="hint" style="padding:8px 10px;margin:0">No topic matches that. Try fewer or different words.</p>';
  }
  function renderArticle() {
    const a = byId[current];
    $('#helpBody').innerHTML = `<div class="eyebrow">Help</div><h2>${esc(a.title)}</h2>${a.html}`;
    $('#helpBody').parentElement.scrollTop = 0;
  }
  function show(id) { if (!byId[id]) return; current = id; store.set(id); renderList(); renderArticle(); }

  window.openHelp = id => {
    if (id) show(id);
    query = ''; $('#helpSearch').value = ''; renderList();
    window.navTo('help');
  };

  document.addEventListener('click', e => {
    const t = e.target;
    const q = t.closest('[data-help]');
    if (q) { e.preventDefault(); return window.openHelp(q.dataset.help); }
    const topic = t.closest('.ht[data-topic]');
    if (topic) return show(topic.dataset.topic);
    const g = t.closest('#helpBody [data-goto]');
    if (g) return window.navTo(g.dataset.goto);
  });
  document.addEventListener('DOMContentLoaded', () => {
    $('#helpSearch').addEventListener('input', e => {
      query = e.target.value; renderList();
      const first = $('#helpList .ht'); const a = byId[current];
      if (first && !$('#helpList .ht[aria-current="true"]') && query.trim()) show(first.dataset.topic);      // the open topic dropped out of the results: show the best match
      else if (!a) renderArticle();
    });
    renderList(); renderArticle();
  });
})();
