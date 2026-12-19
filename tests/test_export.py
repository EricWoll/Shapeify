"""PNG export tests (need Pillow, no display)."""
import os
import tempfile
import unittest

try:
    from PIL import Image
    from shapeify.export import export_png, render
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

from shapeify.core import Shape


@unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
class ExportTests(unittest.TestCase):
    def shapes(self):
        return [Shape(1, "rectangle", [10, 10, 60, 60], "#ff0000"),
                Shape(2, "oval", [40, 40, 90, 90], "#0000ff", "#00ff00", 4.0),
                Shape(3, "triangle", [0, 0, 100, 0, 50, 8], "#00ff00", visible=False)]

    def test_size_scale_and_background(self):
        img = render(self.shapes(), (100, 80))
        self.assertEqual((img.size, img.mode), ((100, 80), "RGBA"))
        self.assertEqual(render(self.shapes(), (100, 80), 2).size, (200, 160))
        self.assertEqual(img.getpixel((95, 75)), (255, 255, 255, 255))      # white background
        self.assertEqual(render([], (10, 10), background=None).getpixel((5, 5))[3], 0)

    def test_colors_stacking_and_hidden_layers(self):
        img = render(self.shapes(), (100, 100))
        self.assertEqual(img.getpixel((20, 20))[:3], (255, 0, 0))           # rectangle
        self.assertEqual(img.getpixel((75, 75))[:3], (0, 0, 255))           # oval on top
        self.assertEqual(img.getpixel((50, 2))[:3], (255, 255, 255))        # hidden triangle not drawn

    def test_stroke_is_drawn_only_when_set(self):
        stroked = render([Shape(1, "rectangle", [10, 10, 60, 60], "#ff0000", "#0000ff", 6.0)], (80, 80))
        plain = render([Shape(1, "rectangle", [10, 10, 60, 60], "#ff0000")], (80, 80))
        self.assertEqual(stroked.getpixel((11, 30))[:3], (0, 0, 255))
        self.assertEqual(plain.getpixel((11, 30))[:3], (255, 0, 0))

    def test_edges_are_antialiased(self):
        img = render([Shape(1, "triangle", [0, 0, 100, 0, 50, 100], "#000000")], (100, 100))
        edge = {img.getpixel((x, 50))[0] for x in range(20, 30)}
        self.assertTrue(any(0 < v < 255 for v in edge))

    def test_export_png_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "out.png")
            export_png(path, self.shapes(), (100, 80), scale=2)
            with Image.open(path) as img:
                self.assertEqual(img.size, (200, 160))
            export_png(path, self.shapes(), (100, 80), transparent=True)
            with Image.open(path) as img:
                self.assertEqual(img.convert("RGBA").getpixel((95, 75))[3], 0)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
class BandedRenderTests(unittest.TestCase):
    def test_banded_render_matches_single_pass_render(self):
        import random
        from PIL import ImageChops, ImageStat
        from shapeify import export
        from shapeify.core import Shape, shape_in_box
        rng = random.Random(3)
        shapes = []
        for i in range(120):
            x, y = rng.random() * 500, rng.random() * 400
            kind = rng.choice(["rectangle", "oval", "triangle", "polygon"])
            shapes.append(Shape(i, kind, shape_in_box(kind, x, y, x + rng.random() * 90, y + rng.random() * 90),
                                fill="#%06x" % rng.randrange(1 << 24),
                                outline="#000000" if i % 2 else "", stroke_width=rng.choice([1, 3, 9])))
        banded = export.render(shapes, (600, 500))
        old_band, export.BAND = export.BAND, 10 ** 9
        try:
            single = export.render(shapes, (600, 500))
        finally:
            export.BAND = old_band
        self.assertEqual(banded.size, single.size)
        diff = ImageChops.difference(banded.convert("RGB"), single.convert("RGB"))
        # identical except for sub-pixel rounding of wide round joins at band edges
        self.assertLess(max(ImageStat.Stat(diff).mean), 0.05)
