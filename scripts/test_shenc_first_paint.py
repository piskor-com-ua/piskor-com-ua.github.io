import unittest
from html import unescape

from shenc_first_paint import INLINE_MEDIA, PRELOAD_MEDIA, _inline_mobile_cover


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


if __name__ == '__main__':
    unittest.main()
