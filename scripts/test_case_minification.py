from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import re
import unittest

from case_minification import MINIFIED_CASES, minify_fragment, minify_reviewed_cases
from first_paint import (inline_consent, inline_page_critical_scripts, validate_page_inline_scripts,
                         _critical_payload, PAGE_CRITICAL_PROFILES, PAGE_INLINE_MARKER)


REVIEWED_2020 = {
    f'portfolio/2020/{slug}/index.html' for slug in (
        'bartativ-house-reconstruction', 'bortnianskoho-apartment', 'dolce-flower-lviv',
        'family-house-solonka', 'green-accent-loft-apartment', 'meduza-lounge-lviv',
        'shenc-park-yavoriv', 'sholts-restaurant-drohobych', 'urban-loft-odesa',
        'zhyvyi-khlib-bakery-lviv',
    )
}
REVIEWED_2021 = {
    f'portfolio/2021/{slug}/index.html' for slug in (
        'aurum-blue-apartment-lviv', 'berloha-lounge-bar-lviv', 'davydiv-house',
        'light-classic-apartment-briukhovychi', 'marko-luxe-restaurant-lviv', 'pine-house-soluky',
        'turquoise-home-briukhovychi', 'two-level-loft-lviv', 'vasha-terasa-showroom',
    )
}
REVIEWED_2023 = {
    f'portfolio/2023/{slug}/index.html' for slug in (
        'apartment-shevchenka-lviv', 'avalon-flex-apartment', 'avalon-holiday-apartment',
        'coffee-power-lviv', 'private-house-briukhovychi', 'troyanda-zhytomyr', 'troyanda',
        'two-storey-house-briukhovychi', 'zamartynivska-40-apartment',
    )
}
REVIEWED_2024 = {
    f'portfolio/2024/{slug}/index.html' for slug in (
        'domazhyr-house', 'fitme-fitness-club', 'markosoli-store',
        'markosoli-vault-store', 'rosa-store', 'stavova-apartment',
    )
}
REVIEWED_2025 = {
    f'portfolio/2025/{slug}/index.html' for slug in (
        'continental-apartment', 'franka-apartment', 'gogolya-apartment', 'lviv-apartment',
        'neoclassic-apartment', 'vesteros-house', 'zamartynivska-apartment',
    )
}


