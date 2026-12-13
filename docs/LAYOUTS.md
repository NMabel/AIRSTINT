# Window layouts: which one is current

History file. The Carbon layout files named below (`src/carbon_dashboard.py`, `src/window_layout.py`, `page_*.py`, `gpu_panel.py`, `gl_view.py`) are deleted. The current UI is the web page (`web/`). Read the current state in the next section first.

## Current state (2026-12)

- The desktop window is the web window (`web/`, `src/web_ui.py`, `src/web_views.py`).
- The SteamVR dashboard panel is the same web page, drawn off-screen in an Edge WebView2 window (`src/web_panel_host.py`, `src/web_panel.py`, `src/web_panel_view.py`, `src/panel_protocol.py`, loaded with `?vr=1`).
- The Carbon PIL/GPU panel was deleted with no fallback. Slipstream and the classic Tk window were removed earlier.
- An old `desktop_layout` key in `settings.json` is ignored and dropped on the next save.

## Decision (Mabel, 2026-11-19)

**The 16:9 Carbon Dash window built by Mabel and ChatGPT is the one and only Carbon layout.** It replaces every earlier Carbon layout (the old 1600 x 1000 pages). The old drawing code was deleted, not hidden. Do not bring it back from git history or from `stash@{0}`.

**Slipstream and the classic Tk window were removed (2026-12).** The desktop window is the web window (`web/`, `src/web_ui.py`, `src/web_views.py`); the headset panel is the only place Carbon Dash is still drawn. An old `desktop_layout` key in `settings.json` is ignored and dropped on the next save.

## What was lost once, and why

On 2026-11-19 a rebuild produced an exe with the *old* Carbon layout. The 16:9 Carbon work was uncommitted and had been stashed (`stash@{0}`, "local edits before Slipstream") while Slipstream was added on a branch cut from the older commit `71c74a5`. The rebuild was made from code without the stash. The stash was re-applied and committed that day. **Never rebuild with uncommitted layout work sitting in a stash.** Run `git stash list` and `git status` first.

## Carbon Dash (history, deleted 2026-12)

Kept only as a record. None of these files exist any more.

- One 1920 x 1080 surface (`carbon_dashboard.WIDTH, HEIGHT`) shown by the SteamVR panel (the desktop window used to show it too).
- `src/window_layout.py`: the frame (136 px rail, 120 px header, status plate), the page registry (`PAGE_BUILDERS`), the neutral-output banner logic, shared parts (`card`, `stepper`).
- One module per page, each registering its builder: `src/page_drive.py`, `src/page_wheel.py`, `src/page_feel.py`, `src/page_setup.py` (also Display settings, Advanced wheel feel, Welcome via `src/page_welcome.py`), `src/page_inputs.py` (Assign, Touch and press, Fingers, Hold the wheel; Profiles via `src/page_profiles.py`). Controller line art: `src/controller_art.py`, `src/controller_outline.py`.
- `src/carbon_dashboard.py` keeps the drawing engine (`Panel`, keys, text, LEDs) and the Assign/Current List drawing that Inputs reuses. There is no second, older page drawing in it any more.
- Design source: `docs/dev/DESIGN-SYSTEM.md` and `design/next-window/`.
- Rules that still hold: raised keys, colour as light, no dragging, one primary key, keys at least 76 px (56 px is the floor for laser targets), Barlow fonts.
- Things you can rely on: Inputs shows one controller at a time (`ui['hand']`); force settings are under Setup > Advanced wheel feel; Feel has the response curve (`steer_curve`: linear, soft, sharp) and Compare to saved.

## Checks (history)

Current checks are in [docs/dev/TESTING.md](dev/TESTING.md). The old commands below no longer match the code.

`.build/venv/Scripts/python.exe -W ignore -m unittest discover -s tests -t .` (530 tests, 1 skipped) and `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build\build.ps1`.
