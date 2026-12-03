"""Verify the Arabic exhibition and its shipped fonts against an HTTP preview."""

import argparse
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

from typefaces.build import ALPHABET, COMPARE, FORMATS, MARKS, SITE, catalog, family


def load(page, url):
    response = page.goto(url)
    assert response.ok, (url, response.status)
    assert page.locator('html').get_attribute('lang') == 'ar'
    assert page.locator('html').get_attribute('dir') == 'rtl'
    page.evaluate('document.fonts.ready')


def check_face(locator, expected):
    loaded = locator.evaluate("""async (element, expected) => {
        const style = getComputedStyle(element);
        const font = style.fontFamily.split(',')[0].trim();
        if (font !== expected) return font;
        const faces = await document.fonts.load(`${style.fontSize} ${font}`, 'العربية');
        return faces.length > 0 && faces.every(face => face.status === 'loaded');
    }""", expected)
    assert loaded is True, (expected, loaded)


def rasters(stage, selector, specimen=None):
    return stage.evaluate("""(stage, {selector, specimen}) => {
        const canvas = document.createElement('canvas');
        canvas.width = specimen ? 1400 : 170;
        canvas.height = 170;
        const context = canvas.getContext('2d');
        context.direction = 'rtl';
        context.textAlign = 'right';
        return Array.from(stage.querySelectorAll(selector), element => {
            context.clearRect(0, 0, canvas.width, canvas.height);
            context.font = `92px ${getComputedStyle(element).fontFamily}`;
            context.fillText(specimen ?? element.textContent, canvas.width - 20, 108);
            return canvas.toDataURL();
        });
    }""", {'selector': selector, 'specimen': specimen})


