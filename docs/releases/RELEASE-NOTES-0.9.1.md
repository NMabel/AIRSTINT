# AIRSTINT 0.9.1 (beta)

## What AIRSTINT is

AIRSTINT turns your hands into a virtual racing wheel in SteamVR, for any racing game: arcade, sim, kart, truck. You grab a wheel in the air with your VR controllers (built and tested with Valve Index) and turn it. The triggers are your pedals. The game sees a real DirectInput wheel (with pedals, buttons, two hats and force feedback input) or an Xbox pad, so games that only support wheels work without changes.

## Requirements

- Windows 10 or 11, 64-bit.
- SteamVR.
- Valve Index controllers. They are the only controllers tested.
- A game that accepts a DirectInput wheel or an Xbox pad.
- ViGEmBus, only if you want the optional Xbox pad output. Its author has retired it. Check its own page before installing it.

## Install

1. Download `AIRSTINT-0.9.1.zip` and check its SHA-256 against the line below.
2. Unzip it anywhere you can write to, for example `C:\Games\AIRSTINT` (not Program Files). AIRSTINT is portable. `settings.json` and the two logs sit next to `AIRSTINT.exe`; binding profiles and caches are in the `data` folder beside it.
3. Double-click `Install-AIRSTINT-Wheel.cmd` once. Windows asks for permission. This installs the AIRSTINT Wheel Service into `C:\Program Files\AIRSTINT Wheel Service`, which creates the virtual wheel the game sees. You can skip this step if you only want the Xbox pad output.
4. Start SteamVR, turn on both controllers, then run `AIRSTINT.exe`.
5. In SteamVR, open Devices > Controller Input Binding > AIRSTINT and reset to the default binding once.

Windows SmartScreen may warn about an unknown app, because the exe is not code-signed yet. Choose More info, then Run anyway.

Uninstall: run `wheel-service\Uninstall-Service.ps1` in an administrator PowerShell (it stops and removes the service and its Program Files folder, and leaves shared HIDMaestro drivers alone), then delete the AIRSTINT folder.

More detail (first headset test, wheel service, troubleshooting) is in `OPERATIONS.md` in the zip.

## What is new in 0.9.1

- Fixed the VR dashboard appearing upside down and controller laser clicks missing controls; fixed a blank dashboard when captured frames have unexpected dimensions and increased the dashboard's startup size.
- The in-headset panel is now the same web page as the desktop window. The older in-headset layout (Carbon) is removed; there is no fallback layout.
- Help wording now says the app works with any racing game, not only the games tested so far.
- The desktop window plays a startup animation.
- When no controllers are found, the window says "No controllers found" instead of showing an empty state.
- A hand-marker switch was added.
- The AIRSTINT Wheel Service DLLs are built deterministically: the build folder path is no longer written into them, so the same source gives the same file hashes.

- Design pass: the page title and help button sit in the same place on every page; Drive fits the headset panel without scrolling and shows which hands are tracked; Feel labels the dead zone and says why a control is greyed out; Settings has one Power saving choice (Full or 30 Hz); the headset panel uses larger text.
- Settings > Something wrong? makes an anonymous diagnostics report (no user name, computer name, folders or addresses) and can open a pre-filled bug report on GitHub. Nothing is sent by AIRSTINT itself.

## Known limits

- Only Valve Index controllers have been tested. Other controllers are expected to work through SteamVR bindings, untested. Community reports and contributions for other controllers are welcome (see docs/ADDING-CONTROLLERS.md).
- F1 2013 is the only game tested.
- The in-headset panel shows the same web page as the desktop window, so it now has the same pages. Headset testing of this release is still being completed.
- Live for Speed rev lights follow LFS's documented format but have not been tested against a real capture.
- The Xbox pad output needs ViGEmBus, which is retired by its author.
- A hard press also fires the light click unless the "Light vs hard wait" setting is on.
- The 3D wheel reads its profile when a model loads, so restart the controls to see profile changes.

## Reporting bugs

Open **Settings > Something wrong? > Report on GitHub** in AIRSTINT. It copies an anonymous diagnostics report (versions, settings and the end of the logs, with your user name, computer name, folders and addresses removed; also saved as `airstint-diagnostics.txt` so you can read it first) and opens a pre-filled bug report. Nothing is sent until you press Submit. Say what you did and what happened. Without the button, open an issue on GitHub Issues and attach `airstint-app.log` and `airstint.log` from the AIRSTINT folder, after checking them for anything personal.

## Checksum

SHA-256 (AIRSTINT-0.9.1.zip): C416EAC433EEE28B47EEFF07920450D11339FBDCD642322C8CF37DAA61A56C1E

## Licence and support

AIRSTINT is free software under GPL-3.0. Third-party parts are listed in `THIRD-PARTY-NOTICES.md`.

If you like it, you can support AIRSTINT on Ko-fi: https://ko-fi.com/nmabel. Support is optional.
