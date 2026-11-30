import hashlib
import tempfile
import unittest
from pathlib import Path
from prepare_future_retention import prepare

class FutureRetentionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.previous = self.root / 'previous'
        self.candidate = self.root / 'candidate'
        self.assets = self.root / 'assets'
        for directory in (self.previous, self.candidate, self.assets):
            directory.mkdir()
        for directory in (self.previous, self.candidate):
            (directory / '.nojekyll').touch()
        self.old = b'published old bytes'
        self.new = b'new bytes'
        (self.previous / 'test.webp').write_bytes(self.old)
        (self.candidate / 'test.webp').write_bytes(self.new)
        self.digest = hashlib.sha256(self.old).hexdigest()
        self.new_digest = hashlib.sha256(self.new).hexdigest()
        self.before = {'origin':'https://piskor.com.ua', 'revision':'before', 'files':{'test.webp':{'sha256':self.digest}}, 'versioned_urls':{'/test.webp?v='+self.digest[:12]:'test.webp'}}
        self.after = {'origin':'https://piskor.com.ua', 'revision':'after', 'files':{'test.webp':{'sha256':self.new_digest}}}
        self.worker = self.root / 'worker.mjs'
        self.worker.write_text('export default {};')
    def run_prepare(self, index=None):
        return prepare(self.previous, self.before, self.candidate, self.after, index or {}, self.assets, self.root/'out', self.worker)
    def test_changed_asset_is_recovered_from_matching_published_artifact(self):
        report = self.run_prepare()
        self.assertEqual(report['new_objects'], 1)
        self.assertEqual((self.root/'out/assets'/(self.digest+'.webp')).read_bytes(), self.old)
    def test_corrupt_previous_and_candidate_artifacts_fail(self):
        (self.previous/'test.webp').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'Previous published bytes unavailable'):
            self.run_prepare()
        (self.previous/'test.webp').write_bytes(self.old)
        (self.candidate/'test.webp').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.run_prepare()
    def test_unsupported_old_video_fails_closed(self):
        (self.previous/'test.mp4').write_bytes(self.old)
        self.before['files']['test.mp4'] = {'sha256':self.digest}
        self.before['versioned_urls'] = {'/test.mp4?v='+self.digest[:12]:'test.mp4'}
        with self.assertRaisesRegex(ValueError, 'Unsupported changed historical asset'):
            self.run_prepare()
    def test_existing_mapping_collision_is_rejected(self):
        key = '/test.webp?v='+self.digest[:12]
        with self.assertRaisesRegex(ValueError, 'Conflicting historic'):
            self.run_prepare({key:'a'*64+'.webp'})

if __name__ == '__main__':
    unittest.main()
