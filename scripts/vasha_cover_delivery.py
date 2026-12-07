"""Fit the English Vasha Terasa mobile cover to its existing visible crop."""
from base64 import b64decode
from html import unescape
from io import BytesIO
from pathlib import Path
import re
from urllib.parse import urlsplit

from PIL import Image

from agent_catalog import Document
from critical_roboto import asset_data_uri, consent_copy, critical_characters, inline_critical_roboto
from first_paint import generated_root
from interior_first_paint import embed_critical_asset
from mobile_lcp_cover_delivery import _attributes, _cover_tags, _replace_attribute


ROUTE = Path('en/portfolio/2021/vasha-terasa-showroom/index.html')
COVER_MEDIA = '(width <= 420px) and (resolution <= 1.75dppx)'
ORIGINAL_MEDIA = '(width <= 700px) and ((width > 420px) or (resolution > 1.75dppx))'
COVER_SIZE = (672, 544)
COVER_SIZES = '89vw'
COVER_MARKER = 'data-vasha-compact-cover'
MAX_BYTES = 12_000
GEOMETRY = '.project-cover img{width:100%;height:min(72vw,730px);object-fit:cover;object-position:center 58%}'
LOGO = 'assets/responsive/piskor-logo.webp'
FAVICON_PNG = 'assets/favicon-32.png'
FAVICON_ICO = re.compile(r'(<link rel="icon" href="/assets/favicon\.ico\?v=[a-f0-9]+" sizes="any")>')
DESKTOP_ICON_MEDIA = '(min-width: 701px)'
VIEWPORT = re.compile(r'<meta name="viewport"[^>]*>')
FONT_URI = re.compile(r'data:font/woff2;base64,[A-Za-z0-9+/=]+')


def _compact_cover(output, image):
    # At 420px the shared frame is 372 × 302.4 CSS px. Keep the full source
    # height and the centered horizontal crop that covers it at up to 1.75 DPR.
    reference = urlsplit(_attributes(image)['src']).path
    if reference != '/assets/portfolio/vasha-terasa-showroom/vasha-terasa-hall-01-1440.webp':
        raise ValueError('Vasha Terasa cover source has changed')
    with Image.open(output / reference.lstrip('/')) as original:
        width, height = original.size
        crop_width = round(height * COVER_SIZE[0] / COVER_SIZE[1])
        margin = (width - crop_width) // 2
        if margin <= 0 or height < COVER_SIZE[1]:
            raise ValueError('Vasha Terasa cover cannot supply its existing mobile crop')
        bounds = (margin, 0, width - margin, height)
        frame = original.convert('RGB').crop(bounds).resize(COVER_SIZE, Image.Resampling.LANCZOS)
    payload = BytesIO()
    frame.save(payload, 'AVIF', quality=34, speed=1, max_threads=1)
    encoded = payload.getvalue()
    if len(encoded) > MAX_BYTES:
        raise ValueError('Vasha Terasa compact cover exceeded its byte budget')
    return encoded


def optimize_vasha_first_paint(output):
    output = generated_root(output)
    page = output / ROUTE
    html = page.read_text()
    _, source, image, preload, _ = _cover_tags(html)
    if (GEOMETRY not in html or
            _attributes(source).get('media') != '(max-width: 700px)' or
            _attributes(preload).get('media') != '(max-width: 700px)'):
        raise ValueError('Vasha Terasa cover no longer matches its reviewed frame or breakpoint')

    encoded = _compact_cover(output, image)
    uri = asset_data_uri('image/avif', encoded)
    compact = (f'<source type="image/avif" media="{COVER_MEDIA}" '
               f'srcset="{uri} {COVER_SIZE[0]}w" sizes="{COVER_SIZES}" {COVER_MARKER}>')
    # The original candidates stay first for their media range so the standard
    # responsive preload and fallback checks continue to use the same pair.
    html = html.replace(source, _replace_attribute(source, 'media', ORIGINAL_MEDIA) + compact, 1)
    html = html.replace(preload, _replace_attribute(preload, 'media', ORIGINAL_MEDIA), 1)
    html = html.replace(image, image[:-1] + ' decoding="sync">', 1)
    controller = (output / 'analytics-consent.js').read_text()
    document = Document(html).root
    headings = document.find(lambda node: node.tag == 'h3')
    labels = document.find(lambda node: node.has_class('eyebrow'))
    title = consent_copy(controller, 'en', has_notice=False)['title']
    # These labels and headings use the existing 400 master. Keep a
    # complementary face for any other glyphs and the full 300 coverage.
    regular = set(map(ord, ' '.join([
        title, *(node.text() for node in headings), *(node.text().upper() for node in labels),
    ])))
    characters = critical_characters(html, controller, 'en', has_notice=False)
    html, font, _, _ = inline_critical_roboto(output, html, characters, regular_characters=regular)
    # Keep the existing image pixels and make the mobile logo and tab icon
    # available with the document. A late standalone request for either can
    # occupy a connection that the browser needs during the first render.
    html = embed_critical_asset(html, 'source', 'srcset', LOGO, 'image/webp', output, 2)
    html = embed_critical_asset(html, 'link', 'href', FAVICON_PNG, 'image/png', output, 1)
    html, icons = FAVICON_ICO.subn(lambda tag: f'{tag[1]} media="{DESKTOP_ICON_MEDIA}">', html)
    # Use the exact URL shared by both scoped Roboto faces. This starts font
    # loading before layout can fall back to another font and lay out again.
    hint = (f'<link rel="preload" as="font" type="font/woff2" crossorigin '
            f'href="{asset_data_uri("font/woff2", font)}">')
    html, viewports = VIEWPORT.subn(lambda tag: tag[0] + hint, html)
    if icons != 1 or viewports != 1:
        raise ValueError('Vasha Terasa is missing its desktop icon or viewport')
    page.write_text(html)
    return len(encoded)


