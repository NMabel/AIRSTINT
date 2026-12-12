from pathlib import Path
import hashlib,json,sys,unittest,zipfile
from unittest.mock import patch
from PIL import Image,ImageChops,ImageStat
import brand_motion as motion

class DriverMotionTests(unittest.TestCase):
    def test_accepted_choreography_and_full_fade(self):
        self.assertEqual(motion.FRAME_RATE,120)
        self.assertEqual(motion.DURATION,3)
        self.assertEqual(motion.state_at(1.7)['opacity'],1)
        self.assertEqual(motion.state_at(1.7)['word_reveal'],1)
        self.assertAlmostEqual(motion.state_at(2.55)['opacity'],.5)
        for t in (0,3,4):
            im=motion.render_frame(t)
            self.assertEqual(im.getcolors(im.width*im.height),[(im.width*im.height,(8,10,14,255))])

    def test_hold_frame_uses_approved_driver_badge(self):
        frame=motion.render_frame(1.7,size=(1280,720))
        with Image.open(motion.resource_directory()/'obsidian-icon-1024.png') as source:
            badge=source.convert('RGBA').resize((224,224),Image.Resampling.LANCZOS)
        expected=Image.new('RGBA',(224,224),motion.BACKGROUND);expected.alpha_composite(badge)
        self.assertIsNone(ImageChops.difference(frame.crop((240,248,464,472)),expected).getbbox())

    def test_sequence_frames_rate_artwork_and_ending(self):
        player=motion.prepare_playback();self.addCleanup(player.close)
        m=player.manifest
        approved=(motion.resource_directory()/'obsidian-icon-1024.png').read_bytes()
        self.assertEqual(m['icon_sha256'],hashlib.sha256(approved).hexdigest())
        self.assertEqual((m['frame_count'],m['fps'],m['size']),(360,120,[640,360]))
        for i in range(360):
            im=player(i/120)
            self.assertEqual((im.size,im.mode),((640,360),'RGB'))
        energies=[sum(ImageStat.Stat(player(t)).mean) for t in (2.1,2.3,2.5,2.7,2.9,3)]
        self.assertTrue(all(a>=b for a,b in zip(energies,energies[1:])))
        self.assertEqual(player(3).getcolors(640*360),[(640*360,(8,10,14))])

    def test_bundle_resource_path(self):
        with patch.object(sys,'_MEIPASS','bundle-root',create=True):
            self.assertEqual(motion.resource_directory(),Path('bundle-root/assets/branding/airstint'))

    def test_invalid_palette_and_dimensions(self):
        with self.assertRaises(ValueError):motion.render_frame(1,palette='green')
        with self.assertRaises(ValueError):motion.render_frame(1,size=(0,360))

if __name__=='__main__':unittest.main()
