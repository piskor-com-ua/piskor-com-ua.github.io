"""Build route-scoped first-paint profiles for the bilingual portfolio catalogs."""
from hashlib import sha256
from html import unescape
from io import BytesIO
from pathlib import Path
import re
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from case_minification import minify_fragment
from catalog_css import catalog_classes, prune_catalog_css
from critical_roboto import MOBILE_ARROW, asset_data_uri, consent_copy, critical_characters, inline_critical_roboto
from deferred_mobile_media import SCRIPT_MARKER
from first_paint import SCOPED_ANNUAL_CATALOGS, _scoped_style_classes, generated_root, validate_page_inline_scripts
from interior_first_paint import embed_critical_asset
from landing_minification import CONSENT_LOCALE, CONSENT_SCRIPT
from mobile_lcp_cover_delivery import _attributes, _catalog_cover_tags, _replace_attribute
from portfolio_picture_delivery import ANNUAL_CATALOG_PROFILES, GROUP, PORTFOLIO_PROFILES, pack_portfolio_pictures
from zabava_first_paint import transform_critical_payload

PORTFOLIO_TOOLS_MARKER = 'data-portfolio-lazy-agent-tools'
COVER_MARKER = 'data-portfolio-compact-cover'
COMPACT_MEDIA = '(width <= 420px) and (resolution <= 1.75dppx)'
EXTERNAL_MEDIA = '(width <= 700px) and ((width > 420px) or (resolution > 1.75dppx))'
AVIF_TYPE = 'image/avif'
COVER_DIRECTORY = 'assets/responsive/case-cover/catalog/compact'
WIDTH = 640
ASPECT = 1.42
QUALITY = 38
PREVIOUS_UK_COVER_QUALITY = 26
MAIN_COVER_QUALITY = 23
MAX_COVER_BYTES = 12_000
ANNUAL_MAX_COVER_BYTES = 16_384
LOGO = 'assets/responsive/piskor-logo.webp'
LOGO_PRELOAD_MARKER = 'data-portfolio-logo-preload'
# The lead card already has a high-priority cover. Keep the same containment
# and focus outline while laying it out on the first pass, even below the fold.
FIRST_CARD_LAYOUT = (
    '@media screen and (max-width:700px){'
    '.catalog-year-group:first-child article:first-of-type .portfolio-card'
    '{content-visibility:visible;contain:layout style paint}}'
)
UK_CATALOG = 'portfolio/index.html'
EN_CATALOG = 'en/portfolio/index.html'
EN_2024 = 'en/portfolio/2024/index.html'
UK_2026 = 'portfolio/2026/index.html'
# These archives have larger first-screen payloads. Keep the same 640px
# crop and original high-density candidates, and retain the previous AVIF.
ANNUAL_COVER_QUALITY = {
    'portfolio/2020/index.html': 30,
    'portfolio/2021/index.html': 30,
    EN_2024: 32,
}
# Old cached documents still reference these content-addressed URLs.
RETAINED_CATALOG_ASSETS = {
    'assets/fonts/catalog-en-2024-critical-ee2c659992f4.woff2': 'retained-fonts',
    'assets/catalog-en-2024-lazy-agent-bbead98c51eb.js': 'retained-agent-scripts',
}


def retain_catalog_assets(output):
    for relative, archive in RETAINED_CATALOG_ASSETS.items():
        target = output / relative
        body = (Path(__file__).with_name(archive) / target.name).read_bytes()
        if target.stem.rsplit('-', 1)[-1] != sha256(body).hexdigest()[:12]:
            raise ValueError(f'Archived catalog asset hash mismatch: {target.name}')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)


