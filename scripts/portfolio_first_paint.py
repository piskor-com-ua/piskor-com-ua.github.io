"""Build the reviewed first-paint profile for the bilingual portfolio catalogs."""
from html import unescape
from io import BytesIO
import re
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from case_minification import minify_fragment
from critical_roboto import asset_data_uri, consent_copy, critical_characters, inline_critical_roboto
from first_paint import generated_root, validate_page_inline_scripts
from interior_first_paint import embed_critical_asset
from landing_minification import CONSENT_LOCALE, CONSENT_SCRIPT
from mobile_lcp_cover_delivery import _attributes, _catalog_cover_tags, _replace_attribute
from portfolio_picture_delivery import GROUP, PORTFOLIO_PROFILES, pack_portfolio_pictures
from zabava_first_paint import transform_critical_payload

PORTFOLIO_TOOLS_MARKER = 'data-portfolio-lazy-agent-tools'
COVER_MARKER = 'data-portfolio-inline-cover'
INLINE_MEDIA = '(width <= 420px) and (resolution <= 1.75dppx)'
EXTERNAL_MEDIA = '(width <= 700px) and ((width > 420px) or (resolution > 1.75dppx))'
AVIF_TYPE = 'image/avif'
WIDTH = 640
ASPECT = 1.42
QUALITY = 38
UK_COVER_QUALITY = 26
MAX_COVER_BYTES = 12_000
LOGO = 'assets/responsive/piskor-logo.webp'


def _mobile_cover(output, html, image, *, quality=QUALITY):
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
    if len(payload) > MAX_COVER_BYTES:
        raise ValueError('Portfolio mobile AVIF exceeded its reviewed byte budget')
    return payload


def _optimize_catalog(output, page, language):
    html = page.read_text()
    validate_page_inline_scripts(output, page, html)
    source, image, preload = _catalog_cover_tags(html)
    original = _attributes(source)
    if original.get('media') != '(max-width: 700px)' or _attributes(preload).get('media') != original['media']:
        raise ValueError('Portfolio mobile and desktop candidate breakpoints changed')
    cover = _mobile_cover(output, html, image, quality=UK_COVER_QUALITY if language == 'uk' else QUALITY)
    uri = asset_data_uri(AVIF_TYPE, cover)
    inline = (f'<source type="{AVIF_TYPE}" media="{INLINE_MEDIA}" sizes="{original["sizes"]}" '
              f'srcset="{uri} {WIDTH}w" {COVER_MARKER}>')
    html = html.replace(source, inline + _replace_attribute(source, 'media', EXTERNAL_MEDIA), 1)
    html = html.replace(preload, _replace_attribute(preload, 'media', EXTERNAL_MEDIA), 1)
    html = html.replace(image, _replace_attribute(image, 'decoding', 'sync'), 1)

    controller = (output / 'analytics-consent.js').read_text()
    # The first year's cards and the consent banner can enter layout before
    # the first paint. The complementary original fonts cover later years.
    font_scope = html
    if language == 'uk':
        first = GROUP.search(html)
        if not first:
            raise ValueError('Missing first Ukrainian portfolio year')
        font_scope = html[:first.end()]
        # Apply the year label's CSS casing to the font input only. This avoids
        # pulling uppercase versions of unrelated body glyphs into Roboto.
        font_scope, labels = re.subn(r'(<span class="catalog-years-label">)([^<]+)',
                                    lambda match: match[1] + match[2].upper(), font_scope)
        font_scope, rules = re.subn(r'(\.catalog-years-label\{[^{}]*?)text-transform:uppercase;?',
                                   r'\1', font_scope)
        if labels != 1 or rules != 1:
            raise ValueError('Unexpected casing for the Ukrainian portfolio year label')
    eyebrows = re.findall(r'<p class="eyebrow [^"]*">([^<]+)</p>', font_scope)
    title = consent_copy(controller, language, has_notice=False)['title']
    regular = set(map(ord, unescape(' '.join(eyebrows).upper()) + ' ' + title))
    text = critical_characters(font_scope, controller, language, has_notice=False)
    html, _, _, _ = inline_critical_roboto(output, html, text, regular_characters=regular)
    html = embed_critical_asset(html, 'source', 'srcset', LOGO, 'image/webp', output, 2)
    icon = r'<link rel="icon" href="/assets/favicon\.ico\?v=[a-f0-9]+" sizes="any">'
    html, count = re.subn(icon, '', html)
    if count != 1:
        raise ValueError('Unexpected portfolio favicon markup')
    html = embed_critical_asset(html, 'link', 'href', 'assets/favicon-32.png', 'image/png', output, 1)
    html = pack_portfolio_pictures(output, page, html)

    script, = CONSENT_SCRIPT.finditer(html)
    is_english = str(language == 'en').lower()
    consent, count = CONSENT_LOCALE.subn(f'  const isEnglish = {is_english};', script[2])
    if count != 1:
        raise ValueError('Portfolio consent locale logic changed')
    html = html[:script.start(2)] + consent + html[script.end(2):]
    html = transform_critical_payload(output, html, marker=PORTFOLIO_TOOLS_MARKER)

    # Below all cards, the contact masks and footer can wait until the visitor
    # scrolls or follows the contact link. Leave both sections in the document.
    html = html.replace('</style>', '#contact,.footer{content-visibility:auto;'
                        'contain-intrinsic-block-size:auto 360px}</style>', 1)
    structured, = re.findall(r'<script type="application/ld\+json">.*?</script>', html, re.S)
    controller_start = html.index('<script data-inline-page-critical="agent-tools.js"')
    html = html[:controller_start] + structured + html[controller_start:]
    html = html.replace(structured, '', 1)
    compact = minify_fragment(html)
    validate_page_inline_scripts(output, page, compact)
    page.write_text(compact)
    return len(cover)


def optimize_portfolio_catalogs(output):
    output = generated_root(output)
    return {language: _optimize_catalog(output, output / relative, language)
            for relative, language in PORTFOLIO_PROFILES.items()}
