import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('authorization_edge', Path(__file__).with_name('check_authorization_edge.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class AuthorizationEdgeAcceptanceTest(unittest.TestCase):
    def test_known_beacon_requires_exact_single_blob_and_artifact_bytes(self):
        artifact = b'<body>content\n</body>'
        beacon = b'<script src="https://static.cloudflareinsights.com/beacon.min.js"></script>\n'
        live = artifact.replace(b'</body>', beacon + b'</body>')
        result = module.compare_public_body(live, artifact, beacon, html=True)
        self.assertTrue(result['compared_byte_equal'])
        self.assertFalse(result['raw_byte_equal'])
        self.assertEqual(result['transformation'], 'remove-one-exact-known-html-injection')
        self.assertNotEqual(result['raw_sha256'], result['artifact_sha256'])
        self.assertEqual(result['compared_sha256'], result['artifact_sha256'])
        self.assertTrue(module.compare_public_body(artifact, artifact, beacon, html=True)['raw_byte_equal'])
        for body, known, html in (
            (live, None, True),
            (live, beacon.replace(b'beacon', b'changed'), True),
            (live.replace(beacon, beacon * 2), beacon, True),
            (live.replace(b'content', b'changed'), beacon, True),
            (live, beacon, False),
        ):
            with self.subTest(body=body, known=known, html=html):
                self.assertFalse(module.compare_public_body(body, artifact, known, html)['compared_byte_equal'])
        self.assertFalse(module.compare_public_body(beacon + live, beacon + artifact, beacon, True)['compared_byte_equal'])

    def test_block_requires_no_store_and_no_cached_or_origin_response(self):
        self.assertTrue(module.blocked(403, {'cache-control': 'private, no-store'}))
        for status, headers in (
            (200, {'cache-control': 'no-store'}),
            (403, {'cache-control': 'no-cache'}),
            (403, {'cache-control': 'no-store', 'age': '0'}),
            (403, {'cache-control': 'no-store', 'x-cache': 'HIT'}),
            (403, {'cache-control': 'no-store', 'cf-cache-status': 'HIT'}),
            (403, {'cache-control': 'no-store', 'x-piskor-edge-cache': 'HIT'}),
        ):
            with self.subTest(status=status, headers=headers):
                self.assertFalse(module.blocked(status, headers))


if __name__ == '__main__':
    unittest.main()
