# GitHub social preview: spec

Spec only. No image is generated here. The image is set by hand in the repository settings (Settings > General > Social preview).

## Size and format

- **Size:** 1280 x 640 px (2:1). PNG or JPG, under 1 MB.
- **Safe area:** keep all text and the logo at least 80 px from each edge. Some places crop or scale the image.

## Colours (from `web/app.css` `:root`)

| Role | Token | Hex |
|---|---|---|
| Background (outer) | `--bg` | `#050607` |
| Window surface | `--win` | `#0A0B0D` |
| Panel, lighter | `--s1` / `--s2` | `#0F1114` / `#14171B` |
| Key face | `--s4` | `#23272E` |
| Hairline border | `--line2` | `#2E333B` |
| Secondary text | `--silver` | `#AEB7C4` |
| Primary text | `--white` | `#F1F3F6` |
| LED: go | `--go` | `#3CDB82` |
| LED: warning | `--warn` | `#FFB224` |
| LED: stop | `--stop` | `#FF5247` |

Rule from the README theme: colour is a light. Use the LEDs only as small lit dots next to a word, never as a large colour block.

## Fonts

- **Headline:** Barlow Condensed, bold (`--f-disp`).
- **Labels:** Barlow Semi Condensed (`--f-semi`).
- **Body line:** Barlow (`--f-body`).

Both are SIL Open Font License (README). Use the official Barlow files, not a substitute, if they are available.

## Layout

```
+--------------------------------------------------------------+
|  [badge]  AIRSTINT                              ( go ) ( warn ) ( stop )
|                                                              |
|  HEADLINE (Barlow Condensed, white #F1F3F6, large)           |
|  Subline (Barlow, silver #AEB7C4)                            |
|                                                              |
|  Small label line (Barlow Semi Condensed, silver)            |
|                                                              |
|  Background #0A0B0D, thin border #2E333B, rounded corners    |
+--------------------------------------------------------------+
```

- **Background:** `#050607` with a single `#0A0B0D` panel inset 48 px from every edge, border `#2E333B`, 16 px radius (the same as the app window).
- **Badge:** `assets/branding/airstint/app-icon.png` (already in the repo), about 96 px, at top left.
- **Headline:** left aligned, about 110 px cap height, in the middle third.
- **Subline:** 40 px, one line.
- **Label line:** 26 px, bottom left.
- **LEDs:** three 14 px dots at top right, in `--go`, `--warn`, `--stop`. Each dot is paired with no text, so keep them decorative. Do not use them as the only signal.
- **Optional:** a faint drawing of the wheel rim in `--line2` at low contrast, on the right. Draw it yourself; do not use a Valve or game image.

## Do not use

- Valve, SteamVR or Index logos, or a Valve controller photo (README: trademarks of Valve).
- Any game logo or game screenshot.
- Ko-fi logo. The Ko-fi link is for the README and app, not the preview.

## Text variants

**A (plain, recommended)**
- Headline: `AIRSTINT`
- Subline: `Grab the wheel in VR. Drive for real.`
- Label: `Virtual racing wheel for SteamVR · Windows · GPL-3.0 · beta`

**B (playful)**
- Headline: `Your hands are the wheel.`
- Subline: `Racing games in VR, with a wheel that is only in the air.`
- Label: `AIRSTINT · free beta · tested with Valve Index`

**C (technical)**
- Headline: `SteamVR in. DirectInput out.`
- Subline: `A virtual racing wheel with pedals, buttons and force feedback.`
- Label: `AIRSTINT · Windows 10/11 · GPL-3.0 · beta`

Check each variant against the README before publishing: the "beta" word and "tested with Valve Index" must stay, and the force feedback claim is for the app, not per game.
