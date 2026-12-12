# GitHub repository info

## Description (one line, under 120 characters)

A virtual steering wheel for any racing game in SteamVR, driven with your VR controllers (Valve Index tested).

## Topics

- steamvr
- openvr
- virtual-reality
- racing-games
- virtual-wheel
- vr-controllers
- valve-index
- directinput
- force-feedback

## First pinned issue

Title: Read me first: reporting bugs and testing other games/controllers

Body:

Thanks for trying AIRSTINT. It is a beta, and so far it has only been tested with Valve Index controllers and F1 2013. Reports from other setups are very welcome, including reports that it works.

**Reporting a bug**

Please open a new issue and include:

- Your headset and controllers (for example Valve Index headset and controllers).
- The game, and its version if you know it.
- The output mode: virtual racing wheel, Xbox pad, both or neither.
- What you did, what you expected, and what happened instead.
- Your AIRSTINT version (0.9.0).
- The logs `airstint-app.log` and `airstint.log` from the AIRSTINT folder. Please open them first and remove anything personal.

**Testing other games and controllers**

Other games and other controllers (Quest, Vive, Pico through SteamVR, and so on) are untested. If you try one, tell us:

- What worked and what did not (steering, pedals, buttons, force feedback, rev lights).
- How you bound the controller in SteamVR.
- Any workarounds you found.

**Reporting a controller**

Run `tools/controller_report.py` with Python while SteamVR is running. It writes `controller-report.txt` with no personal data. Attach that file to your issue. To help add support for your controller, see docs/ADDING-CONTROLLERS.md.

You do not need to fix anything yourself. A short "it works with X" or "it does not work with Y, here is the log" helps a lot.

AIRSTINT is free and stays free. Supporting it on Ko-fi is optional: https://ko-fi.com/nmabel
