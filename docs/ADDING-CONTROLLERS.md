# Adding and using other controllers

AIRSTINT reads its controls through SteamVR Input, so the core of it does not care which controller you hold. The pictures, default bindings and a few extra features are written for the Valve Index only. This guide says which is which, how to use another controller today, and how to contribute proper support.

**Tested only with Valve Index controllers.** Other controllers are expected to work through the steps in section 1, but that is untested.

## 1. Any controller today: bind the actions in SteamVR

AIRSTINT declares its actions in `steamvr/actions.json` (action set `/actions/racing`). SteamVR decides which physical input drives each one.

1. Start SteamVR and AIRSTINT.
2. In SteamVR open its controller binding screen (in the SteamVR settings, under Controllers; the exact menu names differ between SteamVR versions).
3. Choose AIRSTINT, then your controller type. Create a new binding or edit the current one.
4. Bind at least these (names as the binding screen shows them):
   - Grab wheel (left hand) / Grab wheel (right hand): a boolean, e.g. a grip or trigger click. Steering happens while it is held.
   - Pedal: Throttle and Pedal: Brake: analog (vector1), e.g. the triggers.
5. Optional, all booleans unless noted:
   - Steering toggle, Gear up, Gear down, Place wheel.
   - Wheel button 1 to 16, Extra axis (left/right, vector2 sticks or pads).
   - Left haptic / Right haptic (vibration outputs).
6. Save the binding and drive. If AIRSTINT does not pick up a change, restart it.
7. For the Assign page (pressing an input to bind it to a wheel control), bind the raw inputs too: `A button`, `B button`, `Trigger click`, `Thumbstick click/position`, `Trackpad click/position`, the touch entries, and `Grip touch`. Bind only what your controller physically has.

Steering needs only the grab actions and the controller poses. It does not need the skeleton or grip force.

## 2. What is neutral and what is Index-only

Neutral (works from SteamVR bindings, any controller):
- Actions and types: `steamvr/actions.json` (all `/actions/racing/in/*` and `out/*`).
- Action reading: `src/action_input.py:1-3` (docstring says controller-neutral, defaults only for Index).
- Grab, steering, pedals, buttons, haptics.
- Raw input names and decoding of booleans and vector2: `src/input_map.py:40-42` (`RAW`).

Index-only today:
- Default binding: `steamvr/actions.json` `default_bindings` has one entry, `controller_type` `knuckles`, pointing to `steamvr/bindings_index_assign.json`. `steamvr/bindings_index.json` is also `knuckles`. Any other controller starts with no bindings.
- Controller picture: `src/controller_outline.py:23` and `:371-373` read SteamVR's Index SVGs (`drivers/indexcontroller/resources/icons/indexcontroller_<side>.svg`). `src/controller_model.py:26,63,123` reads the Index render models `valve_controller_knu_1_0_<side>`. `src/controller_art.py` is an Index-shaped fallback drawing.
- Assign hit areas: `src/controller_outline.py:315` (`region_polygons`) finds each pressable part in the Index drawing and caches it in `regions-<side>.json` (`src/controller_outline.py:420`). `web/controls.js:110` (`renderController`) draws that image and regions.
- Controller label: `src/essentials.py:44-45` hard-codes `{'kind': 'index', 'drawn': True}`.
- Finger curl and finger-based inputs: `skeleton_left/right` actions, `src/action_input.py:35,115-117` (`_curls`), `src/input_map.py:30,323-330` (`thumb_curl` ... `pinky_hard`). Without a skeleton, curls stay 0 and these inputs never fire.
- Hard presses: `in_pad_force` and `in_grip_force` (`src/input_map.py:140,280`). Controllers without force sensors never trigger `pad_hard` or `grip_hard`.
- Touch inputs (`*_touch`, `in_grip_touch`): neutral in code, but only exist on controllers with capacitive sensing.
- `src/hand_markers.py` and the wheel-grab logic work from poses and are not Index-specific.

## 3. Contributing support for a new controller

1. Run `tools/controller_report.py` while SteamVR is running. It writes `controller-report.txt` (SteamVR version, devices, `controller_type`, input profile inputs, which AIRSTINT actions are bound; no personal data). Attach it.
2. Note your `controller_type` and the path of its input profile (shown in the report).
3. In SteamVR's binding screen make a sensible default binding for AIRSTINT, then use the screen's export option to save the current binding as a JSON file.
4. Add it to the project:
   - Save it as `bindings_<controller_type>.json`; its top-level `controller_type` must match.
   - Add `{"controller_type": "<controller_type>", "binding_url": "bindings_<controller_type>.json"}` to `default_bindings` in `steamvr/actions.json`.
   - Add the file to the explicit copy list in `scripts/build/release.ps1` (the copy list, next to `steamvr/bindings_index.json`).
5. Map the controller's inputs to AIRSTINT's raw names (`src/input_map.py` `RAW`) and put the table in your PR:

   | Controller input | AIRSTINT action | Notes |
   |---|---|---|
   | (e.g. grip) | `steer_grab_left/right` | |
   | (e.g. trigger pull) | `pedal_throttle` / `pedal_brake` | |
   | (e.g. face button 1) | `in_a` | |
   | (e.g. stick) | `in_stick`, `in_stick_click` | |
   | (e.g. pad) | `in_pad`, `in_pad_click`, `in_pad_force` | |

   List which of `in_a`, `in_b`, `in_trigger_click`, `in_stick*`, `in_pad*`, `in_grip_*` your controller has, and say if it has a finger skeleton.
6. Optional: a line drawing of the controller and the clickable region of each part, in the format the code uses (`regions-<side>.json`: `{"stamp": ..., "regions": {part: [[x, y], ...]}}`, polygons in drawing pixels). The code currently derives these only from the Index SVG, so this needs a code change; discuss it in the PR first.

### Proposed layout (not implemented yet)

```
controllers/<controller_type>/
  profile.json          input profile / input mapping table
  default_binding.json  the default binding
  regions.json          optional drawing regions
  README.md             what was tested
```

No loader for this folder exists. Today the files go where the code expects them (section 3, step 4). A loader for this folder is a planned next step.

## 4. Testing

- `.\.build\venv\Scripts\python.exe -m unittest discover -s tests -t .`
- Or `python -m unittest discover -s tests -t .` with `requirements.txt` installed.

PR checklist:
- [ ] Tests pass.
- [ ] Binding file is valid JSON with the right `controller_type`.
- [ ] Added to `steamvr/actions.json` `default_bindings` and to `scripts/build/release.ps1`.
- [ ] `controller-report.txt` attached.
- [ ] What was tested, in which games, and whether it drove as a Windows wheel or Xbox pad.
- [ ] Screenshots of the binding in SteamVR.

## 5. Reporting an untested controller

Open a GitHub issue with the "Controller support" template (`.github/ISSUE_TEMPLATE/controller_support.md`). Say whether it works, partly works, or does not work at all, and attach `controller-report.txt`.
