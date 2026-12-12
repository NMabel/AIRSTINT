# Window layouts: which one is current

Read this before touching `src/carbon_dashboard.py`, `src/window_layout.py`, `page_*.py` or `src/slipstream_ui.py`.

## Decision (Mabel, 2026-11-19)

**The 16:9 Carbon Dash window built by Mabel and ChatGPT is the one and only Carbon layout.** It replaces every earlier Carbon layout (the old 1600 x 1000 pages). The old drawing code was deleted, not hidden. Do not bring it back from git history or from `stash@{0}`.

**Slipstream is the second, selectable layout** for the desktop window only. The headset always shows Carbon Dash.

## What was lost once, and why

On 2026-11-19 a rebuild produced an exe with the *old* Carbon layout. The 16:9 Carbon work was uncommitted and had been stashed (`stash@{0}`, "local edits before Slipstream") while Slipstream was added on a branch cut from the older commit `71c74a5`. The rebuild was made from code without the stash. The stash was re-applied and committed that day. **Never rebuild with uncommitted layout work sitting in a stash.** Run `git stash list` and `git status` first.

## Carbon Dash (current)

- One 1920 x 1080 surface (`carbon_dashboard.WIDTH, HEIGHT`) shown by both the desktop window and the SteamVR panel.
- `src/window_layout.py`: the frame (136 px rail, 120 px header, status plate), the page registry (`PAGE_BUILDERS`), the neutral-output banner logic, shared parts (`card`, `stepper`).
- One module per page, each registering its builder: `src/page_drive.py`, `src/page_wheel.py`, `src/page_feel.py`, `src/page_setup.py` (also Display settings, Advanced wheel feel, Welcome via `src/page_welcome.py`), `src/page_inputs.py` (Assign, Touch and press, Fingers, Hold the wheel; Profiles via `src/page_profiles.py`). Controller line art: `src/controller_art.py`, `src/controller_outline.py`.
- `src/carbon_dashboard.py` keeps the drawing engine (`Panel`, keys, text, LEDs) and the Assign/Current List drawing that Inputs reuses. There is no second, older page drawing in it any more.
- Design source: `docs/dev/DESIGN-SYSTEM.md` and `design/next-window/`.
- Rules that still hold: raised keys, colour as light, no dragging, one primary key, keys at least 76 px (56 px is the floor for laser targets), Barlow fonts.
- Things you can rely on: Inputs shows one controller at a time (`ui['hand']`); force settings are under Setup > Advanced wheel feel; Feel has the response curve (`steer_curve`: linear, soft, sharp) and Compare to saved.

## Slipstream (selectable)

- `src/slipstream_ui.py`, desktop window only, drawn on the Tk canvas. Mockup: `design/slipstream/index.html`.
- Every page is drawn natively (no page is borrowed from Carbon any more): Drive, Wheel (model card, side view, size, position, angle; model-only keys only when a model is loaded), Feel (curve choice, Compare to saved), Settings, and Controls (`src/slipstream_controls.py`: Touch & press, Fingers, Hold the wheel, Current list, Profiles; `src/slipstream_assign.py`: Assign). The title bar shows the active profile. They send the same actions as Carbon's pages, so a setting behaves the same in both layouts. Also native: the first-time setup walkthrough (`src/slipstream_welcome.py`) and the Ctrl K command palette (`src/slipstream_palette.py`).

## How the layout is switched

- Setting `desktop_layout` (`carbon` or `slipstream`) in `src/launcher.py`; saved with the settings, never sent to the bridge or headset.
- Carbon: a SLIPSTREAM key at the bottom of the rail on every desktop page (`window_layout.chrome_new`, desktop only).
- Slipstream: Settings > Window layout.
- `airstint_ui.PanelHost` moves between the GPU view (Carbon) and the Tk canvas (Slipstream).
- Tests ignore the desktop-only `layout:` key when comparing the desktop and headset panels (`test_panel_parity.py`).

## Checks

`.build/venv/Scripts/python.exe -W ignore -m unittest discover -s tests -t .` (530 tests, 1 skipped) and `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build\build.ps1`.

Click-through for the Slipstream window: `.build/venv/Scripts/python.exe scripts/check_slipstream_clicks.py <folder>` drives the real Tk canvas (`airstint_ui.PanelHost`) with real mouse events, in-process and off-screen, and saves what the canvas drew after each step. Use it after changing any Slipstream page. Do not capture the screen to check the exe: it picks up whatever is in front of the window.
