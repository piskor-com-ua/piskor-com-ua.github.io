"""Cached EN 2024 HTML still needs its old registration script."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from portfolio_first_paint import retain_catalog_assets


class CatalogAgentRetentionTest(TestCase):
    def test_cached_catalog_can_still_load_the_original_agent(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            retain_catalog_assets(output)
            script = output / 'assets/catalog-en-2024-lazy-agent-bbead98c51eb.js'
            self.assertEqual(sha256(script.read_bytes()).hexdigest()[:12], 'bbead98c51eb')
