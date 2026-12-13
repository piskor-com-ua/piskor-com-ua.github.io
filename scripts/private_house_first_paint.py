"""Inline the reviewed first-paint assets on the two house service pages."""
from pathlib import Path
import re

from agent_catalog import Document
from critical_roboto import asset_data_uri, consent_copy, critical_characters, inline_critical_roboto
from landing_cover import compact_inline_cover

UK_ROUTE = 'private-house-architecture/index.html'
ROUTES = frozenset({
    UK_ROUTE,
    'en/private-house-architecture/index.html',
})
COVER = 'assets/responsive/case-cover/portfolio/shingle-house-pidriasne/house-garden-day-768.avif'
LOGO = 'assets/responsive/piskor-logo.webp'
FAVICON = 'assets/favicon.ico'
COVER_SOURCE = 'assets/portfolio/shingle-house-pidriasne/house-garden-day-2200.webp'


def replace_once(html, original, replacement, route):
    if html.count(original) != 1:
        raise ValueError(f'Expected one {original} in {route}')
    return html.replace(original, replacement, 1)


def inline_private_house_assets(output):
    output = Path(output)
    if not (output / '.nojekyll').is_file():
        raise ValueError('Only a generated Pages artifact may be prepared')
    cover_url = asset_data_uri('image/avif', compact_inline_cover(output / COVER_SOURCE, output / COVER, quality=30))
    logo_url = asset_data_uri('image/webp', (output / LOGO).read_bytes())
    favicon_url = asset_data_uri('image/x-icon', (output / FAVICON).read_bytes())
    mobile = re.compile(r'<source type="image/avif" media="\(max-width: 700px\)"[^>]*>')
    candidate = '/' + COVER + ' 768w'
    controller = (output / 'analytics-consent.js').read_text()
    for route in sorted(ROUTES):
        page = output / route
        html = page.read_text()
        matches = [source for source in mobile.findall(html) if candidate in source]
        if len(matches) != 1:
            raise ValueError(f'Expected the reviewed mobile cover in {route}')
        mobile_source = matches[0].replace(candidate, cover_url + ' 768w')
        html = replace_once(html, matches[0], mobile_source, route)
        html = replace_once(html, f'<source type="image/webp" srcset="/{LOGO}">',
                            f'<source type="image/webp" srcset="{logo_url}">', route)
        html = replace_once(html, f'<link rel="icon" href="/{FAVICON}" sizes="any">',
                            f'<link rel="icon" href="{favicon_url}" sizes="any">', route)
        lang = 'en' if route.startswith('en/') else 'uk'
        characters = critical_characters(html, controller, lang, has_notice=False)
        regular_characters = None
        if route == UK_ROUTE:
            # The buttons and consent title use the regular face. Keep the full
            # light subset and leave the exact original regular face as fallback.
            buttons = Document(html).root.find(lambda node: node.has_class('house-button'))
            title = consent_copy(controller, lang, has_notice=False)['title']
            regular_characters = set(map(ord, ' '.join([title, *(button.text() for button in buttons)])))
        font_html, font, _, _ = inline_critical_roboto(output, html, characters,
                                                       regular_characters=regular_characters)
        if route == UK_ROUTE:
            # Start decoding the same inline font before the initial layout.
            viewport, = re.findall(r'<meta name="viewport"[^>]*>', font_html)
            (srcset, sizes), = re.findall(r'\bsrcset="([^"]+)"\s+sizes="([^"]+)"', mobile_source)
            cover_preload = ('<link rel="preload" as="image" type="image/avif" fetchpriority="high" '
                             f'media="(max-width: 700px)" imagesrcset="{srcset}" imagesizes="{sizes}">')
            font_preload = (f'<link rel="preload" as="font" type="font/woff2" '
                            f'href="{asset_data_uri("font/woff2", font)}" crossorigin fetchpriority="high">')
            font_html = replace_once(font_html, viewport, viewport + cover_preload + font_preload, route)
        page.write_text(font_html)
    return len(ROUTES)
