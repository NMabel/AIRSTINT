# AIRSTINT operations guide

> The project overview lives in the [README](../README.md). This is the detailed setup, behaviour and troubleshooting reference.

AIRSTINT is a beta Windows utility for using VR controllers as racing inputs for any racing game through SteamVR. It is built and tested with Valve Index controllers; other controllers are expected to work through SteamVR bindings, untested. Index tracking, steering, pedals, controller inputs, and the HIDMaestro wheel have been checked in Windows; the user completed a successful F1 2013 drive with Steering Wheel input override. The overlay is a shaded wheel mesh rendered on a flat compositor surface.

## The window

AIRSTINT.exe opens the desktop window, which is drawn by Microsoft Edge WebView2. Its pages are **Drive**, **Wheel**, **Feel**, **Controls**, **Settings** and **Help**; the **?** button on each page opens the matching Help topic. **Run first-time setup** (bottom of the sidebar) reopens the guided setup. The older Tk window opens only with `--classic`; it is no longer the normal window.

The window does not show a start-up animation; the animation only plays with `--classic` (click, Space or Escape skips it, `--skip-intro` opens the panel directly). The in-headset start-up show (see below) is separate and always plays.

Command-line flags (add them to a shortcut): `--no-auto-start` (open without starting the controls), `--allow-multiple` (do not ask about or close another running copy), `--classic` (old Tk window), `--no-gpu-window` (Tk window only: force the plain canvas), `--haptic-check` (see the end of this guide).

## Where files live

AIRSTINT is portable. `settings.json`, `web-window.json` (window size and place) and the `data` folder (binding profiles, wheel part profiles, controller drawings, 3D wheel cache, web window cache) sit next to `AIRSTINT.exe`; nothing is written to `%APPDATA%`. The first time a new version starts, an existing `%APPDATA%\AIRSTINT` folder is copied into `data` once (the old folder is left alone). If the folder cannot be written, `data` falls back to `%TEMP%\AIRSTINT-data`. Keep `actions.json`, `bindings_index.json`, `bindings_index_assign.json` and `virtual-cockpit.vrmanifest` beside the executable.

