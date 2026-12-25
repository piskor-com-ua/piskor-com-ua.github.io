"""Minify one reviewed route after source validation and conservative CSS pruning."""
from functools import lru_cache
from pathlib import Path
import json
import re
import subprocess


# Only the reviewed projects. New cases require separate approval.
PROJECTS_2020 = (
    'bartativ-house-reconstruction', 'bortnianskoho-apartment', 'dolce-flower-lviv',
    'family-house-solonka', 'green-accent-loft-apartment', 'meduza-lounge-lviv',
    'shenc-park-yavoriv', 'sholts-restaurant-drohobych', 'urban-loft-odesa',
    'zhyvyi-khlib-bakery-lviv',
)
CASES_2020_EN = frozenset(f'en/portfolio/2020/{slug}/index.html' for slug in PROJECTS_2020)
# The Ukrainian Shenc Park page retains its dedicated first-paint policy.
CASES_2020_UK = frozenset(f'portfolio/2020/{slug}/index.html' for slug in PROJECTS_2020
                          if slug != 'shenc-park-yavoriv')
PROJECTS_2021 = (
    'aurum-blue-apartment-lviv', 'berloha-lounge-bar-lviv', 'davydiv-house',
    'light-classic-apartment-briukhovychi', 'marko-luxe-restaurant-lviv', 'pine-house-soluky',
    'turquoise-home-briukhovychi', 'two-level-loft-lviv', 'vasha-terasa-showroom',
)
CASES_2021_UK = frozenset(f'portfolio/2021/{slug}/index.html' for slug in PROJECTS_2021)
CASES_2021_EN = frozenset('en/' + page for page in CASES_2021_UK)
# Zabava EN retains its dedicated inline cover, font and executor.
CASES_2022_UK = frozenset({
    'portfolio/2022/childcare-centre-lviv/index.html',
    'portfolio/2022/shingle-house-pidriasne/index.html',
    'portfolio/2022/zabava-restaurant-sambir/index.html',
})
CASES_2022_EN = frozenset({
    'en/portfolio/2022/childcare-centre-lviv/index.html',
    'en/portfolio/2022/shingle-house-pidriasne/index.html',
})
PROJECTS_2023 = (
    'apartment-shevchenka-lviv', 'avalon-flex-apartment', 'avalon-holiday-apartment',
    'coffee-power-lviv', 'private-house-briukhovychi', 'troyanda-zhytomyr', 'troyanda',
    'two-storey-house-briukhovychi', 'zamartynivska-40-apartment',
)
CASES_2023_UK = frozenset(f'portfolio/2023/{slug}/index.html' for slug in PROJECTS_2023)
CASES_2023_EN = frozenset('en/' + page for page in CASES_2023_UK)
PROJECTS_2024 = (
    'domazhyr-house', 'fitme-fitness-club', 'markosoli-store',
    'markosoli-vault-store', 'rosa-store', 'stavova-apartment',
)
CASES_2024_UK = frozenset(f'portfolio/2024/{slug}/index.html' for slug in PROJECTS_2024)
CASES_2024_EN = frozenset('en/' + page for page in CASES_2024_UK)

PROJECTS_2025 = (
    'continental-apartment', 'franka-apartment', 'gogolya-apartment', 'lviv-apartment',
    'neoclassic-apartment', 'vesteros-house', 'zamartynivska-apartment',
)
CASES_2025_UK = frozenset(f'portfolio/2025/{slug}/index.html' for slug in PROJECTS_2025)
CASES_2025_EN = frozenset('en/' + page for page in CASES_2025_UK)
TARGET_COHORT = json.loads((Path(__file__).with_name('mobile-si-target-routes.json')).read_text())
REVIEWED_UK = CASES_2020_UK | CASES_2021_UK | CASES_2022_UK | CASES_2023_UK | CASES_2024_UK | CASES_2025_UK
REVIEWED_EN = CASES_2020_EN | CASES_2021_EN | CASES_2022_EN | CASES_2023_EN | CASES_2024_EN | CASES_2025_EN
REVIEWED_CASES = REVIEWED_UK | REVIEWED_EN
MINIFIED_CASES = REVIEWED_CASES | frozenset(
    str(Path(route.lstrip('/')) / 'index.html')
    for route in TARGET_COHORT['routes']
    if route not in TARGET_COHORT.get('redirect_aliases', {})
    and re.fullmatch(r'/(?:en/)?portfolio/\d{4}/[^/]+/', route)
) | frozenset({
    'portfolio/2026/briukhovychi-house/index.html',
    'portfolio/2026/vienna-classic-apartment/index.html',
    'en/portfolio/2026/roksoliany-apartment/index.html',
    'en/portfolio/2026/vienna-classic-apartment/index.html',
    'portfolio/2020/shenc-park-yavoriv/index.html',
    'en/portfolio/2022/zabava-restaurant-sambir/index.html',
    'en/portfolio/2026/gloss-nail-bar-lviv/index.html',
    'portfolio/2026/roksoliany-apartment/index.html',
    'portfolio/2026/gloss-nail-bar-lviv/index.html',
})


