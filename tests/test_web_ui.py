import http.client
import json
import time
import unittest
from pathlib import Path

import panel_ui
import web_ui
from model_helper import model


def assigned(m):
    """The Controls page past its first-visit Essentials choice, on the Assign page."""
    m['ui']['ess'] = 'off'
    return m


class SnapshotTests(unittest.TestCase):
    def test_the_drive_page_state_comes_from_the_panel_model(self):
        s = web_ui.snapshot(model('drive', run=True, tracking=(True, True), angle=30., throttle=.5, brake=.2, game_buttons=[1, 5]))
        self.assertEqual((s['run'], s['hero']['title']), (True, 'Controls live'))
        self.assertEqual((s['throttle'], s['brake']), (.5, .2))
        self.assertEqual(s['buttons']['pressed'], [1, 5])
        self.assertTrue(s['buttons']['used'])
        self.assertEqual(s['quick']['vib']['count'], 20)
        self.assertEqual(s['tele']['l'], 'go')
        json.dumps(s)                                             # it must be plain JSON

    def test_the_game_sees_nothing_while_output_is_held(self):
        s = web_ui.snapshot(model('drive', run=True, tracking=(True, True), paused=True, angle=30., throttle=.5))
        self.assertTrue(s['game']['held'])
        self.assertEqual((s['game']['steer'], s['game']['throttle'], s['game']['brake']), (0., 0., 0.))
        self.assertEqual(s['throttle'], .5)                      # the pedals card still shows your hands

    def test_stopped_controls_are_held_and_the_hero_says_so(self):
        s = web_ui.snapshot(model('drive', run=False))
        self.assertTrue(s['game']['held'])
        self.assertEqual(s['hero']['title'], 'Controls are stopped')


    def test_every_page_gets_its_data_as_plain_json(self):
        wanted = {'drive': None, 'wheel': 'wheel', 'feel': 'feel', 'buttons': 'ctl', 'setup': 'set'}
        for page, key in wanted.items():
            assets = {}
            s = web_ui.snapshot(model(page, run=True, tracking=(True, True)), assets)
            self.assertEqual(s['ui']['page'], page)
            self.assertIn('meters', s['s'])
            if key:
                self.assertIn(key, s, page)
            json.dumps(s)

    def test_the_wheel_picker_shows_the_whole_picture_with_each_badge_where_its_control_is(self):
        from PIL import Image
        import assign_page
        m = assigned(model('buttons', run=True, tracking=(True, True)))
        controls = assign_page.controls_for(None)[:3]
        m['assign'] = {'controls': controls, 'functions': [], 'spots': {c['id']: (.3 + .1 * i, .4) for i, c in enumerate(controls)},
                       'picture': Image.new('RGBA', (400, 300), (20, 20, 20, 255)), 'rig': None}
        assets = {}
        wheel = web_ui.snapshot(m, assets)['ctl']['wheel']
        self.assertEqual(wheel['aspect'], round(400 / 300, 4))
        key, data = assets['assign-wheel.png']
        self.assertEqual(Image.open(__import__('io').BytesIO(data)).size, (400, 300))       # the picture is not cropped
        self.assertEqual([round(p['x'], 2) for p in wheel['spots']], [.3, .4, .5])           # each badge sits at its control's own place in it
        self.assertTrue(all(p['w'] > 0 and p['h'] > 0 and p['kind'] for p in wheel['spots']))
        # the 3D view gets every control with its state and action, and what it needs to load the model
        self.assertEqual([i['id'] for i in wheel['items']], [c['id'] for c in controls])
        self.assertTrue(all(i['action'].startswith('asg:w:') and i['state'] in ('sel', 'link', 'set', 'empty') and i['short'] and i['kind'] for i in wheel['items']))
        self.assertEqual(set(wheel['model']), {'custom', 'glb', 'rev', 'rigkey'})

    def test_both_controllers_are_drawn_at_once_each_with_its_own_actions(self):
        s = web_ui.snapshot(assigned(model('buttons', run=True, tracking=(True, True))), {})['ctl']
        self.assertEqual(set(s['ctls']), {'left', 'right'})
        for hand, c in s['ctls'].items():
            self.assertEqual(c['hand'], hand)
            self.assertTrue(c['parts'])
            self.assertTrue(all(p['action'].startswith(('asg:g:' + hand, 'asg:i:' + hand)) or hand in p['action'] for p in c['parts'] + c['pills'] if p['action']), hand)
        self.assertEqual(s['ctls'][s['ctl']['hand']], s['ctl'])                 # the single controller view is still the picked hand

    def test_the_assign_view_describes_each_key_with_its_action(self):
        s = web_ui.snapshot(assigned(model('buttons', run=True, tracking=(True, True))), {})['ctl']
        self.assertEqual(s['drawer']['kind'], 'profile')
        self.assertTrue(all(k['action'] for k in s['drawer']['keys'] if not k['disabled']))
        self.assertTrue(all(f['action'].startswith('asg:w:') for f in s['wheel']['functions']))
        self.assertEqual(len(s['levels']), 28)

    def test_feel_sends_the_curve_the_bridge_uses(self):
        f = web_ui.snapshot(model('feel'), {})['feel']
        self.assertEqual(len(f['now']), 121)
        self.assertEqual((f['now'][0], f['now'][-1]), (-1.0, 1.0))


