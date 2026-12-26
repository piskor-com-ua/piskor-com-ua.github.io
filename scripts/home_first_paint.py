"""Prepare the prerendered home pages without changing interactive scripts."""
from hashlib import sha256
from io import BytesIO
import re

from PIL import Image, ImageOps

from agent_catalog import Document
from case_minification import minify_fragment
from critical_roboto import asset_data_uri, consent_copy, critical_characters, inline_critical_roboto
from landing_minification import CONSENT_LOCALE, CONSENT_SCRIPT
from first_paint import (HOME_INLINE_PAGES, compact_home_controllers, generated_root,
                         validate_home_inline_scripts)


# Roboto lacks U+2197. Prefer a direct family match when DejaVu Sans is
# installed, retaining the local-only symbol fallback on other devices.
MOBILE_ARROW = (
    '@media screen and (max-width:700px){'
    '@font-face{font-family:PiskorArrow;'
    'src:local("HiraginoSans-W2"),local("DejaVu Sans"),local("Noto Sans Symbols 2"),'
    'local("Segoe UI Symbol");font-weight:300;font-display:swap;unicode-range:U+2197}'
    'body{font-family:Roboto,Arial,"DejaVu Sans",PiskorArrow,sans-serif}'
    '.contact-other a{font-family:Roboto,"DejaVu Sans",PiskorArrow,sans-serif}}'
)


# The full-motion story occupies multiple viewports. Only skip work beyond
# it until the story initializes. Hash targets need exact geometry up front.
# Reserve the content boxes (padding is separate), remembering real sizes
# once rendered. The approach includes a responsive image above the text.
def _mobile_after_story(language):
    # The preferences button follows the footer. On a return visit to /en/,
    # laying out those sections during a jump can move it mid-tap.
    targets = ':target'
    if language == 'en':
        targets += ',.analytics-preferences:not([hidden])'
    return (
        '@media screen and (max-width:700px) and (scripting:enabled) and (prefers-reduced-motion:no-preference){'
        f'body:not([data-home-enhanced]):not(:has({targets})) :is(.services,.approach,.contact,.footer)'
        '{content-visibility:auto}'
        '.services{contain-intrinsic-block-size:auto 790px}'
        '.approach{contain-intrinsic-block-size:auto calc(408px + 89vw)}'
        '.contact{contain-intrinsic-block-size:auto 400px}'
        '.footer{contain-intrinsic-block-size:auto 216px}}'
    )


def _compact_mobile_hero(output):
    # Re-encode from the original, using exactly the same mobile crop as the
    # existing source. Keep the old hashed URL available to cached documents.
    folder = output / 'assets/responsive/home-media'
    source = folder / 'house-concept-crop-549-0-1185-1024-636.avif'
    old = source.read_bytes()
    with Image.open(output / 'assets/house-concept.webp') as original:
        image = ImageOps.exif_transpose(original).convert('RGB')
        if image.size != (1536, 1024):
            raise ValueError('Unexpected home cover master')
        frame = image.crop((549, 0, 1185, 1024))
    encoded = BytesIO()
    frame.save(encoded, 'AVIF', quality=38, speed=0, max_threads=1)
    body = encoded.getvalue()
    if len(body) >= len(old):
        raise ValueError('Compact home cover did not reduce the mobile payload')
    version = sha256(body).hexdigest()[:12]
    target = folder / f'{source.stem}-{version}.avif'
    target.write_bytes(body)
    return (f'/{source.relative_to(output)}?v={sha256(old).hexdigest()[:12]}',
            f'/{target.relative_to(output)}?v={version}')


def _uk_home_characters(root, consent):
    # Only eyebrows and the concept label are uppercased in the static story.
    # Keep mixed case for the brand, the active chapter and the consent title.
    # Both global complementary faces stay available after interaction.
    body, = root.find(lambda node: node.tag == 'body')
    labels = body.find(lambda node: node.has_class('eyebrow') or node.has_class('concept-label'))
    normal = body.find(lambda node: node.tag in {'strong', 'b'} or node.has_class('story-brand')
                       or node.attrs.get('aria-pressed') == 'true')
    regular = ' '.join(['UA EN', consent['title'], *(node.text().upper() for node in labels),
                        *(node.text() for node in normal)])
    text = ' '.join([body.text(), regular, *consent.values(), '0123456789 ↗ ↓ ← → + ×'])
    return set(map(ord, text)), set(map(ord, regular))


def _heading_first(html):
    # Keep the H1 in the same early HTML chunk as the navigation whenever
    # possible. The absolute cover already has matching preloads in the head.
    # Move whole siblings only, preserving the picture and the CTA tab order.
    picture = '<div class="hero-picture">'
    copy = '<div class="hero-copy">'
    bottom = '<div class="hero-bottom">'
    if any(html.count(marker) != 1 for marker in (picture, copy, bottom)):
        raise ValueError('Expected a single home hero')
    start, middle, end = (html.index(marker) for marker in (picture, copy, bottom))
    media, heading = html[start:middle], html[middle:end]
    if (not start < middle < end or not media.strip().endswith('</picture></div>') or
            '<h1 id="hero-title">' not in heading or not heading.strip().endswith('</div>') or
            not 0 < html.rfind('data-home-hero-preload') < html.find('</head>') < start):
        raise ValueError('Unexpected hero structure or preload order')
    return html[:start] + heading + media + html[end:]