CASE_LOCALE_TOOL_PAGES = REVIEWED_EN | frozenset({
    'en/portfolio/2026/briukhovychi-house/index.html',
    'en/portfolio/2026/roksoliany-apartment/index.html',
    'en/portfolio/2026/vienna-classic-apartment/index.html',
    'en/portfolio/2026/gloss-nail-bar-lviv/index.html',
})
CASE_EXECUTOR_TOOL_PAGES = CASE_LOCALE_TOOL_PAGES | REVIEWED_UK | {
    'portfolio/2026/briukhovychi-house/index.html',
    'portfolio/2026/roksoliany-apartment/index.html',
    'portfolio/2026/vienna-classic-apartment/index.html',
    'portfolio/2020/shenc-park-yavoriv/index.html',
    'portfolio/2026/gloss-nail-bar-lviv/index.html',
}
CASE_LOCALE_TOOLS_MARKER = 'data-case-executor-tools'


@lru_cache(maxsize=8)
def minify_fragment(html):
    result = subprocess.run(['node', str(Path(__file__).with_name('minify-case-page.cjs'))],
                            input=json.dumps([html]), text=True, capture_output=True,
                            check=True)
    values = json.loads(result.stdout)
    if not isinstance(values, list) or len(values) != 1 or not isinstance(values[0], str):
        raise ValueError('Unexpected pinned minifier result')
    return values[0]


def _english_case_consent(output, html):
    from first_paint import _reviewed_style_controller
    from landing_minification import CONSENT_LOCALE, CONSENT_SCRIPT

    if not re.search(r'<html\b[^>]*\blang="en"', html):
        raise ValueError('Case consent specialization requires an English document')
    if not _reviewed_style_controller(output, 'analytics-consent.js'):
        raise ValueError('Case consent specialization requires the reviewed shared controller')
    consent, = CONSENT_SCRIPT.finditer(html)
    source = (output / 'analytics-consent.js').read_text()
    controller, count = CONSENT_LOCALE.subn('  const isEnglish = true;', source)
    if count != 1:
        raise ValueError('Unknown shared consent locale logic')
    original = consent[1] + source + consent[3]
    localized = consent[1] + controller + consent[3]
    return consent, original, localized


def validate_case_executor_consent(output, html, relative):
    from first_paint import _reviewed_style_controller
    from landing_minification import CONSENT_SCRIPT
    from zabava_first_paint import _lazy_tools

    if relative in CASE_LOCALE_TOOL_PAGES:
        consent, _, expected = _english_case_consent(output, html)
        mismatch = 'Case consent differs from the exact English specialization'
    elif relative in CASE_EXECUTOR_TOOL_PAGES:
        if not re.search(r'<html\b[^>]*\blang="uk"', html):
            raise ValueError('Ukrainian lazy tools require a Ukrainian document')
        if not _reviewed_style_controller(output, 'analytics-consent.js'):
            raise ValueError('Case consent requires the reviewed shared controller')
        consent, = CONSENT_SCRIPT.finditer(html)
        expected = consent[1] + (output / 'analytics-consent.js').read_text() + consent[3]
        mismatch = 'Case consent differs from the exact shared controller'
    else:
        raise ValueError('Lazy tools are restricted to the reviewed cases')
    if consent[0] not in (expected, minify_fragment(expected)):
        raise ValueError(mismatch)
    executor = _lazy_tools(output)
    if not (output / executor['filename']).is_file():
        raise ValueError('Missing prepared shared case tools executor')


def minify_reviewed_cases(output):
    from first_paint import (generated_root, validate_page_inline_scripts,
                             _critical_payload, page_controller_names, PAGE_INLINE_MARKER)
    from zabava_first_paint import transform_critical_payload

    output = generated_root(output)
    count = 0
    for relative in sorted(MINIFIED_CASES):
        page = output / relative
        if not page.is_file():
            continue
        html = page.read_text()
        validate_page_inline_scripts(output, page, html)
        _, payload = _critical_payload(output, page_controller_names('case', relative), PAGE_INLINE_MARKER)
        if 'data-zabava-agent-tools' in html:
            payload = transform_critical_payload(output, payload)
        if relative in CASE_EXECUTOR_TOOL_PAGES:
            payload = transform_critical_payload(output, payload, marker=CASE_LOCALE_TOOLS_MARKER)
            if CASE_LOCALE_TOOLS_MARKER not in html:
                if relative in CASE_LOCALE_TOOL_PAGES:
                    consent, original, localized = _english_case_consent(output, html)
                    if consent[0] != original:
                        raise ValueError('Expected the original case consent before minification')
                    html = html[:consent.start()] + localized + html[consent.end():]
                html = transform_critical_payload(output, html, marker=CASE_LOCALE_TOOLS_MARKER)
        if minify_fragment(payload) in html:
            continue
        compact = minify_fragment(html)
        validate_page_inline_scripts(output, page, compact)
        page.write_text(compact)
        count += 1
    return count
