from pathlib import Path
import unittest

from agent_catalog import Document
from critical_roboto import asset_data_uri, consent_copy
from home_first_paint import MOBILE_ARROW, _prepare_home, _heading_first, _uk_home_characters


class HomeTests(unittest.TestCase):
    controller = (Path(__file__).resolve().parents[1] / 'concept/analytics-consent.js').read_text()

    def test_mobile_arrow_uses_local_sources_only_and_keeps_text_fallbacks(self):
        self.assertTrue(MOBILE_ARROW.startswith('@media screen and (max-width:700px){'))
        self.assertNotIn('url(', MOBILE_ARROW)
        self.assertIn('src:local(', MOBILE_ARROW)
        self.assertIn('unicode-range:U+2197}', MOBILE_ARROW)
        self.assertIn('body{font-family:Roboto,Arial,"DejaVu Sans",PiskorArrow,sans-serif}', MOBILE_ARROW)
        self.assertIn('.contact-other a{font-family:Roboto,"DejaVu Sans",PiskorArrow,sans-serif}', MOBILE_ARROW)

    def test_uk_heading_precedes_responsive_markup_without_changing_media_or_links(self):
        start = '<head><link data-home-hero-preload></head><body><section class="hero">'
        picture = ('<div class="hero-picture"><picture><source srcset="small.avif 636w">'
                   '<img src="large.webp" fetchpriority="high"></picture></div>\n')
        copy = ('<div class="hero-copy"><div class="eyebrow">Львів</div>'
                '<h1 id="hero-title">Простір.</h1><a href="tel:123">Зателефонувати</a></div>\n')
        end = '<div class="hero-bottom"><a href="#design-process">Далі</a></div></section></body>'
        original = start + picture + copy + end
        self.assertEqual(_heading_first(original), start + copy + picture + end)
        for changed in (original.replace('data-home-hero-preload', ''), original.replace(copy, ''),
                        original.replace(picture, picture * 2), original.replace('hero-title', 'title')):
            with self.assertRaises(ValueError):
                _heading_first(changed)

    def test_first_frame_includes_visible_weights_and_consent(self):
        root = Document('<body><h1>Простір.</h1><div class="eyebrow">Львів</div>'
                        '<div class="concept-label">Дім</div><button aria-pressed="true">Ідея</button>'
                        '<script>unusedScript</script></body>').root
        copy = consent_copy(self.controller, 'uk', has_notice=False)
        light, regular = _uk_home_characters(root, copy)
        self.assertTrue(set(map(ord, 'Простір.' + ''.join(copy.values()))) <= light)
        self.assertTrue(set(map(ord, 'ЛЬВІВ ДІМ Ідея UA EN ' + copy['title'])) <= regular)
        self.assertNotIn(ord('S'), light)

    def test_early_matching_font_and_localized_consent_only(self):
        font = b'wOF2'
        uri = asset_data_uri('font/woff2', font)
        html = ('<html lang="uk"><head><link data-home-hero-preload><meta name="theme-color">'
                f'<style>{uri} {uri}</style></head><body><main></main>'
                f'<script data-consent-inline>{self.controller}</script></body></html>')
        result = _prepare_home(html, font, self.controller, 'uk')
        english = _prepare_home(html.replace('lang="uk"', 'lang="en"'), font, self.controller, 'en')
        self.assertIn('Google Privacy Policy', english)
        self.assertNotIn('Ваш вибір щодо аналітики', english)
        self.assertEqual(english.count(uri), 3)
        self.assertEqual(result.count(uri), 3)
        self.assertLess(result.index('data-home-hero-preload'), result.index(uri))
        self.assertLess(result.index(uri), result.index('<style>'))
        self.assertIn('Ваш вибір щодо аналітики', result)
        self.assertNotIn('Google Privacy Policy', result)
        self.assertLess(result.index('</main>'), result.index('data-consent-inline'))
        for changed in [html.replace('lang="uk"', 'lang="en"'), html.replace(uri, '', 1),
                        html.replace('data-home-hero-preload', ''), html.replace('const isEnglish', 'let isEnglish')]:
            with self.assertRaises(ValueError):
                _prepare_home(changed, font, self.controller, 'uk')
