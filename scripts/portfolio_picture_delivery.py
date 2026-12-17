"""Keep the bilingual catalog images responsive while deferring their full markup."""
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

from case_minification import minify_fragment
from deferred_mobile_media import (
    CONTROLLER, FALLBACK_MARKER, PICTURE_MARKER, SCRIPT_MARKER, TRANSPARENT_PIXEL,
    _controller_tag, _prepare_picture, target_root_margin,
)
from mobile_lcp_cover_delivery import _attributes

PORTFOLIO_PROFILES = {'portfolio/index.html': 'uk', 'en/portfolio/index.html': 'en'}
# Measured annual routes with LCP risk on the first card, despite an eager
# responsive image and matching preload. EN 2024 was reviewed on December 17.
ANNUAL_CATALOG_PROFILES = {
    **{f'portfolio/{year}/index.html': 'uk' for year in range(2020, 2027)},
    **{f'en/portfolio/{year}/index.html': 'en' for year in (2020, 2021, 2023, 2024, 2026)},
}
CATALOG_FIRST_PAINT_PROFILES = PORTFOLIO_PROFILES | ANNUAL_CATALOG_PROFILES
MODULE_ATTR = 'data-portfolio-pictures'
LOADER = Path(__file__).with_name('portfolio-picture-loader.js')
GROUP = re.compile(r'(<section class="catalog-year-group" id="year-(\d{4})"[^>]*>)(.*?)(</section>)', re.S)
DEFERRED_CARD = re.compile(
    r'(<a\b[^>]*\bdata-project-id="([a-z0-9-]+)"[^>]*><div class="portfolio-card-image">)(<picture '
    + PICTURE_MARKER + r'>.*?</picture>)<noscript ' + FALLBACK_MARKER
    + r'>(<picture>.*?</picture>)</noscript>', re.S)
MODULE = re.compile(r'/assets/catalog-pictures/(\d{4})-([a-f0-9]{12})\.js\?v=\2')
SCRIPT_PREFIX = 'export default '
LOADER_MARKER = 'data-portfolio-picture-loader'


def _read_versioned(output, reference):
    url = urlsplit(reference)
    if url.scheme or url.netloc or not url.path.startswith('/assets/'):
        raise ValueError('Catalog picture assets must be local')
    path = output / url.path.lstrip('/')
    if not path.is_file() or not path.resolve().is_relative_to(output.resolve()):
        raise ValueError('Missing catalog picture asset: ' + url.path)
    body = path.read_bytes()
    digest = sha256(body).hexdigest()[:12]
    if parse_qs(url.query).get('v') != [digest]:
        raise ValueError('Incorrect catalog picture asset version: ' + reference)
    return body, digest


def _alias(output, reference, *, write):
    body, digest = _read_versioned(output, reference)
    relative = f'assets/pc/{digest}.webp'
    path = output / relative
    if write and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    if not path.is_file() or path.read_bytes() != body:
        raise ValueError('Compact catalog fallback differs from its original WebP')
    return f'/{relative}?v={digest}'


def _card_pictures(output, original, *, write):
    image, = re.findall(r'<img\b[^>]*>', original)
    attrs = _attributes(image)
    entries = [item.strip().split() for item in attrs['srcset'].split(',')]
    widths = {int(descriptor.removesuffix('w')): url for url, descriptor in entries}
    available = sorted(widths)
    compact_width = next((width for width in available if width >= 640), available[-1])
    full_width = available[-1]
    preferred_widths = sorted({compact_width, full_width})
    candidates = {width: _alias(output, widths[width], write=write) for width in preferred_widths}
    full = _alias(output, attrs['src'], write=write)
    fallback_set = ', '.join(f'{reference} {width}w' for width, reference in candidates.items())
    dimensions = f'width="{attrs["width"]}" height="{attrs["height"]}"'
    fallback = (
        f'<picture><img class="portfolio-card-cover" src="{full}" alt="{attrs["alt"]}" {dimensions} '
        f'loading="lazy" decoding="async" sizes="{attrs["sizes"]}" srcset="{fallback_set}"></picture>')
    placeholder = (f'<picture {PICTURE_MARKER}><img class="portfolio-card-cover" src="{TRANSPARENT_PIXEL}" '
                   f'alt="{attrs["alt"]}" {dimensions} loading="lazy"></picture>')
    return placeholder, fallback


