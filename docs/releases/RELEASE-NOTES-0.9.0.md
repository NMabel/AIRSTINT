# AIRSTINT 0.9.0 (beta, first public release)

## What AIRSTINT is

AIRSTINT turns your hands into a virtual racing wheel in SteamVR, for any racing game: arcade, sim, kart, truck. You grab a wheel in the air with your VR controllers (built and tested with Valve Index) and turn it. The triggers are your pedals. The game sees a real DirectInput wheel (with pedals, buttons, two hats and force feedback input) or an Xbox pad, so games that only support wheels work without changes.

## Requirements

- Windows 10 or 11, 64-bit.
- SteamVR.
- Valve Index controllers. They are the only controllers tested.
- A game that accepts a DirectInput wheel or an Xbox pad.
- ViGEmBus, only if you want the optional Xbox pad output. Its author has retired it. Check its own page before installing it.

## Install

1. Download `AIRSTINT-0.9.0.zip` and check its SHA-256 against the line below.
2. Unzip it anywhere you can write to, for example `C:\Games\AIRSTINT` (not Program Files). AIRSTINT is portable. `settings.json` and the two logs sit next to `AIRSTINT.exe`; binding profiles and caches are in the `data` folder beside it. Files from an older `%APPDATA%\AIRSTINT` folder are copied into `data` once.
3. Double-click `Install-AIRSTINT-Wheel.cmd` once. Windows asks for permission. This installs the AIRSTINT Wheel Service into `C:\Program Files\AIRSTINT Wheel Service`, which creates the virtual wheel the game sees. You can skip this step if you only want the Xbox pad output.
4. Start SteamVR, turn on both controllers, then run `AIRSTINT.exe`.
5. In SteamVR, open Devices > Controller Input Binding > AIRSTINT and reset to the default binding once.

Windows SmartScreen may warn about an unknown app, because the exe is not code-signed yet. Choose More info, then Run anyway.

Uninstall: run `wheel-service\Uninstall-Service.ps1` in an administrator PowerShell (it stops and removes the service and its Program Files folder, and leaves shared HIDMaestro drivers alone), then delete the AIRSTINT folder.

More detail (first headset test, wheel service, troubleshooting) is in `OPERATIONS.md` in the zip.

## What is new in 0.9.0

This is the first public release.

- A virtual racing wheel you drive with your hands in SteamVR: a DirectInput wheel (through the AIRSTINT Wheel Service) or an optional Xbox pad. The wheel appears in Windows as `AIRSTINT Wheel Controller` (VID 1209, PID 5645) with steering, throttle and brake axes, two thumbstick axis pairs, two POV hats and 32 buttons. All eight directions of a hat reached Windows in a test. Force feedback from the game is turned into vibration on the controllers, not real torque.
- A desktop window with these pages: Drive, Wheel, Feel, Controls, Settings and Help. Controls has a guided first setup (Essentials), Assign by clicking the controller or wheel, press to bind, tuning for touch, press, fingers and hold rules, and binding profiles. A first-time setup walks through Check SteamVR, game output, bindings, pedals and recenter, and shows the Check SteamVR result in the window.
- A design pass on the window: one name per thing, clearer Drive actions, and status dots that also use text and shapes.
- A live input log on Drive with raw capture, flip axes, thumbstick dead zone, hand markers and Place wheel.
- Game rev lights (F1 2013; the Live for Speed decoder is untested).
- Portable: everything stays in the app folder. The wheel service has a one-click installer.
- Logging from the start: `airstint-app.log` records the window and any crash from the moment AIRSTINT opens. `airstint.log` keeps the controls' log.
- A Support button (Settings footer and the side bar) that opens the Ko-fi page. It asks first.
- Licensed under GPL-3.0.

## Known limits

- Only Valve Index controllers have been tested. Other controllers are expected to work through SteamVR bindings, untested. Community reports and contributions for other controllers are welcome (see docs/ADDING-CONTROLLERS.md).
- F1 2013 is the only game tested.
- The in-headset (SteamVR dashboard) panel is the older layout and is due a redesign. It has no Help, no Drive log and no press to bind.
- Live for Speed rev lights follow LFS's documented format but have not been tested against a real capture.
- The Xbox pad output needs ViGEmBus, which is retired by its author.
- A hard press also fires the light click unless the "Light vs hard wait" setting is on.
- The 3D wheel reads its profile when a model loads, so restart the controls to see profile changes.

## Reporting bugs

Open an issue on GitHub Issues. Say what you did and what happened, and attach `airstint-app.log` and `airstint.log` from the AIRSTINT folder. Check them for anything personal first.

## Checksum

SHA-256 (AIRSTINT-0.9.0.zip): 4F24BF1DB0842684714D753AD164393D0D6109D7A00CCD9882DA4922C37C026C

## Licence and support

AIRSTINT is free software under GPL-3.0. Third-party parts are listed in `THIRD-PARTY-NOTICES.md`.

If you like it, you can support it on Ko-fi: https://ko-fi.com/nmabel. This is optional. The app is free and stays free.