def _preload_logo(html):
    # Discover the exact WebP before the large inline styles without competing
    # with the hero. The header and footer reuse the same cache entry.
    sources = re.findall(r'srcset="(/assets/responsive/piskor-logo\.webp\?v=[a-f0-9]{12})"', html)
    image = r'(<img src="/assets/piskor-logo\.png\?v=[a-f0-9]{12}"[^>]*)(>)'
    boundary = '<meta name="theme-color"'
    if len(sources) != 2 or len(set(sources)) != 1 or html.count(boundary) != 1:
        raise ValueError('Expected two matching home logos')
    html, count = re.subn(image, r'\1 fetchpriority="low"\2', html)
    if count != 2:
        raise ValueError('Unexpected home logo fallback')
    hint = f'<link rel="preload" as="image" type="image/webp" fetchpriority="low" href="{sources[0]}">'
    return html.replace(boundary, hint + boundary, 1)


def _prepare_home(html, font, controller, language):
    # Start decoding both weights after the responsive cover hints, before
    # parsing the styles. This data URL must not cause a network request.
    uri = asset_data_uri('font/woff2', font)
    boundary = '<meta name="theme-color"'
    if (html.count(uri) != 2 or html.count(boundary) != 1 or
            not 0 < html.rfind('data-home-hero-preload') < html.index(boundary) < html.index(uri)):
        raise ValueError('Unexpected home preload order or Roboto payload')
    preload = f'<link rel="preload" as="font" type="font/woff2" crossorigin href="{uri}">'
    html = html.replace(boundary, preload + boundary, 1)

    # Use the prerendered locale. Keep the consent script
    # in its original position so local choices and first taps still work.
    script, = CONSENT_SCRIPT.finditer(html)
    localized, count = CONSENT_LOCALE.subn(
        f'  const isEnglish = {str(language == "en").lower()};', controller)
    if (language not in HOME_INLINE_PAGES.values() or count != 1 or script[2] != controller
            or f'<html lang="{language}">' not in html):
        raise ValueError('Unexpected home consent controller or locale')
    compact = minify_fragment(script[1] + localized + script[3])
    return html[:script.start()] + compact + html[script.end():]


def optimize_home_first_paint(output):
    output = generated_root(output)
    controller = (output / 'analytics-consent.js').read_text()
    previous, mobile = _compact_mobile_hero(output)
    sizes = {}
    for route, language in HOME_INLINE_PAGES.items():
        page = output / route
        html = page.read_text()
        if f'data-home-render="{language}"' not in html:
            raise ValueError('Home font profile requires its prerendered locale')
        if html.count(previous + ' 636w') != 2:
            raise ValueError('Expected matching mobile home preload and picture')
        html = html.replace(previous, mobile)
        # Keep light text complete. Only the labels, bold copy and consent
        # heading require regular outlines before the interactive story opens.
        root = Document(html).root
        consent = consent_copy(controller, language, has_notice=False)
        if route == 'index.html':
            characters, regular_codes = _uk_home_characters(root, consent)
        else:
            labels = root.find(lambda node: node.tag in {'b', 'strong'} or
                               node.has_class('eyebrow') or node.has_class('story-brand'))
            regular = ' '.join([consent['title'], *(node.text() for node in labels)])
            characters = critical_characters(html, controller, language, has_notice=False)
            regular_codes = set(map(ord, regular + regular.upper()))
        html, font, _, _ = inline_critical_roboto(
            output, html, characters, regular_characters=regular_codes)
        # Compile only these inline styles, preserving the SSR DOM and the
        # source-verified controllers. The minifier refreshes each style digest.
        styles = re.findall(r'<style data-page-styles="[^"]+">.*?</style>', html, re.S)
        if not styles or not any('data:font/woff2' in tag for tag in styles):
            raise ValueError('Missing inline home styles or Roboto subset')
        source = ''.join(styles)
        # Include both mobile rules in the existing style digest.
        source = source.removesuffix('</style>') + MOBILE_ARROW + _mobile_after_story(language) + '</style>'
        compact = minify_fragment(source)
        replacements = re.findall(r'<style data-page-styles="[^"]+">.*?</style>', compact, re.S)
        for before, after in zip(styles, replacements, strict=True):
            html = html.replace(before, after, 1)
        html = _prepare_home(html, font, controller, language)
        html = _preload_logo(_heading_first(html))
        html = compact_home_controllers(output, html)
        validate_home_inline_scripts(output, html, compact=True)
        page.write_text(html)
        sizes[language] = len(font)
    return sizes
