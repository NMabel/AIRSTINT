import unittest
from PIL import Image, ImageChops
import carbon_dashboard as cd
import page_drive as wl
import window_layout


def compose_live_on_cpu(static, spec):
    """Reference for what the GPU renderer must produce: the static layer with the live parts on top."""
    image = static.copy()
    dy, dim = spec['dy'], spec['dim']
    for pedal in spec['pedals']:
        top, bottom = wl.pedal_caps()[pedal['color']]
        for piece in wl.fill_pieces(pedal['color'], pedal['fill']):
            if piece[0] == 'body':
                image.paste(pedal['color'], (pedal['x'], piece[1] + dy, pedal['x'] + wl.PEDAL_W, piece[1] + dy + piece[2]))
            else:
                image.alpha_composite(top if piece[0] == 'top' else bottom, (pedal['x'], piece[1] + dy))
        sprite, offset = wl.number_sprite('pedal', pedal['percent'], dim)
        image.alpha_composite(sprite, (pedal['x'] + wl.PEDAL_W // 2 + offset[0], wl.PEDAL_NUMBER_Y + dy + offset[1]))
    for dash in spec['dashes']:
        sprite, at = wl.gauge_dash(*dash)
        image.alpha_composite(sprite, (at[0], at[1] + dy))
    wheel = wl.wheel_sprite(dim).rotate(-spec['wheel'], resample=Image.Resampling.BICUBIC, expand=False)
    image.alpha_composite(wheel, (wl.WHEEL_CENTRE[0] - wl.WHEEL_SIZE // 2, wl.WHEEL_CENTRE[1] - wl.WHEEL_SIZE // 2 + dy))
    sprite, offset = wl.number_sprite('angle', spec['angle_text'], dim)
    image.alpha_composite(sprite, (wl.ANGLE_AT[0] + offset[0], wl.ANGLE_AT[1] + dy + offset[1]))
    return image


def model(**live):
    m = cd.default_model(run=True, tracking=(True, True))
    m['s'].update(live.pop('settings', {}))
    m.update(live)
    return m


CASES = (
    dict(angle=0., throttle=0., brake=0.),
    dict(angle=37.4, throttle=.5, brake=.12),
    dict(angle=-88.6, throttle=1., brake=1.),
    dict(angle=-.4, throttle=.03, brake=.97),
    dict(angle=140., throttle=.77, brake=0., settings={'swap_pedals': True}),
    dict(angle=-200., throttle=.2, brake=.6, settings={'steering_range': 120.}),
    dict(angle=50., throttle=.5, brake=.5, tracking=(False, True)),                  # output neutral: the banner, the page moved down, everything dimmed
    dict(angle=-30., throttle=.3, brake=0., paused=True),
)


class LiveLayerTests(unittest.TestCase):
    def test_static_plus_live_parts_equals_the_full_draw(self):
        for case in CASES:
            m = model(**case)
            full, _ = cd.render_panel(m)
            static, _ = cd.render_panel(m, layer='static')
            spec = cd.live_spec(m)
            rebuilt = compose_live_on_cpu(static, spec)
            diff = ImageChops.difference(full.convert('RGB'), rebuilt.convert('RGB'))
            extrema = diff.getextrema()
            worst = max(high for _, high in extrema)
            changed = sum(1 for p in diff.getdata() if max(p) > 3)
            self.assertLessEqual(changed, 400, (case, worst, changed))   # only anti-aliasing rounding at text/ring edges

    def test_static_layer_does_not_depend_on_live_values(self):
        a, _ = cd.render_panel(model(angle=0., throttle=0., brake=0.), layer='static')
        b, _ = cd.render_panel(model(angle=120., throttle=1., brake=.5), layer='static')
        self.assertIsNone(ImageChops.difference(a, b).getbbox())

    def test_neutral_output_shows_zero_everywhere_and_moves_the_page_down(self):
        live = cd.live_spec(model(angle=80., throttle=.9, brake=.4))
        self.assertEqual((live['dy'], live['dim']), (0, False))
        neutral = cd.live_spec(model(angle=80., throttle=.9, brake=.4, tracking=(True, False)))
        self.assertEqual((neutral['dy'], neutral['dim']), (wl.NEUTRAL_DY, True))
        self.assertEqual([p['fill'] for p in neutral['pedals']], [0, 0])
        self.assertEqual((neutral['dashes'], neutral['angle_text']), ([], '0'))
        for changes in (dict(paused=True), dict(tracking=(False, False)), dict(dashboard_open=True, ctx='desk')):
            self.assertEqual(cd.live_spec(model(**changes))['dy'], wl.NEUTRAL_DY, changes)
        self.assertEqual(cd.live_spec(model(dashboard_open=True, ctx='vr'))['dy'], wl.NEUTRAL_DY)
        self.assertEqual(cd.live_spec(cd.default_model(run=False))['dy'], 0)                  # stopped controls are not "neutral"

    def test_only_the_drive_page_has_live_parts(self):
        m = model(angle=5.)
        m['ui']['page'] = 'setup'
        self.assertIsNone(cd.live_spec(m))
        full, _ = cd.render_panel(m)
        static, _ = cd.render_panel(m, layer='static')
        self.assertIsNone(ImageChops.difference(full, static).getbbox())

    def test_spec_matches_what_the_panel_shows(self):
        spec = cd.live_spec(model(angle=-88.6, throttle=.5, brake=.12))
        self.assertEqual(spec['angle_text'], '+89')          # the control sign is mirrored for display
        self.assertEqual([p['percent'] for p in spec['pedals']], ['12', '50'])
        self.assertEqual([p['fill'] for p in spec['pedals']], [wl.pedal_fill_px(.12), wl.pedal_fill_px(.5)])       # the bars follow the pedals exactly
        self.assertTrue(spec['dashes'] and all(side == 1 for side, _, _ in spec['dashes']))      # turned right: the right half of the ring lights
        self.assertEqual(len(spec['dashes']), 15)
        left = cd.live_spec(model(angle=88.6))
        self.assertEqual(left['angle_text'], '-89')
        self.assertTrue(all(side == -1 for side, _, _ in left['dashes']))
        self.assertEqual(left['wheel'], -88.5)
        self.assertEqual(cd.live_spec(model(angle=0.))['dashes'], [])
        self.assertEqual(cd.live_spec(model(angle=0.))['angle_text'], '0')


if __name__ == '__main__': unittest.main()
