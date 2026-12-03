"""Load and render the specimen and each font format in a real browser."""

import argparse
from base64 import b64encode
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from tests.test_font import ALPHABET, BASMALA, DIGITS, Font, FONTS, ROOT, STEM

MEASURE = """async ({fonts, values}) => {
  const canvas = document.createElement('canvas');
  canvas.width = 1000;
  canvas.height = 300;
  const context = canvas.getContext('2d', {willReadFrequently: true});
  context.direction = 'rtl';
  context.textAlign = 'left';

  function render(value) {
    context.clearRect(0, 0, 1000, 300);
    context.fillText(value, 10, 150);
    return context.getImageData(0, 0, 1000, 300).data;
  }

  const results = {};
  for (const {family, url} of fonts) {
    const face = await new FontFace(family, `url(${url})`).load();
    document.fonts.add(face);
    context.font = `100px ${family}`;
    const normal = render(values.canonical);
    const decomposed = render(values.canonical.normalize('NFD'));
    const metrics = context.measureText(values.basmala);
    context.font = `1000px ${family}`;
    results[family] = {
      status: face.status,
      equal: normal.every((byte, i) => byte === decomposed[i]),
      hasInk: normal.some(byte => byte > 0),
      advances: values.widths.map(value => context.measureText(value).width / 10),
      ascent: metrics.actualBoundingBoxAscent,
      descent: metrics.actualBoundingBoxDescent,
    };
  }
  return results;
}"""


def check(browser, preview, comparison_preview):
    page = browser.new_page(viewport={"width": 1240, "height": 960}, device_scale_factor=1)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto((ROOT / "specimen.html").as_uri())
    assert page.locator("html").get_attribute("lang") == "ar"
    assert page.locator("html").get_attribute("dir") == "rtl"
    assert page.locator("h1").text_content() == "الخط المنفصل"
    assert page.evaluate("document.fonts.ready.then(() => [...document.fonts].map(face => face.status))") == [
        "loaded", "loaded", "loaded"
    ]
    chart = page.locator("#alphabet .glyphs").first
    alphabet = "".join(chart.locator(".face").all_text_contents())
    assert alphabet == ALPHABET, alphabet
    first, second = (chart.locator("li").nth(i).bounding_box() for i in range(2))
    assert first["x"] > second["x"], "The alphabet chart must start from the right."
    comparison = page.locator("#comparison")
    revised_letters = "سشصضفقءأإؤئ"
    for row, family in (("before", "MunfasilBefore"), ("revised", "Munfasil")):
        cells = comparison.locator(f".{row} .face")
        assert "".join(cells.all_text_contents()) == revised_letters
        assert cells.first.evaluate("el => getComputedStyle(el).fontFamily").startswith(family + ",")
    basmala = page.locator("#diacritics")
    assert basmala.text_content() == BASMALA
    assert basmala.evaluate("el => getComputedStyle(el).direction") == "rtl"

    values = {"canonical": "آ أ ؤ إ ئِ", "basmala": BASMALA,
              "widths": ["لا", "الى", "ببب", "ثَّٰ", BASMALA, revised_letters, DIGITS]}
    mime_types = {"ttf": "font/ttf", "otf": "font/otf", "woff2": "font/woff2"}
    fonts = []
    for ext, mime_type in mime_types.items():
        content = b64encode((FONTS / f"{STEM}.{ext}").read_bytes()).decode("ascii")
        fonts.append({"family": ext, "url": f"data:{mime_type};base64,{content}"})
    results = page.evaluate(MEASURE, {"fonts": fonts, "values": values})
    for ext, actual in results.items():
        font = Font(ext)
        expected = [sum(glyph.advance for glyph in font.shape(value)) / 10 for value in values["widths"]]
        assert actual["status"] == "loaded" and actual["equal"] and actual["hasInk"], (ext, actual)
        assert all(abs(a - b) < 1 for a, b in zip(actual["advances"], expected)), (ext, actual, expected)
        assert actual["ascent"] >= 70 and actual["descent"] >= 15, (ext, actual)

    # Copy rendered text with the browser's own selection and clipboard path.
    basmala.evaluate("el => getSelection().selectAllChildren(el)")
    assert page.evaluate("getSelection().toString()") == BASMALA
    page.keyboard.press("ControlOrMeta+c")
    field = page.locator("#sample")
    field.fill("")
    field.press("ControlOrMeta+v")
    assert field.input_value() == BASMALA, "Copying text must preserve the original Unicode sequence."
    assert field.evaluate("el => getComputedStyle(el).direction") == "rtl"
    slider = page.locator("#size")
    slider.focus()
    slider.press("Home")
    assert field.evaluate("el => getComputedStyle(el).fontSize") == "14px"
    assert page.locator("#size-label").text_content() == "١٤ بكسل"
    slider.press("End")
    assert field.evaluate("el => getComputedStyle(el).fontSize") == "96px"

    if preview or comparison_preview:
        page.add_style_tag(content="body { margin: 22px 0; } #alphabet, #comparison { padding: 26px; }")
    if preview:
        page.locator("#alphabet").screenshot(path=preview)
    if comparison_preview:
        comparison.screenshot(path=comparison_preview)

    for width in (320, 390, 768, 1240):
        page.set_viewport_size({"width": width, "height": 800})
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth"), width
    assert not errors, errors
    page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engines", nargs="*", default=["chromium", "firefox", "webkit"])
    parser.add_argument("--preview", type=Path, help="Save the Chromium alphabet chart as a PNG.")
    parser.add_argument("--comparison-preview", type=Path, help="Save the Chromium comparison as a PNG.")
    args = parser.parse_args()
    unknown = set(args.engines) - {"chromium", "firefox", "webkit"}
    if unknown:
        parser.error(f"Unknown browser engines: {', '.join(sorted(unknown))}")
    results = {}
    with sync_playwright() as playwright:
        for engine in args.engines:
            with getattr(playwright, engine).launch() as browser:
                previews = (args.preview, args.comparison_preview) if engine == "chromium" else (None, None)
                check(browser, *previews)
                results[engine] = browser.version
                print(f"{engine} {browser.version}: passed", flush=True)
    print(json.dumps(results))


if __name__ == "__main__":
    main()
