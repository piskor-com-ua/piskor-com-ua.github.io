"""Verify the versioned, conditional catalog WebMCP bootstrap contract."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from portfolio_first_paint import (EN_2024_AGENT_MARKER, EN_2024_AGENT_PREFIX,
                                   RETAINED_AGENT_SCRIPTS, externalize_en_2024_agent)


class CatalogAgentRetentionTest(unittest.TestCase):
    def test_reviewed_source_is_retained_and_missing_output_fails_validation(self):
        asset, = RETAINED_AGENT_SCRIPTS.glob(EN_2024_AGENT_PREFIX + '*.js')
        source = asset.read_text()
        prefix = '(()=>{const start=()=>{'
        suffix = '};if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",start,{once:true});else start()})();'
        self.assertTrue(source.startswith(prefix) and source.endswith(suffix))
        wrapped = 'document.addEventListener("DOMContentLoaded",()=>{' + source[len(prefix):-len(suffix)] + '},{once:!0})'
        html = '<script data-inline-page-critical="agent-tools.js" data-portfolio-lazy-agent-tools>' + wrapped + '</script>'
        with TemporaryDirectory() as directory:
            output = Path(directory)
            (output / 'assets').mkdir()
            transformed = externalize_en_2024_agent(output, html, create=True)
            self.assertIn(EN_2024_AGENT_MARKER, transformed)
            self.assertIn('document.modelContext||navigator.modelContext', transformed)
            self.assertEqual((output / 'assets' / asset.name).read_text(), source)
            self.assertEqual(externalize_en_2024_agent(output, html), transformed)
            (output / 'assets' / asset.name).unlink()
            with self.assertRaisesRegex(ValueError, 'Missing retained'):
                externalize_en_2024_agent(output, html)

if __name__ == '__main__':
    unittest.main()
