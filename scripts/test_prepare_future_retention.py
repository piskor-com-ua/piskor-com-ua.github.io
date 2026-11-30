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
    def test_unchanged_url_is_added_to_cumulative_history(self):
        self.after['files']['test.webp']['sha256'] = self.digest
        (self.candidate/'test.webp').write_bytes(self.old)
        report = self.run_prepare()
        self.assertEqual(report['new_objects'], 1)
        self.assertEqual(report['threatened_urls'], 0)
        self.assertEqual((self.root/'out/assets'/(self.digest+'.webp')).read_bytes(), self.old)
    def test_retention_survives_when_url_disappears_from_next_inventory(self):
        import json
        self.run_prepare()
        first = self.root/'out'
        index = json.loads((first/'index.json').read_text())
        empty = {'origin':'https://piskor.com.ua', 'revision':'later', 'files':{}, 'versioned_urls':{}}
        result = prepare(self.candidate, empty, self.candidate, empty, index, first/'assets', self.root/'later', self.worker)
        self.assertEqual(result['historical_urls'], 1)
        self.assertEqual((self.root/'later/assets'/(self.digest+'.webp')).read_bytes(),self.old)
    def test_history_inventory_adds_published_url_missing_from_previous_inventory(self):
        empty = {'origin':'https://piskor.com.ua', 'revision':'later', 'files':{}, 'versioned_urls':{}}
        result = prepare(self.previous, empty, self.candidate, self.after, {}, self.assets, self.root/'out', self.worker, [self.before])
        self.assertEqual(result['historical_urls'], 1)
        self.assertEqual((self.root/'out/assets'/(self.digest+'.webp')).read_bytes(),self.old)
    def test_corrupt_previous_and_candidate_artifacts_fail(self):
        (self.previous/'test.webp').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'Previous published bytes unavailable'):
            self.run_prepare()
        (self.previous/'test.webp').write_bytes(self.old)
        (self.candidate/'test.webp').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.run_prepare()
    def test_unsupported_old_format_fails_closed(self):
        (self.previous/'test.xyz').write_bytes(self.old)
        self.before['files']['test.xyz'] = {'sha256':self.digest}
        self.before['versioned_urls'] = {'/test.xyz?v='+self.digest[:12]:'test.xyz'}
        with self.assertRaisesRegex(ValueError, 'Unsupported changed historical asset'):
            self.run_prepare()
    def test_existing_mapping_collision_is_rejected(self):
        key = '/test.webp?v='+self.digest[:12]
        different = b'different historical data'
        name = hashlib.sha256(different).hexdigest() + '.webp'
        (self.assets/name).write_bytes(different)
        with self.assertRaisesRegex(ValueError, 'Conflicting historic'):
            self.run_prepare({key:name})

if __name__ == '__main__':
    unittest.main()
