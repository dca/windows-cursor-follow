import unittest

from PIL import Image, ImageChops, ImageOps

import cat_logic as L
from cat_sprites import Sprites


class SpritesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Sprites(160)

    def every(self, sizes=(160, 96), facings=(1, -1)):
        for name, act in self.s.actions.items():
            for i in range(len(act.images)):
                for px in sizes:
                    for f in facings:
                        yield self.s.render(name, i, px, f)

    def test_every_state_has_frames(self):
        self.assertLessEqual(set(L.ACTIONS.values()), set(self.s.actions))
        for act in self.s.actions.values():
            self.assertTrue(all(im.size == (512, 512) for im in act.images))

    def test_timing(self):
        sit, run, paw = (self.s.actions[k] for k in ("sit", "run", "paw"))
        self.assertEqual([sit.index_at(t) for t in (0, 1.79, 1.85, 1.95, 2.1, 2.13)],
                         [0, 0, 1, 2, 3, 0])
        self.assertEqual([run.index_at(t) for t in (0, 0.15, 0.75, 0.85)], [0, 1, 7, 0])
        self.assertEqual([paw.index_at(t) for t in (0, paw.start_of(2), 0.7, 99)], [0, 2, 4, 4])

    def test_feet_on_same_row_for_every_action_and_size(self):
        for im in self.every():
            solid = im.getchannel("a").point(lambda v: 255 * (v > 127))
            self.assertAlmostEqual(solid.getbbox()[3], self.s.anchor[1], delta=1)

    def test_not_clipped(self):
        for im in self.every():
            edge = ImageChops.subtract(im.getchannel("a"),
                                       Image.new("L", im.size, 8))  # 忽略看不見的殘點
            left, top, right, bottom = edge.getbbox()
            self.assertTrue(left > 0 and top > 0 and right < 160 and bottom < 160)

    def test_mirror_is_exact(self):
        for right, left in zip(self.every(facings=(1,)), self.every(facings=(-1,))):
            self.assertEqual(ImageOps.mirror(right).tobytes(), left.tobytes())

    def test_premultiplied_and_smooth_edges(self):
        for im in self.every():
            *rgb, a = im.split()
            for c in rgb:  # 顏色超過 alpha 會在 Windows 上變成亮點
                self.assertIsNone(ImageChops.subtract(c, a).getbbox())
            self.assertGreater(sum(a.histogram()[16:240]), 100)

    def test_bgra_byte_order(self):
        im = Image.new("RGBa", (1, 1), (10, 20, 30, 40))
        self.assertEqual(im.tobytes("raw", "BGRa"), bytes((30, 20, 10, 40)))


if __name__ == "__main__":
    unittest.main()
