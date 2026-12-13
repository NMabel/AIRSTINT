import input_sources
import panel_ui


def default_model(**overrides):
    from_launcher = {'mode': 'hold', 'steering_range': 90., 'deadzone': .03, 'smoothing': .25, 'swap_pedals': False,
                     'wheel_visible': True, 'wheel_width': .52, 'wheel_opacity': 1., 'offset_x': 0., 'offset_y': 0.,
                     'offset_z': 0., 'tilt': 0., 'yaw': 0., 'wheel_dynamics': True, 'resistance_strength': .35, 'wheel_damping': 8.,
                     'ffb_strength': .25, 'reverse_force': False, 'held_response': 'Direct hands', 'wheel_inertia': 100., 'steer_curve': 'linear', 'curve_points': '0.333,0.333,0.667,0.667',
                     'spawn_distance': .55, 'spawn_drop': .35, 'input_mode': 'actions', 'wheel_output': False, 'gamepad': False,
                     'wheel_rate': 'full', 'panel_rate': 'full', 'desktop_rate': 'full', 'status_style': 'colour', 'desktop_text': 'normal',
                     'wheel_model': '', 'model_axis': 'auto', 'model_flip': False, 'model_roll': 0., 'wheel_3d': False, 'model_scale': 100., 'model_on': True, 'game_rev': False, 'wheel_shading': 'lit'}
    from_launcher['button_map'] = input_sources.default_button_map()
    model = {'s': from_launcher, 'ui': panel_ui.new_ui(), 'ctx': 'desk', 'run': False, 'paused': False,
             'tracking': (False, False), 'output': None, 'msg': '', 'angle': 0., 'throttle': 0., 'brake': 0.,
             'hovered': None, 'pressed': None, 'saved': True, 'slots': [], 'status': None}
    model.update(overrides)
    return model


def model(page, **overrides):
    """A desktop panel model on one page (shared by the web and curve tests)."""
    m = default_model(**overrides)
    m['s']['desktop_layout'] = 'slipstream'
    m['ui']['page'] = page
    return m
