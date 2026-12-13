import unittest
from pathlib import Path

import input_map
import panel_ui

WEB = Path(__file__).resolve().parent.parent / 'web'


def settings_with(*extra_names, active=None):
    store = input_map.new_store(None)
    for name in extra_names:
        input_map.copy_profile(store, 'Everyday')['name'] = name
    if active:
        store['active'] = active
    return {'input_profiles': store}


def names(result):
    return [p['name'] for p in result['input_profiles']['profiles']]


class RenameTests(unittest.TestCase):
    def test_a_profile_is_renamed_and_the_markers_follow_it(self):
        s = settings_with('Rally')
        out = panel_ui.change_profile(s, 'rename:0:Daily')
        self.assertEqual(names(out), ['Daily', 'Rally'])
        self.assertEqual(out['input_profiles']['default'], 'Daily')
        self.assertEqual(out['input_profiles']['active'], 'Daily')

    def test_a_name_with_a_colon_or_spaces_is_kept_whole(self):
        out = panel_ui.change_profile(settings_with('Rally'), 'rename:1:  Night: wet  ')
        self.assertEqual(names(out)[1], 'Night: wet')

    def test_a_taken_name_gets_a_number_and_a_long_one_is_cut(self):
        s = settings_with('Rally')
        self.assertEqual(names(panel_ui.change_profile(s, 'rename:1:Everyday'))[1], 'Everyday 2')
        self.assertEqual(len(names(panel_ui.change_profile(s, 'rename:1:' + 'x' * 90))[1]), 40)

    def test_empty_unchanged_or_unknown_renames_do_nothing(self):
        s = settings_with('Rally')
        for action in ('rename:1:', 'rename:1:   ', 'rename:1:Rally', 'rename:7:Nope', 'rename:x:Nope'):
            self.assertEqual(panel_ui.change_profile(s, action), {}, action)

    def test_the_original_settings_are_not_changed_in_place(self):
        s = settings_with('Rally')
        panel_ui.change_profile(s, 'rename:1:Other')
        self.assertEqual(s['input_profiles']['profiles'][1]['name'], 'Rally')


class DeleteTests(unittest.TestCase):
    def test_a_saved_profile_is_removed_and_the_active_one_stays(self):
        out = panel_ui.change_profile(settings_with('Rally'), 'delete:1')
        self.assertEqual(names(out), ['Everyday'])
        self.assertEqual(out['input_profiles']['active'], 'Everyday')

    def test_the_last_profile_cannot_be_deleted(self):
        self.assertEqual(panel_ui.change_profile(settings_with(), 'delete:0'), {})

    def test_deleting_the_default_makes_the_first_remaining_the_default(self):
        out = panel_ui.change_profile(settings_with('Rally', 'Kart'), 'delete:0')
        self.assertEqual(out['input_profiles']['default'], 'Rally')

    def test_deleting_the_active_profile_loads_the_default_one(self):
        s = settings_with('Rally', active='Rally')
        out = panel_ui.change_profile(s, 'delete:1')
        self.assertEqual(names(out), ['Everyday'])
        self.assertEqual(out['input_profiles']['active'], 'Everyday')

    def test_unknown_numbers_do_nothing(self):
        self.assertEqual(panel_ui.change_profile(settings_with('Rally'), 'delete:9'), {})


class ActionAndPageTests(unittest.TestCase):
    def test_the_actions_are_valid_only_when_well_formed(self):
        ok = panel_ui.is_valid_action
        self.assertTrue(ok('profile:rename:1:Rally'))
        self.assertTrue(ok('profile:delete:1'))
        self.assertFalse(ok('profile:rename:1:'))
        self.assertFalse(ok('profile:rename:99:Rally'))
        self.assertFalse(ok('profile:delete:x'))

    def test_every_card_has_rename_and_delete_and_the_headset_hides_rename(self):
        js = (WEB / 'controls.js').read_text(encoding='utf-8')
        self.assertIn('data-prof-ren=', js)
        self.assertIn('data-prof-del=', js)
        self.assertIn('profile:rename:', js)
        self.assertIn('profile:delete:', js)
        self.assertIn('html.vr [data-prof-ren]', (WEB / 'vr.css').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
