import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('authorization_edge', Path(__file__).with_name('check_authorization_edge.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class AuthorizationEdgeAcceptanceTest(unittest.TestCase):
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
