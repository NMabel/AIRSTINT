"""Desktop first-run walkthrough using the existing setup actions."""
import carbon_dashboard as cd
import panel_ui
import window_layout as wl


STEPS = ('SteamVR', 'Wheel service', 'Controllers', 'Pedals', 'Recenter')


def welcome_new(panel):
    step = panel.ui['welcome_step']
    titles = ('Check SteamVR', 'Choose your game output', 'Check controller bindings',
              'Test your pedals', 'Place the wheel')
    hints = (
        'Open SteamVR and turn on your headset and controllers. Check SteamVR to confirm Windows can see them.',
        'The racing wheel uses the AIRSTINT Wheel Service. Install it once with Install-AIRSTINT-Wheel.cmd in the AIRSTINT folder. The Xbox pad output needs ViGEmBus (optional).',
        'Start controls, then open SteamVR Bindings to review the actions for your controllers.',
        'Pull the controls you bound to throttle and brake. The bars below show the current readings.',
        'Press Recenter, close the SteamVR dashboard if it is open, and look where you want the wheel. It appears after the countdown.',
    )
    panel.lbl(184, 168, 'First-time setup', 22, cd.DIM)
    for index, name in enumerate(STEPS):
        y = 208 + index * 126
        wl.card(panel, (184, y, 667, y + 108))
        panel.num(224, y + 54, index + 1, 34, cd.WHITE if index == step else cd.DIM)
        panel.fit(277, y + 54, name, 32, cd.WHITE, max_width=220, align='l')
        panel.led(536, y + 54, 'go' if index < step else 'warn' if index == step else None)
        panel.lbl(552, y + 54, 'Visited' if index < step else 'Now' if index == step else 'Next', 16, cd.DIM)
    panel.key((184, 874, 667, 950), 'SKIP SETUP', 'welcome_finish', size=24)

    wl.card(panel, (715, 208, 1872, 950))
    panel.lbl(763, 251, f'Step {step + 1} of 5', 22, cd.DIM)
    panel.fit(763, 330, titles[step], 65, cd.WHITE, 'title', .02, 1060, 'l')
    for index, line in enumerate(cd._wrap(hints[step], 25, 'body', 715)[:4]):
        panel.text(763, 410 + index * 38, line, 25, cd.SILVER)

    if step == 0:
        panel.key((763, 578, 1824, 682), 'CHECK STEAMVR', 'check', size=38)
    elif step == 1:
        choice = panel_ui.output_choice(panel.s)
        panel.selector(tuple((label, None, f'out:{key}', key == choice)
                             for key, label in (('wheel', 'RACING WHEEL'), ('pad', 'XBOX'), ('both', 'BOTH'), ('off', 'MONITOR ONLY'))),
                       578, 104, 763, 1061, 10, None, size=25)
        panel.text(763, 731, 'Output changes apply when controls start.', 20, cd.DIM)
    elif step == 2:
        if panel.run:
            panel.key((763, 578, 1824, 682), 'OPEN STEAMVR BINDINGS', 'bindings', size=36)
        else:
            panel.key((763, 578, 1824, 682), 'START CONTROLS', 'start', size=36)
    elif step == 3:
        for index, (name, colour) in enumerate((('Throttle', cd.GO), ('Brake', cd.STOP))):
            y = 560 + index * 82
            raw = float(panel.m.get(name.lower()) or 0.)
            level = min(1., max(0., raw))
            panel.text(763, y + 17, name, 29, cd.WHITE, 'display')
            if not panel.dry:
                panel.d.rounded_rectangle((978, y, 1650, y + 34), radius=8, fill='#1B1E23')
                if level > 0:
                    panel.d.rounded_rectangle((978, y, 978 + round(672 * level), y + 34), radius=8, fill=colour)
            panel.num(1818, y + 17, round(level * 100), 36, cd.WHITE, 'r', unit='%')
    elif panel.run:
        pending = panel.m.get('recenter_pending')
        panel.key((763, 578, 1824, 682), 'CANCEL RECENTER' if pending else 'RECENTER',
                  'cancel_recenter' if pending else 'recenter', size=36)
    else:
        panel.key((763, 578, 1824, 682), 'START CONTROLS', 'start', size=36)

    panel.key((763, 830, 1280, 906), 'BACK', f'welcome:{step - 1}', disabled=step == 0, size=26)
    panel.key((1307, 830, 1824, 906), 'DONE' if step == 4 else 'NEXT',
              'welcome_finish' if step == 4 else f'welcome:{step + 1}', size=26)
