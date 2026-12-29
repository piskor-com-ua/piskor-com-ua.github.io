from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import unittest
from unittest.mock import patch

from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
from first_paint import (inline_consent, subset_fonts, inline_catalog_styles,
                         inline_page_styles, inline_page_critical_scripts,
                         PAGE_STYLE_SCOPES)


class FirstPaintTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / '.nojekyll').touch()

    def test_consent_runs_after_page_content_and_before_deferred_scripts_finish(self):
        (self.root / 'analytics-consent.js').write_text('document.body.dataset.test = document.currentScript.dataset.measurementId;')
        page = self.root / 'index.html'
        page.write_text('<html><head><script src="/analytics-consent.js" data-measurement-id="G-ABC" defer></script></head><body class="test"><header>Studio</header></body></html>')
        self.assertEqual(inline_consent(self.root), 1)
        result = page.read_text()
        self.assertNotIn('src="/analytics-consent.js"', result)
        self.assertIn('<header>Studio</header><script data-consent-inline data-measurement-id="G-ABC">', result)
        self.assertLess(result.index('<header>'), result.index('document.body'))
        self.assertLess(result.index('document.body'), result.index('</body>'))
        self.assertEqual(inline_consent(self.root), 0)

    def test_reviewed_catalogs_scope_year_styles_before_font_collection(self):
        css = '.catalog-years-label{text-transform:uppercase}.card:hover{color:red}'
        (self.root / 'catalog-bundle.css').write_text(css)
        link = '<link rel="stylesheet" href="/catalog-bundle.css">'
        scoped = [self.root / f'portfolio/{year}/index.html' for year in (2020, 2021, 2024, 2025, 2026)]
        scoped.extend(self.root / f'en/portfolio/{year}/index.html' for year in (2020, 2022, 2025))
        shared = [self.root / path for path in (
            'en/portfolio/2024/index.html', 'en/portfolio/2023/index.html',
            'en/portfolio/2026/index.html', 'portfolio/2023/index.html')]
        for page in scoped + shared:
            page.parent.mkdir(parents=True)
            page.write_text(link + '<a class="card">Project</a>')
        index = self.root / 'portfolio/index.html'
        index.write_text(link + '<span class="catalog-years-label">За роками</span>')
        self.assertEqual(inline_catalog_styles(self.root), len(scoped) + len(shared) + 1)
        for page in scoped:
            self.assertNotIn('.catalog-years-label', page.read_text())
            self.assertIn('.card:hover', page.read_text())
        for page in [index, *shared]:
            self.assertIn(css, page.read_text())

        # Unreviewed code may construct classes dynamically.
        annual = scoped[0]
        annual.write_text(link + '<script>init()</script><a class="card">Project</a>')
        index.write_text(link + '<span class="catalog-years-label">За роками</span>')
        inline_catalog_styles(self.root)
        self.assertIn(css, annual.read_text())

    def test_annual_consent_follows_intro_only_for_reviewed_routes(self):
        (self.root / 'analytics-consent.js').write_text('document.body.dataset.test = true;')
        reviewed = ('portfolio/2020/', 'portfolio/2021/', 'portfolio/2024/', 'portfolio/2025/', 'portfolio/2026/',
                    'en/portfolio/2020/', 'en/portfolio/2022/', 'en/portfolio/2025/')
        for route in (*reviewed, 'en/portfolio/2024/', 'en/portfolio/2026/', 'portfolio/2023/'):
            page = self.root / route / 'index.html'
            page.parent.mkdir(parents=True)
            page.write_text('<body><section><p class="catalog-intro">Intro</p></section>'
                            '<div class="catalog-navigation"><nav class="catalog-years"></nav></div>'
                            '<div class="portfolio catalog-projects"><article>Project</article></div>'
                            '<script src="/analytics-consent.js" data-measurement-id="G-ABC"></script></body>')
            self.assertEqual(inline_consent(self.root), 1)
            html = page.read_text()
            self.assertEqual(html.count('data-consent-inline'), 1)
            self.assertLess(html.index('</section>'), html.index('data-consent-inline'))
            self.assertEqual(html.index('data-consent-inline') < html.index('class="catalog-navigation"'),
                             route in reviewed, route)

    def test_consent_inlining_fails_closed_when_page_has_no_body_end(self):
        (self.root / 'analytics-consent.js').write_text('document.body.dataset.test = true;')
        page = self.root / 'index.html'
        page.write_text('<html><head><script src="/analytics-consent.js" data-measurement-id="G-ABC"></script></head><body>Content')
        with self.assertRaisesRegex(ValueError, 'Missing consent configuration or body'):
            inline_consent(self.root)

    def test_inline_css_preserves_versioned_root_relative_resources(self):
        (self.root / 'catalog-bundle.css').write_text('@font-face{src:url("assets/fonts/light.woff2?v=abc")}a{mask:url(/assets/icon.svg?v=def)}')
        page = self.root / 'index.html'
        page.write_text('<head><link rel="stylesheet" href="/catalog-bundle.css?v=123"></head>')
        self.assertEqual(inline_catalog_styles(self.root), 1)
        result = page.read_text()
        self.assertIn('url("/assets/fonts/light.woff2?v=abc")', result)
        self.assertIn('url(/assets/icon.svg?v=def)', result)
        self.assertNotIn('<link', result)

    def test_font_subsets_cover_dynamic_and_escaped_text_and_keep_sources(self):
        assets = self.root / 'assets'
        assets.mkdir()
        for name in ('roboto-light', 'roboto-regular'):
            (assets / (name + '.woff2')).write_bytes((Path('concept/assets') / (name + '.woff2')).read_bytes())
        (self.root / 'index.html').write_text('<html lang="uk">Київ м² → &#x3A8;<link rel="preload" href="/assets/roboto-light.woff2"></html>')
        (self.root / 'app.js').write_text('const text = "Your privacy choices: \u0490"; const escaped = "\\u03A9";')
        (self.root / 'style.css').write_text('@font-face{src:url(assets/roboto-regular.woff2)}a:after{content:"\\2197"}')
        sizes = subset_fonts(self.root)
        for name in sizes:
            original = assets / (name + '.woff2')
            target = assets / 'fonts' / (name + '-subset.woff2')
            before = target.read_bytes()
            with TTFont(original) as source, TTFont(target) as font:
                for code in map(ord, 'КиївҐґм²→↗Your privacy choicesΩΨ'):
                    if code in source.getBestCmap():
                        self.assertIn(code, font.getBestCmap())
                        self.assertEqual(source['hmtx'][source.getBestCmap()[code]], font['hmtx'][font.getBestCmap()[code]])
                        original_pen = DecomposingRecordingPen(source.getGlyphSet())
                        subset_pen = DecomposingRecordingPen(font.getGlyphSet())
                        source.getGlyphSet()[source.getBestCmap()[code]].draw(original_pen)
                        font.getGlyphSet()[font.getBestCmap()[code]].draw(subset_pen)
                        self.assertEqual(original_pen.value, subset_pen.value)
                self.assertNotIn('fpgm', font)
                self.assertNotIn('prep', font)
                self.assertIn('GPOS', font)
            self.assertEqual(original.read_bytes(), (Path('concept/assets') / original.name).read_bytes())
            self.assertLess(len(before), original.stat().st_size)
        # Repeating a generated build step must not change font bytes.
        first = {p.name: p.read_bytes() for p in (assets / 'fonts').glob('*.woff2')}
        subset_fonts(self.root)
        self.assertEqual(first, {p.name: p.read_bytes() for p in (assets / 'fonts').glob('*.woff2')})

    def test_source_directories_cannot_be_rewritten(self):
        for function in (inline_consent, subset_fonts, inline_catalog_styles, inline_page_styles):
            with self.assertRaises(ValueError):
                function(Path('concept'))

    def test_page_styles_keep_cascade_dynamic_states_and_relative_resources(self):
        (self.root / 'styles').mkdir()
        (self.root / 'styles/first.css').write_text('.used{background:url(../assets/bg.webp?v=abc)}.future:focus-visible{color:red}.absent{color:blue}')
        (self.root / 'second.css').write_text('.used{color:green}@media print{.future{display:block}}')
        (self.root / 'controller.js').write_text('element.classList.add("future");')
        page = self.root / 'index.html'
        page.write_text('<head><link rel="stylesheet" href="/styles/first.css?v=a"><style>.used{color:red}</style><link rel="stylesheet" href="/second.css?v=b" media="screen"><script src="/controller.js"></script></head><body class="used">Actual content</body>')
        self.assertEqual(inline_page_styles(self.root), 2)
        html = page.read_text()
        self.assertIn('/assets/bg.webp?v=abc', html)
        self.assertIn('.future:focus-visible', html)
        self.assertNotIn('.absent', html)
        self.assertLess(html.index('background:'), html.index('.used{color:red}'))
        self.assertLess(html.index('.used{color:red}'), html.index('.used{color:green}'))
        self.assertIn('media="screen"', html)
        self.assertIn('Actual content', html)
        self.assertEqual(inline_page_styles(self.root), 0)

    def test_page_families_keep_both_languages_all_cases_and_their_dynamic_states(self):
        (self.root / 'shared.css').write_text(
            '@font-face{font-family:Brand;src:url(/font.woff2)}body{color:black}'
            '.home-uk{color:red}.home-en{color:blue}.home-open:focus-visible{outline:0}'
            '.case-one{color:red}.case-two{color:blue}.gallery-open:hover{color:green}'
            '.not-found-page{color:red}.error-open{color:blue}.unused{display:none}'
            ':is(.future-state,a){color:inherit}')
        (self.root / 'home.js').write_text('element.classList.add("home-open");')
        (self.root / 'case.js').write_text('element.classList.add("gallery-open");')
        (self.root / 'error.js').write_text('element.classList.add("error-open");')
        fixtures = {
            'index.html': ('home-uk', 'home'),
            'en/index.html': ('home-en', None),
            'portfolio/2026/first/index.html': ('project-page case-one', 'case'),
            'en/portfolio/2025/second/index.html': ('project-page case-two', None),
            '404.html': ('not-found-page', 'error'),
            'old-alias/index.html': ('alias', None),
        }
        for relative, (classes, controller) in fixtures.items():
            page = self.root / relative
            page.parent.mkdir(parents=True, exist_ok=True)
            script = '<script src="/' + controller + '.js"></script>' if controller else ''
            page.write_text('<head><link rel="stylesheet" href="/shared.css">' + script
                            + '</head><body class="' + classes + '">Content</body>')
        self.assertEqual(inline_page_styles(self.root), len(fixtures))
        for relative in ('index.html', 'en/index.html'):
            html = (self.root / relative).read_text()
            for selector in ('.home-uk', '.home-en', '.home-open:focus-visible'):
                self.assertIn(selector, html)
            for selector in ('.case-one', '.gallery-open', '.not-found-page', '.error-open'):
                self.assertNotIn(selector, html)
        for relative in ('portfolio/2026/first/index.html', 'en/portfolio/2025/second/index.html'):
            html = (self.root / relative).read_text()
            for selector in ('.case-one', '.case-two', '.gallery-open:hover'):
                self.assertIn(selector, html)
            for selector in ('.home-uk', '.home-open', '.not-found-page', '.error-open'):
                self.assertNotIn(selector, html)
        error = (self.root / '404.html').read_text()
        self.assertIn('.not-found-page', error)
        self.assertIn('.error-open', error)
        self.assertNotIn('.home-uk', error)
        self.assertNotIn('.case-one', error)
        unknown = (self.root / 'old-alias/index.html').read_text()
        for selector in ('.home-uk', '.home-en', '.home-open', '.case-one', '.case-two', '.gallery-open', '.not-found-page', '.error-open'):
            self.assertIn(selector, unknown)
        for relative in fixtures:
            html = (self.root / relative).read_text()
            self.assertIn('@font-face', html)
            self.assertIn('body{color:black}', html)
            self.assertIn(':is(.future-state,a)', html)
            self.assertNotIn('.unused', html)

    def test_unknown_controller_disables_pruning_only_for_its_family_and_unknown_pages(self):
        css = '.home-state{color:red}.case-state{color:blue}.unknown-state{color:green}'
        (self.root / 'shared.css').write_text(css)
        for relative, classes, script in (
            ('index.html', 'home-state', '<script src="https://example.test/controller.js"></script>'),
            ('portfolio/2026/first/index.html', 'project-page case-state', ''),
            ('alias/index.html', 'alias', ''),
        ):
            page = self.root / relative
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text('<link rel="stylesheet" href="/shared.css">' + script
                            + '<body class="' + classes + '">Content</body>')
        self.assertEqual(inline_page_styles(self.root), 3)
        self.assertIn(css, (self.root / 'index.html').read_text())
        self.assertIn(css, (self.root / 'alias/index.html').read_text())
        case = (self.root / 'portfolio/2026/first/index.html').read_text()
        self.assertIn('.case-state', case)
        self.assertNotIn('.home-state', case)
        self.assertNotIn('.unknown-state', case)

    def scoped_case(self, script='', route='en/portfolio/2022/zabava-restaurant-sambir/index.html'):
        page = self.root / route
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text('<html lang="en"><head><link rel="stylesheet" href="/shared.css">'
                        + script + '</head><body class="project-page zabava-restaurant-sambir-page">'
                        '<main id="main"></main><dialog class="project-lightbox"><div class="lightbox-caption"></div>'
                        '<div class="lightbox-controls"></div></dialog></body></html>')
        return page

    def test_explicit_case_scope_leaves_every_other_output_byte_identical(self):
        css = ('.zabava-restaurant-sambir-page{color:red}.other-case{color:blue}'
               '.home-only{color:green}.ua-only{color:purple}.alias-only{color:gray}'
               '.other-case :is(a,button){color:blue}.ua-only:not(.unavailable){color:purple}')
        (self.root / 'shared.css').write_text(css)
        target = self.scoped_case()
        for route in sorted(PAGE_STYLE_SCOPES - {target.relative_to(self.root).as_posix()}):
            self.scoped_case(route=route)
        fixtures = {
            'index.html': 'home-only', 'en/index.html': 'home-only',
            'portfolio/2022/zabava-restaurant-sambir/index.html': 'project-page ua-only',
            'en/portfolio/2021/other/index.html': 'project-page other-case',
            '404.html': 'not-found-page', 'alias/index.html': 'alias-only',
        }
        for relative, classes in fixtures.items():
            page = self.root / relative
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text('<link rel="stylesheet" href="/shared.css"><body class="'
                            + classes + '">Unchanged content</body>')
        originals = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        with patch('first_paint.PAGE_STYLE_SCOPES', frozenset()):
            inline_page_styles(self.root)
        baseline = {p: p.read_bytes() for p in originals}
        for page, data in originals.items():
            page.write_bytes(data)
        inline_page_styles(self.root)
        changed = sorted(p.relative_to(self.root).as_posix() for p in originals
                         if p.read_bytes() != baseline[p])
        self.assertEqual(changed, sorted(PAGE_STYLE_SCOPES))
        self.assertIn('.zabava-restaurant-sambir-page{color:red}', target.read_text())
        self.assertNotIn('.other-case', target.read_text())
        self.assertNotIn('.ua-only', target.read_text())

    def test_current_slow_production_case_uses_route_scoped_css(self):
        self.assertIn('portfolio/2024/domazhyr-house/index.html', PAGE_STYLE_SCOPES)

    def test_bilingual_engineering_service_pages_use_route_scoped_css(self):
        css = 'body{color:black}.engineering-page{color:green}.other-route{color:red}'
        (self.root / 'shared.css').write_text(css)
        routes = ('engineering-automation/index.html', 'en/engineering-automation/index.html')
        for route in routes:
            page = self.root / route
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text('<link rel="stylesheet" href="/shared.css">'
                            '<body class="engineering-page">Service</body>')
        self.assertEqual(inline_page_styles(self.root), 2)
        for route in routes:
            html = (self.root / route).read_text()
            self.assertIn('body{color:black}', html)
            self.assertIn('.engineering-page{color:green}', html)
            self.assertNotIn('.other-route', html)

    def test_engineering_secondary_style_retains_native_and_no_script_delivery(self):
        (self.root / 'engineering-story.css').write_text('.engineering-area[open]{color:green}')
        page = self.root / 'engineering-automation/index.html'
        page.parent.mkdir(parents=True)
        markup = ('<link rel="preload" as="style" href="/engineering-story.css" fetchpriority="low" '
                  'onload="this.onload=null;this.rel=\'stylesheet\'" data-engineering-deferred-style>'
                  '<noscript><link rel="stylesheet" href="/engineering-story.css" data-engineering-deferred-style></noscript>'
                  '<body class="engineering-page">Service</body>')
        page.write_text(markup)
        inline_page_styles(self.root)
        self.assertEqual(page.read_text(), markup)
        unrelated = self.root / 'index.html'
        unrelated.write_text(markup)
        with self.assertRaisesRegex(ValueError, 'Unsupported deferred engineering'):
            inline_page_styles(self.root)

    def test_only_measured_guides_inline_tools_and_prune_css(self):
        controller = Path('concept/agent-tools.js').read_bytes()
        (self.root / 'agent-tools.js').write_bytes(controller)
        version = hashlib.sha256(controller).hexdigest()[:12]
        (self.root / 'style.css').write_text('.guide{color:green}.other{color:red}')
        markup = ('<html><head><link rel="stylesheet" href="/style.css">'
                  f'<script src="/agent-tools.js?v={version}" defer></script></head>'
                  '<body class="guide"><main>Guide</main></body></html>')
        routes = ['engineering-automation/before-renovation/index.html',
                  'en/engineering-automation/before-renovation/index.html',
                  'en/engineering-automation/smart-home-cost/index.html',
                  'engineering-automation/smart-home-cost/index.html',
                  'engineering-automation/other-guide/index.html']
        for route in routes:
            page = self.root / route
            page.parent.mkdir(parents=True)
            page.write_text(markup)
        (self.root / 'index.html').write_text('<body class="other"></body>')
        self.assertEqual(inline_page_critical_scripts(self.root), 4)
        inline_page_styles(self.root)
        for route in routes[:-1]:
            text = (self.root / route).read_text()
            self.assertIn('.guide{color:green}', text)
            self.assertNotIn('.other{', text)
            self.assertIn('DOMContentLoaded', text)
            self.assertEqual(text.count('data-inline-page-critical="agent-tools.js"'), 1)
        excluded = (self.root / routes[-1]).read_text()
        self.assertIn('src="/agent-tools.js?', excluded)
        self.assertIn('.other{color:red}', excluded)

    def test_engineering_controller_preserves_all_photo_states_only_on_reviewed_routes(self):
        controller = Path('concept/engineering-automation.js').read_bytes()
        (self.root / 'engineering-automation.js').write_bytes(controller)
        selectors = ('.is-active', '.is-preparing', '.is-retiring', '.is-eco', '.is-enhanced')
        css = '.engineering-page{color:green}' + ''.join(selector + '{color:red}' for selector in selectors)
        css += '.unrelated-page{color:blue}'
        (self.root / 'shared.css').write_text(css)
        markup = ('<link rel="stylesheet" href="/shared.css">'
                  '<script src="/engineering-automation.js" defer></script>'
                  '<body class="engineering-page">Photo demo</body>')
        for route in ('engineering-automation/index.html', 'en/engineering-automation/index.html'):
            page = self.root / route
            page.parent.mkdir(parents=True)
            page.write_text(markup)
        inline_page_styles(self.root)
        for page in self.root.glob('**/engineering-automation/index.html'):
            for selector in selectors:
                self.assertIn(selector + '{color:red}', page.read_text())
            self.assertNotIn('.unrelated-page', page.read_text())
        # A changed/unreviewed controller must fail closed rather than prune
        # classes whose future mutations cannot be inferred from the old code.
        (self.root / 'engineering-automation.js').write_bytes(controller + b'\nelement.className = computedName;')
        page.write_text(markup)
        inline_page_styles(self.root)
        self.assertIn(css, page.read_text())
        # Service-specific approval must not silently apply to case pages.
        (self.root / 'engineering-automation.js').write_bytes(controller)
        unrelated = self.scoped_case('<script src="/engineering-automation.js" defer></script>')
        inline_page_styles(self.root)
        self.assertIn(css, unrelated.read_text())

    def test_engineering_inline_controllers_keep_reviewed_dynamic_css_and_fail_closed(self):
        names = ('analytics-consent.js', 'engineering-automation.js', 'agent-tools.js')
        for name in names:
            (self.root / name).write_bytes((Path('concept') / name).read_bytes())
        selectors = ('.is-active', '.is-preparing', '.is-retiring', '.is-eco', '.is-enhanced',
                     '.analytics-consent', '.analytics-preferences')
        css = ''.join(selector + '{color:red}' for selector in selectors) + '.unrelated-page{color:blue}'
        (self.root / 'shared.css').write_text(css)
        scripts = '<script src="/analytics-consent.js" data-measurement-id="G-TEST123" defer></script>'
        for name in names[1:]:
            digest = hashlib.sha256((self.root / name).read_bytes()).hexdigest()[:12]
            hint = ' fetchpriority="low"' if name == 'engineering-automation.js' else ''
            scripts += '<script src="/' + name + '?v=' + digest + '" defer' + hint + '></script>'
        pages = []
        for route in ('engineering-automation/index.html', 'en/engineering-automation/index.html'):
            page = self.root / route
            page.parent.mkdir(parents=True)
            page.write_text('<html><head><link rel="stylesheet" href="/shared.css">' + scripts
                            + '</head><body class="engineering-page">Photo demo</body></html>')
            pages.append(page)
        inline_consent(self.root)
        inline_page_critical_scripts(self.root)
        before_styles = {page: page.read_text() for page in pages}
        inline_page_styles(self.root)
        for page in pages:
            for selector in selectors:
                self.assertIn(selector + '{color:red}', page.read_text())
            self.assertNotIn('.unrelated-page', page.read_text())
        controller = self.root / 'engineering-automation.js'
        controller.write_text(controller.read_text() + '\nelement.className = computedName;')
        for page in pages:
            page.write_text(before_styles[page])
        inline_page_styles(self.root)
        for page in pages:
            self.assertIn(css, page.read_text())

    def test_case_scope_preserves_shared_controllers_consent_and_native_dialog_states(self):
        for name in ('analytics-consent.js', 'portfolio.js', 'agent-tools.js', 'url-compat.js'):
            (self.root / name).write_bytes((Path('concept') / name).read_bytes())
        selectors = ('.analytics-consent', '.analytics-consent__copy', '.analytics-preferences',
                     '.project-lightbox[open]', '.project-lightbox::backdrop',
                     '.lightbox-caption', '.lightbox-controls button:focus-visible')
        css = ''.join(selector + '{color:red}' for selector in selectors)
        css += '@media(max-width:700px){.lightbox-controls{gap:12px}}'
        css += '.other-case{color:blue}:is(.future,a){color:inherit}'
        (self.root / 'shared.css').write_text(css)
        scripts = '<script src="/analytics-consent.js" data-measurement-id="G-ABC" defer></script>'
        for name in ('agent-tools.js', 'portfolio.js', 'url-compat.js'):
            digest = hashlib.sha256((self.root / name).read_bytes()).hexdigest()[:12]
            scripts += '<script src="/' + name + '?v=' + digest + '" defer></script>'
        page = self.scoped_case(scripts)
        # Exercise the real build order, including source-hashed inline payloads.
        inline_consent(self.root)
        inline_page_critical_scripts(self.root)
        inline_page_styles(self.root)
        result = page.read_text()
        for selector in selectors:
            self.assertIn(selector + '{color:red}', result)
        self.assertIn('@media(max-width:700px){.lightbox-controls{gap:12px}}', result)
        self.assertIn(':is(.future,a){color:inherit}', result)
        self.assertNotIn('.other-case', result)

    def test_zabava_style_scope_ignores_data_and_read_only_tool_descriptions(self):
        # "systems" occurs in the agent tool description but is a homepage class.
        tools = Path('concept/agent-tools.js').read_text()
        self.assertIn('systems', tools.split())
        css = ('.systems{color:red}.portfolio{color:green}'
               '.irrelevant figure:nth-child(2) img{object-position:center}'
               '.project-page figure:nth-child(2) img{object-position:top}')
        (self.root / 'shared.css').write_text(css)
        scripts = '<script type="application/ld+json">{"name":"portfolio"}</script>'
        for name in ('agent-tools.js', 'portfolio.js', 'url-compat.js'):
            data = (Path('concept') / name).read_bytes()
            (self.root / name).write_bytes(data)
            scripts += f'<script src="/{name}?v={hashlib.sha256(data).hexdigest()[:12]}" defer></script>'
        for inline in (False, True):
            with self.subTest(inline=inline):
                page = self.scoped_case(scripts)
                if inline:
                    inline_page_critical_scripts(self.root)
                inline_page_styles(self.root)
                self.assertNotIn('.systems{', page.read_text())
                self.assertNotIn('.portfolio{', page.read_text())
                self.assertNotIn('.irrelevant ', page.read_text())
                self.assertIn('.project-page figure:nth-child(2)', page.read_text())
                self.assertIn('{"name":"portfolio"}', page.read_text())

        page = self.scoped_case(scripts)
        page.write_text(page.read_text().replace('<main ', '<main class="portfolio systems" '))
        inline_page_styles(self.root)
        self.assertIn('.systems{color:red}.portfolio{color:green}', page.read_text())

        other = self.scoped_case(scripts, route='portfolio/2020/shenc-park-yavoriv/index.html')
        inline_page_styles(self.root)
        self.assertIn(css, other.read_text())

    def test_reviewed_navigation_allows_scoping_only_for_exact_script(self):
        (self.root / 'shared.css').write_text('.project-page{color:red}.future-state{color:blue}')
        navigation = Path('concept/_includes/navigation.html').read_text()
        start, branches = navigation.split('{% if page.catalog and page.year %}')
        branches, end = branches.rsplit('{% endif %}', 1)
        annual, other = branches.rsplit('{% else %}', 1)
        before, condition = annual.split("{% if page.permalink == '/en/portfolio/2024/' %}")
        alternatives, after = condition.split('{% endif %}')
        observed, immediate = alternatives.split('{% else %}')
        for branch in (other, before + observed + after, before + immediate + after):
            script = start + branch + end
            page = self.scoped_case(script)
            inline_page_styles(self.root)
            self.assertNotIn('.future-state', page.read_text())
            page = self.scoped_case(script.replace('</script>', 'extra();</script>'))
            inline_page_styles(self.root)
            self.assertIn('.future-state', page.read_text())

    def test_case_scope_unknown_controller_keeps_complete_stylesheet(self):
        css = '.zabava-restaurant-sambir-page{color:red}.future-state{color:blue}'
        (self.root / 'shared.css').write_text(css)
        for script in ('<script src="https://example.test/unknown.js"></script>',
                       '<script src="/missing.js"></script>',
                       '<script src="/new-controller.js"></script>',
                       '<script>element.className = computedName;</script>',
                       '<script>element.classList.add(computedName);</script>',
                       '<script>element.classList.toggle("\\u0066uture-state");</script>'):
            with self.subTest(script=script):
                (self.root / 'new-controller.js').write_text('element.className = computedName;')
                page = self.scoped_case(script)
                inline_page_styles(self.root)
                self.assertIn(css, page.read_text())

    def test_changed_reviewed_controller_keeps_full_css_for_uninferable_future_classes(self):
        css = '.zabava-restaurant-sambir-page{color:red}.future-state{color:blue}'
        (self.root / 'shared.css').write_text(css)
        (self.root / 'portfolio.js').write_text('element.className = computedName;')
        page = self.scoped_case('<script src="/portfolio.js"></script>')
        inline_page_styles(self.root)
        self.assertIn(css, page.read_text())

    def test_case_scope_stale_inline_controller_keeps_complete_stylesheet(self):
        css = '.zabava-restaurant-sambir-page{color:red}.future-state{color:blue}'
        (self.root / 'shared.css').write_text(css)
        for name in ('agent-tools.js', 'portfolio.js'):
            (self.root / name).write_bytes((Path('concept') / name).read_bytes())
        scripts = ''.join('<script src="/' + name + '?v='
                          + hashlib.sha256((self.root / name).read_bytes()).hexdigest()[:12]
                          + '" defer></script>' for name in ('agent-tools.js', 'portfolio.js'))
        page = self.scoped_case(scripts)
        inline_page_critical_scripts(self.root)
        page.write_text(page.read_text().replace("dialog.showModal();", "dialog.showModal(); unknown();"))
        inline_page_styles(self.root)
        self.assertIn(css, page.read_text())

    def test_deferred_home_styles_keep_versioned_template_and_native_fallback_links(self):
        (self.root / 'base.css').write_text('body{color:black}')
        automation = '.device-biodynamic .visual-image{filter:sepia(.22)}'
        (self.root / 'automation.css').write_text(automation)
        link = '<link rel="stylesheet" href="/automation.css?v=actualhash" data-home-deferred-style="automation">'
        page = self.root / 'index.html'
        page.write_text('<head><link rel="stylesheet" href="/base.css">'
                        '<noscript>' + link + '</noscript>'
                        '<template id="home-controllers">' + link
                        + '<script src="/app.js?v=actualjs"></script></template></head><body>Home</body>')
        self.assertEqual(inline_page_styles(self.root), 1)
        html = page.read_text()
        self.assertIn('<noscript>' + link + '</noscript>', html)
        self.assertIn('<template id="home-controllers">' + link, html)
        self.assertNotIn(automation, html)
        self.assertEqual((self.root / 'automation.css').read_text(), automation)
        self.assertEqual(inline_page_styles(self.root), 0)
        for wrong in [link.replace('automation"', 'other"'), link.replace('/automation.css', '/base.css')]:
            page.write_text('<template>' + wrong + '</template>')
            with self.assertRaises(ValueError):
                inline_page_styles(self.root)
        page.write_text('<body>Home</body>')
        case = self.root / 'portfolio/2026/case/index.html'
        case.parent.mkdir(parents=True)
        case.write_text('<body class="project-page">' + link + '</body>')
        with self.assertRaises(ValueError):
            inline_page_styles(self.root)


if __name__ == '__main__':
    unittest.main()
