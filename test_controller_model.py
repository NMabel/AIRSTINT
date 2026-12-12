import os
import tempfile
import unittest

os.environ['AIRSTINT_NO_PICTURES'] = '1'                  # tests never draw the real controllers from the Steam install unless they say so

from PIL import Image

import carbon_dashboard
import controller_model as cm
import test_assign_page as tap


def fake_picture(side):
    spots = {'stick': (60.0, 50.0), 'pad': (135.0, 94.0), 'a': (194.0, 115.0), 'b': (204.0, 78.0), 'sys': (156.0, 149.0), 'trigger': (135.0, 193.0), 'squeeze': (188.0, 336.0),
             'grip': (135.0, 247.0), 'curl': (135.0, 293.0), 'tight': (135.0, 339.0)}
    return {'image': Image.new('RGBA', (cm.OUT_W, cm.OUT_H), (60, 62, 66, 255)), 'spots': spots, 'scale': 3300.0}


class FindingTests(unittest.TestCase):
    def test_the_model_folder_is_found_in_any_steam_library(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as other:
            self.assertIsNone(cm.model_folder('left', [root]))
            folder = os.path.join(other, cm.SUBFOLDER, 'valve_controller_knu_1_0_left')
            os.makedirs(folder)
            for extension in ('obj', 'json'):
                open(os.path.join(folder, f'valve_controller_knu_1_0_left.{extension}'), 'w').close()
            self.assertEqual(cm.model_folder('left', [root, other]), folder)
            self.assertIsNone(cm.model_folder('right', [root, other]))

    def test_libraries_listed_in_steams_own_file_are_searched_too(self):
        with tempfile.TemporaryDirectory() as base, tempfile.TemporaryDirectory() as library:
            steam = os.path.join(base, 'Steam')
            os.makedirs(os.path.join(steam, 'steamapps'))
            with open(os.path.join(steam, 'steamapps', 'libraryfolders.vdf'), 'w') as handle:
                handle.write('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"' + library.replace('\\', '\\\\') + '"\n\t}\n}\n')
            saved = os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles')
            try:
                os.environ['ProgramFiles(x86)'] = base
                os.environ['ProgramFiles'] = base
                roots = cm.steam_roots()
            finally:
                for key, value in zip(('ProgramFiles(x86)', 'ProgramFiles'), saved):
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
            self.assertIn(os.path.normcase(os.path.abspath(library)), [os.path.normcase(os.path.abspath(r)) for r in roots])

    def test_without_steam_there_is_simply_no_picture(self):
        pictures = cm.Pictures(roots=[])
        self.assertIsNone(pictures.get())                      # the test switch is on: nothing starts
        pictures._make()
        self.assertIsNone(pictures._value)
        self.assertIn('not found', pictures.error)


class CacheTests(unittest.TestCase):
    def test_a_cached_picture_is_reused_until_the_model_file_changes(self):
        with tempfile.TemporaryDirectory() as steam, tempfile.TemporaryDirectory() as cache:
            folder = os.path.join(steam, 'valve_controller_knu_1_0_left')
            os.makedirs(folder)
            obj = os.path.join(folder, 'valve_controller_knu_1_0_left.obj')
            with open(obj, 'w') as handle:
                handle.write('o x\n')
            calls = []
            real = cm.render_side
            cm.render_side = lambda side, f, render=cm.RENDER: calls.append(side) or fake_picture(side)
            try:
                first = cm.load_or_render('left', folder, cache)
                second = cm.load_or_render('left', folder, cache)
                self.assertEqual(calls, ['left'])                                    # the second came from the cache
                self.assertEqual(second['spots']['pad'], first['spots']['pad'])
                self.assertEqual(second['image'].size, (cm.OUT_W, cm.OUT_H))
                with open(obj, 'w') as handle:
                    handle.write('o x\no y with more\n')                             # a different file: drawn again
                cm.load_or_render('left', folder, cache)
                self.assertEqual(calls, ['left', 'left'])
            finally:
                cm.render_side = real


class PanelTests(unittest.TestCase):
    def test_the_real_controllers_replace_the_drawn_ones_and_every_spot_still_works(self):
        tc = tap.PageDrawingTests()
        m = tc.model(wsel='x', slot='press')
        m['assign']['controllers'] = {side: fake_picture(side) for side in ('left', 'right')}
        image, hits = carbon_dashboard.render_panel(m)
        actions = {h[4] for h in hits}
        for side in ('left', 'right'):                                     # one controller at a time (the Hand switch)
            side_hits = carbon_dashboard.render_panel({**m, 'ui': {**m['ui'], 'hand': side}})[1]
            for group in ('a', 'b', 'trigger', 'stick', 'pad', 'slide', 'grip'):
                self.assertIn(f'asg:g:{side}_{group}', {h[4] for h in side_hits}, (side, group))
        plain = {h[4] for h in carbon_dashboard.render_panel(tc.model(wsel='x', slot='press'))[1]}
        self.assertEqual({a for a in actions if a.startswith('asg:g:')}, {a for a in plain if a.startswith('asg:g:')})

    def test_the_spots_sit_on_the_pictures_and_do_not_leave_them(self):
        layout = carbon_dashboard._real_layout(fake_picture('left'), (934, 262))
        for part, (x, y, rx, ry) in layout.items():
            self.assertTrue(934 <= x - rx and x + rx <= 934 + cm.OUT_W, part)
            self.assertTrue(262 <= y - ry and y + ry <= 262 + cm.OUT_H, part)
        self.assertLess(layout['stick'][2], 30)                                    # sized to the real part, not blown up


class DrawingTests(unittest.TestCase):
    def test_the_real_models_draw_when_steam_has_them(self):
        folders = {side: cm.model_folder(side) for side in cm.SIDES}
        if not all(folders.values()):
            self.skipTest('SteamVR controller models not installed')
        try:
            import moderngl
            moderngl.create_standalone_context().release()
        except Exception:
            self.skipTest('no GL context')
        for side, folder in folders.items():
            result = cm.render_side(side, folder, render=900)
            self.assertEqual(result['image'].size, (cm.OUT_W, cm.OUT_H))
            self.assertGreater(result['image'].getchannel('A').getbbox()[2], 100)       # something was drawn
            spots = result['spots']
            if side == 'left':
                self.assertLess(spots['stick'][0], spots['pad'][0])
            else:
                self.assertGreater(spots['stick'][0], spots['pad'][0])                   # the right hand is the mirror
            self.assertLess(spots['b'][1], spots['a'][1])                                # B above A on both


if __name__ == '__main__':
    unittest.main()
