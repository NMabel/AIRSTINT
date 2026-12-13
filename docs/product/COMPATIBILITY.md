# Game and controller compatibility

Only facts the repo documents are filled in. Anything else says **not yet reported**. Add a row when a real report comes in, and link the report.

Sources: `README.md` (Status and known limits, Feature list), `docs/OPERATIONS.md` (F1 2013 setup, line 92), `docs/ADDING-CONTROLLERS.md`.

## Game compatibility

| Game | Tested by | Controller | Output mode (wheel / gamepad) | Force feedback | Rev lights | Notes | Link |
|---|---|---|---|---|---|---|---|
| F1 2013 | Mabel (README: "a full F1 2013 drive ... completed") | Valve Index | Wheel (virtual DirectInput wheel, through the AIRSTINT Wheel Service). Set up with the game's Custom configuration and the Steering Wheel override. | Not yet reported | Yes: F1 2013 telemetry decoder (UDP port 20777). Headset check is in the dev notes, not in the README. | Game needed the axes mapped again after the axis layout change (see OPERATIONS.md). Start the controls before the game. | [README: Status](../../README.md#status-and-known-limits), [OPERATIONS.md](../OPERATIONS.md) |
| Live for Speed | not yet reported | not yet reported | not yet reported | not yet reported | Decoder built and tested with synthetic packets. Not yet proven against a real capture (README). | Rev-light decoder only. No drive report. | [README: Status](../../README.md#status-and-known-limits) |
| *(any other game)* | not yet reported | not yet reported | not yet reported | not yet reported | not yet reported | Add a row when a report comes in. | |

Rules for filling the table:

- **Tested by:** who drove it. Use "not yet reported" if nobody has.
- **Output mode:** `Wheel` (the DirectInput wheel), `Gamepad` (the optional Xbox pad, which needs ViGEmBus), or `Both`.
- **Force feedback:** `Yes`, `No`, or `Unknown`. Use `Not yet reported` when nobody has tried it. General force feedback is in the app (vibration in the controllers), but per-game force feedback has not been reported for any game yet.
- **Rev lights:** `Yes` (the app's decoder reads the game), `No`, or `Not yet reported`. Do not write Yes for a game with only synthetic tests.

## Controller compatibility

| Controller | Tested by | Result (works / partly / not at all) | Notes | Link |
|---|---|---|---|---|
| Valve Index | Mabel | Works (README: tested with Valve Index controllers) | Only controller with a built-in binding and pictures. | [README](../../README.md) |
| Any other controller | not yet reported | not yet reported | Expected to work by binding actions in SteamVR, but untested. | [ADDING-CONTROLLERS.md](../ADDING-CONTROLLERS.md) |

## How to report

1. **A game:** open a new issue with the **Game compatibility** template (`.github/ISSUE_TEMPLATE/game_compatibility.md`, title starts with `[Game]`, label `game`). It asks for the game name, version and store, the output used (Wheel, Xbox pad or Both), whether the game detected the wheel, steering, pedals, buttons, force feedback and RPM lights, and any in-game mapping you needed.
2. **A controller:** open a new issue with the **Controller support** template (`.github/ISSUE_TEMPLATE/controller_support.md`, title starts with `[Controller]`, label `controller`). Attach `controller-report.txt` from `tools/controller_report.py`, after checking it for personal data.
3. **A bug in the app:** use the **Bug report** template and attach `airstint-app.log` and `airstint.log`.

Say whether it works, partly works, or does not work, and what you did. A "does not work" report is as useful as a "works" report.
