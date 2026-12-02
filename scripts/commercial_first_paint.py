"""Deliver the first render of the bilingual commercial interior landings."""
from io import BytesIO
import re

from PIL import Image, ImageOps

from agent_catalog import Document
from critical_roboto import asset_data_uri, consent_copy, critical_characters, inline_critical_roboto
from first_paint import generated_root
from interior_consent import COMMERCIAL_INTERIOR_PAGES, HERO_CONSENT_SELECTORS, interior_consent
from interior_first_paint import embed_critical_asset

HERO_SOURCE = 'assets/portfolio/marko-luxe-restaurant-lviv/hall-012-2200.webp'
HERO_AVIF = '/assets/responsive/case-cover/portfolio/marko-luxe-restaurant-lviv/hall-012-'
HERO_RESPONSIVE = 'assets/responsive/commercial-hero/marko-luxe-restaurant-lviv'
MOBILE_SIZES = 'calc(100vw - max(40px, 9vw))'
MOBILE_MEDIA = '(max-width: 700px)'
DESKTOP_MEDIA = '(width > 700px)'
INLINE_WIDTH = 656
MOBILE_CROP_GUARD = '.house-hero img{aspect-ratio:1.35}'


def _encode_cover(crop, width, *, quality, speed):
    height = round(crop.height * width / crop.width)
    frame = crop.resize((width, height), Image.Resampling.LANCZOS)
    payload = BytesIO()
    frame.save(payload, 'AVIF', quality=quality, speed=speed, max_threads=1)
    return payload.getvalue()


def _mobile_cover(output):
    with Image.open(output / HERO_SOURCE) as source:
        pixels = ImageOps.exif_transpose(source).convert('RGB')

    # The existing mobile figure is centered with object-fit: cover and a
    # 1.35 aspect ratio. Encode exactly that visible part of the same master.
    width = round(pixels.height * 1.35)
    left = (pixels.width - width) // 2
    if left <= 0 or width <= 1440:
        raise ValueError('Unexpected commercial landing cover geometry')
    crop = pixels.crop((left, 0, left + width, pixels.height))
    wider_candidates = []
    files = []
    for size in (832, 1080, 1440, width):
        path = f'{HERO_RESPONSIVE}/hall-012-{size}.avif'
        files.append((output / path, _encode_cover(crop, size, quality=50, speed=6)))
        wider_candidates.append(f'/{path} {size}w')

    sources = {}
    for language, quality in {'uk': 25, 'en': 36}.items():
        inline = asset_data_uri('image/avif', _encode_cover(crop, INLINE_WIDTH, quality=quality, speed=1))
        candidates = ', '.join([f'{inline} {INLINE_WIDTH}w', *wider_candidates])
        sources[language] = (f'<source type="image/avif" media="{MOBILE_MEDIA}" sizes="{MOBILE_SIZES}" '
                             f'width="{width}" height="{crop.height}" srcset="{candidates}">')
    return sources, files


def _with_mobile_cover(html, mobile_source):
    cover, = re.finditer(r'<source\b[^>]*\bsrcset="' + re.escape(HERO_AVIF) + r'[^"]+"[^>]*>', html)
    preload, = re.finditer(r'<link\b[^>]*\bimagesrcset="' + re.escape(HERO_AVIF) + r'[^"]+"[^>]*>', html)
    source_sizes = re.search(r'\bsizes="([^"]+)"', cover[0])
    preload_sizes = re.search(r'\bimagesizes="([^"]+)"', preload[0])
    if (not source_sizes or not preload_sizes or source_sizes[1] != preload_sizes[1]
            or MOBILE_CROP_GUARD not in html):
        raise ValueError('Commercial landing cover no longer matches its reviewed layout')
    if 'media=' in preload[0] or 'media=' in cover[0]:
        raise ValueError('Commercial landing cover discovery is already scoped')
    html = html.replace(cover[0], mobile_source + cover[0], 1)
    return html.replace(preload[0], preload[0][:-1] + f' media="{DESKTOP_MEDIA}">', 1)


def _regular_characters(html, consent, language):
    root = Document(html).root
    labels = root.find(lambda node: node.tag == 'strong' or (
        node.tag == 'a' and node.has_class('contact-button')))
    title = consent_copy(consent, language)['title']
    return set(map(ord, ' '.join([title, *(node.text() for node in labels)])))


def optimize_commercial_landings(output):
    output = generated_root(output)
    routes = [route for route in sorted(COMMERCIAL_INTERIOR_PAGES) if (output / route).is_file()]
    if not routes:
        return 0
    if len(routes) != len(COMMERCIAL_INTERIOR_PAGES):
        raise ValueError('Commercial interiors require both language versions')
    mobile_sources, files = _mobile_cover(output)
    controller = (output / 'analytics-consent.js').read_text()
    pages = []
    for route in routes:
        page = output / route
        html = page.read_text()
        language = 'en' if route.startswith('en/') else 'uk'
        consent = interior_consent(controller, HERO_CONSENT_SELECTORS[route])
        characters = critical_characters(html, consent, language)
        regular_characters = _regular_characters(html, consent, language) if language == 'uk' else None
        html, _, _, _ = inline_critical_roboto(output, html, characters, regular_characters=regular_characters)
        if language == 'en':
            html = embed_critical_asset(html, 'source', 'srcset', 'assets/responsive/piskor-logo.webp',
                                        'image/webp', output, 1)
        html = embed_critical_asset(html, 'link', 'href', 'assets/favicon.ico', 'image/x-icon', output, 1)
        pages.append((page, _with_mobile_cover(html, mobile_sources[language])))
    for path, payload in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    for page, html in pages:
        page.write_text(html)
    return len(pages)
