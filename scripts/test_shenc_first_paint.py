import unittest
from html import unescape

from shenc_first_paint import (INLINE_MEDIA, PRELOAD_MEDIA, _defer_complementary_fonts,
                               _inline_mobile_cover)


class ShencFirstPaintTests(unittest.TestCase):
    def setUp(self):
        self.source = ('<source type="image/avif" media="(max-width: 700px)" '
                       'srcset="/cover-640.avif?v=a 640w, /cover-960.avif?v=b 960w" sizes="calc(100vw - 48px)">')
        self.preload = ('<link data-case-cover-preload rel="preload" as="image" fetchpriority="high" '
                        'media="(max-width: 700px)" '
                        'imagesrcset="/cover-640.avif?v=a 640w, /cover-960.avif?v=b 960w" '
                        'imagesizes="calc(100vw - 48px)">')
        self.html = self.preload + '<figure class="project-cover"><picture>' + self.source + '<img src="/cover.webp"></picture></figure>'

    def test_inline_cover_preserves_responsive_fallback_and_preload(self):
        result = _inline_mobile_cover(self.html, b'cover')
        self.assertIn('media="' + INLINE_MEDIA + '"', result)
        self.assertIn('srcset="data:image/avif;base64,Y292ZXI= 640w"', result)
        self.assertIn(self.source, result)
        self.assertIn('media="' + PRELOAD_MEDIA + '"', unescape(result))
        self.assertLess(result.index('data-shenc-inline-cover'), result.index(self.source))
        self.assertIn('<img src="/cover.webp">', result)

    def test_refuses_mismatched_preload(self):
        with self.assertRaises(ValueError):
            _inline_mobile_cover(self.html.replace('imagesizes="calc(100vw - 48px)"', 'imagesizes="100vw"'), b'cover')


class ShencDeferredFontTests(unittest.TestCase):
    def setUp(self):
        self.inline300 = '@font-face{font-family:Roboto;src:url("data:font/woff2;base64,AA==");font-weight:300;unicode-range:U+41}'
        self.inline400 = '@font-face{font-family:Roboto;src:url("data:font/woff2;base64,AA==");font-weight:400;unicode-range:U+41}'
        self.extra300 = '@font-face{font-family:Roboto;src:url("/assets/fonts/roboto-light-subset.woff2?v=a");font-weight:300;unicode-range:U+490}'
        self.extra400 = '@font-face{font-family:Roboto;src:url("/assets/fonts/roboto-regular-subset.woff2?v=b");font-weight:400;unicode-range:U+490}'
        self.html = '<html><head><style>' + self.inline300 + self.extra300 + self.inline400 + self.extra400 + '</style></head><body></body></html>'

    def test_fallback_is_available_on_load_input_and_without_javascript(self):
        result = _defer_complementary_fonts(self.html)
        self.assertIn('<style>' + self.inline300 + self.inline400 + '</style>', result)
        self.assertIn('<style media="not all" data-shenc-deferred-fonts>' + self.extra300 + self.extra400 + '</style>', result)
        self.assertIn('<noscript><style>' + self.extra300 + self.extra400 + '</style></noscript>', result)
        for event in ('load', 'pointerdown', 'keydown', 'focusin'):
            self.assertIn('"' + event + '"', result)

    def test_unknown_font_inventory_fails_closed(self):
        with self.assertRaises(ValueError):
            _defer_complementary_fonts(self.html.replace(self.extra300, ''))


if __name__ == '__main__':
    unittest.main()
