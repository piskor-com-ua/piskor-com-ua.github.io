"""Compile the approved bilingual service landing pages."""
from hashlib import sha256
import re

from case_minification import minify_fragment
from critical_roboto import asset_data_uri
from interior_consent import COMMERCIAL_INTERIOR_PAGES, INTERIOR_LANDING_PAGES
from interior_first_paint import preload_header_logo
from private_house_first_paint import ROUTES as PRIVATE_HOUSE_PAGES, UK_ROUTE as UK_HOUSE

LANDING_PAGES = INTERIOR_LANDING_PAGES | PRIVATE_HOUSE_PAGES | COMMERCIAL_INTERIOR_PAGES
LANDING_TOOLS_MARKER = 'data-service-lazy-agent-tools'
CONSENT_LOCALE = re.compile(
    r'  const isNotFound = document\.body\.classList\.contains\(\'not-found-page\'\);\n'
    r'  const requested = isNotFound .*?\.get\(\'lang\'\) : null;\n'
    r'  const isEnglish = isNotFound\n.*?\n'
    r"    : document\.documentElement\.lang\.toLowerCase\(\)\.startsWith\('en'\);",
    re.S,
)
CONSENT_SCRIPT = re.compile(
    r'(<script\b[^>]*\bdata-consent-inline\b[^>]*>)([\s\S]*?)(</script>)', re.I,
)
ICON = re.compile(r'<link\b[^>]*\brel="icon"[^>]*href="data:image/x-icon;base64,[^"]+"[^>]*>')
PNG_ICON = re.compile(r'<link\b[^>]*\brel="icon"[^>]*href="/assets/favicon-32\.png(?:\?v=[a-f0-9]+)?"[^>]*>')


def minify_landing_pages(output):
    from first_paint import generated_root, validate_page_inline_scripts
    from zabava_first_paint import transform_critical_payload

    output = generated_root(output)
    icon = asset_data_uri('image/png', (output / 'assets/favicon-32.png').read_bytes())
    icon_tag = f'<link rel="icon" type="image/png" sizes="32x32" href="{icon}">'
    plans = []
    for relative in sorted(LANDING_PAGES):
        page = output / relative
        if relative in COMMERCIAL_INTERIOR_PAGES and not page.is_file():
            continue
        html = page.read_text()
        english = relative.startswith('en/')
        language = 'en' if english else 'uk'
        if not re.search(rf'<html\b[^>]*\blang="{language}"', html):
            raise ValueError('Unexpected page language on ' + relative)
        markers = ('<!--email_off-->', '<!--/email_off-->')
        if any(html.count(marker) != 1 for marker in markers):
            raise ValueError('Missing public email markers on ' + relative)
        validate_page_inline_scripts(output, page, html)

        consent, = CONSENT_SCRIPT.finditer(html)
        controller, count = CONSENT_LOCALE.subn(f'  const isEnglish = {str(english).lower()};', consent[2])
        if count != 1:
            raise ValueError('Unknown consent locale logic on ' + relative)
        html = html[:consent.start(2)] + controller + html[consent.end(2):]

        if relative == UK_HOUSE:
            html = preload_header_logo(output, html, 'data-house-logo-preload', sources=1)
        replacement = icon_tag
        if relative in {'interior-design/index.html', UK_HOUSE}:
            # The shared icon is cacheable and does not participate in layout.
            version = sha256((output / 'assets/favicon-32.png').read_bytes()).hexdigest()[:12]
            replacement = icon_tag.replace(icon, f'/assets/favicon-32.png?v={version}')
        html, additional = PNG_ICON.subn('', html)
        html, count = ICON.subn(replacement, html)
        if count != 1 or additional != int(relative in INTERIOR_LANDING_PAGES):
            raise ValueError('Unexpected landing favicon links on ' + relative)
        html = transform_critical_payload(output, html, marker=LANDING_TOOLS_MARKER)

        compact = minify_fragment(html)
        if any(compact.count(marker) != 1 for marker in markers):
            raise ValueError('Minification removed a public email marker on ' + relative)
        validate_page_inline_scripts(output, page, compact)
        plans.append((page, compact))
    for page, compact in plans:
        page.write_text(compact)
    return len(plans)
