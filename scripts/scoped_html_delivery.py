"""Read the shared HTML delivery profiles and verify the paired edge rule."""

import json
from pathlib import Path
import re


CONFIG = Path(__file__).resolve().parents[1] / 'cloudflare/markosoli-html-delivery.json'
ENCODING_HEADER = 'x-piskor-markosoli-accept-encoding'
ENCODING_EXPRESSION = (
    'concat(to_string(http.request.headers.truncated), ":", '
    'coalesce(join(raw.http.request.headers["accept-encoding"], ","), ""))'
)


def load_profiles(config=CONFIG):
    delivery = json.loads(config.read_text())
    profiles = delivery['profiles']
    cache_paths, switches = set(), set()
    for route, item in profiles.items():
        if (route not in {'/', '/en/', '/portfolio/', '/en/portfolio/', '/portfolio/2026/', '/en/portfolio/2024/'}
                and not re.fullmatch(r'/(?:en/)?portfolio/20\d{2}/[a-z0-9-]+/', route)):
            raise ValueError(f'Scoped HTML delivery requires an approved exact path: {route}')
        language = 'en' if route.startswith('/en/') else 'uk'
        if item['language'] != language:
            raise ValueError(f'Scoped HTML delivery language does not match the route: {route}')
        cache_path, flag, budget = item['cachePath'], item['enableVar'], item['maxBytes']
        if (not re.fullmatch(rf'/\.well-known/piskor-cache/[a-z0-9-]+-{language}\.br', cache_path)
                or not re.fullmatch(r'[A-Z][A-Z0-9_]*_HTML_PRECOMPRESSED_ENABLED', flag)
                or type(budget) is not int or budget <= 0
                or cache_path in cache_paths or flag in switches):
            raise ValueError(f'Scoped HTML delivery has invalid or duplicate metadata: {route}')
        cache_paths.add(cache_path)
        switches.add(flag)
    paths = ' '.join(f'"{route}"' for route in profiles)
    expected_filter = (
        '(ssl and http.host eq "piskor.com.ua" and http.request.uri.path in {' + paths
        + '} and http.request.uri.query eq "" and http.request.method in {"GET" "HEAD"})'
    )
    rules = delivery['rules']
    expected_headers = {'headers': {ENCODING_HEADER: {'operation': 'set', 'expression': ENCODING_EXPRESSION}}}
    if (not profiles or delivery['phase'] != 'http_request_late_transform' or len(rules) != 1
            or rules[0]['enabled'] is not True or rules[0]['action'] != 'rewrite'
            or rules[0]['expression'] != expected_filter or rules[0]['action_parameters'] != expected_headers):
        raise ValueError('The single unconditional request transform must exactly match the scoped HTML profiles')
    return profiles