Logs, next to the executable: `airstint-app.log` (the window's own messages and crashes) and `airstint.log` (the controls; started afresh each time the controls start). **Settings > SteamVR > Open log** opens the controls log. `wheel-host-error.log` and `ffb-output.log` are written by the wheel host when relevant.

## Automatic initialization

Opening `AIRSTINT.exe` prepares the controls automatically (the **Start controls when AIRSTINT opens** switch under **Settings > Wheel service**; `--no-auto-start` skips it once). If SteamVR is closed, AIRSTINT waits and continues once SteamVR opens. Preparation runs in the background so the desktop stays responsive. The saved output choice (**Settings > Game output**: Wheel, Xbox pad, Both, None) is respected, including monitor-only mode with None.

There is no calibration step. When the controls start, a 5-second AIRSTINT start-up show plays in front of you, then the wheel appears in the direction you are looking at that moment; driving input stays neutral until then. On **Drive**, **Stop** ends the session (it asks first if a game is using the wheel) and the main button reads **Start controls** while stopped and **Recenter** while running. Closing the window also stops the controls.

## First-time setup

The guided setup has five steps: **SteamVR**, **Wheel service**, **Controllers**, **Pedals**, **Recenter**. **Check SteamVR** (Settings > SteamVR) inspects the runtime, headset and SteamVR server and shows its result as a message in the window.

## Wheel service (virtual wheel)

The wheel output needs the **AIRSTINT Wheel Service**, installed once. Double-click `Install-AIRSTINT-Wheel.cmd` (it needs the `wheel-service` folder beside it); Windows asks for administrator permission. It runs `wheel-service\Install-Service.ps1`, which checks the payload hashes, installs to `C:\Program Files\AIRSTINT Wheel Service`, registers the Windows service `AirstintWheelService` (starts automatically with Windows), allows your Windows account to start and stop it without a prompt, and starts it. Normal launches of AIRSTINT need no elevation. Remove it with `wheel-service\Uninstall-Service.ps1` as administrator.

The service creates the virtual wheel **AIRSTINT Wheel Controller** (VID 1209, PID 5645) and removes it about 15 seconds after the last app lets go of it (measured 18 seconds). It exposes 7 axes (steering = Z, throttle = Slider, brake = Z rotation, the left thumbstick = X and Y, the right thumbstick = X and Y rotation), two POV hats (the left and right pad, 8 directions each) and 32 buttons, plus force feedback. A test showed all 8 hat directions reach Windows through the wheel.

**Settings > Wheel service** shows the state and has **Start**, **Stop** and **Restart** (Stop and Restart ask first), and **Allow AIRSTINT to manage it** (Windows asks once; afterwards AIRSTINT starts and stops the service itself). The switch **Also stop the wheel service when AIRSTINT closes** is best left off: the service removes the wheel by itself a few seconds after AIRSTINT ends, even after a crash.

## First headset test

1. Start SteamVR, put on your headset, and turn on both Index controllers.
2. For a monitor-only check, open `AIRSTINT.exe --no-auto-start`, set **Settings > Game output** to **None**, then press **Start controls** on Drive. Normal launches prepare automatically. Use **Settings > SteamVR > Check SteamVR** to inspect the runtime, headset and SteamVR server.
3. Once setup is ready, face where you want the wheel; it appears there after the start-up show. To place it again, open the SteamVR dashboard, press **Recenter**, look where you want it and close the menu. The start-up show and wheel stay hidden while the SteamVR Dashboard is open.
4. Open **Drive** on the desktop: **Steering**, **Input log** and **Game buttons** show what the game is getting; the live values are calculated by AIRSTINT, not confirmation that a game received them.
5. Open the **AIRSTINT** SteamVR dashboard tab (the in-headset panel; it keeps the older layout). Its pages are **Drive**, **Wheel**, **Feel**, **Buttons** and **Setup**. Drive pauses/resumes, shows wheel visibility and grip mode, and starts recentering. Wheel changes overlay width and position in 5 cm steps. Feel adjusts steering range, dead zone, pedals, dynamics and response. Buttons shows every SteamVR action, the control bound to it and the game button it sends, or opens SteamVR bindings. Setup has the output choices, refresh rates and wheel spawn. The wheel remains hidden over the dashboard and game output is neutral there. When launched through the desktop app, VR changes save automatically and appear in the desktop window; direct console bridge changes are session-only.
6. Press **Stop** on Drive when finished. If startup fails, **Settings > SteamVR > Open log** shows the error.

New settings use `actions` input; `legacy` mode is a fallback (**Settings > SteamVR > Input**; applies the next time the controls start). Existing saved choices are preserved. Index grip, steering, triggers, face buttons and thumbsticks have been checked through the SteamVR actions path. During calibration the bridge also falls back to controller-state poses if Dashboard focus affects the normal pose read. In Actions mode **Open SteamVR bindings** (Settings, and the **SteamVR bindings** button on Controls) opens SteamVR's binding interface. Keep `virtual-cockpit.vrmanifest` beside the executable; check the log if identification or opening bindings fails. Button numbers and gear shifting are set on the **Controls** page and require Actions mode. The two optional axis actions and the bound wheel buttons are forwarded to the virtual wheel.

## Virtual gamepad

Virtual Xbox output requires ViGEmBus to be installed separately; the executable does not install a system driver. After it is installed, choose **Xbox pad** or **Both** under **Settings > Game output**, then verify axes and buttons before trying a game. **Settings > Windows controller slots** lists all XInput slots, including physical controllers; identify the virtual device by watching which slot changes. It also has **Open Windows game controllers** and **Open gamepad tester** (opens a tester page in your browser after asking). The right trigger defaults to throttle and the left trigger to brake; **Swap pedals** on Feel exchanges them. Index A/B buttons can be mapped to Xbox face buttons, shoulders, Start or Back in Actions mode.

Tracking loss and normal shutdown neutralize output. Abrupt termination, a frozen process, or driver failure cannot guarantee a final neutral update. Both controllers must currently be tracked even for one-hand steering. After tracking loss or pausing, release the activation input (grips in Hold mode, the selected toggle button in Toggle mode) before engaging steering again.

## Controls and SteamVR bindings

AIRSTINT does not know your controller. It declares generic **actions** to SteamVR and you bind any physical control of any controller to them in SteamVR's own binding menu (the **SteamVR bindings** button on Controls, **Open SteamVR bindings** on Settings, or SteamVR > Devices > Controller Input Binding). Actions: *Grab wheel* (left/right), *Pedal* (left = brake, right = throttle), *Steering toggle*, *Gear up*, *Gear down*, *Wheel button 1-16*, and two optional extra axes. Only Valve Index (`knuckles`) ships a default binding; every other controller starts with no bindings in SteamVR and is bound by the user. Personal bindings take priority over our defaults and survive updates.

Index defaults: grips grab; the left trigger is *Pedal: Brake* and the right trigger *Pedal: Throttle*; A/B and the left thumbstick click are wheel buttons 1-5; the right thumbstick pushed left/right shifts gears; the left trackpad press is button 7; the right trackpad dpad is *north = Place wheel*, *south = Steering toggle*. The left thumbstick also drives the extra axes. Pedals and Place wheel are single actions you can bind to any control on either hand; the **Swap pedals** option on Feel exchanges throttle and brake. SteamVR keeps your own copy of a binding once you have used the app, so a changed default (or a renamed action) only reaches you after you reset it in SteamVR (Controller Input Binding > AIRSTINT > the default binding) or bind the new actions by hand.

The **Controls** page lists every action, the real control SteamVR has bound to it (read from SteamVR, shown once controls are running; "not bound" otherwise) and which wheel button number (0-32, or off) and Xbox button it sends. Defaults keep the numbers older versions sent (A/B 1-4, gears 5/6, stick clicks 9/10, trackpad presses 11/12). In **Toggle** grip mode (Drive > Quick settings > Grip) the Steering toggle action grabs and releases the wheel; it is never sent to the game. Old hardware-named settings (`toggle_source`, `extra_mappings`, `map_*`, pad-press threshold) are ignored; rebind in SteamVR once. **Settings > Advanced > Flip axes** mirrors any output a game shows reversed.

**Place wheel (move or tilt it with one button).** Bind *Place wheel* in SteamVR (on either hand, or both). Hold it with your hand **on the side of the wheel (9 or 3 o'clock)** and the wheel follows your hand in all three directions; hold it **on the top or bottom (12 or 6 o'clock)** and the wheel tilts as you push or pull that point, so pulling the top towards you tips it towards you. The press decides which one you get, from where your hand is at that moment. Each hand decides on its own, so with both hands bound one hand can move the wheel while the other tilts it. **It faces you while you move it:** holding on a side (one hand, or one on each side) also keeps turning the wheel (yaw) to face your headset, wherever you stand or move it, so you can walk around and see it from every side before you put it down. Tilting from the top or bottom does not turn it. Let go and it stays exactly where it is. Recenter starts the yaw from zero again. The game sees a neutral wheel while you place it. The result is written to the same *offset* and *tilt* numbers the Wheel page shows, so you can still fine-tune them there, and it is saved automatically.

`python -B scripts/input_probe.py` reads which actions are bound without creating a virtual controller and saves `input-check-result.json`. Input references: [Valve SteamVR Input](https://github.com/ValveSoftware/openvr/wiki/SteamVR-Input), [Action manifest](https://github.com/ValveSoftware/openvr/wiki/Action-manifest).

## Refresh rate and performance mode

The wheel and the VR panel follow the headset's refresh rate (read from SteamVR, re-checked every few seconds); the desktop window follows the monitor. On **Settings > Performance** each of **Wheel in VR**, **VR panel** and **This window** can be switched separately between **Full** and **30 Hz** to save CPU/GPU (the headset panel's Setup page offers the same). The choice is remembered and applies the next time the controls start (the Settings page for the desktop window may apply it sooner; untested). The panel's moving parts are drawn by the GPU, in the headset and, in the classic window, on the desktop; if the GPU path cannot start the classic window falls back to CPU drawing (`--no-gpu-window` forces that).

## Calibration and display

The wheel appears 55 cm in front of your eyes and 35 cm below them, along the horizontal direction of your gaze, upright (**Wheel > Position > Distance in front / Drop below eyes** change both numbers; they apply the next time you Recenter). Fine-tune from there on the **Wheel** page: it adjusts size, position, angle, opacity and visibility; offsets start at zero. Positive depth moves the wheel toward the headset; positive tilt tips the top toward it. The same placement defines the steering plane. Settings save automatically. Only the headset needs to be tracked to place the wheel.

A shaded 3D wheel mesh is rendered to a flat transparent SteamVR compositor overlay. It does not have stereoscopic depth or game-world occlusion. A customizable cockpit for theater mode is a later feasibility investigation; native VR games and community full-view VR conversions are intended to use the wheel-only display.

## Development

The executable includes its Python libraries. To run from source, create a virtual environment, set `VGAMEPAD_SKIP_VIGEMBUS_INSTALL=true`, and install `requirements.txt`. Run `python src/bridge.py` for the console bridge or `python src/launcher.py` for the desktop launcher. Run `python -m unittest discover -s tests -t . -v` for automated tests; tests requiring OpenVR are skipped if the library is unavailable. Simulated tests do not replace headset, driver, and game testing.

To rebuild the standalone executable on Windows, run `powershell -ExecutionPolicy Bypass -File .\scripts\build\build.ps1` from the project folder. The script creates a `.build` environment, downloads the Python build dependencies, and builds `AIRSTINT.exe` only after a successful build. It skips automatic installation of the virtual gamepad driver. Keep the manifest and binding files next to the executable.

To run the optional Windows output integration test from the source environment, close any games that could respond to controller input, then run `$env:VC_TEST_VIRTUAL_PAD="1"; python -m unittest tests.test_virtual_gamepad_integration -v`. It creates a virtual controller, sends simulated steering, pedal and button input, checks Windows readings and resets the controller. It requires ViGEmBus and a free XInput slot. This does not test SteamVR or headset tracking.

## HIDMaestro virtual wheel output

Start controls before launching F1 2013. When the virtual wheel has been removed and needs to be recreated, exit F1 and close Windows controller Properties first: they may keep the previous HID device open, preventing Windows from recreating it. The helper writes startup failures to `wheel-host-error.log`, and the launcher displays the specific error immediately.

The wheel output is on when **Settings > Game output** is **Wheel** or **Both**. Starting controls connects to the AIRSTINT Wheel Service, which creates the HIDMaestro host without a per-session UAC prompt. The SteamVR bridge sends authenticated values over loopback UDP. If controller tracking is lost, controls are paused, or packets stop, the host returns axes to neutral. Stopping controls sends a shutdown message and the app lets go of the wheel; the service removes it after the idle delay above. The Xbox pad option remains available as a separate fallback.

The host requires the bundled local .NET 10 runtime/SDK and HIDMaestro release files under `hidmaestro-probe`. F1 2013 was tested with Custom configuration and Steering Wheel override. The axis layout has since changed (steering Z, throttle Slider, brake Z rotation, see above); map them again in the game if needed.

## Experimental force-driven wheel response

The **Feel** page offers two held steering behaviors when **Game forces** are on (**While you hold the wheel**):

- **Direct hands** (default): hand-angle changes move the wheel immediately, without added inertia or force deflection while held. Vibration remains available. After release, game feedback and release damping can move the wheel.
- **Game resistance**: game forces can resist or assist steering. **Weight** (virtual inertia) adjusts response from **0%** (instant force-adjusted steering) to **100%** (approximately the previous weighted feel). Lower weight responds faster. **Resistance** strength independently controls force deflection, so reducing weight does not remove resistance. Rotating the hands farther can overcome resistance.

These are simulated effects; the controllers cannot physically resist your hands. Regrabbing or changing held behavior anchors the target to the current wheel angle to avoid a jump under constant force. Releasing removes hand coupling. With zero game force and zero velocity, a released wheel stays where it is: centering depends on feedback from the game. Direct hands and zero inertia do not add hand momentum on release. Weighted response can retain angular velocity.

The game and compositor receive the same wheel angle (subject to output deadzone). Steering range is center to either lock. Released motion is limited to three steering ranges per second; weighted held response scales that limit with weight. Direct hands and zero inertia follow their targets immediately, bounded by wheel locks. The model preserves full turns and neutralizes/resets on tracking loss, pause, dashboard, recenter or a frame stall over 250ms. These settings are simulated units, not torque in Nm. **Force direction** supports games needing inversion. The held-response options still require a driving feel check.

New settings default to Direct hands, with weight stored at 100% for switching to Game resistance. Existing resistance, damping, vibration and physics choices are preserved. Turn game forces off for the original direct steering/recenter behavior; its steering smoothing setting applies only with game forces off. Resistance strength zero removes game-force influence, while vibration strength independently affects haptics only.

Live tuning is on the **Feel** page (and the headset panel's Feel page). Game-force controls are inactive while game forces are off, and Weight is inactive until **Game resistance** is selected. Vibration remains independently adjustable. Dashboard changes are saved and reflected in the desktop window.

`scripts/wheel_response_replay.py ffb-f1-capture.log` exercises the model at three strengths using the recorded F1 force reports, synthetic hand movements and release intervals. It verifies finite/bounded states and force influence without a headset or a driver. The result explicitly says that the hands and heartbeat are simulated and that the live game feedback loop is unverified: a recorded car cannot react to newly simulated steering. Closed-loop unit checks separately exercise modeled restoring forces at 0/50/100ms delay and several steering ranges and strengths. This does not establish the driving feel of F1.

## Game-force vibration details

F1 2013 capture analysis confirmed that it sends nonzero constant-force parameters with effect index 0 before a later Set Effect / Start identifies effect 1. The decoder buffers those updates and resolves them against the following compatible effect instead of dropping them. DirectInput's polar 90-degree direction is projected onto the steering axis with sine. `ffb_replay.py ffb-f1-capture.log` replays the preserved game reports without driving or generating controller vibration; it explicitly simulates the transport heartbeat and does not claim live in-game haptics are verified.

The wheel host forwards HID PID output reports over authenticated loopback UDP and records them in `ffb-output.log`. The bridge evaluates constant, ramp, and periodic effects (including start/stop, gain, direction, pause/reset, and finite duration) and sends brief SteamVR vibration actions to both Index controllers. Strength is adjustable from 0 to 1 (Vibration on Drive > Quick settings and on Feel), default 0.25; 0 disables vibration. The stronger hand indicates the force sign. This provides vibration cues rather than mechanical torque.

Spring, damper, inertia, friction, custom effects, and envelope reports are currently reported as unsupported. Drive's monitor shows received reports, nonzero vibration calls, errors, and unsupported effects. This is not a claim that F1's actual effect mix has been verified. Tracking loss, dashboard/pause, released grip, or a missing host heartbeat suppresses output; each vibration request expires after 40 ms.

`AIRSTINT.exe --haptic-check` runs a short headless synthetic-force check against connected controllers and writes `haptic-check.log`. It needs SteamVR, but does not install the wheel driver or request elevation. It checks output bindings and counts accepted nonzero and zero/stop API calls separately. API acceptance verifies submission to SteamVR; it cannot measure what a person feels. `ffb_diagnostic.py` is the equivalent source command. This diagnostic explicitly reports `game_ffb_verified: false`; a real game run and its force reports remain the final integration check.

`scripts/Run-Headless-Checks.ps1` (in the source folder, not in the release zip) runs the automated suite, the wheel-response replay when the preserved F1 capture is available, and then the packaged executable's haptic check in one command. It saves `headless-tests.log`, `wheel-response-replay-result.json`, `haptic-check.log`, and `headless-check-result.json`. SteamVR and both controllers must be connected for the live part. It does not launch a game, create a virtual wheel, or require a calibration pose. A failed or unavailable live check produces a failure instead of reporting success from the simulated tests alone.
