# Changelog

## 0.9.2 (beta)

- Added the new AIRSTINT built-in wheel design; the original remains available as Legacy in the Wheel page.
- Improved the release tools with an interactive release selector, clearer publishing confirmation and an explicit choice before replacing existing release assets.

## 0.9.1 (beta)

- The headset panel is now the same page as the desktop window: the same design, layout and animations, shown in the SteamVR dashboard at 16:9. It only draws while the dashboard is open. The headset keeps its own start-up animation.
- Startup animation in the desktop window (switch in Settings; Esc or a click skips it).
- Drive says "No controllers found" with what to do when both controllers are missing.
- Hand markers in VR can be switched off in Settings.
- Clearer disabled controls; messages that used to be Windows pop-ups now appear in the window.
- Removed the old classic window and the old headset drawing code.
- The wheel service files are built the same way every time (no build folder path inside).
- Settings > Something wrong?: Copy diagnostics makes an anonymous report (no user name, computer name, folders or addresses; saved beside the exe so you can read it) and Report on GitHub opens a pre-filled bug report. Nothing is sent by AIRSTINT itself.
- Manage profiles: each profile card now has Rename and Delete (Delete asks first; the last profile cannot be deleted; deleting the profile in use loads the default one). Rename is desktop only, as it needs typing.
- Settings: the Advanced badge now says "changed" only when a flipped axis differs from the defaults (the thumbstick Y axes are flipped on purpose, so it used to show on every fresh install).
- Design pass: the page title and help button sit in the same place on every page; Drive fits the 1080 headset panel without scrolling and shows which hands are tracked; Feel labels the dead zone and says why a control is greyed out; Settings has one Power saving choice (Full or 30 Hz) for the wheel in VR, the VR panel and this window, with the separate speed rows and Drive capture under Advanced; the headset panel uses larger text and hides the Ko-fi link.

## 0.9.0 (beta, first public release)

- Licensed under GPL-3.0.
- A virtual racing wheel you drive with your hands in SteamVR: DirectInput wheel `AIRSTINT Wheel Controller` (via the AIRSTINT Wheel Service) with steering, throttle and brake axes, two thumbstick axis pairs, two POV hats and 32 buttons, or an optional Xbox pad. Game force feedback becomes vibration on the controllers.
- Desktop window (web window): Drive, Wheel, Feel, Controls (Essentials guided first setup, Assign by clicking the controller or wheel, press to bind, touch/press/finger/hold tuning, binding profiles), Settings, Help.
- Live input log on Drive with raw capture; flip axes; thumbstick dead zone; hand markers; Place wheel.
- Game rev lights (F1 2013; Live for Speed decoder untested).
- Portable: everything stays in the app folder; one-click wheel service installer.
- Logging from the start: `airstint-app.log` records the window and any crash from the moment AIRSTINT opens; `airstint.log` keeps the controls' log.
- Support button: the Settings footer and the side bar open AIRSTINT's Ko-fi page (asks first).
- Window design pass: one name per thing, clearer Drive actions, status dots with text and shapes. First-time setup shows the Check SteamVR result in the window.
- Known limits: built and tested with Valve Index only (other controllers are expected to work through SteamVR bindings, untested; reports welcome); F1 2013 is the only game tested; in-headset panel is the older layout and is due a redesign (no Help, Drive log or press to bind); Live for Speed rev lights are untested; the optional Xbox pad needs ViGEmBus, which its author has retired.
