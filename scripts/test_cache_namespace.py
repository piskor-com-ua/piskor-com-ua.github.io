import unittest
from urllib.parse import parse_qsl
from cache_namespace import rule_for_token, public_cache_expression


class CacheNamespaceTest(unittest.TestCase):
    def test_generated_rule_preserves_the_full_query_and_excludes_sensitive_routes(self):
        token = 'a' * 64
        rule = rule_for_token(token)
        expression = rule['expression']
        self.assertIn('http.request.uri.query ne ""', expression)
        self.assertIn('not has_key(http.request.headers, "authorization")', expression)
        self.assertIn('contains "text/markdown"', expression)
        self.assertIn('starts_with(http.request.uri.query, "v=")', expression)
        self.assertIn('http.request.uri.query contains "&v="', expression)
        self.assertIn('"/mcp"', expression)
        self.assertIn('ends_with(http.request.uri.path, "/")', expression)
        cache_rule = public_cache_expression(token)
        self.assertIn('ends_with(http.request.uri.query, "&__piskor_cache_epoch=' + token + '")', cache_rule)
        self.assertIn('not (http.request.uri.path.extension', cache_rule)
        self.assertIn('not starts_with(http.request.uri.path, "/agent-api/")', cache_rule)
        self.assertEqual(rule['action_parameters']['uri']['query']['expression'],
                         'concat(http.request.uri.query, "&__piskor_cache_epoch=' + token + '")')

    def test_fixed_suffix_is_injective_and_retains_language_and_duplicate_parameters(self):
        suffix = '&__piskor_cache_epoch=' + 'a' * 64
        queries = ['lang=en', 'lang=uk', 'lang=en&lang=uk', 'x=1', 'x=2',
                   'x=1' + suffix, 'x=%26v%3Dfoo', 'x=1&empty=']
        rewritten = [query + suffix for query in queries]
        self.assertEqual(len(rewritten), len(set(rewritten)))
        for before, after in zip(queries, rewritten):
            self.assertEqual(parse_qsl(after, keep_blank_values=True)[:-1],
                             parse_qsl(before, keep_blank_values=True))

    def test_rejects_unreviewed_or_malformed_tokens(self):
        for token in ('', 'a' * 63, 'A' * 64, 'x' * 64, 'a"' * 32):
            with self.assertRaises(ValueError):
                rule_for_token(token)


if __name__ == '__main__':
    unittest.main()
