"""Guard the reviewed response-header rule against widening its scope."""
import json
from pathlib import Path
import re
import unittest


class CompactResponseHeadersTest(unittest.TestCase):
    def test_only_reviewed_successful_html_routes_are_compacted(self):
        rule = json.loads(Path('cloudflare/case-compact-response-headers.json').read_text())
        expression = rule['expression']
        paths, = re.findall(r'http\.request\.uri\.path in \{([^}]+)\}', expression)
        self.assertEqual(set(re.findall(r'"([^"]+)"', paths)), {
            '/en/portfolio/2022/zabava-restaurant-sambir/',
            '/en/portfolio/2020/sholts-restaurant-drohobych/',
            '/en/portfolio/2023/avalon-holiday-apartment/',
            '/en/portfolio/2020/dolce-flower-lviv/',
            '/portfolio/2020/shenc-park-yavoriv/',
            '/en/portfolio/2024/',
        })
        for clause in ('http.host eq "piskor.com.ua"',
                       'http.request.method in {"GET" "HEAD"}',
                       'http.request.uri.query eq ""', 'http.response.code eq 200',
                       'lower(http.response.headers["content-type"][0])',
                       'all(http.response.headers["vary"][*]',
                       'all(http.response.headers["link"][*]'):
            self.assertIn(clause, expression)
        headers = rule['action_parameters']['headers']
        self.assertEqual(headers['vary'], {'operation': 'set', 'value': 'Accept-Encoding, Accept'})
        for relation in ('rel="ard"', 'rel="agent-skills"', 'rel="api-catalog"', 'rel="describedby"'):
            self.assertIn(relation, headers['link']['value'])
        self.assertTrue({'cache-control', 'content-signal', 'content-type', 'set-cookie',
                         'report-to', 'nel'}.isdisjoint(headers))


if __name__ == '__main__':
    unittest.main()
