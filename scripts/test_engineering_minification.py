from base64 import b64decode
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from agent_catalog import Document
from critical_roboto import _subset_pair_positions
from engineering_minification import (DAY_FRAME_SELECTOR, EN_ROUTE, FILM_FIGURE_STYLE, HERO_SIZES, INITIAL_DAY_FRAME_SELECTOR,
                                      MOBILE_FRAME, MOBILE_STORY_STYLE, ROUTES,
                                      inline_engineering_mobile_frame, SMART_GUIDE_SCOPES,
                                      minify_engineering_pages, validate_engineering_consent, _uk_initial_characters,
                                      _uk_phone, _uk_kerning_text)


class EngineeringMinificationTest(unittest.TestCase):
    def test_uk_first_paint_includes_checked_controls_and_caption_but_not_later_text(self):
        controller = Path('concept/analytics-consent.js').read_text()
        html = ('<header><a class="header-call">+38</a></header><section class="engineering-hero">'
                '<p class="eyebrow">ґанок</p><h1>дім</h1>'
                '<input name="engineering-system" checked aria-controls="one">'
                '<fieldset class="engineering-mode-controls" id="one">%</fieldset>'
                '<fieldset class="engineering-mode-controls" id="two">°</fieldset></section>'
                '<section class="engineering-routines">'
                '<input name="engineering-scene" checked aria-controls="morning">'
                '<article class="engineering-scene-panel" id="morning"><figcaption>·</figcaption>'
                '<div class="engineering-scene-copy">Ω</div></article>'
                '<article class="engineering-scene-panel" id="other">β</article></section>'
                '<section class="engineering-proof">²</section>')
        light, regular = _uk_initial_characters(Document(html).root, controller)
        self.assertTrue(set(map(ord, 'дімUAEN10%·')) <= light)
        self.assertFalse(set(map(ord, '+23456789')) & light)
        self.assertTrue(set(map(ord, 'ҐАНОК0:Ваш вибір')) <= regular)
        self.assertFalse(set(map(ord, '°Ωβ²')) & light)
        with self.assertRaises(ValueError):
            _uk_initial_characters(Document(html.replace(' checked', '')).root, controller)

    def test_uk_phone_keeps_the_accessible_number_and_desktop_copy(self):
        html = ('<style>@media(max-width:1150px){header.header .header-call span{display:none}}</style>'
                '<a class="header-call" href="tel:+380123"><svg aria-hidden="true"></svg>'
                '+380 123 <span aria-hidden="true">↗</span></a>')
        result = _uk_phone(html)
        self.assertIn('href="tel:+380123" aria-label="+380 123"', result)
        self.assertIn('<bdi>+380 123</bdi>', result)
        self.assertIn('@media(max-width:1150px){header.header .header-call bdi,', result)
        with self.assertRaises(ValueError):
            _uk_phone(html.replace('display:none', 'display:block'))

    def test_uk_kerning_covers_hidden_content_uppercase_alt_and_consent(self):
        doc = Document('<p class="eyebrow">Ґанок</p><div hidden>Еко</div>'
                       '<figcaption><span>Для цього рішення</span>Кімната</figcaption>'
                       '<img alt="Фасад"><div data-error-label="Повторіть"></div>').root
        text = _uk_kerning_text(doc, Path('concept/analytics-consent.js').read_text())
        for value in ('ҐАНОК', 'Еко', 'ДЛЯ ЦЬОГО РІШЕННЯ', 'Фасад', 'Повторіть', 'Ваш вибір'):
            self.assertIn(value, text)

    def test_only_explicit_unused_pairs_are_removed(self):
        class Font(dict):
            def getBestCmap(self):
                return {ord(c): c for c in 'АУВ0'}

        pairs = [SimpleNamespace(SecondGlyph=g) for g in ('У', 'В', '0', 'alternate')]
        group = SimpleNamespace(PairValueRecord=pairs)
        sub = SimpleNamespace(Format=1, Coverage=SimpleNamespace(glyphs=['А']), PairSet=[group])
        lookup = SimpleNamespace(LookupType=2, SubTable=[sub, SimpleNamespace(Format=2)])
        font = Font(GPOS=SimpleNamespace(table=SimpleNamespace(LookupList=SimpleNamespace(Lookup=[lookup]))))
        _subset_pair_positions(font, 'АВ')
        self.assertEqual(group.PairValueRecord, pairs[1:])

    def test_inline_mobile_frame_reuses_bytes_and_disables_only_the_matching_preload(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / '.nojekyll').touch()
            candidate = root / MOBILE_FRAME
            candidate.parent.mkdir(parents=True)
            candidate.write_bytes(b'original 640w AVIF bytes')
            srcset = f'/{MOBILE_FRAME.as_posix()}?v=example 640w, /assets/living-day-960.avif?v=example 960w'
            html = (f'<style>{DAY_FRAME_SELECTOR}{{display:block}}</style>'
                    f'<link rel="preload" as="image" type="image/avif" imagesrcset="{srcset}" '
                    f'imagesizes="{HERO_SIZES}" fetchpriority="high" data-engineering-hero-preload>'
                    f'<picture><source type="image/avif" srcset="{srcset}" sizes="{HERO_SIZES}">'
                    '<img src="/assets/living-day.webp" alt="Вітальня" data-engineering-hero></picture>')
            uk, en = (root / route for route in ROUTES)
            for page in (uk, en):
                page.parent.mkdir(parents=True)
                page.write_text(html)

            self.assertEqual(inline_engineering_mobile_frame(root), len(candidate.read_bytes()))
            document = Document(uk.read_text()).root
            inline, native = (node.attrs for node in document.find(lambda n: n.tag == 'source'))
            preload, = document.find(lambda n: n.tag == 'link')
            uri, descriptor = inline['srcset'].split()
            self.assertEqual(inline['media'], '(width <= 413px) and (resolution <= 1.75dppx)')
            self.assertEqual(descriptor, '640w')
            self.assertEqual(b64decode(uri.removeprefix('data:image/avif;base64,')), candidate.read_bytes())
            self.assertEqual(preload.attrs['media'], '(width > 413px) or (resolution > 1.75dppx)')
            self.assertEqual(preload.attrs['imagesrcset'], native['srcset'])
            self.assertEqual(preload.attrs['imagesizes'], native['sizes'])
            self.assertEqual(document.find(lambda n: n.tag == 'img')[0].attrs['alt'], 'Вітальня')
            self.assertIn(INITIAL_DAY_FRAME_SELECTOR, uk.read_text())
            self.assertNotIn(DAY_FRAME_SELECTOR, uk.read_text())
            self.assertIn(FILM_FIGURE_STYLE, uk.read_text())
            self.assertIn(MOBILE_STORY_STYLE, uk.read_text())
            self.assertEqual(en.read_text(), html)
            self.assertEqual(inline_engineering_mobile_frame(root, route=EN_ROUTE), len(candidate.read_bytes()))
            self.assertEqual(en.read_text(), uk.read_text())

    def test_guide_consent_language_and_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / '.nojekyll').touch()
            source = Path('concept/analytics-consent.js').read_text()
            (root / 'analytics-consent.js').write_text(source)
            excluded = 'engineering-automation/other-guide/index.html'
            for route in (*SMART_GUIDE_SCOPES, excluded):
                language = 'en' if route.startswith('en/') else 'uk'
                html = (f'<html lang="{language}"><head>'
                        '</head><body class="guide"><main id="main">Guide</main>'
                        '<script data-consent-inline>' + source + '</script></body></html>')
                page = root / route
                page.parent.mkdir(parents=True)
                page.write_text(html)
            self.assertEqual(minify_engineering_pages(root), 4)
            self.assertEqual((root / excluded).read_text(), html)
            for route in SMART_GUIDE_SCOPES:
                compact = (root / route).read_text()
                self.assertTrue(validate_engineering_consent(root, compact))
                self.assertLess(compact.index('data-consent-inline'), compact.index('<main'))
                self.assertEqual('Allow analytics' in compact, route.startswith('en/'))
                self.assertEqual('Дозволити аналітику' in compact, not route.startswith('en/'))
            self.assertEqual(minify_engineering_pages(root), 0)

    def test_exact_consent_transform_scoped_pages_and_atomic_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / '.nojekyll').touch()
            source = Path('concept/analytics-consent.js').read_text()
            (root / 'analytics-consent.js').write_text(source)
            html = ('<!doctype html><html lang="uk"><head><title>Service</title></head>'
                    '<body class="engineering-page"><main id="main"><p>Lighting and comfort</p></main>'
                    '<script data-consent-inline data-measurement-id="G-TEST123">' + source + '</script></body></html>')
            pages = []
            for route in ROUTES:
                page = root / route
                page.parent.mkdir(parents=True)
                page.write_text(html)
                pages.append(page)
            unrelated = root / 'index.html'
            unrelated.write_text(html)
            self.assertEqual(minify_engineering_pages(root), 2)
            self.assertEqual(unrelated.read_text(), html)
            for page in pages:
                self.assertLess(len(page.read_text()), len(html))
                validate_engineering_consent(root, page.read_text())
                self.assertLess(page.read_text().index('data-consent-inline'), page.read_text().index('<main'))
            self.assertEqual(minify_engineering_pages(root), 0)
            pages[0].write_text(html)
            pages[1].write_text(html.replace('window.dataLayer', 'window.changedDataLayer'))
            with self.assertRaisesRegex(ValueError, 'exact pinned transform'):
                minify_engineering_pages(root)
            self.assertEqual(pages[0].read_text(), html)
