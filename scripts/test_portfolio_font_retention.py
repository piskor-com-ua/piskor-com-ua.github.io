from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portfolio_first_paint import retain_catalog_assets


class RetainedCatalogFonts(TestCase):
    def test_cached_catalog_can_still_request_the_published_font(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            retain_catalog_assets(output)
            font = output / 'assets/fonts/catalog-en-2024-critical-ee2c659992f4.woff2'
            self.assertEqual(sha256(font.read_bytes()).hexdigest()[:12], 'ee2c659992f4')

    def test_changed_archive_cannot_replace_a_published_url(self):
        with TemporaryDirectory() as tmp:
            with patch('portfolio_first_paint.Path.read_bytes', return_value=b'other font'):
                with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                    retain_catalog_assets(Path(tmp))
