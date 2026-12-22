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
from critical_roboto import asset_data_uri, consent_copy, critical_characters, inline_critical_roboto
from deferred_mobile_media import SCRIPT_MARKER
from first_paint import SCOPED_UK_ANNUAL_CATALOGS, _scoped_style_classes, generated_root, validate_page_inline_scripts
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
EN_2024_COVER_QUALITY = 32
MAX_COVER_BYTES = 12_000
ANNUAL_MAX_COVER_BYTES = 16_384
LOGO = 'assets/responsive/piskor-logo.webp'
LOGO_PRELOAD_MARKER = 'data-portfolio-logo-preload'
UK_CATALOG = 'portfolio/index.html'
EN_CATALOG = 'en/portfolio/index.html'
EN_2024 = 'en/portfolio/2024/index.html'
RETAINED_FONTS = Path(__file__).with_name('retained-fonts')
RETAINED_AGENT_SCRIPTS = Path(__file__).with_name('retained-agent-scripts')
EN_2024_FONT_PREFIX = 'catalog-en-2024-critical-'
EN_2024_AGENT_PREFIX = 'catalog-en-2024-lazy-agent-'
EN_2024_AGENT_MARKER = 'data-catalog-en-2024-agent-loader'


def externalize_en_2024_agent(output, html, *, create=False):
    """Load the exact native-tool registration only in a WebMCP-capable browser."""
    pattern = re.compile(r'(<script\b(?=[^>]*\bdata-inline-page-critical="agent-tools\.js")'
                         r'(?=[^>]*\bdata-portfolio-lazy-agent-tools\b)[^>]*>)([\s\S]*?)(</script>)')
    matches = list(pattern.finditer(html))
    if len(matches) != 1 or EN_2024_AGENT_MARKER in html:
        raise ValueError('Expected one reviewed catalog tool registration')
    match = matches[0]
    source = match[2]
    prefix = 'document.addEventListener("DOMContentLoaded",()=>{'
    suffix = '},{once:!0})'
    if not source.startswith(prefix) or not source.endswith(suffix):
        raise ValueError('Unexpected catalog tool registration wrapper')
    body = source[len(prefix):-len(suffix)]
    external = ('(()=>{const start=()=>{' + body +
                '};if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",start,{once:true});else start()})();')
    digest = sha256(external.encode()).hexdigest()[:12]
    name = f'{EN_2024_AGENT_PREFIX}{digest}.js'
    archived = sorted(RETAINED_AGENT_SCRIPTS.glob(EN_2024_AGENT_PREFIX + '*.js'))
    if name not in {asset.name for asset in archived}:
        raise ValueError('Archive the reviewed catalog agent script before publishing its URL')
    for asset in archived:
        data = asset.read_bytes()
        if asset.name != f'{EN_2024_AGENT_PREFIX}{sha256(data).hexdigest()[:12]}.js':
            raise ValueError('Archived catalog agent script hash does not match its name')
        target = Path(output) / 'assets' / asset.name
        if create:
            target.write_bytes(data)
        elif not target.is_file() or target.read_bytes() != data:
            raise ValueError('Missing retained catalog agent script')
        if asset.name == name and data != external.encode():
            raise ValueError('Archived catalog agent script differs from generated code')
    url = f'/assets/{name}?v={digest}'
    loader = ('document.addEventListener("DOMContentLoaded",()=>{if(document.modelContext||navigator.modelContext)'
              '{const s=document.createElement("script");s.src="' + url +
              '";s.fetchPriority="low";document.head.append(s)}},{once:true})')
    tag = match[1][:-1] + ' ' + EN_2024_AGENT_MARKER + '>' + loader + match[3]
    return html[:match.start()] + tag + html[match.end():]


def _external_en_2024_font(output, html, font):
    """Keep each published font available to HTML cached from an older release."""
    digest = sha256(font).hexdigest()[:12]
    name = f'{EN_2024_FONT_PREFIX}{digest}.woff2'
    archived = sorted(RETAINED_FONTS.glob(EN_2024_FONT_PREFIX + '*.woff2'))
    if not archived or name not in {path.name for path in archived}:
        raise ValueError('Archive the reviewed catalog font before publishing its URL')
    folder = output / 'assets/fonts'
    folder.mkdir(parents=True, exist_ok=True)
    for asset in archived:
        body = asset.read_bytes()
        if asset.name != f'{EN_2024_FONT_PREFIX}{sha256(body).hexdigest()[:12]}.woff2':
            raise ValueError('Archived catalog font hash does not match its name')
        (folder / asset.name).write_bytes(body)
        if asset.name == name and body != font:
            raise ValueError('Archived catalog font differs from the generated font')
    data_url = asset_data_uri('font/woff2', font)
    if html.count(data_url) != 2:
        raise ValueError('Expected one shared critical font for both Roboto weights')
    url = f'/assets/fonts/{name}?v={digest}'
    html = html.replace(data_url, url)
    preload = f'<link rel="preload" as="font" type="font/woff2" href="{url}" crossorigin fetchpriority="high">'
    if html.count('<style data-catalog-styles') != 1:
        raise ValueError('Expected one catalog stylesheet for the critical font preload')
    return html.replace('<style data-catalog-styles', preload + '<style data-catalog-styles', 1)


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
    quality = MAIN_COVER_QUALITY if not annual else EN_2024_COVER_QUALITY if relative == EN_2024 else QUALITY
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
    html = html.replace(preload, compact_preload + _replace_attribute(preload, 'media', EXTERNAL_MEDIA), 1)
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
    if relative == UK_CATALOG or relative in SCOPED_UK_ANNUAL_CATALOGS:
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
    html, font, _, _ = inline_critical_roboto(output, html, text, regular_characters=regular)
    if relative == EN_2024:
        html = _external_en_2024_font(output, html, font)
    # One cached low-priority request for both lossless logo pictures.
    logo = f'/{LOGO}?v={sha256((output / LOGO).read_bytes()).hexdigest()[:12]}'
    if html.count(f'srcset="{logo}"') != 2:
        raise ValueError('Portfolio logo sources do not match the versioned asset')
    # Keep Chromium from promoting either logo element above the large cover.
    logo_image = r'(<img\b[^>]*\bsrc="/assets/piskor-logo\.png\?v=[a-f0-9]+"[^>]*)(>)'
    html, logos = re.subn(logo_image, r'\1 fetchpriority="low"\2', html)
    if logos != 2:
        raise ValueError('Unexpected number of portfolio logo images')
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
    if relative == EN_2024:
        compact = externalize_en_2024_agent(output, compact, create=True)
    validate_page_inline_scripts(output, page, compact)
    if scoped:
        classes = catalog_classes(output, [page], html_overrides={page: compact})
        match, = re.finditer(r'(<style data-catalog-styles="[^"]+">)(.*?)(</style>)', compact, re.S)
        css = prune_catalog_css(match[2], classes, prune_functional_ancestors=True)
        compact = compact[:match.start(2)] + css + compact[match.end(2):]
        validate_page_inline_scripts(output, page, compact)
    page.write_text(compact)
    return len(cover)


def optimize_portfolio_catalogs(output):
    output = generated_root(output)
    return {language: _optimize_catalog(output, output / relative, language)
            for relative, language in PORTFOLIO_PROFILES.items()}


def optimize_annual_catalogs(output):
    output = generated_root(output)
    return {relative: _optimize_catalog(output, output / relative, language, annual=True)
            for relative, language in ANNUAL_CATALOG_PROFILES.items()}
