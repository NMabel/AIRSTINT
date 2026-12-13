"""Small pieces the web window shares, kept apart from the old Carbon/Slipstream UI modules (which re-export them)."""

GO = 'Go to'
DO = 'Do'
SET = 'Set'

ENTRIES = (
    ('Drive', GO, ('nav:drive',)),
    ('Wheel', GO, ('nav:wheel',)),
    ('Feel', GO, ('nav:feel',)),
    ('Controls · Assign', GO, ('nav:buttons', 'asg:sub:assign')),
    ('Controls · Touch & press', GO, ('nav:buttons', 'asg:tunetab:general')),
    ('Controls · Fingers', GO, ('nav:buttons', 'asg:tunetab:fingers')),
    ('Controls · Hold the wheel', GO, ('nav:buttons', 'asg:sub:hold')),
    ('Controls · Current list', GO, ('nav:buttons', 'asg:sub:list')),
    ('Profiles', GO, ('profiles:0',)),
    ('Settings', GO, ('nav:setup',)),
    ('Start controls', DO, ('start',)),
    ('Stop controls', DO, ('stop',)),
    ('Recenter the wheel', DO, ('recenter',)),
    ('Pause or resume output', DO, ('pause',)),
    ('Open SteamVR bindings', DO, ('bindings',)),
    ('Check SteamVR', DO, ('check',)),
    ('First-time setup', DO, ('welcome_open',)),
    ('Choose a wheel model', DO, ('model',)),
    ('Back to the built-in wheel', DO, ('model_clear',)),
    ('Open the log', DO, ('log',)),
    ('Windows game controllers', DO, ('joy',)),
    ('Reset the wheel position', DO, ('reset:position',)),
    ('Wheel size · Formula 28 cm', SET, ('set:wheel_width:0.28',)),
    ('Wheel size · GT 32 cm', SET, ('set:wheel_width:0.32',)),
    ('Wheel size · Road 37 cm', SET, ('set:wheel_width:0.37',)),
    ('Wheel size · Truck 45 cm', SET, ('set:wheel_width:0.45',)),
    ('Steering curve · Linear', SET, ('set:steer_curve:linear',)),
    ('Steering curve · Soft centre', SET, ('set:steer_curve:soft',)),
    ('Steering curve · Sharp', SET, ('set:steer_curve:sharp',)),
    ('Grip · Hold to steer', SET, ('set:mode:hold',)),
    ('Grip · Press to grab', SET, ('set:mode:toggle',)),
    ('Show the wheel in VR', SET, ('set:wheel_visible:1',)),
    ('Hide the wheel in VR', SET, ('set:wheel_visible:0',)),
    ('Game output · Racing wheel', SET, ('out:wheel',)),
    ('Game output · Xbox pad', SET, ('out:pad',)),
    ('Game output · Both', SET, ('out:both',)),
    ('Game output · None', SET, ('out:off',)),
)


STEPS = ('SteamVR', 'Wheel service', 'Controllers', 'Pedals', 'Recenter')
TITLES = ('Check SteamVR', 'Choose your game output', 'Check controller bindings', 'Test your pedals', 'Place the wheel')
HINTS = (
    'Open SteamVR and turn on your headset and controllers. Check SteamVR to confirm Windows can see them.',
    'The racing wheel uses the AIRSTINT Wheel Service. Install it once with Install-AIRSTINT-Wheel.cmd in the AIRSTINT folder. The Xbox pad output needs ViGEmBus (optional).',
    'Start controls, then open SteamVR Bindings to review the actions for your controllers.',
    'Pull the controls you bound to throttle and brake. The bars below show the current readings.',
    'Press Recenter, close the SteamVR dashboard if it is open, and look where you want the wheel. It appears after the countdown.',
)


_SLOT_WORDS = {'press': 'Pressed', 'cw': 'Turn right', 'ccw': 'Turn left', 'push': 'Pushed in', 'up': 'Up', 'right': 'Right', 'down': 'Down', 'left': 'Left'}

def shown_angle(model):
    """The steering angle as the panel draws it. The control code's sign is what the game needs (turning right
    steers right in the game); the panel showed it mirrored, so it is negated here and nowhere else."""
    return -float(model.get('angle') or 0.)



def neutral_state(m):
    """None while the output is live (or controls are stopped); otherwise what the Drive page's banner says:
    {'headline', 'hint', 'chips': [(text, led state or None)], 'status'}."""
    if not m.get('run'):
        return None
    left, right = m.get('tracking') or (False, False)
    lost = [name for name, ok in (('L hand', left), ('R hand', right)) if not ok]
    paused = bool(m.get('paused'))
    menu = bool(m.get('dashboard_open'))
    recentering = bool(m.get('recenter_pending'))
    if not (lost or paused or menu or recentering):
        return None
    if lost:
        if len(lost) == 1:
            side = 'left' if lost[0] == 'L hand' else 'right'
            headline, hint = f'{side.capitalize()} hand not tracked', f'Bring your {side} controller back into view, '
            hint += 'let go of both grips, then squeeze again to take the wheel.'
        else:
            headline, hint = 'No controllers found', 'Turn them on and check SteamVR is running.'
    elif recentering:
        headline, hint = 'Recentering', 'Close the SteamVR dashboard to start the countdown.'
        if not menu:
            hint = 'Look where you want the wheel to appear.'
    elif paused:
        headline, hint = 'Output is paused', 'Press Resume output on this page to give the wheel back to the game.'
    else:
        headline, hint = 'Wheel released', 'The game sees a centred wheel and idle pedals. Close SteamVR’s dashboard to take the wheel again.'
    chips = [(f'Tracking lost: {", ".join(lost)}', 'stop') if lost else ('Tracking ok', None),
             ('Release grips to re-engage', 'warn') if lost else ('Grips free', None),
             ('Dashboard open', 'warn') if menu else ('Dashboard closed', None),
             ('Paused', 'warn') if paused else ('Not paused', None)]
    return {'headline': headline, 'hint': hint, 'chips': chips, 'status': 'Output neutral. The game sees a centred wheel.'}
