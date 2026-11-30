import hashlib
import tempfile
import unittest
from pathlib import Path
from guard_retained_assets import verify


class GuardRetainedAssetsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.site = Path(self.temp.name)
        (self.site / '.nojekyll').touch()
        (self.site / 'assets').mkdir()
        self.old = b'previous released asset'
        self.sha = hashlib.sha256(self.old).hexdigest()
        self.url = '/assets/test.avif?v=' + self.sha[:12]
        self.previous = {'origin': 'https://piskor.com.ua', 'revision': 'previous',
                         'versioned_urls': {self.url: 'assets/test.avif'},
                         'files': {'assets/test.avif': {'sha256': self.sha}}}
        self.index = {self.url: self.sha + '.avif'}
        (self.site / 'assets/test.avif').write_bytes(self.old)

    def test_matching_original_does_not_require_archive(self):
        self.assertEqual(verify(self.site, self.previous, {})['missing'], 0)

    def test_changed_or_deleted_original_requires_verified_archive(self):
        (self.site / 'assets/test.avif').write_bytes(b'new version')
        with self.assertRaisesRegex(ValueError, 'not retained'):
            verify(self.site, self.previous, self.index)
        folder = self.site / 'retained-asset-objects'
        folder.mkdir()
        obj = folder / (self.sha + '.avif')
        obj.write_bytes(self.old)
        self.assertEqual(verify(self.site, self.previous, self.index)['missing'], 0)
        obj.write_bytes(b'bad bytes')
        with self.assertRaisesRegex(ValueError, 'not retained'):
            verify(self.site, self.previous, self.index)

    def test_wrong_domain_and_malformed_archive_names_fail(self):
        with self.assertRaisesRegex(ValueError, 'actual previous'):
            verify(self.site, {**self.previous, 'origin': 'https://other.example'}, {})
        (self.site / 'assets/test.avif').unlink()
        with self.assertRaisesRegex(ValueError, 'not retained'):
            verify(self.site, self.previous, {self.url: self.sha + '.avif/../../other'})


if __name__ == '__main__':
    unittest.main()
