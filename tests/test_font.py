"""Inspect the output binaries and shape standard Unicode with HarfBuzz."""

from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from itertools import combinations, product
from pathlib import Path
import tempfile
import unittest
import unicodedata

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen, replayRecording
from fontTools.ttLib import TTFont
import uharfbuzz as hb

from build_font import build

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "fonts"
STEM = "Al-Khatt-Al-Munfasil-Regular"
ALPHABET = "ابتثجحخدذرزسشصضطظعغفقكلمنهوي"
LETTERS = ALPHABET + "ءآأؤإئةىٱ"
UPPER = "\u064b\u064c\u064e\u064f\u0651\u0652\u0653\u0654\u0670"
LOWER = "\u064d\u0650\u0655"
DIGITS = "٠١٢٣٤٥٦٧٨٩0123456789"
PUNCTUATION = "،؛؟٪؉٫٬۔.,;:!?…-–—()[]{}«»‹›'\"‘’“”%‰/\\−+="
BASMALA = "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ"
READING = ("أ ب ت ث ج ح خ د ذ ر ز س ش ص ض ط ظ ع غ ف ق ك ل م ن ه و ي",
           "الخط المنفصل", "اللغة العربية لغة جميلة", "الجمهورية التونسية",
           "العلم نور والجهل ظلام", BASMALA, "ببب تتت ثثث ننن ييي",
           "سسس ششش ججج ححح خخخ", "ا ل ى", "ب ت ث ن ي ى", "ه ة", "ف ق")


@dataclass(frozen=True)
class ShapedGlyph:
    name: str
    cluster: int
    advance: int
    box: tuple[float, float, float, float] | None


class Font:
    def __init__(self, extension, path=None):
        path = path or FONTS / f"{STEM}.{extension}"
        self.sfnt = TTFont(path)
        self.cmap = self.sfnt.getBestCmap()
        self.glyphs = self.sfnt.getGlyphSet()
        if extension == "woff2":
            # HarfBuzz expects the SFNT that a browser decompresses first.
            with BytesIO() as decoded:
                self.sfnt.recalcTimestamp = False
                self.sfnt.flavor = None
                self.sfnt.save(decoded)
                self.sfnt.flavor = "woff2"
                data = decoded.getvalue()
        else:
            data = path.read_bytes()
        self.hbfont = hb.Font(hb.Face(data))

    def glyph(self, char):
        return self.cmap[ord(char)]

    def width(self, char):
        return self.sfnt["hmtx"].metrics[self.glyph(char)][0]

    @lru_cache(maxsize=None)
    def ink_bounds(self, glyph):
        pen = BoundsPen(self.glyphs)
        self.glyphs[glyph].draw(pen)
        return pen.bounds

    def shape(self, value, features=None, direction="rtl"):
        buffer = hb.Buffer()
        buffer.add_str(value)
        buffer.direction = direction
        buffer.script = "Arab"
        buffer.language = "ar"
        hb.shape(self.hbfont, buffer, features)
        cursor = 0
        result = []
        for info, pos in zip(buffer.glyph_infos, buffer.glyph_positions):
            glyph = self.sfnt.getGlyphName(info.codepoint)
            extent = self.ink_bounds(glyph)
            box = None
            if extent:
                left, bottom, right, top = extent
                x, y = cursor + pos.x_offset, pos.y_offset
                box = x + left, y + bottom, x + right, y + top
            result.append(ShapedGlyph(glyph, info.cluster, pos.x_advance, box))
            cursor += pos.x_advance
        return result

    def contours(self, char):
        pen = RecordingPen()
        self.glyphs[self.glyph(char)].draw(pen)
        boxes = []
        commands = []
        for command in pen.value:
            commands.append(command)
            if command[0] == "closePath":
                contour = BoundsPen(self.glyphs)
                replayRecording(commands, contour)
                boxes.append(contour.bounds)
                commands = []
        return boxes


class FontTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = {ext: Font(ext) for ext in ("ttf", "otf", "woff2")}

    def test_unicode_coverage_and_tables(self):
        for ext, font in self.fonts.items():
            with self.subTest(format=ext):
                required = LETTERS + UPPER + LOWER + DIGITS + PUNCTUATION + " ◌"
                self.assertTrue(all(ord(char) in font.cmap for char in required))
                self.assertEqual(len({font.glyph(char) for char in LETTERS}), 37)
                self.assertFalse(any(0xFB50 <= value <= 0xFDFF or 0xFE70 <= value <= 0xFEFF
                                     for value in font.cmap))
                tables = font.sfnt
                self.assertIn("CFF " if ext == "otf" else "glyf", tables)
                self.assertEqual(tables["head"].unitsPerEm, 1000)
                self.assertEqual(tables["OS/2"].usWeightClass, 400)
                self.assertEqual(tables["name"].getDebugName(1), "Al-Khatt Al-Munfasil")
                self.assertTrue(any(entry.nameID == 1 and entry.toUnicode() == "الخط المنفصل"
                                    for entry in tables["name"].names))
                gsub = tables["GSUB"].table
                self.assertEqual({record.FeatureTag for record in gsub.FeatureList.FeatureRecord}, {"ccmp"})
                compositions = set()
                for lookup in gsub.LookupList.Lookup:
                    self.assertEqual(lookup.LookupType, 4)
                    for subtable in lookup.SubTable:
                        for base, ligatures in subtable.ligatures.items():
                            compositions.update((base, *glyph.Component, glyph.LigGlyph) for glyph in ligatures)
                expected = {tuple(map(font.glyph, unicodedata.normalize("NFD", char) + char))
                            for char in "آأؤإئ"}
                self.assertEqual(compositions, expected)
                gpos = tables["GPOS"].table
                self.assertEqual({record.FeatureTag for record in gpos.FeatureList.FeatureRecord}, {"mark", "mkmk"})
                self.assertEqual({lookup.LookupType for lookup in gpos.LookupList.Lookup}, {4, 6})
                self.assertTrue(all(font.width(mark) == 0 for mark in UPPER + LOWER))

    def test_invariant_rtl_shapes_and_lam_alif(self):
        for ext, font in self.fonts.items():
            for char in LETTERS:
                with self.subTest(format=ext, letter=char):
                    for value in (char, char + "ب", "ب" + char + "ب", "ب" + char):
                        shaped = font.shape(value)
                        self.assertEqual([glyph.name for glyph in shaped],
                                         [font.glyph(letter) for letter in reversed(value)])
                        self.assertEqual([glyph.cluster for glyph in shaped], list(reversed(range(len(value)))))
            for alif in "اآأإٱ":
                self.assertEqual([glyph.name for glyph in font.shape("ل" + alif)],
                                 [font.glyph(alif), font.glyph("ل")])
            for join_control in "\u200c\u200d":
                visible = [glyph.name for glyph in font.shape("ب" + join_control + "ب") if glyph.box]
                self.assertEqual(visible, [font.glyph("ب")] * 2)

    def test_detached_body_geometry_and_dots(self):
        for ext, font in self.fonts.items():
            with self.subTest(format=ext):
                for char, dot_count in zip("بتثنيى", (1, 2, 3, 1, 2, 0)):
                    contours = font.contours(char)
                    stem = next(box for box in contours if box[3] - box[1] == 260)
                    self.assertEqual((stem[2] - stem[0], stem[1], stem[3]), (80, 0, 260))
                    dots = sorted((box for box in contours if box != stem), key=lambda box: (box[1], box[0]))
                    self.assertEqual(len(dots), dot_count)
                    for left, bottom, right, top in dots:
                        self.assertAlmostEqual(right - left, 80, delta=1)
                        self.assertAlmostEqual(top - bottom, 80, delta=1)
                        self.assertTrue(top < 0 if char in "بي" else bottom > 260)
                    if dot_count == 3:
                        self.assertEqual(dots[0][1], dots[1][1])
                        self.assertGreater(dots[2][1], dots[0][3])
                alif, lam, maqsura = [font.shape(char)[0].box for char in "الى"]
                self.assertEqual(alif[3], lam[3])
                self.assertEqual(alif[3], 2 * maqsura[3])
                self.assertGreater(lam[2] - lam[0], alif[2] - alif[0])
                self.assertEqual(font.width(" "), 240)
                self.assertGreater(len({font.width(letter) for letter in ALPHABET}), 10)
                for char in "جحخم":
                    body_boxes = [box for box in font.contours(char) if box[3] > 0]
                    self.assertTrue(all(box[1] >= -1 for box in body_boxes))
                for char in "رزو":
                    self.assertLess(font.shape(char)[0].box[1], -100)

    def test_canonical_equivalence_with_vowels(self):
        for ext, font in self.fonts.items():
            for char, vowel in product("آأؤإئ", ("", "َ", "ِ", "َّ", "ْ")):
                with self.subTest(format=ext, letter=char, vowel=vowel):
                    value = char + vowel
                    self.assertEqual(font.shape(value), font.shape(unicodedata.normalize("NFD", value)))

    def assert_clearance(self, glyphs, minimum):
        boxes = [glyph.box for glyph in glyphs if glyph.box]
        for a, b in combinations(boxes, 2):
            gap = max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3])
            self.assertGreaterEqual(gap, minimum, (a, b))

    def test_spacing_for_all_letter_pairs(self):
        for ext, font in self.fonts.items():
            for a, b in product(LETTERS, repeat=2):
                with self.subTest(format=ext, pair=a+b):
                    self.assert_clearance(font.shape(a + b), 40)
                    self.assert_clearance(font.shape(a + "ٌ" + b + "ّ"), 29)

    def test_mark_clearance_metrics_and_width(self):
        for ext, font in self.fonts.items():
            metrics = font.sfnt["OS/2"]
            for base in LETTERS + "◌":
                for marks in (*UPPER, *LOWER, "َّٰ", "ٌّ", "ِّ", "ٍِْٰ", "ّٰٓ"):
                    with self.subTest(format=ext, example=base + marks):
                        value = unicodedata.normalize("NFC", base + marks)
                        glyphs = font.shape(value)
                        self.assertEqual(sum(glyph.advance for glyph in glyphs), font.width(value[0]))
                        self.assert_clearance(glyphs, 28)
                        for glyph in glyphs:
                            self.assertNotEqual(glyph.name, ".notdef")
                            self.assertGreaterEqual(glyph.box[1], -metrics.usWinDescent)
                            self.assertLessEqual(glyph.box[3], metrics.usWinAscent)
            self.assertNotEqual(font.shape("ثَّٰ"), font.shape("ثَّٰ", {"mkmk": False}))
            self.assertNotEqual(font.shape("ثَ"), font.shape("ثَ", {"mark": False}))

    def test_specimen_and_number_order(self):
        for ext, font in self.fonts.items():
            with self.subTest(format=ext):
                for value in READING:
                    glyphs = font.shape(value)
                    self.assertNotIn(".notdef", [glyph.name for glyph in glyphs])
                    self.assert_clearance(glyphs, 28)
                self.assertEqual([glyph.name for glyph in font.shape(DIGITS, direction="ltr")],
                                 [font.glyph(char) for char in DIGITS])

    def test_reproducible_build(self):
        with tempfile.TemporaryDirectory() as destination:
            build(Path(destination))
            for extension in self.fonts:
                filename = f"{STEM}.{extension}"
                self.assertEqual((Path(destination) / filename).read_bytes(), (FONTS / filename).read_bytes())


if __name__ == "__main__":
    unittest.main()
