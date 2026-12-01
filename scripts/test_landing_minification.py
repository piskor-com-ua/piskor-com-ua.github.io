from pathlib import Path
from unittest import TestCase

from case_minification import minify_fragment
from critical_roboto import critical_characters


class LandingAssetTests(TestCase):
    def test_preserves_cloudflare_email_markers(self):
        link = '<!--email_off--><a href="mailto:info@piskor.com.ua">Email</a><!--/email_off-->'
        self.assertIn(link, minify_fragment('<p>' + link + '</p>'))

    def test_subsets_uppercase_for_reviewed_labels_and_falls_back_for_new_scopes(self):
        controller = (Path(__file__).resolve().parents[1] / 'concept/analytics-consent.js').read_text()
        fragment = '<p class="eyebrow">q</p><p>z</p>'
        known = '<style>.eyebrow { text-transform: uppercase }</style>'
        scoped = critical_characters(known + fragment, controller, 'uk', has_notice=False)
        self.assertTrue({ord('Q'), ord('z')}.issubset(scoped))
        self.assertNotIn(ord('Z'), scoped)
        for unknown in ('<style>p { text-transform: uppercase }</style>',
                        '<div class="eyebrow">z</div>',
                        '<p style="text-transform: uppercase">z</p>'):
            with self.subTest(unknown=unknown):
                conservative = critical_characters(known + fragment + unknown, controller, 'uk', has_notice=False)
                self.assertIn(ord('Z'), conservative)
