<p align="center">
  <img src="assets/branding/airstint/app-icon.png" alt="AIRSTINT" width="120">
</p>

<h1 align="center">AIRSTINT</h1>

<p align="center"><i>Your hands are the wheel.</i></p>

<p align="center"><b>A virtual racing wheel you drive with your hands in SteamVR.</b><br>
Grab the wheel in the air with your VR controllers and play any racing game (arcade, sim, kart, truck) as if you had a real wheel and pedals. Built and tested with Valve Index controllers.</p>

<!-- TODO(owner): demo GIF from docs/product/DEMO-GIF-PLAN.md -->

<p align="center">
  <img src="docs/screenshots/drive.png" alt="The AIRSTINT Drive page" width="860">
</p>

> **Status: beta (v0.9.1).** AIRSTINT is a personal project that is being built in the open. It has been tested with Valve Index controllers, and a full F1 2013 drive with the steering-wheel input override has been completed. Expect rough edges, and read [Status and known limits](#status-and-known-limits) before relying on it.

**Download:** get `AIRSTINT-0.9.1.zip` from the [Releases page](https://github.com/NMabel/AIRSTINT/releases), unzip it anywhere, start SteamVR and open `AIRSTINT.exe` (details in [Getting started](#getting-started) below). The exe is not code-signed, so Windows SmartScreen may warn (More info > Run anyway); the zip's SHA-256 is in the release notes.

---

## What it is

AIRSTINT puts a racing wheel in front of you in VR and turns your hands into the wheel's input:

- A wheel appears in front of you in SteamVR. Squeeze both grips, turn your hands, and the wheel turns with them.
- The controller **triggers** are your **pedals** (throttle and brake). Buttons, gear shifts and dials are mapped from any control on your controllers.
- The game sees **a real racing wheel**, a virtual DirectInput wheel with pedals, buttons and force feedback, or an **Xbox controller**. Games that only support wheels work without changes.
- Everything is set up in a desktop window. A panel in the SteamVR dashboard shows the same web page, so the headset and the desktop show the same settings.

## Goal

Racing games in VR work best when your hands stay where your eyes expect them, but most racing games only understand a physical wheel. AIRSTINT closes that gap:

1. **Make hand-held steering a first-class input.** Smooth, predictable steering with a believable wheel that you can see, feel and tune.
2. **Use every capability of the controller.** Index controllers have far more inputs than a wheel needs: touch sensors, hard presses, finger tracking, a trackpad you can slide. AIRSTINT lets you assign all of them to wheel functions.
3. **Stay controller-neutral.** AIRSTINT declares generic SteamVR *actions* and never hard-codes a controller. Valve Index has a default binding, and any other controller can be bound in SteamVR.
4. **Be a good VR citizen.** Readable at arm's length, never needs dragging, and never leaves the game with a stuck input.

---

## A tour of the app

### Drive
Live view of the wheel, steering angle, throttle and brake, with big keys for the things you need while sitting down: **Recenter**, **Pause** and **Stop**, plus quick settings for grip mode, vibration and the wheel's size, position and look.

<p align="center"><img src="docs/screenshots/drive.png" width="780" alt="Drive page"></p>

### Wheel
Choose the wheel's size (Formula, GT, Road, Truck, or any size you like), then place it with your hands or with the arrow keys. A side view shows how it sits relative to you. You can also load **your own wheel model** (`.glb` or `.obj`), with its buttons and dials animated.

<p align="center"><img src="docs/screenshots/wheel.png" width="780" alt="Wheel page"></p>

### Feel
Steering range (lock to lock), centre dead zone, smoothing, virtual inertia and damping, how the wheel behaves in your hands, and how strongly the game's force feedback is felt through the controllers.

<p align="center"><img src="docs/screenshots/feel.png" width="780" alt="Feel page"></p>

### Controls
Thirty-two wheel buttons, gear up and down, the steering toggle and the axes, all assigned **by pointing at the control** you want on the controller diagram. There are two layers (**Normal** and **Shifted**) and saved profiles you can switch between. Profiles can be renamed (desktop window), duplicated, deleted (it asks first, and the last profile cannot be deleted), exported and imported. The page has four tabs: **Assign**, **Touch & press**, **Fingers** and **Hold the wheel**, described next.

<p align="center"><img src="docs/screenshots/buttons.png" width="780" alt="Controls page"></p>

### Touch & press (a Controls tab)
Index controllers sense far more than clicks. This page tunes each kind of input and shows a **live bar** of how hard you are pressing, with the threshold marked on it:

- **Touch** on the pad, grip, A, B, stick and trigger, with a delay you set (0 is instant).
- **Hard presses** on the pad and the grip, each with a threshold you choose.
- **Squeeze tap**, a quick hard squeeze that works as a button (for example shift up on the right hand and shift down on the left).
- **Pad slide**, where sliding a thumb on the trackpad repeats a command and turns a dial like a scroll wheel, in either direction.

<p align="center"><img src="docs/screenshots/touch-and-press.png" width="780" alt="Touch and press page"></p>

### Fingers (a Controls tab)
Each finger of each hand can be a button: a **curl** (finger bent) and a **hard curl** (finger bent all the way), each with its own level.

<p align="center"><img src="docs/screenshots/touch-and-press-fingers.png" width="780" alt="Fingers tab"></p>

### Hold the wheel (a Controls tab)
Choose exactly **what counts as holding the wheel**: a grip squeeze, a thumb resting on the pad or stick, or a combination of several things at once (for example grip squeeze **and** a thumb on the pad).

<p align="center"><img src="docs/screenshots/hold-the-wheel.png" width="780" alt="Hold the wheel page"></p>

### Settings
Choose the game output (wheel, Xbox pad, both or none), check the wheel service, pick one **Power saving** choice (Full or 30 Hz) that sets the wheel in VR, the VR panel and this window together (the three separate rows are under **Advanced** if you want to mix them), set the display options, and see the Windows controller slots. **Something wrong?** has Copy diagnostics and Report on GitHub, an anonymous report that AIRSTINT never sends by itself.

<p align="center"><img src="docs/screenshots/setup.png" width="780" alt="Settings page"></p>

### Help
Help for every page, with pictures, searchable from the window.

<p align="center"><img src="docs/screenshots/help.png" width="780" alt="Help page"></p>

---

## Feature list

**Steering and driving**
- Steering angle from the position of your hands on the wheel, with adjustable steering range (10°–720° lock to lock), dead zone and smoothing.
- Optional virtual wheel dynamics: inertia, release damping and resistance. It simulates response, not physical torque.
- Hold or toggle grip, and a Recenter countdown that places the wheel where you are looking.
- Neutral output whenever tracking is lost, controls are paused, the dashboard is open, or the app closes normally.

**Game output**
- A **virtual DirectInput racing wheel** (through an installed Windows service, so the main app needs no elevation after setup), with pedals, up to 32 buttons, two POV hats (the D-pads), the thumbsticks as extra axes, and force feedback. Windows lists it as *AIRSTINT Wheel Controller*.
- An optional **virtual Xbox controller** (needs ViGEmBus installed separately).
- Haptic feedback through the controllers, driven by the game's force feedback.

**Inputs**
- Every Index input is available: triggers (pull and click), grips (squeeze, hard squeeze, touch, tap), thumbsticks (directions, click, touch), trackpad (press, hard press, touch, slide), A and B (press, touch), and finger curls.
- Assign by wheel: pick the control on the wheel, then pick the control on the controller. A live "currently bound" list shows everything that is set.
- Two layers (Normal and Shifted), switchable binding profiles, and a per-input hold rule.

**The wheel you see**
- A shaded 3D wheel drawn into SteamVR, in **stereo** for real depth, with a lit or flat look, an opacity setting and a size you choose.
- **Bring your own model**: load a `.glb` or `.obj` wheel. AIRSTINT finds its buttons, dials, paddles and LEDs, animates them as you press them, and lets you tune each part (type, button number, pivot, angle, travel).
- A **3D inspector** window on the desktop to look around the model and play every moving part, at your monitor's refresh rate (with a 30 Hz performance toggle).
- **RPM lights** that follow the game's engine telemetry (F1 2013 and Live for Speed decoders).

**Interface**
- A desktop window with every page shown here, and the same page in the SteamVR dashboard, drawn off-screen and shown to the headset. See [Theme](#theme).
- A start-up animation with the AIRSTINT driver emblem, which can be skipped with a click, Space or Escape.
- One **Power saving** choice (Full or 30 Hz) sets the wheel in VR, the VR panel and the desktop window together. Full follows the headset and the monitor, except the VR panel, which is captured at up to 60 fps. The three can be mixed under Settings > Advanced.
- Profiles can be renamed (in the desktop window), duplicated, deleted (it asks first, and the last profile cannot be deleted), exported and imported.

---

## Theme

The look is a race-car dash, not a settings app. It follows four rules:

1. **Raised means pressable.** Anything that looks like a machined grey key reacts to the pointer. Everything flat and recessed is a readout.
2. **Colour is a light.** The panel is black and grey. Green, amber and red appear only as lit LEDs or meter segments, and each is paired with a word, so colour is never the only signal.
3. **Never drag.** A VR laser pointer shakes, so there are no slider knobs. Every value is a row of real steps plus large − and + keys.
4. **One primary action per screen.** Recenter is the only light-coloured key on Drive, so it is the first thing you find.

| Token | Value | Used for |
|---|---|---|
| Dark base | `#040506` · `#0A0B0D` · `#111317` · `#191C21` · `#23272E` | Surfaces, darkest to lightest |
| Silver | `#AEB7C4` | Key text and meter fill (the Centerline silver) |
| White | `#F1F3F6` | Primary text and the primary key |
| Go · Warn · Stop | `#3CDB82` · `#FFB224` · `#FF5247` | Lit status LEDs only |

Type is **Barlow Condensed** for titles and display text, **Barlow Semi Condensed** for compact labels and **Barlow** for sentences, all under the SIL Open Font License. The SteamVR panel is drawn at 1920 × 1080 pixels (16:9), and sizes are chosen to be readable at arm's length in a headset.
---

## How it works

```
 Valve Index controllers ──► SteamVR (actions, bindings, skeleton)
                                     │
                          action_input.py  reads actions
                                     │
                 input_map.py  decode touch / hard press / slide / tap / curls
                 input_router.py  hold rules, layers, button numbers
                                     │
   bridge.py  (the loop) ─► wheel dynamics ─► virtual wheel (service) / Xbox pad
        │                                     └► haptics (force feedback)
        ├─► web_panel_host.py  SteamVR dashboard panel (the web page)
        ├─► overlay.py       flat wheel + start-up splash
        ├─► stereo_wheel.py  stereo 3D wheel with the room light
        └─► telemetry / game_telemetry.py  rev lights from the game

 launcher.py  desktop window: the web window (web/, served through web_views.py)
```

| Area | Main files |
|---|---|
| SteamVR input | `src/action_input.py`, `steamvr/actions.json`, `steamvr/bindings_index_assign.json`, `src/input_map.py`, `src/input_router.py` |
| Steering and force feedback | `src/controls.py`, `src/wheel_dynamics.py`, `src/force_feedback.py`, `src/placement.py` |
| Outputs | `src/wheel_service_client.py`, `wheel-service/`, `hidmaestro-probe/live-host/`, `src/xinput_reader.py` |
| Desktop window | `src/launcher.py`, `web/`, `src/web_views.py` |
| SteamVR dashboard panel | `src/web_panel_host.py`, `src/web_panel.py`, `src/web_panel_view.py`, `src/panel_protocol.py`, `src/overlay.py` (wheel and splash) |
| Wheel models | `src/mesh_import.py`, `src/mesh_render.py`, `src/rig.py`, `src/rig_motion.py`, `src/wheel_model.py`, `src/wheel_profile.py`, `src/wheel_viewer.py`, `src/stereo_wheel.py` |
| Controller pictures | `src/controller_model.py`, `src/controller_outline.py` |
| Startup and branding | `src/startup_intro.py`, `src/brand_motion.py`, `assets/branding/` |
| Checks | `src/ffb_diagnostic.py`, `tools/controller_report.py`, `src/diagnostics.py` (the anonymous report) |

**Controller pictures come from your own SteamVR install.** The controller line art and hover regions in the Assign page are read at runtime from the SteamVR drivers' own files and cached on your computer. They are not shipped with AIRSTINT.

---

## Getting started

**You need:** Windows 10 or 11, SteamVR, and Valve Index controllers (other controllers can be bound in SteamVR, but are untested).

AIRSTINT is **portable**: unzip it anywhere you can write to (for example `C:\Games\AIRSTINT`, not Program Files). `settings.json`, the `data` folder and the logs stay next to `AIRSTINT.exe`. If you used an older version, its files are copied in once on first start. To uninstall, delete the folder and run `wheel-service\Uninstall-Service.ps1` as administrator.

1. Download the latest zip from the [Releases](../../releases) page and unzip it.
2. Double-click **`Install-AIRSTINT-Wheel.cmd`** once. Windows asks for permission: this installs the small *AIRSTINT Wheel Service* that creates the racing wheel the game sees. Skip this step only if you want the Xbox-pad output.
3. Start SteamVR and turn on both controllers, then open `AIRSTINT.exe`. If Windows SmartScreen warns about an unknown app, choose *More info > Run anyway* (the exe is not code-signed yet; the zip's SHA-256 is in the release notes).
4. Follow the welcome walkthrough. Controls start automatically, and the wheel appears where you are looking. Use **Recenter** to place it again.
5. In SteamVR open *Devices > Controller Input Binding > AIRSTINT* and reset to the default binding once, so SteamVR adopts the Index defaults.
6. Check axes and buttons in Windows (`joy.cpl`, *AIRSTINT Wheel Controller*) before starting a game, then pick the wheel as the game's input.

The detailed operating notes, including the first headset test, the wheel service and troubleshooting, are in [docs/OPERATIONS.md](docs/OPERATIONS.md). If something goes wrong, two logs next to the exe say why: `airstint-app.log` (the window, from the moment AIRSTINT opens, including crashes) and `airstint.log` (the controls, started afresh each time they start). When you report a bug, open **Settings > Something wrong? > Report on GitHub**: it copies an anonymous diagnostics report (versions, settings and the end of the logs, with your user name, computer name, folders and addresses removed) and opens a pre-filled bug report. Nothing is sent until you press Submit. Say what you did and what happened.

### Build and run from source

```powershell
# Build the standalone executable (creates a .build environment)
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build\build.ps1

# Build the whole release zip (exe + wheel service + installer + checksum)
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build\release.ps1

# Run from source
$env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = 'true'
pip install -r requirements.txt
python src/launcher.py    # the desktop app (the web window; the old Tk window was removed)
```

The wheel host and service need the .NET 10 SDK to build (installed on your PATH, or placed in `hidmaestro-probe\dotnet`). The optional Xbox-pad output needs [ViGEmBus](https://github.com/nefarius/ViGEmBus), which its author has retired; it still works but gets no updates.

### Tests

```powershell
python -m unittest discover -s tests -t .
```

---

## Status and known limits

AIRSTINT.exe is **not code-signed** yet, so Windows SmartScreen may say "Windows protected your PC". Choose *More info > Run anyway*, and compare the zip's SHA-256 with the one in the release notes.

- Tested with Valve Index controllers; a full F1 2013 drive has been completed. Other games and controllers have not been tested.
- A hard press also fires the light click unless the *Light vs hard wait* setting is on.
- The 3D wheel reads its profile when a model loads, so restart the controls to see profile changes.
- Live for Speed rev lights follow LFS's documented format but have not been proven against a capture.
- The desktop window and the SteamVR dashboard panel are the same web page. The panel is captured only while the dashboard is open, at most 60 fps. The headset session with real controllers is still to be checked.
- This is a beta (v0.9.1): expect rough edges, and please report them on the Issues page.

## Other controllers

AIRSTINT is built and tested with Valve Index controllers. Other controllers are expected to work by binding AIRSTINT's actions in SteamVR's Controller Input Binding screen, but this is untested. The controller picture, the Assign page hit areas and the finger features are Index-only today. See [docs/ADDING-CONTROLLERS.md](docs/ADDING-CONTROLLERS.md), and run [tools/controller_report.py](tools/controller_report.py) to help us support yours. Contributions are welcome.

### Ideas and next steps
- A controller-neutral version of the assign page that reads each SteamVR driver's own profile and drawing.
- Finger curls as hold-rule conditions, and NOT conditions in hold rules.
- RPM LEDs on supported wheels.
- Compatibility checks for more games.

---

## Contributing

Bug reports, ideas and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first: it covers the licence of contributions, which assets can be added, and running the tests. Supporting the project on Ko-fi is optional and never needed to use or contribute to AIRSTINT.

---

## Credits and notes

- Built by Mabel with Claude (Anthropic) as a coding partner.
- If AIRSTINT is useful to you, you can support its development on Ko-fi: [ko-fi.com/nmabel](https://ko-fi.com/nmabel) (also from the Support button in the app's Settings). Support is optional.
- Fonts: Barlow, SIL Open Font License.
- Valve, SteamVR and Index are trademarks of Valve Corporation. AIRSTINT is an independent project and is not affiliated with Valve, Logitech or any game publisher.
- No wheel model is included for download. The built-in wheel is drawn by the app, and you load your own `.glb` or `.obj` file for a custom one.
- Licence: [GPL-3.0](LICENSE). Free software: you may use, study, share and change it, and anything you distribute based on it must stay under the same licence. Third-party components: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
