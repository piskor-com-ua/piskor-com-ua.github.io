from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from avalon_first_paint import externalize_registration


class AvalonExternalRegistrationTests(unittest.TestCase):
    def test_exact_registration_is_deferred_and_verified(self):
        source = 'document.addEventListener("DOMContentLoaded",()=>register(),{once:!0})'
        script = ('<script data-inline-page-critical="agent-tools.js" '
                  'data-case-executor-tools data-source-sha256="reviewed">'
                  + source + '</script>')
        with TemporaryDirectory() as directory:
            output = Path(directory)
            (output / 'assets').mkdir()
            generated = externalize_registration(output, script, create=True)
            self.assertEqual(generated, externalize_registration(output, script))
            self.assertIn('defer fetchpriority="low"', generated)
            self.assertIn('data-avalon-external-register', generated)
            asset, = (output / 'assets').iterdir()
            self.assertEqual(asset.read_text(), source)
            asset.write_text('registerDifferentTools()')
            with self.assertRaisesRegex(ValueError, 'changed Avalon agent registration'):
                externalize_registration(output, script)

    def test_rejects_an_unreviewed_registration_wrapper(self):
        script = ('<script data-inline-page-critical="agent-tools.js" '
                  'data-case-executor-tools>register()</script>')
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'DOM-ready registration'):
                externalize_registration(Path(directory), script, create=True)


if __name__ == '__main__':
    unittest.main()