class CaseMinificationTests(unittest.TestCase):
    def test_minification_scope_is_limited_to_canonical_case_routes_in_approved_cohort(self):
        manifest = json.loads(Path('scripts/mobile-si-target-routes.json').read_text())
        expected = {
            route.lstrip('/') + 'index.html'
            for route in manifest['routes']
            if route not in manifest.get('redirect_aliases', {})
            and re.fullmatch(r'/(?:en/)?portfolio/\d{4}/[^/]+/', route)
        }
        expected.update(f'{prefix}portfolio/2022/{slug}/index.html'
                        for prefix in ('', 'en/')
                        for slug in ('childcare-centre-lviv', 'shingle-house-pidriasne', 'zabava-restaurant-sambir'))
        expected.add('en/portfolio/2026/gloss-nail-bar-lviv/index.html')
        expected.add('portfolio/2026/gloss-nail-bar-lviv/index.html')
        expected.add('portfolio/2026/roksoliany-apartment/index.html')
        expected.update({
            'portfolio/2026/briukhovychi-house/index.html',
            'portfolio/2026/vienna-classic-apartment/index.html',
            'en/portfolio/2026/roksoliany-apartment/index.html',
            'en/portfolio/2026/vienna-classic-apartment/index.html',
        })
        expected.update(REVIEWED_2020 | REVIEWED_2021 | REVIEWED_2023 | REVIEWED_2024 | REVIEWED_2025)
        expected.update('en/' + route for route in REVIEWED_2020 | REVIEWED_2021 | REVIEWED_2023 | REVIEWED_2024 | REVIEWED_2025)
        self.assertEqual(MINIFIED_CASES, expected)
        self.assertNotIn('en/portfolio/index.html', MINIFIED_CASES)
        self.assertNotIn('en/portfolio/2026/bedroom-lighting-automation/index.html', MINIFIED_CASES)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / '.nojekyll').touch()
        for name in ('agent-tools.js', 'portfolio.js', 'analytics-consent.js'):
            (self.root / name).write_bytes((Path('concept') / name).read_bytes())
        self.relative = 'en/portfolio/2022/zabava-restaurant-sambir/index.html'
        self.page = self.root / self.relative
        self.page.parent.mkdir(parents=True)
        self.schema = {'@context': 'https://schema.org', 'name': 'Zabava & café', 'description': 'Text with < and >.'}
        scripts = ''.join('<script src="/' + name + '?v=' + hashlib.sha256(
            (self.root / name).read_bytes()).hexdigest()[:12] + '" defer></script>'
            for name in ('agent-tools.js', 'portfolio.js'))
        self.page.write_text('<!doctype html><html lang="en"><head>' + scripts
                             + '<script type="application/ld+json">' + json.dumps(self.schema, indent=2)
                             + '</script><script src="/analytics-consent.js" data-measurement-id="G-ABC" defer></script>'
                             + '<style data-page-styles="source">p { color: red; }</style></head><body class="project-page"><a href="#contact">Contact</a>'
                             + '<main id="main"><p id="contact">Natural visible text.</p></main></body></html>')
        inline_consent(self.root)
        inline_page_critical_scripts(self.root)

    def test_only_reviewed_case_is_compiled_and_sources_links_schema_are_preserved(self):
        other = self.root / 'portfolio/2022/other/index.html'
        other.parent.mkdir(parents=True)
        other.write_bytes(self.page.read_bytes())
        before = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file() and p != self.page}
        self.assertEqual(minify_reviewed_cases(self.root), 1)
        html = self.page.read_text()
        validate_page_inline_scripts(self.root, self.page, html)
        self.assertIn('<a href="#contact">Contact</a>', html)
        self.assertIn('Natural visible text.', html)
        schema = re.search(r'<script type="application/ld\+json">(.*?)</script>', html).group(1)
        self.assertEqual(json.loads(schema), self.schema)
        style = re.search(r'<style data-page-styles="([a-f0-9]{12})">(.*?)</style>', html)
        self.assertEqual(style[1], hashlib.sha256(style[2].encode()).hexdigest()[:12])
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.assertEqual(minify_reviewed_cases(self.root), 0)
        self.assertEqual(self.page.read_text(), html)
        with self.assertRaises(ValueError):
            # A minified payload on a different route cannot relax its contract.
            validate_page_inline_scripts(self.root, other, html)

    def test_exact_compiled_contract_rejects_stale_sources_hashes_callbacks_or_extra_scripts(self):
        minify_reviewed_cases(self.root)
        html = self.page.read_text()
        for bad in (html.replace('data-source-sha256="', 'data-source-sha256="bad', 1),
                    # Target the critical callback even when consent registers an earlier listener.
                    re.sub(r'(<script [^>]*data-inline-page-critical=[^>]*>.*?)once:!0',
                           r'\1once:!1', html, count=1, flags=re.S),
                    html.replace('</body>', '<script>window.changed=true</script></body>'),
                    html.replace('data-inline-page-critical="agent-tools.js"',
                                 'data-inline-page-critical="portfolio.js"', 1)):
            with self.subTest(tamper=bad[-100:]), self.assertRaises(ValueError):
                validate_page_inline_scripts(self.root, self.page, bad)
        (self.root / 'portfolio.js').write_text('window.changed = true;')
        with self.assertRaises(ValueError):
            validate_page_inline_scripts(self.root, self.page, html)

    def test_invalid_json_is_rejected_instead_of_silently_rewriting_structured_data(self):
        with self.assertRaises(Exception):
            minify_fragment('<script type="application/ld+json">{"broken":}</script>')
        with self.assertRaises(ValueError):
            minify_reviewed_cases('concept')

    def test_lazy_tools_compilation_keeps_exact_route_source_and_idempotency_contract(self):
        from zabava_first_paint import _lazy_tools, transform_critical_payload
        _, original = _critical_payload(self.root, PAGE_CRITICAL_PROFILES['case'], PAGE_INLINE_MARKER)
        transformed = transform_critical_payload(self.root, original)
        data = _lazy_tools(self.root)
        module = self.root / data['filename']
        module.parent.mkdir(parents=True, exist_ok=True)
        module.write_text(data['implementation'])
        self.page.write_text(self.page.read_text().replace(original, transformed))
        self.assertEqual(minify_reviewed_cases(self.root), 1)
        html = self.page.read_text()
        validate_page_inline_scripts(self.root, self.page, html)
        self.assertEqual(minify_reviewed_cases(self.root), 0)
        self.assertEqual(self.page.read_text(), html)
        other = self.root / 'portfolio/2022/other/index.html'
        with self.assertRaisesRegex(ValueError, 'restricted'):
            validate_page_inline_scripts(self.root, other, html)
        with self.assertRaises(ValueError):
            validate_page_inline_scripts(self.root, self.page, html.replace('search_projects', 'changed_projects', 1))
        module.write_text('export function execute() {}')
        with self.assertRaisesRegex(ValueError, 'Stale generated'):
            validate_page_inline_scripts(self.root, self.page, html)

    def test_reviewed_english_case_compiles_exact_consent_and_reuses_existing_executor(self):
        from case_minification import CASE_LOCALE_TOOL_PAGES, CASE_LOCALE_TOOLS_MARKER
        from zabava_first_paint import _lazy_tools

        route = 'en/portfolio/2025/zamartynivska-apartment/index.html'
        self.assertEqual(CASE_LOCALE_TOOL_PAGES, {
            'en/portfolio/2022/childcare-centre-lviv/index.html',
            'en/portfolio/2022/shingle-house-pidriasne/index.html',
            'en/portfolio/2026/briukhovychi-house/index.html',
            'en/portfolio/2026/roksoliany-apartment/index.html',
            'en/portfolio/2026/vienna-classic-apartment/index.html',
            *('en/' + page for page in REVIEWED_2020 | REVIEWED_2021 | REVIEWED_2023 | REVIEWED_2024 | REVIEWED_2025),
            'en/portfolio/2026/gloss-nail-bar-lviv/index.html',
        })
        consent_source = self.root / 'analytics-consent.js'
        source_bytes = consent_source.read_bytes()
        executor = _lazy_tools(self.root)
        module = self.root / executor['filename']
        module.parent.mkdir(parents=True)
        module.write_text(executor['implementation'])
        original = self.page.read_text()
        target = self.root / route
        target.parent.mkdir(parents=True)
        target.write_text(original)
        translation = self.root / route.removeprefix('en/')
        translation.parent.mkdir(parents=True)
        translation.write_text(original.replace('lang="en"', 'lang="uk"'))

        self.assertEqual(minify_reviewed_cases(self.root), 3)
        self.assertEqual(self.page.read_text(), minify_fragment(original))
        self.assertIn('data-case-executor-tools', translation.read_text())
        validate_page_inline_scripts(self.root, translation, translation.read_text())
        updated = target.read_text()
        self.assertIn(CASE_LOCALE_TOOLS_MARKER, updated)
        self.assertIn('Your privacy choices', updated)
        self.assertNotIn('Ваш вибір щодо аналітики', updated)
        self.assertIn(executor['filename'], updated)
        validate_page_inline_scripts(self.root, target, updated)
        with self.assertRaisesRegex(ValueError, 'Ukrainian lazy tools require a Ukrainian document'):
            validate_page_inline_scripts(self.root, translation, updated)
        with self.assertRaisesRegex(ValueError, 'exact English specialization'):
            validate_page_inline_scripts(self.root, target,
                                         updated.replace('Your privacy choices', 'Changed privacy choices'))
        self.assertEqual(minify_reviewed_cases(self.root), 0)
        self.assertEqual(consent_source.read_bytes(), source_bytes)
        self.assertEqual(module.read_text(), executor['implementation'])
        module.unlink()
        with self.assertRaisesRegex(ValueError, 'Missing prepared shared'):
            validate_page_inline_scripts(self.root, target, updated)

    def test_berloha_allows_one_inert_structured_data_script_after_the_controllers(self):
        from case_cover_first_paint import BERLOHA_JSON_LD, BERLOHA_PAGE
        from zabava_first_paint import _lazy_tools

        berloha = self.root / BERLOHA_PAGE
        berloha.parent.mkdir(parents=True)
        original = self.page.read_text().replace('"Zabava & café"', '"Berloha"')
        berloha.write_text(original)
        executor = _lazy_tools(self.root)
        module = self.root / executor['filename']
        module.parent.mkdir(parents=True, exist_ok=True)
        module.write_text(executor['implementation'])
        self.assertEqual(minify_reviewed_cases(self.root), 2)
        html = berloha.read_text()
        schema, = BERLOHA_JSON_LD.finditer(html)
        self.assertLess(schema.end(), html.index('</head>'))
        moved = html.replace(schema[0], '', 1).replace('</body>', schema[0] + '</body>', 1)
        validate_page_inline_scripts(self.root, berloha, moved)
        changed = moved.replace(schema[0], schema[0] + '<script>window.injected=true</script>', 1)
        with self.assertRaisesRegex(ValueError, 'body position differs'):
            validate_page_inline_scripts(self.root, berloha, changed)
        changed = moved.replace(schema[0], schema[0].replace('https://schema.org', 'https://example.com'), 1)
        with self.assertRaisesRegex(ValueError, 'Unexpected Berloha structured data'):
            validate_page_inline_scripts(self.root, berloha, changed)

    def test_reviewed_ukrainian_executor_preserves_shared_consent_and_exact_scope(self):
        from case_minification import CASE_EXECUTOR_TOOL_PAGES, CASE_LOCALE_TOOL_PAGES, CASE_LOCALE_TOOLS_MARKER
        from landing_minification import CONSENT_SCRIPT
        from zabava_first_paint import _lazy_tools

        route = 'portfolio/2026/gloss-nail-bar-lviv/index.html'
        self.assertEqual(CASE_EXECUTOR_TOOL_PAGES - CASE_LOCALE_TOOL_PAGES, {
            'portfolio/2022/childcare-centre-lviv/index.html',
            'portfolio/2022/shingle-house-pidriasne/index.html',
            'portfolio/2022/zabava-restaurant-sambir/index.html',
            'portfolio/2026/briukhovychi-house/index.html',
            'portfolio/2026/roksoliany-apartment/index.html',
            'portfolio/2026/vienna-classic-apartment/index.html',
            route,
            *REVIEWED_2020, *REVIEWED_2021, *REVIEWED_2023, *REVIEWED_2024, *REVIEWED_2025,
        })
        data = _lazy_tools(self.root)
        module = self.root / data['filename']
        module.parent.mkdir(parents=True)
        module.write_text(data['implementation'])
        target = self.root / route
        target.parent.mkdir(parents=True)
        original = self.page.read_text().replace('lang="en"', 'lang="uk"')
        target.write_text(original)
        self.assertEqual(minify_reviewed_cases(self.root), 2)
        compiled = target.read_text()
        self.assertIn(CASE_LOCALE_TOOLS_MARKER, compiled)
        self.assertEqual(CONSENT_SCRIPT.search(compiled)[0], minify_fragment(CONSENT_SCRIPT.search(original)[0]))
        validate_page_inline_scripts(self.root, target, compiled)
        with self.assertRaisesRegex(ValueError, 'exact shared controller'):
            validate_page_inline_scripts(self.root, target, compiled.replace('Ваш вибір щодо аналітики', 'Changed choice'))
        with self.assertRaisesRegex(ValueError, 'require a Ukrainian document'):
            validate_page_inline_scripts(self.root, target, compiled.replace('lang="uk"', 'lang="en"'))
        with self.assertRaisesRegex(ValueError, 'restricted'):
            validate_page_inline_scripts(self.root, self.root / 'portfolio/2026/other-case/index.html', compiled)
        self.assertEqual(minify_reviewed_cases(self.root), 0)
        self.assertEqual(target.read_text(), compiled)


if __name__ == '__main__':
    unittest.main()
