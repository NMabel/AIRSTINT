"""Hardware-neutral racing inputs.

AIRSTINT declares *actions* ("Gear up", "Wheel button 3"...) to SteamVR. The user binds any physical
control of any controller to them in SteamVR's own binding menu. This module only decides which game
button each action sends. It knows nothing about a particular controller.
"""

BUTTON_COUNT = 16
BUTTON_ACTIONS = tuple(f'button_{i:02d}' for i in range(1, BUTTON_COUNT + 1))
SHIFT_ACTIONS = ('shift_up', 'shift_down')
TOGGLE_ACTION = 'steer_toggle'
GRAB_ACTIONS = ('steer_grab_left', 'steer_grab_right')
PLACE_ACTION = 'place_wheel'                    # hold to move, tilt or carry the wheel (see placement.py); asked per hand
PLACE_ACTIONS = (PLACE_ACTION,)
PEDAL_ACTIONS = ('pedal_throttle', 'pedal_brake')   # bound to any control in SteamVR; the panel's flip swaps them
AXIS_ACTIONS = ('axis_left', 'axis_right')

# Digital actions that send a button to the game (everything else is read directly).
MAPPABLE = SHIFT_ACTIONS + BUTTON_ACTIONS
DIGITAL_ACTIONS = GRAB_ACTIONS + PLACE_ACTIONS + (TOGGLE_ACTION,) + MAPPABLE
# Actions that are bound in SteamVR but never reach the game (they drive AIRSTINT itself).
INFO_ACTIONS = (TOGGLE_ACTION,) + PLACE_ACTIONS + PEDAL_ACTIONS
GAMEPAD_BUTTONS = ('None', 'A', 'B', 'X', 'Y', 'LB', 'RB', 'Start', 'Back')

# Rows the Buttons page lists, in order.
ROWS = (TOGGLE_ACTION,) + PLACE_ACTIONS + PEDAL_ACTIONS + SHIFT_ACTIONS + BUTTON_ACTIONS


def label(action):
    """Name shown on the panel (matches the name SteamVR's binding menu shows)."""
    if action == TOGGLE_ACTION: return 'Steering toggle'
    if action == PLACE_ACTION: return 'Place wheel'
    if action == 'pedal_throttle': return 'Pedal: Throttle'
    if action == 'pedal_brake': return 'Pedal: Brake'
    if action == 'shift_up': return 'Gear up'
    if action == 'shift_down': return 'Gear down'
    if action in BUTTON_ACTIONS: return f'Wheel button {int(action[-2:])}'
    return action


def default_button_map():
    """Defaults chosen so the Index default binding keeps the numbers older versions sent:
    A/B -> 1-4, thumbstick clicks -> 9/10, trackpad presses -> 11/12; gears -> 5/6."""
    pads = {'button_01': 'X', 'button_02': 'Y', 'button_03': 'A', 'button_04': 'B'}
    result = {'shift_up': {'wheel': 5, 'gamepad': 'None'}, 'shift_down': {'wheel': 6, 'gamepad': 'None'}}
    for index, action in enumerate(BUTTON_ACTIONS, start=1):
        result[action] = {'wheel': index if index <= 4 else index + 4, 'gamepad': pads.get(action, 'None')}
    return result


def validate_button_map(values):
    """Fill in anything missing; reject unknown actions and out-of-range entries."""
    if not isinstance(values, dict) or set(values) - set(MAPPABLE):
        raise ValueError('Invalid button action')
    result = default_button_map()
    for action, mapping in values.items():
        if not isinstance(mapping, dict) or set(mapping) not in ({'wheel', 'gamepad'}, {'wheel', 'gamepad', 'part'}):
            raise ValueError('Invalid button mapping')
        part = mapping.get('part', '')
        if not isinstance(part, str) or len(part) > 64 or not all(c.isalnum() or c == '_' for c in part):
            raise ValueError('Invalid wheel part name')
        number = mapping['wheel']
        if isinstance(number, bool) or not isinstance(number, int) or not 0 <= number <= 32 or mapping['gamepad'] not in GAMEPAD_BUTTONS:
            raise ValueError('Wheel button must be 0-32, with a valid gamepad button')
        result[action] = dict(mapping)
    return result


def wheel_button_numbers(pressed, button_map):
    """Wheel button numbers (1-32) for every pressed action. 0 means the action sends nothing."""
    return sorted({button_map[a]['wheel'] for a in MAPPABLE if pressed.get(a) and button_map[a]['wheel']})


def gamepad_button_names(pressed, button_map):
    """Gamepad button names (see bridge.BUTTON_CONSTANTS) for every pressed action."""
    return {button_map[a]['gamepad'] for a in MAPPABLE if pressed.get(a) and button_map[a]['gamepad'] != 'None'}
