# Changelog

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
