# Al-Khatt Al-Munfasil · الخط المنفصل

Al-Khatt Al-Munfasil Regular is a geometric, non-cursive Arabic font. Each letter has one outline in every word position. Type and copy standard Arabic Unicode in the usual right-to-left order.

[Try the font and download it on GitHub Pages.](https://burawi.github.io/munfasil/)

## Files

| File | Use |
| --- | --- |
| [Exhibition](index.html) | Arabic introduction with interactive comparison, reading and writing |
| [Regular TTF](fonts/Al-Khatt-Al-Munfasil-Regular.ttf) | TrueType font for applications that accept custom fonts |
| [Regular OTF](fonts/Al-Khatt-Al-Munfasil-Regular.otf) | OpenType font with CFF outlines |
| [Regular WOFF2](fonts/Al-Khatt-Al-Munfasil-Regular.woff2) | Compressed web font with TrueType outlines |
| [Interactive specimen](specimen.html) | Standalone HTML with embedded fonts, the glyph comparison, all charter specimens, and an editable size-controlled sample |
| [Alphabet preview](alphabet-preview.png) | Rendered chart of all 28 letters and nine additional forms |
| [Glyph comparison](glyph-comparison.png) | Previous and revised outlines for س ش ص ض ف ق ء أ إ ؤ ئ |
| [Paragraph sample](paragraph-sample.png) | An Arabic paragraph rendered in Regular |
| [Arabic glyphs](src/arabic.json) · [Numerals and punctuation](src/symbols.json) | Editable geometry and glyph recipes |
| [Builder](build_font.py) · [Font tests](tests/test_font.py) · [Browser tests](tests/browser_check.py) | Reproducible builds and validation |

## Use the font

Open `specimen.html` in a browser. Enter Arabic in the sample field and use the size slider to compare reading sizes. The embedded font works offline.

The Arabic interface uses a subset of [Noto Sans Arabic](https://github.com/notofonts/arabic), distributed under the [SIL Open Font License](NotoSansArabic-OFL.txt).

The exhibition is a static site. Run `python -m http.server 8000 --bind 127.0.0.1` from the project root and open `http://127.0.0.1:8000/`. The separate specimen holds the technical notes, Unicode chart, and previous glyph comparisons. The exhibition uses [Noto Naskh Arabic](https://github.com/notofonts/arabic) for its connected Arabic examples and editorial text. [Font license](assets/NotoNaskhArabic-OFL.txt)

The exhibition uses the nine existing Munfasil builds directly. Edit [the exhibition’s typeface catalogue](typefaces/catalog.json) to update descriptions or specimens, then run `python -m typefaces.build` to regenerate the specimen pages, font CSS, catalogue markup, and font-only download bundle. This command reads the fonts without rebuilding them. The GitHub Pages workflow stages the individual files and collection ZIP alongside the exhibition.

In an application that supports custom fonts, import the TTF or OTF through the application's font picker and select **Al-Khatt Al-Munfasil Regular**. The Arabic family name is **الخط المنفصل**.

For a website, place the WOFF2 next to the stylesheet or adjust the source path to match your assets. Use `lang="ar"` and `dir="rtl"` on Arabic passages. HTML direction sets layout and keeps numbers and mixed-script text in their usual bidirectional order.

```css
@font-face {
  font-family: "Al-Khatt Al-Munfasil";
  src: url("Al-Khatt-Al-Munfasil-Regular.woff2") format("woff2");
  font-weight: 400;
  font-style: normal;
  font-display: swap;
}

.munfasil {
  font-family: "Al-Khatt Al-Munfasil", sans-serif;
  line-height: 1.9;
}
```

```html
<p class="munfasil" lang="ar" dir="rtl">اللغة العربية لغة جميلة</p>
```

## Glyph design and shaping

- **Short stems.** ب ت ث ن ي ى share one 80 × 260 unit rectangle. Alif and lam are 520 units tall. Lam has a short left foot.
- **Isolated forms.** د ذ ر ز ه ة ا ط ظ و retain their isolated structure. ه and ة share a circular ring, with two dots above ة. ر ز و extend below the baseline.
- **Detached forms.** ج ح خ ع غ ك ل م draw on their initial silhouettes. ج ح خ م keep the initial body above the baseline. س and ش share a wide V with an upright center stem that reaches the height of the diagonal tips. ص and ض use a closed, asymmetric bowl. ف and ق share a q-shaped counter and right-hand stem that ends at the baseline. GNU FreeSerif served as a visual reference for traditional silhouettes and numerals.
- **Hamza.** The standalone ء and the hamza in أ إ ؤ ئ are horizontally mirrored to distinguish them from ع. Combining hamza above and below use the same orientation.
- **Spacing.** The nominal stroke and dot diameter are 80 units. Two 30-unit sidebearings give a typical 60-unit gap, and a word space advances 240 units. Narrow letters leave clearance around the widest marks. Double dots sit side by side and triple dots form an upright triangle.
- **Unicode.** The font covers 28 basic letters, ء آ أ ؤ إ ئ ة ى ٱ, common Arabic vowel and combining marks, both numeral sets, and common Arabic and international punctuation. Arabic letters map directly to standard Unicode. The only GSUB feature is `ccmp`, which composes the five canonically equivalent base-plus-mark sequences into آ أ ؤ إ ئ. This keeps decomposed ئ dotless and leaves lam and alif as two separate glyphs.
- **Diacritics.** GPOS `mark` uses base-specific top and bottom anchors. GPOS `mkmk` stacks marks on each side independently. Marks have zero advance. The vertical metrics span 1,360 units above the baseline and 540 below to accommodate tested combinations. [OpenType GPOS specification](https://learn.microsoft.com/en-us/typography/opentype/spec/gpos)

## Rebuild and validate

Build from the project root with Python 3.11 or newer. The checked-in outputs were built with Python 3.14 and the pinned dependencies in `requirements.txt`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python build_font.py
python -m unittest discover -s tests -p 'test_font.py' -v
```

The JSON paths use SVG path commands in font units with the baseline at `y=0` and positive `y` upward. `fill` is an outline, `stroke` is a centerline expanded with flat terminals, and `width` overrides the default stroke. Related letter recipes refer to shared bodies and add dots or marks. The build writes TTF, OTF and WOFF2 into `fonts/` and refreshes the current font embedded in `specimen.html`. The comparison's “Before” rows use an embedded subset of the previous build. Use `--output <directory>` to generate only the font binaries in another directory.

Install the Playwright browsers for the engines available on your host and run the browser checks. The optional preview flags regenerate the PNGs from Chromium.

```sh
python -m playwright install chromium firefox --only-shell
python -m tests.browser_check chromium firefox --preview alphabet-preview.png --comparison-preview glyph-comparison.png
```

With the local HTTP preview running, verify the exhibition, all nine specimens, and their download files in both browsers.

```sh
python -m tests.exhibition_check http://127.0.0.1:8000/
```

On a host with Playwright WebKit's native libraries, run `python -m playwright install webkit` and `python -m tests.browser_check webkit` for additional engine coverage.

## Verified platforms

| Target | Result |
| --- | --- |
| Linux | Fontconfig recognized the TTF and OTF with both localized family names. HarfBuzz 15.0.0 passed on all three formats, with WOFF2 decompressed to its SFNT first. |
| Chromium 159.0.8154.6 on Linux | Passed actual font loading/rendering for TTF, OTF and WOFF2, canonical raster equivalence, sample width checks, Unicode clipboard round-trip, text sizing from 14 to 96 px, and layout checks from 320 to 1,240 px. |
| Firefox 159.0 on Linux | Passed the same browser checks. |
| Safari and WebKit | Unverified. Playwright WebKit was downloaded but could not launch because the Linux host is missing required native libraries. |
| Windows, macOS, Android and iOS | Unverified in native applications or platform browsers. Narrow-viewport browser checks ran on Linux. |

The font tests check Unicode coverage, proportional geometry, shaping in all four positions, lam–alif separation, the spacing of every ordered letter pair, mark attachment and stacking, and byte-for-byte build reproducibility. The revised outlines were visually reviewed in the alphabet chart, in words, and in the before-and-after comparison in Chromium. A comparison against the previous build confirmed that changes to outlines and advance widths are limited to the eleven revised letters and the two combining hamza marks in all three formats.
