# README demo GIF plan

Goal: one GIF of 15 to 20 seconds that shows what AIRSTINT is in under a minute of viewing. It goes near the top of the README.

Facts used (from the README and the docs): the desktop window shows the Drive page; the SteamVR dashboard panel shows the same page; you check the wheel in Windows with `joy.cpl`, where the device is called *AIRSTINT Wheel Controller*; the only game documented as fully driven is F1 2013.

## Shot list (about 18 seconds)

| # | Time | Shot | What must be visible | Source |
|---|---|---|---|---|
| 1 | 0:00 to 0:03 | Desktop window, Drive page, idle | The AIRSTINT title and the big Recenter key | Desktop screen capture of `AIRSTINT.exe` |
| 2 | 0:03 to 0:07 | Headset view: the wheel in front of the player, both hands on it | The 3D wheel and the hands | Headset capture or SteamVR's desktop mirror. **Not yet reported for this setup. Mabel to record.** |
| 3 | 0:07 to 0:11 | Close-up on the Drive page while the hands turn the wheel | The steering angle readout moves | Desktop capture, cropped to the steering readout |
| 4 | 0:11 to 0:14 | `joy.cpl` (Game Controllers) with *AIRSTINT Wheel Controller* open, axis bar moving | The steering axis bar moves with the wheel | Desktop capture, cropped to the dialog |
| 5 | 0:14 to 0:19 | A lap in F1 2013, wheel steering, rev lights lit | Car on track, steering inputs, the 3D wheel's rev lights | Game capture. F1 2013 is the only game documented as fully driven. |
| 6 | 0:19 to 0:20 | Title card: "AIRSTINT, beta" and the URL | Text only, in the palette | Added in the editor |

Keep shots 4 and 5 only if they look clear at the README width. If a shot is not clear, cut it and extend shot 3.

## Capture settings

- **Output size:** 960 px wide, height as the source aspect ratio (for example 960 x 540 for a 16:9 crop). The README shows images at up to 860 px, so 960 px is enough and keeps the file small.
- **Frame rate:** 12 fps. Use 15 fps only for the wheel shot (3) if the motion looks choppy.
- **Length:** 15 to 20 seconds, which is about 180 to 240 frames at 12 fps.
- **Colours:** 128 colours or fewer, dithering off for the dark panel (the dashboard is near-black, so dithering makes it noisy).
- **Loop:** forever.
- **File size budget:** under 5 MB. If it is bigger, drop to 10 fps, then to 800 px wide, then cut a second.
- **Name and path:** `docs/media/demo.gif`. Do not commit it until Mabel approves the cut.

## Tools (free)

- **ScreenToGif** (free, open source, Windows): records a region, edits frames and exports the GIF with palette control. Recommended.
- **OBS Studio** (free): record a clean MP4 of the desktop and the SteamVR mirror, then import it into ScreenToGif to cut and export.
- **gifski** (free, open source): higher quality for the same size. Optional, for a final pass.

Do not use a paid editor. Do not use a screen recorder that adds a watermark.

## Headset capture notes

- SteamVR's own mirror or desktop view is the simplest way to record what the headset shows. Check that the mirror shows the wheel, not only the desktop.
- If the mirror does not show the 3D wheel, shot 2 must be filmed with a phone. Mark it as a photo, not a screen capture.
- Turn off notifications and the SteamVR overlay clutter before recording.

## Where it goes in README.md

In `README.md`, directly after the hero screenshot (line 11 to 12, the `<img src="docs/screenshots/drive.png" ...>` block) and before the `---` at line 16. Use the same centred style:

```html
<p align="center">
  <img src="docs/media/demo.gif" alt="AIRSTINT demo: the wheel in VR, the steering readout and a lap in F1 2013" width="860">
</p>
```

Keep the hero screenshot. The GIF adds motion; the screenshot stays as the still image for people who load the page without animation.

## Checklist before publishing

- [ ] Shot 2 recorded by Mabel on the Index (not placeholder).
- [ ] Shot 5 is F1 2013 only, the game the README documents as driven.
- [ ] File under 5 MB, under 20 seconds, loops cleanly.
- [ ] No personal names, file paths or account names on screen.
- [ ] No Valve or game logos beyond what the README already shows.
