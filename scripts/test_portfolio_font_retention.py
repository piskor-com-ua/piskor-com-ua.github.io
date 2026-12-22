from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from critical_roboto import asset_data_uri
from portfolio_first_paint import _preload_uk_catalog_font, retain_catalog_assets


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


class UkrainianCatalogFont(TestCase):
    def test_both_weights_share_one_versioned_preload_after_cover(self):
        font = b'wOF2-uk'
        digest = sha256(font).hexdigest()[:12]
        path = f'assets/fonts/catalog-uk-critical-{digest}.woff2'
        url = f'/{path}?v={digest}'
        cover = '<link data-portfolio-compact-preload>'
        uri = asset_data_uri('font/woff2', font)
        source = cover + f'<style>url("{uri}") url("{uri}")</style>'
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'assets/fonts').mkdir(parents=True)
            result = _preload_uk_catalog_font(root, source, font, cover)
            self.assertEqual((root / path).read_bytes(), font)
            self.assertTrue(result.startswith(cover + '<link rel="preload" as="font"'))
            self.assertIn(f'crossorigin href="{url}">', result)
            self.assertEqual(result.count(url), 3)
            self.assertNotIn(uri, result)
            for invalid in (source.replace(cover, ''), source.replace(uri, '', 1)):
                with self.assertRaises(ValueError):
                    _preload_uk_catalog_font(root, invalid, font, cover)
            (root / path).write_bytes(b'other font')
            with self.assertRaisesRegex(ValueError, 'collision'):
                _preload_uk_catalog_font(root, source, font, cover)
