import unittest
from input_sources import (BUTTON_ACTIONS, MAPPABLE, ROWS, default_button_map, validate_button_map,
                           wheel_button_numbers, gamepad_button_names, label)

class InputSourceTests(unittest.TestCase):
    def test_defaults_keep_the_numbers_older_versions_sent(self):
        m = default_button_map()
        self.assertEqual([m[a]['wheel'] for a in BUTTON_ACTIONS[:4]], [1, 2, 3, 4])
        self.assertEqual((m['shift_up']['wheel'], m['shift_down']['wheel']), (5, 6))
        self.assertEqual((m['button_05']['wheel'], m['button_06']['wheel'], m['button_07']['wheel'], m['button_08']['wheel']), (9, 10, 11, 12))
        self.assertEqual([m[a]['gamepad'] for a in BUTTON_ACTIONS[:4]], ['X', 'Y', 'A', 'B'])
        wheel = [m[a]['wheel'] for a in MAPPABLE]
        self.assertEqual(len(wheel), len(set(wheel)))  # no two actions collide by default

    def test_pressed_actions_become_wheel_and_gamepad_buttons(self):
        m = default_button_map()
        pressed = {'button_01': True, 'shift_up': True, 'button_02': False, 'steer_toggle': True}
        self.assertEqual(wheel_button_numbers(pressed, m), [1, 5])  # the toggle never reaches the game
        self.assertEqual(gamepad_button_names(pressed, m), {'X'})
        m['button_01']['wheel'] = 0
        self.assertEqual(wheel_button_numbers(pressed, m), [5])

    def test_validation(self):
        self.assertEqual(validate_button_map({}), default_button_map())
        ok = validate_button_map({'button_16': {'wheel': 32, 'gamepad': 'Back'}})
        self.assertEqual(ok['button_16'], {'wheel': 32, 'gamepad': 'Back'})
        for bad in ({'left_a': {'wheel': 1, 'gamepad': 'None'}}, {'button_01': {'wheel': 33, 'gamepad': 'None'}},
                    {'button_01': {'wheel': -1, 'gamepad': 'None'}}, {'button_01': {'wheel': 1}},
                    {'button_01': {'wheel': 1.5, 'gamepad': 'None'}}, {'button_01': {'wheel': 1, 'gamepad': 'Q'}}, [], None):
            with self.assertRaises(ValueError): validate_button_map(bad)

    def test_rows_and_labels(self):
        self.assertEqual(ROWS[:4], ('steer_toggle', 'place_wheel', 'pedal_throttle', 'pedal_brake'))
        self.assertEqual(len(ROWS), 22)
        self.assertEqual((label('place_wheel'), label('pedal_throttle'), label('pedal_brake')), ('Place wheel', 'Pedal: Throttle', 'Pedal: Brake'))
        self.assertEqual(label('button_03'), 'Wheel button 3')
        self.assertEqual(label('shift_down'), 'Gear down')

if __name__ == '__main__': unittest.main()