class SupportLinkTests(unittest.TestCase):
    def test_the_page_may_ask_for_ko_fi_and_only_the_fixed_page_opens(self):
        from unittest import mock
        import launcher
        self.assertTrue(web_ui.valid_action('open_kofi'))
        self.assertFalse(web_ui.valid_action('open_kofi:https://example.com'))      # the page cannot choose the address
        self.assertEqual(launcher.SUPPORT_URL, 'https://ko-fi.com/nmabel')
        with mock.patch.object(launcher.webbrowser, 'open') as opened:
            launcher.App.open_kofi(mock.Mock())
        opened.assert_called_once_with('https://ko-fi.com/nmabel')

    def test_both_support_buttons_are_on_the_page_and_ask_first(self):
        page = (Path(web_ui.__file__).resolve().parent.parent / 'web' / 'index.html').read_text(encoding='utf-8')
        self.assertEqual(page.count('kofi-link'), 2)                              # the nav footer and Settings > About
        script = (Path(web_ui.__file__).resolve().parent.parent / 'web' / 'settings.js').read_text(encoding='utf-8')
        self.assertIn("send('open_kofi')", script)

    def test_the_startup_animation_overlay_switch_and_script_are_on_the_page(self):
        web = Path(web_ui.__file__).resolve().parent.parent / 'web'
        page = (web / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="splash"', page)
        self.assertIn('data-tog="intro"', page)
        self.assertIn('src="splash.js"', page)
        self.assertIn("airstint.intro", page)                                      # the early-paint mirror, so "off" never flashes
        self.assertTrue((web / 'splash.js').is_file() and (web / 'splash.css').is_file())
        self.assertIn('Splash.start()', (web / 'boot.js').read_text(encoding='utf-8'))


class NoControllersLineTests(unittest.TestCase):
    def test_the_drive_page_says_no_controllers_when_both_hands_are_missing(self):
        root = Path(web_ui.__file__).resolve().parent.parent / 'web'
        page = (root / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="noCtl" hidden>No controllers found. Turn them on and check SteamVR is running.</p>', page)
        script = (root / 'drive.js').read_text(encoding='utf-8')
        self.assertIn("$('#noCtl').hidden = !(s.run && s.tele.l !== 'go' && s.tele.r !== 'go');", script)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.ui = web_ui.WebUi()
        self.ui.start()
        self.addCleanup(self.ui.stop)

    def get(self, path, host=None, method='GET', body=None):
        c = http.client.HTTPConnection('127.0.0.1', self.ui.port, timeout=5)
        c.putrequest(method, path, skip_host=True)
        c.putheader('Host', host or f'127.0.0.1:{self.ui.port}')
        if body is not None:
            c.putheader('Content-Length', str(len(body)))
        c.endheaders(body)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data

    def test_the_page_its_script_fonts_and_brand_are_served_under_the_token(self):
        base = f'/t/{self.ui.token}/'
        status, html = self.get(base)
        self.assertEqual(status, 200)
        self.assertIn(b'AIRSTINT', html)
        self.assertEqual(self.get(base + 'core.js')[0], 200)
        self.assertEqual(self.get(base + 'app.css')[0], 200)
        self.assertEqual(self.get(base + 'fonts/Barlow-Regular.woff2')[0], 200)
        self.assertEqual(self.get(base + 'brand/app-icon.png')[0], 200)

    def test_anything_without_the_token_or_with_a_foreign_host_is_refused(self):
        base = f'/t/{self.ui.token}/'
        self.assertEqual(self.get('/')[0], 404)
        self.assertEqual(self.get('/t/wrong/')[0], 404)
        self.assertEqual(self.get(base, host='evil.example')[0], 404)              # a page in another tab cannot reach it
        self.assertEqual(self.get(base, host=f'127.0.0.1.evil.example:{self.ui.port}')[0], 404)

    def test_no_path_escapes_the_page_folders(self):
        base = f'/t/{self.ui.token}/'
        for path in ('../launcher.py', '..%2flauncher.py', 'fonts/../../launcher.py', 'launcher.py', 'web_ui.py', 'fonts/OFL.txt', 'nothing/app.js'):
            self.assertEqual(self.get(base + path)[0], 404, path)

    def test_only_real_panel_actions_get_through_and_in_order(self):
        url = f'/t/{self.ui.token}/api/action'
        post = lambda action: self.get(url, method='POST', body=json.dumps({'action': action}).encode())[0]
        self.assertEqual(post('recenter'), 204)
        self.assertEqual(post('set:wheel_visible:0'), 204)
        self.assertEqual(post('start'), 204)
        self.assertEqual(post('model'), 204)                                        # opens the app's own file picker; the page never sends a path
        self.assertEqual(post('palette:go:3'), 204)
        for bad in ('rm -rf', 'set:wheel_model:C:/evil.glb', 'modelfile:C:/evil.glb', 'inspect', '', 'x' * 500):
            self.assertEqual(post(bad), 400, bad)                                   # no file paths and no unknown commands from the page
        self.assertEqual(self.get(url, method='POST', body=b'not json')[0], 400)
        self.assertEqual(self.get(url, method='POST', body=json.dumps({'nope': 1}).encode())[0], 400)
        self.assertEqual(self.ui.drain_actions(), ['recenter', 'set:wheel_visible:0', 'start', 'model', 'palette:go:3'])
        self.assertEqual(self.get(f'/t/wrong/api/action', method='POST', body=b'{}')[0], 404)

    def test_pictures_the_pages_ask_for_and_the_model_file_are_served_safely(self):
        base = f'/t/{self.ui.token}/'
        self.ui.assets['x.png'] = ('k', b'PNGDATA')
        self.assertEqual(self.get(base + 'img/x.png')[0], 200)
        self.assertEqual(self.get(base + 'img/missing.png')[0], 404)
        self.assertEqual(self.get(base + 'img/../web_ui.py')[0], 404)
        self.assertEqual(self.get(base + 'model.glb')[0], 404)                       # no model chosen
        self.ui.model_path = lambda: str(Path(__file__).resolve())                  # not a .glb: refused
        self.assertEqual(self.get(base + 'model.glb')[0], 404)
        self.assertEqual(self.get(base + 'vendor/three.min.js')[0], 200)
        entries = json.loads(self.get(base + 'api/palette')[1])
        self.assertTrue(any(label == 'Drive' for _, label, _ in entries))

    def test_state_is_pushed_live_over_server_sent_events(self):
        self.ui.push({'n': 1})
        c = http.client.HTTPConnection('127.0.0.1', self.ui.port, timeout=5)
        c.putrequest('GET', f'/t/{self.ui.token}/api/events', skip_host=True)
        c.putheader('Host', f'127.0.0.1:{self.ui.port}')
        c.endheaders()
        r = c.getresponse()
        self.assertEqual(r.getheader('Content-Type'), 'text/event-stream')
        self.assertEqual(r.fp.readline(), b'data: {"n":1}\n')
        r.fp.readline()
        self.ui.push({'n': 2})
        self.assertEqual(r.fp.readline(), b'data: {"n":2}\n')
        c.close()

    def test_an_unchanged_state_does_not_wake_the_page(self):
        self.ui.push({'a': 1})
        version = self.ui.version
        self.ui.push({'a': 1})
        self.assertEqual(self.ui.version, version)


if __name__ == '__main__':
    unittest.main()


class IntroSwitchTests(unittest.TestCase):
    def test_the_page_is_told_before_it_draws_when_the_intro_is_off(self):
        import urllib.request
        for on, expected in ((True, False), (False, True)):
            ui = web_ui.WebUi()
            ui.intro_on = lambda on=on: on
            url = ui.start()
            try:
                html = urllib.request.urlopen(url + 'index.html', timeout=5).read().decode('utf-8')
            finally:
                ui.stop()
            self.assertEqual('window.__introOff = true' in html, expected)
            self.assertIn('!window.__introOff', html)
