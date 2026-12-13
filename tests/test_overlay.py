import os
import unittest

os.environ.setdefault('AIRSTINT_NO_PICTURES', '1')

from overlay import wheel_image
from wheel_mesh import MESH


class OverlayTests(unittest.TestCase):
    def test_wheel_transparency_and_rotation(self):
        image = wheel_image(35)
        self.assertEqual(image.size, (512, 512))
        self.assertEqual(image.getpixel((0, 0))[3], 0)
        self.assertGreater(image.getpixel((256, 256))[3], 0)
        self.assertNotEqual(wheel_image(0).tobytes(), wheel_image(30).tobytes())

    def test_mesh_has_depth_and_rotates(self):
        depths = [point[2] for face, _ in MESH for point in face]
        self.assertGreater(max(depths), 0)
        self.assertLess(min(depths), 0)
