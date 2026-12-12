"""First-time setup in the Slipstream window: the same five steps and the same actions as Carbon Dash's page_welcome.py.

Left, the five steps and where you are; right, the step itself with Back and Next. Skip setup and Done both send welcome_finish.
"""
import carbon_dashboard as cd
import panel_ui

STEPS = ('SteamVR', 'Wheel service', 'Controllers', 'Pedals', 'Recenter')
TITLES = ('Check SteamVR', 'Choose your game output', 'Check controller bindings', 'Test your pedals', 'Place the wheel')
HINTS = (
    'Open SteamVR and turn on your headset and controllers. Check SteamVR to confirm Windows can see them.',
    'The racing wheel uses the AIRSTINT Wheel Service. Install it once with Install-AIRSTINT-Wheel.cmd in the AIRSTINT folder. The Xbox pad output needs ViGEmBus (optional).',
    'Start controls, then open SteamVR Bindings to review the actions for your controllers.',
    'Pull the controls you bound to throttle and brake. The bars below show the current readings.',
    'Press Recenter, close the SteamVR dashboard if it is open, and look where you want the wheel. It appears after the countdown.',
)


def welcome(panel):
    import slipstream_ui as su
    x1, y1, x2, y2 = su.CONTENT
    step = int(panel.ui['welcome_step'])
    left_w = 330
    panel.label(x1, y1 + 12, 'First-time setup', 12, su.DIM)
    for index, name in enumerate(STEPS):
        y = y1 + 34 + index * 92
        here = index == step
        panel.box((x1, y, x1 + left_w, y + 80), su.S3 if here else su.S1, su.LINE2 if here else su.LINE, 14)
        panel.number(x1 + 34, y + 40, index + 1, 30, su.WHITE if here else su.DIM, 'c')
        panel.fit(x1 + 68, y + 40, name, 20, su.WHITE if here else su.SILVER, 'display', .3, 160)
        panel.led(x1 + left_w - 96, y + 40, 'go' if index < step else 'warn' if here else None)
        panel.label(x1 + left_w - 82, y + 40, 'Visited' if index < step else 'Now' if here else 'Next', 10, su.DIM)
    panel.button((x1, y2 - 56, x1 + left_w, y2), 'Skip setup', 'welcome_finish', size=13)

    card = (x1 + left_w + 16, y1, x2, y2)
    panel.card(card)
    px, pw = card[0] + 30, card[2] - card[0] - 60
    panel.label(px, y1 + 34, f'Step {step + 1} of 5', 12, su.DIM)
    panel.fit(px, y1 + 86, TITLES[step], 40, su.WHITE, 'display', .3, pw)
    for n, line in enumerate(cd._wrap(HINTS[step], 17, 'body', min(pw, 760))[:4]):
        panel.text(px, y1 + 138 + n * 26, line, 17, su.SILVER)
    ay = y1 + 262                                           # the step's own control
    if step == 0:
        panel.button((px, ay, px + pw, ay + 64), 'Check SteamVR', 'check', primary=True, size=17)
    elif step == 1:
        choice = panel_ui.output_choice(panel.s)
        panel.segmented((px, ay, px + pw, ay + 56), tuple((label, f'out:{key}', key == choice) for key, label in
                                                          (('wheel', 'Racing wheel'), ('pad', 'Xbox'), ('both', 'Both'), ('off', 'Monitor only'))), 13)
        panel.text(px, ay + 84, 'Output changes apply when controls start.', 14, su.DIM)
    elif step == 2:
        if panel.run:
            panel.button((px, ay, px + pw, ay + 64), 'Open SteamVR bindings', 'bindings', primary=True, size=17)
        else:
            panel.button((px, ay, px + pw, ay + 64), 'Start controls', 'start', primary=True, size=17)
    elif step == 3:
        for index, (name, colour) in enumerate((('Throttle', su.GO), ('Brake', su.STOP))):
            y = ay + index * 60
            level = min(1., max(0., float(panel.m.get(name.lower()) or 0.)))
            panel.text(px, y + 16, name, 20, su.WHITE, 'display', .3)
            panel.bar((px + 130, y + 6, px + pw - 110, y + 26), level, colour)
            panel.number(px + pw, y + 16, round(level * 100), 26, su.WHITE, 'r', '%')
    elif panel.run:
        pending = panel.m.get('recenter_pending')
        panel.button((px, ay, px + pw, ay + 64), 'Cancel recenter' if pending else 'Recenter', 'cancel_recenter' if pending else 'recenter', primary=True, size=17)
    else:
        panel.button((px, ay, px + pw, ay + 64), 'Start controls', 'start', primary=True, size=17)
    half = (pw - 16) / 2
    panel.button((px, y2 - 90, round(px + half), y2 - 34), 'Back', f'welcome:{step - 1}', disabled=step == 0, size=14)
    panel.button((round(px + half + 16), y2 - 90, px + pw, y2 - 34), 'Done' if step == 4 else 'Next', 'welcome_finish' if step == 4 else f'welcome:{step + 1}', size=14)
