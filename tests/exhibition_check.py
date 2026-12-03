"""Exercise the Arabic exhibition in a browser against an HTTP preview."""

import argparse
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright

from tests.test_font import ROOT


def load(page, url):
    response = page.goto(url)
    assert response.ok, (url, response.status)
    assert page.locator('html').get_attribute('lang') == 'ar'
    assert page.locator('html').get_attribute('dir') == 'rtl'
    assert page.evaluate("""document.fonts.ready.then(() =>
        [...document.fonts].every(face => face.status === 'loaded'))""")


def position_images(stage):
    return stage.evaluate("""stage => {
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = 170;
      const context = canvas.getContext('2d');
      context.direction = 'rtl';
      context.textAlign = 'right';
      return Array.from(stage.querySelectorAll('dd'), glyph => {
        context.clearRect(0, 0, 170, 170);
        context.font = `110px ${getComputedStyle(glyph).fontFamily}`;
        context.fillText(glyph.textContent, 140, 110);
        return canvas.toDataURL();
      });
    }""")


def check(browser, url):
    page = browser.new_page(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    load(page, url)
    opening = page.get_by_role('heading', level=1)
    assert opening.text_content() == 'هل استطعت قراءة هذه الجملة؟'
    assert opening.evaluate("element => getComputedStyle(element).fontFamily.startsWith('Munfasil')")
    assert page.locator('.revelation').bounding_box()['y'] >= 900

    study = page.locator('.position-study')
    examples = study.locator('.position-stage')
    joined = position_images(examples)
    assert len(set(joined)) == 4, 'Expected four forms of ع in the connected font'
    study.get_by_text('الخطّ المنفصل', exact=True).click()
    separate = position_images(examples)
    assert len(set(separate)) == 1 and separate != joined, 'Expected a single shape of ع in Munfasil'
    assert study.get_by_text('العين بالشكل نفسه في المواضع الأربعة.').is_visible()

    stems = page.locator('.stem-study')
    assert stems.locator('.unified-letters span').all_text_contents() == list('بتثنيى')
    stems.get_by_text('الساق وحدها', exact=True).click()
    assert stems.locator('.shared-stems').is_visible()
    assert stems.locator('.shared-stems span').all_text_contents() == ['ى'] * 6
    assert not stems.locator('.unified-letters').is_visible()

    reading = page.locator('.reading-study')
    passage = reading.locator('.passage')
    original = passage.text_content()
    assert passage.evaluate("element => getComputedStyle(element).fontFamily.startsWith('Munfasil')")
    reading.get_by_text('الكتابة المتصلة', exact=True).click()
    assert passage.evaluate("element => getComputedStyle(element).fontFamily.startsWith('Naskh')")
    assert passage.text_content() == original

    editor = page.get_by_role('textbox')
    editor.click()
    page.keyboard.insert_text('مدينةٌ تتطلّع إلى البحر.')
    assert editor.text_content() == 'مدينةٌ تتطلّع إلى البحر.'
    assert page.evaluate('document.getAnimations().length') == 0

    for width in (320, 390, 768, 1024, 1440):
        page.set_viewport_size({'width': width, 'height': 800})
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth'), width

    resources = page.get_by_role('navigation', name='روابط المشروع')
    resources.get_by_text('تحميل الخط', exact=True).click()
    downloads = resources.locator('a[download]').all()
    assert len(downloads) == 3
    for link in downloads:
        path = link.get_attribute('href')
        with page.expect_download() as pending:
            link.click()
        assert pending.value.path().read_bytes() == (ROOT / path).read_bytes()

    resources.get_by_role('link', name='المواصفات').click()
    assert page.url == urljoin(url, 'specimen.html#specification')
    assert page.get_by_role('heading', name='مواصفات الخطّ الهندسي').is_visible()
    assert page.locator('#alphabet ol li').count() == 28
    assert page.locator('#comparison .revised .face').count() == 11
    assert not errors, errors
    page.close()

    without_script = browser.new_page(java_script_enabled=False)
    without_script.goto(url)
    assert without_script.get_by_role('heading', level=1).is_visible()
    reading = without_script.locator('.reading-study')
    reading.get_by_text('الكتابة المتصلة', exact=True).click()
    assert reading.locator('input[value=joined]').is_checked()
    assert reading.locator('.passage').evaluate("element => getComputedStyle(element).fontFamily.startsWith('Naskh')")
    without_script.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url', help='Exhibition base URL, with a trailing slash')
    parser.add_argument('engines', nargs='*', default=['chromium', 'firefox'])
    args = parser.parse_args()
    with sync_playwright() as playwright:
        for engine in args.engines:
            with getattr(playwright, engine).launch() as browser:
                check(browser, args.url)
                print(f'{engine} {browser.version}: exhibition passed', flush=True)


if __name__ == '__main__':
    main()
