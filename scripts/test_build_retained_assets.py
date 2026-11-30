import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from build_retained_assets import build


class BuildRetainedAssetsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.site = self.root / 'site'
        self.site.mkdir()
        (self.site / '.nojekyll').touch()
        self.body = b'old versioned bytes'
        self.sha = hashlib.sha256(self.body).hexdigest()
        self.url = '/assets/a.avif?v=' + self.sha[:12]
        self.name = self.sha + '.avif'
        self.index = self.root / 'index.json'
        self.index.write_text(json.dumps({self.url: self.name}))
        self.worker = self.root / 'handler.mjs'
        self.worker.write_text('export default {};')
        self.archive = self.root / 'archive.tar.gz'
        manifest = json.dumps({'versions': {self.url: {'path': 'assets/a.avif', 'sha256': self.sha, 'bytes': len(self.body)}}, 'missing': []}).encode()
        with tarfile.open(self.archive, 'w:gz') as tar:
            for name, data in [('manifest.json', manifest), ('objects/' + self.sha[:2] + '/' + self.sha, self.body)]:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        self.archive_sha = hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def run_build(self, **kwargs):
        return build(self.site, self.archive, self.root / 'worker', expected_archive_sha=self.archive_sha,
                     index_path=self.index, worker_path=self.worker, **kwargs)

    def test_validated_archive_produces_exact_content_and_worker(self):
        result = self.run_build()
        self.assertEqual((self.site / 'retained-asset-objects' / self.name).read_bytes(), self.body)
        self.assertEqual(result['urls'], 1)
        self.assertEqual(result['objects'], 1)
        self.assertEqual(hashlib.sha256((self.root / 'worker/worker.mjs').read_bytes()).hexdigest(), result['worker_sha256'])

    def test_wrong_archive_or_index_fails_without_leaving_output(self):
        self.archive.write_bytes(self.archive.read_bytes() + b'corruption')
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            self.run_build()
        self.assertFalse((self.site / 'retained-asset-objects').exists())

    def test_archive_metadata_mismatch_cleans_partial_objects(self):
        self.index.write_text(json.dumps({self.url: '0' * 64 + '.avif'}))
        with self.assertRaisesRegex(ValueError, 'metadata mismatch'):
            self.run_build()
        self.assertFalse((self.site / 'retained-asset-objects').exists())


if __name__ == '__main__':
    unittest.main()