def _mobile_cover(output, html, image, *, quality, max_bytes):
    # This is the existing rendered center crop. The original portrait, all
    # larger candidates, and the searchable WebP fallback are still in HTML.
    if ('.portfolio-card-image{overflow:hidden;aspect-ratio:1.42}' not in html or
            '.portfolio-card-image img{width:100%;height:100%;object-fit:cover;' not in html):
        raise ValueError('Portfolio card crop no longer matches its shared CSS')
    candidates = [candidate.strip().split() for candidate in _attributes(image)['srcset'].split(',')]
    reference, _ = max(candidates, key=lambda candidate: int(candidate[1].removesuffix('w')))
    url = urlsplit(reference)
    if url.scheme or url.netloc or not url.path.startswith(('/assets/portfolio/', '/assets/responsive/portfolio/')):
        raise ValueError('Portfolio cover has an unexpected original')
    with Image.open(output / url.path.lstrip('/')) as original:
        pixels = ImageOps.exif_transpose(original).convert('RGB')
    crop_width = min(pixels.width, round(pixels.height * ASPECT))
    crop_height = min(pixels.height, round(pixels.width / ASPECT))
    if crop_width < WIDTH:
        raise ValueError('Portfolio cover would need upscaling')
    left = (pixels.width - crop_width) // 2
    top = (pixels.height - crop_height) // 2
    crop = pixels.crop((left, top, left + crop_width, top + crop_height))
    mobile = crop.resize((WIDTH, round(WIDTH / ASPECT)), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    mobile.save(buffer, 'AVIF', quality=quality, speed=1, max_threads=1)
    payload = buffer.getvalue()
    if len(payload) > max_bytes:
        raise ValueError('Portfolio mobile AVIF exceeded its reviewed byte budget')
    return payload


def _preload_catalog_font(html, font, cover_preload):
    """Start decoding the shared subset before the first layout."""
    inline = asset_data_uri('font/woff2', font)
    if html.count(inline) != 2 or not cover_preload or html.count(cover_preload) != 1:
        raise ValueError('Expected the catalog cover preload and two Roboto faces')
    hint = f'<link rel="preload" as="font" type="font/woff2" crossorigin href="{inline}">'
    return html.replace(cover_preload, cover_preload + hint, 1)


def _preload_uk_catalog_font(output, html, font, cover_preload):
    """Keep the versioned file available to cached Ukrainian HTML."""
    updated = _preload_catalog_font(html, font, cover_preload)
    digest = sha256(font).hexdigest()[:12]
    path = f'assets/fonts/catalog-uk-critical-{digest}.woff2'
    target = output / path
    if target.exists() and target.read_bytes() != font:
        raise ValueError('Ukrainian catalog font hash collision')
    target.write_bytes(font)
    return updated


def _optimize_catalog(output, page, language, *, annual=False):
    html = page.read_text()
    validate_page_inline_scripts(output, page, html)
    # A known controller inventory is a prerequisite for route-scoped CSS.
    relative = page.relative_to(output).as_posix()
    scoped = (not annual or relative == EN_2024) and _scoped_style_classes(output, page) is not None
    source, image, preload = _catalog_cover_tags(html)
    original = _attributes(source)
    if original.get('media') != '(max-width: 700px)' or _attributes(preload).get('media') != original['media']:
        raise ValueError('Portfolio mobile and desktop candidate breakpoints changed')
    previous_quality = PREVIOUS_UK_COVER_QUALITY if language == 'uk' and not annual else QUALITY
    quality = ANNUAL_COVER_QUALITY.get(relative, QUALITY) if annual else MAIN_COVER_QUALITY
    max_bytes = ANNUAL_MAX_COVER_BYTES if annual else MAX_COVER_BYTES
    # Retain the previous content-addressed AVIF for cached pages.
    for q in dict.fromkeys((previous_quality, quality)):
        cover = _mobile_cover(output, html, image, quality=q, max_bytes=max_bytes)
        digest = sha256(cover).hexdigest()[:12]
        target = output / COVER_DIRECTORY / f'{digest}.avif'
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() != cover:
            raise ValueError('Portfolio compact cover hash collision')
        target.write_bytes(cover)
    # The full Ukrainian catalog can send its title, consent and card text
    # sooner when the already-published compact AVIF loads in parallel.
    compact_preload = ''
    if relative == UK_CATALOG:
        uri = f'/{COVER_DIRECTORY}/{digest}.avif?v={digest}'
        compact_preload = (f'<link rel="preload" as="image" type="{AVIF_TYPE}" media="{COMPACT_MEDIA}" '
                           f'href="{uri}" fetchpriority="high" data-portfolio-compact-preload>')
    else:
        uri = asset_data_uri(AVIF_TYPE, cover)
    compact_source = (f'<source type="{AVIF_TYPE}" media="{COMPACT_MEDIA}" sizes="{original["sizes"]}" '
                      f'srcset="{uri} {WIDTH}w" {COVER_MARKER}>')
    html = html.replace(source, compact_source + _replace_attribute(source, 'media', EXTERNAL_MEDIA), 1)
    external_preload = _replace_attribute(preload, 'media', EXTERNAL_MEDIA)
    html = html.replace(preload, compact_preload + external_preload, 1)
    html = html.replace(image, _replace_attribute(image, 'decoding', 'sync'), 1)

    controller = (output / 'analytics-consent.js').read_text()
    # The first year's cards and the consent banner can enter layout before
    # the first paint. The complementary original fonts cover later years.
    font_scope = html
    if language == 'uk' and not annual:
        first = GROUP.search(html)
        if not first:
            raise ValueError('Missing first Ukrainian portfolio year')
        font_scope = html[:first.end()]
    if relative == UK_CATALOG or relative in SCOPED_ANNUAL_CATALOGS:
        # Apply the year label's CSS casing to the font input only. This avoids
        # pulling uppercase versions of unrelated body glyphs into Roboto.
        font_scope, labels = re.subn(r'(<span class="catalog-years-label">)([^<]+)',
                                    lambda match: match[1] + match[2].upper(), font_scope)
        font_scope, rules = re.subn(r'(\.catalog-years-label\{[^{}]*?)text-transform:uppercase;?',
                                   r'\1', font_scope)
        if labels != 1 or rules != 1:
            raise ValueError('Unexpected casing for the portfolio year label')
    eyebrows = re.findall(r'<p class="eyebrow [^"]*">([^<]+)</p>', font_scope)
    title = consent_copy(controller, language, has_notice=False)['title']
    regular = set(map(ord, unescape(' '.join(eyebrows).upper()) + ' ' + title))
    text = critical_characters(font_scope, controller, language, has_notice=False)
    html, font, _, _ = inline_critical_roboto(output, html, text, regular_characters=regular)
    if relative == UK_CATALOG:
        html = _preload_uk_catalog_font(output, html, font, compact_preload)
    elif relative == EN_2024:
        html = _preload_catalog_font(html, font, external_preload)
    # Both logo pictures must use the same lossless source.
    logo = f'/{LOGO}?v={sha256((output / LOGO).read_bytes()).hexdigest()[:12]}'
    if html.count(f'srcset="{logo}"') != 2:
        raise ValueError('Portfolio logo sources do not match the versioned asset')
    # Keep Chromium from promoting either logo element above the large cover.
    logo_image = r'(<img\b[^>]*\bsrc="/assets/piskor-logo\.png\?v=[a-f0-9]+"[^>]*)(>)'
    html, logos = re.subn(logo_image, r'\1 fetchpriority="low"\2', html)
    if logos != 2:
        raise ValueError('Unexpected number of portfolio logo images')
    if relative == UK_CATALOG:
        # Keep the first card as the only image request on a small phone.
        inline_logo = asset_data_uri('image/webp', (output / LOGO).read_bytes())
        html = html.replace(f'srcset="{logo}"', f'srcset="{inline_logo}"')
    else:
        logo_preload = (f'<link rel="preload" as="image" href="{logo}" type="image/webp" fetchpriority="low" '
                        f'{LOGO_PRELOAD_MARKER}>')
        html = html.replace('<style data-catalog-styles', logo_preload + '<style data-catalog-styles', 1)
    icon = r'<link rel="icon" href="/assets/favicon\.ico\?v=[a-f0-9]+" sizes="any">'
    html, count = re.subn(icon, '', html)
    if count != 1:
        raise ValueError('Unexpected portfolio favicon markup')
    if relative == EN_CATALOG or (annual and relative != EN_2024):
        # Preserve the icon without a separate request during the first paint.
        html = embed_critical_asset(html, 'link', 'href', 'assets/favicon-32.png', 'image/png', output, 1)
    if not annual or SCRIPT_MARKER in html:
        html = pack_portfolio_pictures(output, page, html)

    script, = CONSENT_SCRIPT.finditer(html)
    is_english = str(language == 'en').lower()
    consent, count = CONSENT_LOCALE.subn(f'  const isEnglish = {is_english};', script[2])
    if count != 1:
        raise ValueError('Portfolio consent locale logic changed')
    html = html[:script.start(2)] + consent + html[script.end(2):]
    html = transform_critical_payload(output, html, marker=PORTFOLIO_TOOLS_MARKER)

    # The shared aspect ratio already reserves each image frame. Skip rendering
    # offscreen pictures without estimating card heights or delaying the LCP cover.
    # The contact and footer retain their existing offscreen layout policy.
    html = html.replace('</style>',
                        '.catalog-projects article+article .portfolio-card-image,'
                        '.catalog-year-group+.catalog-year-group .portfolio-card-image'
                        '{content-visibility:auto}'
                        '#contact,.footer{content-visibility:auto;'
                        'contain-intrinsic-block-size:auto 360px}</style>', 1)
    structured, = re.findall(r'<script type="application/ld\+json">.*?</script>', html, re.S)
    controller_start = html.index('<script data-inline-page-critical="agent-tools.js"')
    html = html[:controller_start] + structured + html[controller_start:]
    html = html.replace(structured, '', 1)
    compact = minify_fragment(html)
    validate_page_inline_scripts(output, page, compact)
    if scoped:
        classes = catalog_classes(output, [page], html_overrides={page: compact})
        match, = re.finditer(r'(<style data-catalog-styles="[^"]+">)(.*?)(</style>)', compact, re.S)
        css = prune_catalog_css(match[2], classes, prune_functional_ancestors=True)
        compact = compact[:match.start(2)] + css + compact[match.end(2):]
        validate_page_inline_scripts(output, page, compact)
    if relative in {UK_CATALOG, EN_CATALOG, UK_2026, EN_2024}:
        # Resolve the topic links' U+2197 locally before the first layout.
        # Share the home page fallback without changing Roboto or card loading.
        # The index also has anchor and noscript rules. Only extend the shared sheet.
        sheet, = re.finditer(r'<style data-catalog-styles="[^"]+">.*?(?=</style>)', compact, re.S)
        if 'PiskorArrow' in compact:
            raise ValueError(f'Duplicate arrow fallback: {relative}')
        layout = FIRST_CARD_LAYOUT if relative == UK_CATALOG else ''
        compact = compact[:sheet.end()] + layout + MOBILE_ARROW + compact[sheet.end():]
    page.write_text(compact)
    return len(cover)


def optimize_portfolio_catalogs(output):
    output = generated_root(output)
    return {language: _optimize_catalog(output, output / relative, language)
            for relative, language in PORTFOLIO_PROFILES.items()}


def optimize_annual_catalogs(output):
    output = generated_root(output)
    retain_catalog_assets(output)
    return {relative: _optimize_catalog(output, output / relative, language, annual=True)
            for relative, language in ANNUAL_CATALOG_PROFILES.items()}
