from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from critical_roboto import asset_data_uri
from portfolio_first_paint import _external_en_2024_font, EN_2024_FONT_PREFIX


class RetainedCatalogFonts(TestCase):
    def test_archived_fonts_remain_available_and_current_bytes_are_preloaded(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive, output = root / 'archive', root / 'site'
            archive.mkdir()
            current, previous = b'current font', b'previous font'
            names = []
            for font in (current, previous):
                name = EN_2024_FONT_PREFIX + sha256(font).hexdigest()[:12] + '.woff2'
                (archive / name).write_bytes(font)
                names.append(name)
            data = asset_data_uri('font/woff2', current)
            html = '<head><style data-catalog-styles="x">' + data + data + '</style></head>'
            with patch('portfolio_first_paint.RETAINED_FONTS', archive):
                result = _external_en_2024_font(output, html, current)
            url = '/assets/fonts/' + names[0] + '?v=' + sha256(current).hexdigest()[:12]
            self.assertEqual(result.count(url), 3)
            self.assertIn('rel="preload" as="font"', result)
            self.assertEqual((output / 'assets/fonts' / names[0]).read_bytes(), current)
            self.assertEqual((output / 'assets/fonts' / names[1]).read_bytes(), previous)
            with patch('portfolio_first_paint.RETAINED_FONTS', archive):
                with self.assertRaisesRegex(ValueError, 'Archive the reviewed'):
                    _external_en_2024_font(output, html, b'unarchived')
