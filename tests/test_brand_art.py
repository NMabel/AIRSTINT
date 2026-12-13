import unittest

import brand_art


class BrandArtTests(unittest.TestCase):
    def test_badge_and_wordmark_load(self):
        found = brand_art.assets()
        self.assertIsNotNone(found['badge'])
        self.assertIsNotNone(found['wordmark'])
        self.assertEqual(found['badge'].mode, 'RGBA')

    def test_dashboard_icon_is_512_square_rgba(self):
        icon = brand_art.dashboard_icon()
        self.assertEqual(icon.size, (512, 512))
        self.assertEqual(icon.mode, 'RGBA')

    def test_barlow_fonts_load_from_the_package(self):
        self.assertEqual(brand_art.font(28, 'body').getname()[0], 'Barlow')
        self.assertTrue(brand_art.font(28, 'display').getname()[0].startswith('Barlow Condensed'))

    def test_recenter_card_is_840_by_420_for_every_lamp_count(self):
        for lamps in range(6):
            self.assertEqual(brand_art.recenter_image(lamps).size, (840, 420), lamps)

    def test_a_lit_lamp_changes_its_pixel(self):
        # the first lamp sits at x 48..180, y 192..264
        off = brand_art.recenter_image(0).getpixel((114, 228))
        on = brand_art.recenter_image(1).getpixel((114, 228))
        self.assertNotEqual(off, on)
        self.assertEqual(on[:3], (255, 82, 71))


if __name__ == '__main__':
    unittest.main()
