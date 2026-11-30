"""Inline the reviewed first-paint assets on the two house service pages."""
from pathlib import Path
import re

from PIL import Image

from critical_roboto import asset_data_uri, critical_characters, inline_critical_roboto

ROUTES = frozenset({
    'private-house-architecture/index.html',
    'en/private-house-architecture/index.html',
})
COVER = 'assets/responsive/case-cover/portfolio/shingle-house-pidriasne/house-garden-day-768.avif'
LOGO = 'assets/responsive/piskor-logo.webp'
FAVICON = 'assets/favicon.ico'


def replace_once(html, original, replacement, route):
    if html.count(original) != 1:
        raise ValueError(f'Expected one {original} in {route}')
    return html.replace(original, replacement, 1)


def inline_private_house_assets(output):
    output = Path(output)
    if not (output / '.nojekyll').is_file():
        raise ValueError('Only a generated Pages artifact may be prepared')
    with Image.open(output / COVER) as cover:
        if cover.width != 768:
            raise ValueError('House cover must retain its reviewed 768px candidate')
    cover_url = asset_data_uri('image/avif', (output / COVER).read_bytes())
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
        html = replace_once(html, matches[0], matches[0].replace(candidate, cover_url + ' 768w'), route)
        html = replace_once(html, f'<source type="image/webp" srcset="/{LOGO}">',
                            f'<source type="image/webp" srcset="{logo_url}">', route)
        html = replace_once(html, f'<link rel="icon" href="/{FAVICON}" sizes="any">',
                            f'<link rel="icon" href="{favicon_url}" sizes="any">', route)
        lang = 'en' if route.startswith('en/') else 'uk'
        characters = critical_characters(html, controller, lang, has_notice=False)
        font_html, _, _, _ = inline_critical_roboto(output, html, characters)
        page.write_text(font_html)
    return len(ROUTES)
