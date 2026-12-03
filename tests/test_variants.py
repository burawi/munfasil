"""Verify the alternate typefaces against the Munfasil construction rules."""

from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory
import unicodedata
import unittest

from fontTools.pens.recordingPen import RecordingPen
import pathops

from tests.test_font import ALPHABET, DIGITS, LETTERS, LOWER, PUNCTUATION, READING, UPPER, Font
from variants.build import ROOT, build_variants, designs, font_design


class VariantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = {
            (design.filename, extension): (design, Font(extension, ROOT / "fonts" / f"{design.filename}.{extension}"))
            for design, extension in product(map(font_design, designs()), ("ttf", "otf", "woff2"))
        }

    def test_coverage_and_names(self):
        self.assertEqual(len(self.fonts), 24)
        base = Font("ttf")
        for (filename, ext), (design, font) in self.fonts.items():
            with self.subTest(font=filename, format=ext):
                self.assertEqual(font.cmap, base.cmap)
                self.assertTrue(all(ord(char) in font.cmap for char in LETTERS + UPPER + LOWER + DIGITS + PUNCTUATION))
                self.assertEqual(font.sfnt["name"].getDebugName(1), design.family)
                self.assertEqual(font.sfnt["name"].getDebugName(6), design.postscript)
                self.assertEqual(font.sfnt["OS/2"].usWeightClass, 400)
                self.assertIn("CFF " if ext == "otf" else "glyf", font.sfnt)
                self.assertEqual({feature.FeatureTag for feature in font.sfnt["GSUB"].table.FeatureList.FeatureRecord}, {"ccmp"})
                self.assertEqual({feature.FeatureTag for feature in font.sfnt["GPOS"].table.FeatureList.FeatureRecord}, {"mark", "mkmk"})

    def test_shapes_and_unicode_equivalence(self):
        for (filename, ext), (_, font) in self.fonts.items():
            with self.subTest(font=filename, format=ext):
                for char in LETTERS:
                    for value in (char, char + "ب", "ب" + char + "ب", "ب" + char):
                        shaped = font.shape(value)
                        self.assertEqual([glyph.name for glyph in shaped], list(map(font.glyph, reversed(value))))
                        self.assertEqual([glyph.cluster for glyph in shaped], list(reversed(range(len(value)))))
                self.assertEqual([glyph.name for glyph in font.shape("لا")], list(map(font.glyph, "ال")))
                for char, vowel in product("آأؤإئ", ("", "ِ", "َّ")):
                    value = char + vowel
                    self.assertEqual(font.shape(value), font.shape(unicodedata.normalize("NFD", value)))
                self.assertEqual([glyph.name for glyph in font.shape(DIGITS, direction="ltr")], list(map(font.glyph, DIGITS)))

    def test_shared_letter_bodies_dots_and_monospace(self):
        for (filename, ext), (design, font) in self.fonts.items():
            with self.subTest(font=filename, format=ext):
                base = font.shape("ى")[0].box
                normalize = lambda box: tuple(round(value, 4) for value in (box[2] - box[0], box[1], box[3]))
                for char, count in zip("بتثنيى", (1, 2, 3, 1, 2, 0)):
                    contours = font.contours(char)
                    body, = [box for box in contours if normalize(box) == normalize(base)]
                    dots = [box for box in contours if box != body]
                    self.assertEqual(len(dots), count)
                    self.assertTrue(all(box[3] < base[1] if char in "بي" else box[1] > base[3] for box in dots))
                alif, lam = (font.shape(char)[0].box for char in "ال")
                self.assertGreater(alif[3], base[3])
                self.assertAlmostEqual(alif[3], lam[3], delta=8)
                self.assertGreater(lam[2] - lam[0], alif[2] - alif[0])
                for char in "رزو":
                    self.assertLess(font.shape(char)[0].box[1], -100)
                if design.cell:
                    advances = {advance for advance, _ in font.sfnt["hmtx"].metrics.values()}
                    self.assertEqual(advances, {0, design.cell})
                    self.assertEqual(font.sfnt["post"].isFixedPitch, 1)
                else:
                    self.assertGreater(len({font.width(char) for char in ALPHABET}), 10)

    def assert_clear(self, shaped, minimum):
        boxes = [glyph.box for glyph in shaped if glyph.box]
        for a, b in combinations(boxes, 2):
            gap = max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3])
            self.assertGreaterEqual(gap, minimum, (a, b))

    def test_clearance_and_marks(self):
        for (filename, ext), (_, font) in self.fonts.items():
            with self.subTest(font=filename, format=ext):
                self.assertTrue(all(font.width(mark) == 0 for mark in UPPER + LOWER))
                for a, b in product(LETTERS, repeat=2):
                    self.assert_clear(font.shape(a + b), 30)
                    self.assert_clear(font.shape(a + "ٌ" + b + "ّ"), 26)
                for base, marks in product(LETTERS + "◌", (*UPPER, *LOWER, "َّٰ", "ٌّ", "ِّ", "ٍِْٰ", "ّٰٓ")):
                    value = unicodedata.normalize("NFC", base + marks)
                    shaped = font.shape(value)
                    self.assertEqual(sum(glyph.advance for glyph in shaped), font.width(value[0]))
                    self.assert_clear(shaped, 27)
                    for glyph in shaped:
                        self.assertNotEqual(glyph.name, ".notdef")
                        self.assertGreaterEqual(glyph.box[1], -font.sfnt["OS/2"].usWinDescent)
                        self.assertLessEqual(glyph.box[3], font.sfnt["OS/2"].usWinAscent)
                for value in READING:
                    self.assert_clear(font.shape(value), 26)

    def test_distinct_designs(self):
        def outlines(font):
            result = []
            for letter in "جسصعفم":
                pen = RecordingPen()
                font.glyphs[font.glyph(letter)].draw(pen)
                result.append(repr(pen.value))
            return result

        variants = [outlines(font) for (_, extension), (_, font) in self.fonts.items() if extension == "ttf"]
        for a, b in combinations([outlines(Font("ttf")), *variants], 2):
            self.assertEqual(sum(x != y for x, y in zip(a, b)), 6)

    def test_closed_letter_counters(self):
        for (filename, ext), (_, font) in self.fonts.items():
            for char, count in zip("هةطظوصضفقم", (2, 4, 2, 3, 2, 2, 3, 3, 4, 2)):
                with self.subTest(font=filename, format=ext, letter=char):
                    self.assertEqual(len(font.contours(char)), count)

    def test_reproducible_build(self):
        with TemporaryDirectory() as destination:
            build_variants(Path(destination))
            for filename, extension in self.fonts:
                name = f"{filename}.{extension}"
                self.assertEqual((Path(destination) / name).read_bytes(), (ROOT / "fonts" / name).read_bytes())

    def test_encoded_contours_are_clean(self):
        all_fonts = list(self.fonts.values()) + [(None, Font(ext)) for ext in ("ttf", "otf", "woff2")]
        for design, font in all_fonts:
            for name in font.glyphs.keys():
                path = pathops.Path()
                font.glyphs[name].draw(path.getPen())
                if not len(path):
                    continue
                cleaned = pathops.simplify(path)
                with self.subTest(font=design.filename if design else "Original", glyph=name):
                    self.assertEqual(len(list(path.contours)), len(list(cleaned.contours)))
                    self.assertAlmostEqual(path.area, cleaned.area, delta=1)


if __name__ == "__main__":
    unittest.main()