def check_widths(page, widths):
    for width in widths:
        page.set_viewport_size({'width': width, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth'), (page.url, width)


def check_links(page, selector, paths):
    links = page.locator(selector).all()
    assert len(links) == len(paths)
    for link, path in zip(links, paths):
        response = page.request.get(urljoin(page.url, link.get_attribute('href')))
        assert response.ok and response.body() == (SITE / path).read_bytes(), path
        assert link.get_attribute('download') == Path(path).name


def check_narrative(page, faces):
    opening = page.get_by_role('heading', level=1)
    assert opening.text_content() == 'هل استطعت قراءة هذه الجملة؟'
    check_face(opening, 'Munfasil')
    assert page.locator('.revelation').bounding_box()['y'] >= 900
    for selector, name in (
        ('.revelation [data-face=rounded]', 'MunfasilRounded'),
        ('.revelation [data-face=impact]', 'MunfasilImpact'),
        ('.archive-line .ink', 'MunfasilTypewriter'),
        ('.position-phrase', 'MunfasilFuture'),
    ):
        check_face(page.locator(selector).first, name)

    study = page.locator('.position-study')
    joined = rasters(study, 'dd')
    assert len(set(joined)) == 4, 'Expected four contextual shapes of ع'
    study.get_by_text('الخطّ المنفصل', exact=True).click()
    check_face(study.locator('dd').first, 'MunfasilSans')
    separate = rasters(study, 'dd')
    assert len(set(separate)) == 1 and separate != joined
    assert study.get_by_text('العين بالشكل نفسه في المواضع الأربعة.').is_visible()

    stems = page.locator('.stem-study')
    check_face(stems.locator('.unified-letters'), 'MunfasilPlay')
    assert stems.locator('.unified-letters span').all_text_contents() == list('بتثنيى')
    stems.get_by_text('الساق وحدها', exact=True).click()
    assert stems.locator('.shared-stems').is_visible()
    assert stems.locator('.shared-stems span').all_text_contents() == ['ى'] * 6
    assert not stems.locator('.unified-letters').is_visible()

    reading = page.locator('.reading-study')
    passage = reading.locator('.passage')
    original = passage.text_content()
    check_face(passage, 'MunfasilSerif')
    for face in faces:
        reading.locator('select').select_option(face['id'])
        check_face(passage, family(face))
    reading.locator('select').select_option('traditional')
    check_face(passage, 'Naskh')
    assert passage.text_content() == original

    writing = page.locator('.writing')
    editor = writing.get_by_role('textbox')
    check_face(editor, 'MunfasilHandwritten')
    sentence = 'مدينةٌ تتطلّع إلى البحر. ٢٧'
    editor.click()
    page.keyboard.insert_text(sentence)
    for face in faces:
        writing.locator('select').select_option(face['id'])
        check_face(editor, family(face))
        assert editor.text_content() == sentence


def check_collection(page, faces):
    page.locator('.opening-nav').get_by_role('link', name='الخطوط').click()
    collection = page.locator('.collection')
    assert collection.get_by_role('heading', name='الخطوط الطباعية').is_visible()
    entries = collection.locator('.typeface-entry').all()
    assert [entry.locator('h3').text_content() for entry in entries] == [face['name'] for face in faces]
    outputs = collection.locator('[data-comparison-output]')
    assert outputs.all_text_contents() == [COMPARE] * 9
    for face, entry, output in zip(faces, entries, outputs.all()):
        check_face(entry.locator('.typeface-line'), family(face))
        check_face(output, family(face))
        assert entry.get_by_role('link', name=f'استكشف {face["name"]}').get_attribute('href') == f'typefaces/{face["id"]}.html'
    assert len(set(rasters(collection, '[data-comparison-output]', 'الخط المنفصل بَ تَ ق م س ٢٧'))) == 9
    assert len(set(rasters(collection, '[data-comparison-output]', '٠١٢٣٤٥٦٧٨٩'))) == 9

    editor = collection.get_by_role('textbox')
    editor.click()
    text = 'اختلافٌ في الخطّ، واتّفاقٌ في الحروف.'
    page.keyboard.insert_text(text)
    assert outputs.all_text_contents() == [text] * 9
    page.keyboard.press('Enter')
    page.keyboard.insert_text('٢٧!')
    assert outputs.all_text_contents() == [text + '\n٢٧!'] * 9

    check_links(page, '.typeface-entry a[download]', [f'{face["path"]}.ttf' for face in faces])
    with page.expect_download() as pending:
        collection.get_by_role('link', name='تحميل مجموعة الخطوط التسعة').click()
    bundle = (SITE / 'typefaces/Munfasil-collection.zip').read_bytes()
    assert pending.value.path().read_bytes() == bundle
    with ZipFile(BytesIO(bundle)) as archive:
        expected = {f'{face["id"]}/{Path(face["path"]).name}.{ext}': f'{face["path"]}.{ext}'
                    for face in faces for ext in FORMATS}
        assert set(archive.namelist()) == set(expected)
        for entry, source in expected.items():
            assert archive.read(entry) == (SITE / source).read_bytes()


def check_detail(page, url, face):
    detail = urljoin(url, f'typefaces/{face["id"]}.html')
    loaded_fonts = []

    def record_font(request):
        if request.resource_type == 'font':
            loaded_fonts.append(request.url)

    page.on('request', record_font)
    load(page, detail)
    assert page.get_by_role('heading', level=1).text_content() == face['name']
    assert page.locator('.face-alphabet span').all_text_contents() == list(ALPHABET)
    assert page.locator('.face-paragraphs p').count() == 2
    assert page.locator('.face-diacritics').text_content() == MARKS
    assert [row.evaluate('element => getComputedStyle(element).fontSize') for row in
            page.locator('.face-sizes p').all()] == ['18px', '32px', '48px', '72px']
    for selector in ('.face-title-sample', '.face-alphabet', '.face-paragraphs', '.face-digits',
                     '.face-diacritics', '[data-editable]'):
        check_face(page.locator(selector), family(face))
    font_url = urljoin(url, f'{face["path"]}.woff2')
    downloaded = [path for path in loaded_fonts if path.split('?')[0] == font_url]
    assert len(downloaded) == 1, loaded_fonts
    response = page.request.get(downloaded[0])
    assert response.ok and response.body() == (SITE / f'{face["path"]}.woff2').read_bytes(), font_url
    assert len([path for path in loaded_fonts if 'Regular.woff2' in path]) == 1
    page.remove_listener('request', record_font)

    editor = page.get_by_role('textbox')
    editor.click()
    page.keyboard.insert_text('كلماتٌ على الورق، ١٢٣.')
    assert editor.text_content() == 'كلماتٌ على الورق، ١٢٣.'
    check_links(page, '.face-downloads a[download]', [f'{face["path"]}.{ext}' for ext in FORMATS])
    check_widths(page, (320, 390, 768, 1440))
    page.locator('.typeface-page-nav').get_by_role('link', name='الخطوط').click()
    assert page.locator('.collection').get_by_role('heading', name='الخطوط الطباعية').is_visible()


def check(browser, url):
    faces = catalog()
    page = browser.new_page(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    load(page, url)
    check_narrative(page, faces)
    check_collection(page, faces)
    assert page.evaluate('document.getAnimations().length') == 0
    check_widths(page, (320, 390, 768, 1024, 1440))

    resources = page.get_by_role('navigation', name='روابط المشروع')
    resources.get_by_role('link', name='المواصفات').click()
    assert page.url == urljoin(url, 'specimen.html#specification')
    assert page.get_by_role('heading', name='مواصفات الخطّ الهندسي').is_visible()
    assert page.locator('#alphabet ol li').count() == 28
    assert page.locator('#comparison .revised .face').count() == 11
    assert not errors, errors
    page.close()

    for face in faces:
        detail_page = browser.new_page(reduced_motion='reduce')
        detail_errors = []
        detail_page.on('pageerror', lambda error: detail_errors.append(str(error)))
        check_detail(detail_page, url, face)
        assert not detail_errors, detail_errors
        detail_page.close()

    without_script = browser.new_page(java_script_enabled=False)
    assert without_script.goto(url).ok
    assert without_script.get_by_role('heading', level=1).is_visible()
    reading = without_script.locator('.reading-study')
    reading.locator('select').select_option('traditional')
    assert reading.locator('.passage').evaluate("element => getComputedStyle(element).fontFamily.startsWith('Naskh')")
    assert without_script.locator('.typeface-entry').count() == 9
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
                print(f'{engine} {browser.version}: nine exhibition typefaces passed', flush=True)


if __name__ == '__main__':
    main()
