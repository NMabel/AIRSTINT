# Naming the working parts of a wheel model

AIRSTINT reads the **object names** in your `.glb` once, when the model loads, and builds a "rig": which objects belong to which
button, paddle, rotary encoder or rev light. The result is cached in `%APPDATA%\AIRSTINT\rigs\` (you can edit it there).
A model that ignores this guide still loads and looks right; it just has no moving parts.

## The rule

    <Group> | <part>

* **Group** names one control: `Left X`, `Right paddle`, `Left encoder`, `Rev LED 03`, `Status LED`.
* **part** says what the object is. In Blender, name the *object* (not only the mesh data), e.g. `Left X | cap`.
* `|` may also be `_` or `.` (`Left_X_cap`). Upper/lower case does not matter. `L`/`R` mean left/right.

| Control | Group contains | Moves with the control | Stays put |
|---|---|---|---|
| Button | any name, plus a `cap` (or `button`/`key`) part | `cap`, `mark`, `legend` | `bezel`, `recess`, `surround` |
| Paddle | the word `paddle` | `shift`, `blade`, `lever`, `legend` | `mount`, `recess` |
| Rotary encoder | the word `encoder` | `cap`, `knurled`, `flute`, `indicator` | `base`, `pod`, `insert`, `ring`, `label` |
| Rev (RPM) light | a word for what it is for + a word for a light + its number, see below | the whole object (it lights) | |
| Status light | `Status LED` | `lens` | `surround` |

## Rev (RPM) lights: the rule

A rev light is its own **object**, named:

    <Rev | RPM | Shift>  <LED | Light | Lamp>  <number>

* `Rev LED 03`, `RPM_Light_3`, `Shift LED 1`, `rpm led05` and `Rev.Lamp.12` all work. Case, spaces, `_` and `.` do not matter.
* `RPM 7` on its own also works, since nothing else is called that. `Rev 1`, `LED 3` or `Rev Light` (no number) do not: they could be anything.
* The **number** is the light's place in the row, **1 first**. The lights come on in that order as the revs rise: with ten lights, the first at 10 % of the range and the last at the limit.
* The **colour** shown is the object's material **Base Color**. Colour them green, yellow, then red, or any way you like.
* Each light is one object with one material. A strip of many lights in one mesh cannot light one at a time.

AIRSTINT shows the Wheel tab's **RPM lights** block only for models that have them: a switch, Emission (how strongly they glow, 0 to 300 %) and
Bloom (the halo in the preview, 0 to 100 %). For a model without lights the tab says so, lists any objects that look like lights but are not
named by the rule, and shows these steps. Emission and the switch also apply in the headset; Bloom is drawn in the preview only.

To add a row to a model that has none, run `tools/blender/make_rev_leds.py` in Blender: it creates `Rev LED 01` to `Rev LED 10` (set `LED_COUNT`
for another number) with green, yellow and red materials under an empty called `Rev LEDs`. Move the empty to where the lights sit on your wheel, then export.

## Pivots

Put each object's **origin** where it should turn or press from (the hinge of a paddle, the centre of a button).
Blender's "Set Origin" does this. A button presses straight into the wheel face, a paddle is pulled towards the driver.

## Orientation

Export with the wheel's front facing **+Z** in glTF (Blender: front towards -Y with "+Y Up" export ticked). The size you model is
the size it is shown at: model a 30 cm wheel as 0.30 m.

## Checking it

Start the controls with your model chosen; the log prints `controls: 12 buttons, 2 encoders, 2 paddles, 10 rev leds, ...`.

## My model's controls are fused into one hub mesh

Many downloadable wheels (and the RS50 reference) have every button, knob and paddle inside ONE mesh. `tools/blender/split_hub_into_controls.py`
cuts them out and names them for you, with no labelling by hand:

    blender -b --factory-startup wheel.blend --python tools/blender/split_hub_into_controls.py

It measures the loose pieces of the hub and decides: a mirrored pair of mid-size pieces behind the face = paddles; a mirrored pair of chunky
cubic pieces = rotary knobs; small round pieces near the face = buttons (a cap with its ring is one control: the piece nearest the driver is
the moving cap). Names come from position (`Left button 2 | cap`, `Right paddle | shift`, `Left encoder | knurled`), pivots sit at each
control's centre, and it exports a `.glb` plus a colour-coded preview picture (`preview_face.png`) showing what it decided. All the size limits
are plain numbers at the top of the script; change them if your wheel is different. Set `SPLIT_OUT` for the output folder and `SPLIT_HUB` to the
start of your hub object's name.
