import copy
import json
from pathlib import Path
import tempfile
import unittest

from scoped_html_delivery import CONFIG, load_profiles


class ScopedHtmlDeliveryTest(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(CONFIG.read_text())
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'delivery.json'

    def load(self, config):
        self.path.write_text(json.dumps(config))
        return load_profiles(self.path)

    def test_production_profiles_are_distinct_and_valid(self):
        profiles = self.load(self.config)
        self.assertEqual(len(profiles), 63)
        self.assertEqual({p for p in profiles if '/2020/' in p}, {
            '/portfolio/2020/bartativ-house-reconstruction/',
            '/portfolio/2020/bortnianskoho-apartment/',
            '/portfolio/2020/dolce-flower-lviv/',
            '/portfolio/2020/family-house-solonka/',
            '/portfolio/2020/green-accent-loft-apartment/',
            '/portfolio/2020/meduza-lounge-lviv/',
            '/portfolio/2020/shenc-park-yavoriv/',
            '/portfolio/2020/sholts-restaurant-drohobych/',
            '/portfolio/2020/urban-loft-odesa/',
            '/portfolio/2020/zhyvyi-khlib-bakery-lviv/',
            '/en/portfolio/2020/bortnianskoho-apartment/',
            '/en/portfolio/2020/dolce-flower-lviv/',
            '/en/portfolio/2020/family-house-solonka/',
            '/en/portfolio/2020/shenc-park-yavoriv/',
            '/en/portfolio/2020/sholts-restaurant-drohobych/',
        })
        self.assertEqual({p for p in profiles if '/2021/' in p}, {
            '/portfolio/2021/aurum-blue-apartment-lviv/',
            '/portfolio/2021/berloha-lounge-bar-lviv/',
            '/portfolio/2021/davydiv-house/',
            '/portfolio/2021/light-classic-apartment-briukhovychi/',
            '/portfolio/2021/marko-luxe-restaurant-lviv/',
            '/portfolio/2021/pine-house-soluky/',
            '/portfolio/2021/turquoise-home-briukhovychi/',
            '/portfolio/2021/two-level-loft-lviv/',
            '/portfolio/2021/vasha-terasa-showroom/',
            '/en/portfolio/2021/davydiv-house/',
            '/en/portfolio/2021/light-classic-apartment-briukhovychi/',
            '/en/portfolio/2021/marko-luxe-restaurant-lviv/',
            '/en/portfolio/2021/pine-house-soluky/',
            '/en/portfolio/2021/turquoise-home-briukhovychi/',
            '/en/portfolio/2021/two-level-loft-lviv/',
            '/en/portfolio/2021/vasha-terasa-showroom/',
        })
        self.assertEqual({p for p in profiles if '/2022/' in p}, {
            '/portfolio/2022/childcare-centre-lviv/',
            '/portfolio/2022/shingle-house-pidriasne/',
            '/portfolio/2022/zabava-restaurant-sambir/',
            '/en/portfolio/2022/shingle-house-pidriasne/',
            '/en/portfolio/2022/zabava-restaurant-sambir/',
        })
        self.assertEqual({p for p in profiles if '/2023/' in p}, {
            '/portfolio/2023/apartment-shevchenka-lviv/',
            '/portfolio/2023/avalon-flex-apartment/',
            '/portfolio/2023/avalon-holiday-apartment/',
            '/portfolio/2023/coffee-power-lviv/',
            '/portfolio/2023/troyanda-zhytomyr/',
            '/portfolio/2023/troyanda/',
            '/portfolio/2023/two-storey-house-briukhovychi/',
            '/portfolio/2023/zamartynivska-40-apartment/',
            '/en/portfolio/2023/avalon-holiday-apartment/',
            '/en/portfolio/2023/troyanda/',
        })
        self.assertEqual({p for p in profiles if '/2024/' in p}, {
            '/portfolio/2024/domazhyr-house/', '/portfolio/2024/fitme-fitness-club/',
            '/portfolio/2024/markosoli-store/', '/portfolio/2024/markosoli-vault-store/',
            '/portfolio/2024/rosa-store/', '/en/portfolio/2024/',
        })
        self.assertEqual({p for p in profiles if '/2025/' in p}, {
            '/portfolio/2025/lviv-apartment/', '/portfolio/2025/vesteros-house/',
            '/portfolio/2025/neoclassic-apartment/', '/portfolio/2025/zamartynivska-apartment/',
        })
        self.assertEqual({p for p in profiles if '/2026/' in p}, {
            '/portfolio/2026/', '/portfolio/2026/briukhovychi-house/', '/portfolio/2026/vienna-classic-apartment/',
        })
        self.assertEqual(profiles['/portfolio/2026/'], {
            'language': 'uk', 'cachePath': '/.well-known/piskor-cache/portfolio-2026-uk.br',
            'enableVar': 'PORTFOLIO_2026_UK_HTML_PRECOMPRESSED_ENABLED', 'maxBytes': 34000,
        })
        self.assertEqual(profiles['/en/portfolio/2024/'], {
            'language': 'en', 'cachePath': '/.well-known/piskor-cache/portfolio-2024-en.br',
            'enableVar': 'PORTFOLIO_2024_EN_HTML_PRECOMPRESSED_ENABLED', 'maxBytes': 23000,
        })
        self.assertEqual(profiles['/en/portfolio/']['language'], 'en')
        self.assertEqual(profiles['/en/'], {
            'language': 'en', 'cachePath': '/.well-known/piskor-cache/home-en.br',
            'enableVar': 'HOME_EN_HTML_PRECOMPRESSED_ENABLED', 'maxBytes': 30000,
        })
        for route, slug, budget in [('/', 'home', 31000), ('/portfolio/', 'portfolio', 34000)]:
            self.assertEqual(profiles[route], {
                'language': 'uk', 'cachePath': f'/.well-known/piskor-cache/{slug}-uk.br',
                'enableVar': f'{slug.upper()}_UK_HTML_PRECOMPRESSED_ENABLED', 'maxBytes': budget,
            })
        self.assertEqual(len({profile['cachePath'] for profile in profiles.values()}), len(profiles))
        self.assertEqual(len({profile['enableVar'] for profile in profiles.values()}), len(profiles))

    def test_invalid_profiles_and_rule_drift_are_rejected(self):
        routes = list(self.config['profiles'])
        variants = []
        for path in ('/en', '/en/index.html', '/index.html', '/portfolio', '/portfolio/index.html', '/portfolio/2025/',
                     '/portfolio/2026', '/portfolio/2026/index.html',
                     '/en/portfolio/2024', '/en/portfolio/2024/index.html', '/portfolio/2024/',
                     '/en/portfolio/2026/', '/en/portfolio/index.html'):
            other = copy.deepcopy(self.config)
            other['profiles'][path] = other['profiles'].pop('/en/portfolio/')
            other['profiles'][path]['language'] = 'en' if path.startswith('/en/') else 'uk'
            rule = other['rules'][0]
            rule['expression'] = rule['expression'].replace('"/en/portfolio/"', f'"{path}"')
            variants.append(other)
        wrong_language = copy.deepcopy(self.config)
        wrong_language['profiles'][routes[1]]['language'] = 'uk'
        variants.append(wrong_language)
        duplicate_switch = copy.deepcopy(self.config)
        duplicate_switch['profiles'][routes[1]]['enableVar'] = duplicate_switch['profiles'][routes[0]]['enableVar']
        variants.append(duplicate_switch)
        duplicate_cache = copy.deepcopy(self.config)
        duplicate_cache['profiles'][routes[2]]['cachePath'] = duplicate_cache['profiles'][routes[0]]['cachePath']
        variants.append(duplicate_cache)
        disabled_rule = copy.deepcopy(self.config)
        disabled_rule['rules'][0]['enabled'] = False
        variants.append(disabled_rule)
        changed_scope = copy.deepcopy(self.config)
        changed_scope['rules'][0]['expression'] = changed_scope['rules'][0]['expression'].replace(routes[1], '/')
        variants.append(changed_scope)
        changed_header = copy.deepcopy(self.config)
        changed_header['rules'][0]['action_parameters']['headers'].clear()
        variants.append(changed_header)
        for config in variants:
            with self.subTest(config=config):
                with self.assertRaises(ValueError):
                    self.load(config)


if __name__ == '__main__':
    unittest.main()