def validate_vasha_cover(output, page, html):
    if page.relative_to(output) != ROUTE:
        if COVER_MARKER in html:
            raise ValueError('Vasha Terasa compact cover was applied outside the English case')
        return

    picture, source, image, preload, _ = _cover_tags(html)
    compact, = re.findall(r'<source[^>]*\b' + COVER_MARKER + r'\b[^>]*>', picture)
    attrs = _attributes(compact)
    if (attrs.get('media') != COVER_MEDIA or attrs.get('sizes') != COVER_SIZES or
            attrs.get('type') != 'image/avif' or
            any(unescape(_attributes(tag).get('media', '')) != ORIGINAL_MEDIA for tag in (source, preload)) or
            _attributes(image).get('decoding') != 'sync' or GEOMETRY not in html):
        raise ValueError('Vasha Terasa responsive cover or preload changed')
    uri, width = attrs['srcset'].split()
    mime, data = uri.split(',', 1)
    encoded = b64decode(data, validate=True)
    if mime != 'data:image/avif;base64' or width != f'{COVER_SIZE[0]}w' or len(encoded) > MAX_BYTES:
        raise ValueError('Vasha Terasa inline cover has an unexpected descriptor or payload')
    with Image.open(BytesIO(encoded)) as cover:
        if cover.format != 'AVIF' or cover.size != COVER_SIZE:
            raise ValueError('Vasha Terasa inline cover has unexpected dimensions')
        cover.verify()
    logos = re.findall(r'<source\b[^>]*\bsrcset="(data:image/webp;base64,[^"]+)"', html)
    inline_logo = asset_data_uri('image/webp', (output / LOGO).read_bytes())
    if logos != [inline_logo, inline_logo]:
        raise ValueError('Vasha Terasa logo differs from the original asset')
    metadata = Document(html).root
    icons = metadata.find(lambda node: node.tag == 'link' and node.attrs.get('rel') == 'icon')
    inline_png = asset_data_uri('image/png', (output / FAVICON_PNG).read_bytes())
    if (not any(icon.attrs.get('href') == inline_png and icon.attrs.get('sizes') == '32x32' for icon in icons) or
            not any(urlsplit(icon.attrs.get('href', '')).path == '/assets/favicon.ico' and
                    icon.attrs.get('media') == DESKTOP_ICON_MEDIA for icon in icons)):
        raise ValueError('Vasha Terasa is missing its original mobile or desktop icon')
    fonts = metadata.find(lambda node: node.tag == 'link' and
                          node.attrs.get('rel') == 'preload' and node.attrs.get('as') == 'font')
    faces = FONT_URI.findall(''.join(re.findall(r'<style\b[^>]*>(.*?)</style>', html, re.S)))
    if (len(fonts) != 1 or len(faces) != 2 or set(faces) != {fonts[0].attrs.get('href')} or
            'crossorigin' not in fonts[0].attrs or VIEWPORT.search(html).end() > html.index(faces[0])):
        raise ValueError('Vasha Terasa font preload does not match both inline Roboto faces')
