"""Inline the reviewed first-paint assets on the two house service pages."""
from base64 import b64encode
from html import unescape
from io import BytesIO
from pathlib import Path
import re

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image

ROUTES = frozenset({
    'private-house-architecture/index.html',
    'en/private-house-architecture/index.html',
})
COVER = 'assets/responsive/case-cover/portfolio/shingle-house-pidriasne/house-garden-day-768.avif'
LOGO = 'assets/responsive/piskor-logo.webp'
FAVICON = 'assets/favicon.ico'


def data_url(mime, content):
    return f'data:{mime};base64,' + b64encode(content).decode('ascii')


def replace_once(html, original, replacement, route):
    if html.count(original) != 1:
        raise ValueError(f'Expected one {original} in {route}')
    return html.replace(original, replacement, 1)


def unicode_ranges(unicodes):
    ranges = []
    for codepoint in sorted(unicodes):
        if ranges and codepoint == ranges[-1][1] + 1:
            ranges[-1][1] = codepoint
        else:
            ranges.append([codepoint, codepoint])
    return ','.join(f'U+{start:x}' + (f'-{end:x}' if start != end else '')
                    for start, end in ranges)


def inline_fonts(output, html, route):
    text = unescape(html)
    characters = set(map(ord, text + text.upper()))
    for weight, style in ((300, 'light'), (400, 'regular')):
        fallback = f'assets/fonts/roboto-{style}-subset.woff2'
        original = (f"@font-face{{font-family:Roboto;src:url('/{fallback}') format('woff2');"
                    f"font-weight:{weight};font-display:swap}}")
        with TTFont(output / fallback) as font:
            fallback_characters = set(font.getBestCmap())
        with TTFont(output / f'assets/roboto-{style}.woff2', recalcTimestamp=False) as font:
            included = characters.intersection(font.getBestCmap(), fallback_characters)
            options = subset.Options()
            options.flavor = 'woff2'
            options.hinting = False
            options.layout_features = ['*']
            subsetter = subset.Subsetter(options=options)
            subsetter.populate(unicodes=sorted(included))
            subsetter.subset(font)
            font.flavor = 'woff2'
            buffer = BytesIO()
            font.save(buffer)
        inline = data_url('font/woff2', buffer.getvalue())
        critical_css = (f"@font-face{{font-family:Roboto;src:url('{inline}') format('woff2');"
                        f"font-weight:{weight};font-display:swap;unicode-range:{unicode_ranges(included)}}}")
        remaining = fallback_characters - included
        fallback_css = original[:-1] + f';unicode-range:{unicode_ranges(remaining)}}}' if remaining else ''
        html = replace_once(html, original, critical_css + fallback_css, route)
    return html


def inline_private_house_assets(output):
    output = Path(output)
    if not (output / '.nojekyll').is_file():
        raise ValueError('Only a generated Pages artifact may be prepared')
    with Image.open(output / COVER) as cover:
        if cover.width != 768:
            raise ValueError('House cover must retain its reviewed 768px candidate')
    cover_url = data_url('image/avif', (output / COVER).read_bytes())
    logo_url = data_url('image/webp', (output / LOGO).read_bytes())
    favicon_url = data_url('image/x-icon', (output / FAVICON).read_bytes())
    mobile = re.compile(r'<source type="image/avif" media="\(max-width: 700px\)"[^>]*>')
    candidate = '/' + COVER + ' 768w'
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
        page.write_text(inline_fonts(output, html, route))
    return len(ROUTES)
