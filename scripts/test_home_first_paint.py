from pathlib import Path
import unittest

from agent_catalog import Document
from critical_roboto import asset_data_uri, consent_copy
from home_first_paint import _prepare_uk_home, _uk_home_characters


class UkrainianHomeTests(unittest.TestCase):
    controller = (Path(__file__).resolve().parents[1] / 'concept/analytics-consent.js').read_text()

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
        result = _prepare_uk_home(html, font, self.controller)
        self.assertEqual(result.count(uri), 3)
        self.assertLess(result.index('data-home-hero-preload'), result.index(uri))
        self.assertLess(result.index(uri), result.index('<style>'))
        self.assertIn('Ваш вибір щодо аналітики', result)
        self.assertNotIn('Google Privacy Policy', result)
        self.assertLess(result.index('</main>'), result.index('data-consent-inline'))
        for changed in [html.replace('lang="uk"', 'lang="en"'), html.replace(uri, '', 1),
                        html.replace('data-home-hero-preload', ''), html.replace('const isEnglish', 'let isEnglish')]:
            with self.assertRaises(ValueError):
                _prepare_uk_home(changed, font, self.controller)