def _root_margin(output, page):
    relative = page.relative_to(output).as_posix()
    if relative not in CATALOG_FIRST_PAINT_PROFILES:
        raise ValueError('Packed pictures escaped the reviewed portfolio catalogs')
    return target_root_margin('/' + relative.removesuffix('index.html'))


def _bootstrap(source, margin):
    script = _controller_tag(source, margin)
    return script.replace(f'<script {SCRIPT_MARKER}', f'<script {SCRIPT_MARKER} {LOADER_MARKER}', 1)


def _module_body(pictures):
    return SCRIPT_PREFIX + json.dumps(pictures, ensure_ascii=False, separators=(',', ':')) + ';'


def pack_portfolio_pictures(output, page, html):
    margin = _root_margin(output, page)
    count = 0

    def pack_group(match):
        nonlocal count
        opening, year, cards, closing = match.groups()
        pictures = {}

        def pack_card(card):
            nonlocal count
            lead, project, active, original = card.groups()
            if _prepare_picture(original, 'catalog') != active + f'<noscript {FALLBACK_MARKER}>' + original + '</noscript>':
                raise ValueError('Unexpected source formatting for deferred portfolio image')
            if project in pictures:
                raise ValueError('Duplicate card in catalog picture module: ' + project)
            pictures[project] = original
            count += 1
            placeholder, fallback = _card_pictures(output, original, write=True)
            return lead + placeholder + f'<noscript {FALLBACK_MARKER}>' + fallback + '</noscript>'

        body = DEFERRED_CARD.sub(pack_card, cards)
        if not pictures:
            return match[0]
        payload = _module_body(pictures)
        digest = sha256(payload.encode()).hexdigest()[:12]
        path = output / 'assets' / 'catalog-pictures' / f'{year}-{digest}.js'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload)
        return opening[:-1] + f' {MODULE_ATTR}="/assets/catalog-pictures/{year}-{digest}.js?v={digest}">' + body + closing

    packed = GROUP.sub(pack_group, html)
    if not count or count != html.count(f'<noscript {FALLBACK_MARKER}>'):
        raise ValueError('Incomplete portfolio picture coverage')
    source = _controller_tag(CONTROLLER.read_text(), margin)
    if packed.count(source) != 1:
        raise ValueError('Unrecognized portfolio picture controller')
    return packed.replace(source, _bootstrap(LOADER.read_text(), margin), 1)


def expand_portfolio_pictures(output, page, html):
    """Restore the exact original responsive tags for the artifact validators."""
    if LOADER_MARKER not in html:
        return html
    margin = _root_margin(output, page)
    packed_script = minify_fragment(_bootstrap(LOADER.read_text(), margin))
    if html.count(packed_script) != 1:
        raise ValueError('Unexpected compiled catalog picture loader')

    def expand_group(match):
        opening, year, cards, closing = match.groups()
        reference = _attributes(opening).get(MODULE_ATTR)
        if not reference:
            if PICTURE_MARKER in cards:
                raise ValueError('Deferred portfolio group has no picture module')
            return match[0]
        module = MODULE.fullmatch(reference)
        if not module or module[1] != year:
            raise ValueError('Unexpected year for portfolio picture module')
        body, _ = _read_versioned(output, reference)
        source = body.decode()
        if not source.startswith(SCRIPT_PREFIX) or not source.endswith(';'):
            raise ValueError('Invalid portfolio picture module')
        pictures = json.loads(source[len(SCRIPT_PREFIX):-1])
        remaining = set(pictures)

        def expand_card(card):
            lead, project, active, fallback = card.groups()
            if project not in remaining:
                raise ValueError('Missing or repeated portfolio picture entry')
            original = pictures[project]
            expected, no_js = _card_pictures(output, original, write=False)
            if active != expected or fallback != no_js:
                raise ValueError('Compact catalog markup changed its picture or fallback')
            remaining.remove(project)
            return lead + _prepare_picture(original, 'catalog')

        expanded = DEFERRED_CARD.sub(expand_card, cards)
        if remaining:
            raise ValueError('Unused portfolio picture module entries')
        return opening + expanded + closing

    expanded = GROUP.sub(expand_group, html)
    return expanded.replace(packed_script, _controller_tag(CONTROLLER.read_text(), margin), 1)
