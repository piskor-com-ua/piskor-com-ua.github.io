"""Prepare the engineering service pages for first paint."""
import hashlib
from html import escape
from pathlib import Path
import re
from urllib.parse import urlsplit

from agent_catalog import Document, Node
from case_minification import minify_fragment
from critical_roboto import asset_data_uri, consent_copy, critical_characters, inline_critical_roboto
from first_paint import SCOPED_CONTROLLER_SHA256, SMART_GUIDE_SCOPES, generated_root
from landing_minification import CONSENT_LOCALE
from interior_first_paint import embed_critical_asset, preload_header_logo
from mobile_lcp_cover_delivery import _attributes

UK_ROUTE = 'engineering-automation/index.html'
EN_ROUTE = 'en/engineering-automation/index.html'
ROUTES = (UK_ROUTE, EN_ROUTE)
CONSENT_SHA256 = 'd6ab73acf6feb4033832c9e9813e12207eddbac38e34a2ae9ea0a0839b3141db'
CONSENT = re.compile(r'(<script\b[^>]*\bdata-consent-inline\b[^>]*>)([\s\S]*?)(</script>)', re.I)
HERO_SOURCE = re.compile(r'<picture>(<source\b[^>]*>)(?=<img\b[^>]*\bdata-engineering-hero\b[^>]*>)')
HERO_PRELOAD = re.compile(r'<link\b[^>]*\bdata-engineering-hero-preload\b[^>]*>')
HERO_SIZES = '(max-width: 700px) calc(100vw - 48px), 91vw'
DAY_FRAME_SELECTOR = (':where(.engineering-playground:has(#system-lighting:checked)'
                      ':has(#state-lighting-day:checked)) [data-demo-frame=living-day]')
INITIAL_DAY_FRAME_SELECTOR = (':where(.engineering-playground:has(#system-lighting:checked)'
                              ':not(:has(input[name=state-lighting]:checked:not(#state-lighting-day)))) '
                              '[data-demo-frame=living-day]')
FILM_FIGURE_STYLE = ('.engineering-film figure{content-visibility:auto;'
                     'contain-intrinsic-block-size:auto clamp(210px,50vw + 25px,680px)}')
MOBILE_STORY_STYLE = (
    '@media screen and (max-width:700px){'
    '.engineering-scenes,.engineering-area-explorer,.engineering-steps,.engineering-projects{contain:layout}'
    '.engineering-scene-panel figure,.engineering-area figure,.engineering-project-link figure'
    '{content-visibility:auto}}'
)
# Keep the demo in the first layout and reserve the mobile story content
# boxes (padding excluded). Fragment navigation needs real section heights
# before the browser computes a scroll destination, including on deep links.
UK_STORY_STYLE = (
    '@media screen and (max-width:700px){'
    '.engineering-playground,.engineering-demo-stage{contain:layout}'
    '.engineering-routines{contain-intrinsic-block-size:auto 1090px}'
    'body:not(:has(:target)) :is(.engineering-scene-copy,main>.engineering-hero~section,.footer)'
    '{content-visibility:auto}'
    '.engineering-scene-copy{contain-intrinsic-block-size:auto 376px}'
    '.engineering-principle{contain-intrinsic-block-size:auto 300px}'
    '.engineering-areas,.engineering-proof{contain-intrinsic-block-size:auto 1400px}'
    '.engineering-film{contain-intrinsic-block-size:auto 620px}'
    '.engineering-process{contain-intrinsic-block-size:auto 1170px}'
    '.engineering-contact{contain-intrinsic-block-size:auto 440px}'
    '.footer{contain-intrinsic-block-size:auto 184px}'
    # Roboto lacks ↗ and ↓. Name the same local faces Chrome resolves on
    # macOS so a fresh renderer needn't scan system fonts at first layout.
    # Keep the original families ahead of them and the generic fallback last.
    '.analytics-consent a,.engineering-actions .text-link'
    '{font-family:Roboto,Arial,HiraginoSans-W2,sans-serif}'
    '.engineering-button.ui-action span{font-family:Roboto,Lucida Grande,sans-serif}}'
)
MOBILE_FRAME = Path('assets/responsive/engineering-hero/engineering-demo/living-day-1536-640.avif')
LOGO = re.compile(r'(<img\b[^>]*src="/assets/piskor-logo\.png\?v=[a-f0-9]+"[^>]*)(>)')
DESKTOP_ICON = re.compile(r'(<link\b[^>]*href="/assets/favicon\.ico\?v=[a-f0-9]+"[^>]*)(>)')
VIEWPORT = re.compile(r'<meta name="viewport"[^>]*>')


def uk_picker_source(source):
    """Measure the active tab after native layout, before the first paint."""
    if hashlib.sha256(source.encode()).hexdigest() != SCOPED_CONTROLLER_SHA256['engineering-automation.js']:
        raise ValueError('Review the changed engineering picker before compiling its startup')
    # The first observer delivery covers startup. Observe the labels too, since
    # a font change can redistribute them without resizing their parent.
    start = source.index('  function moveSelection()')
    end = source.index('\n  moveSelection();', start) + len('\n  moveSelection();')
    return source[:start] + """  function moveSelection() {
    const { offsetLeft, offsetTop, offsetWidth } = picker.querySelector('input:checked + label');
    picker.style.setProperty('--tab-left', offsetLeft + 'px');
    picker.style.setProperty('--tab-top', offsetTop + 'px');
    picker.style.setProperty('--tab-width', offsetWidth + 'px');
  }
  picker.addEventListener('change', () => { expand(true); moveSelection(); });
  const tabs = new ResizeObserver(moveSelection);
  tabs.observe(picker);
  picker.querySelectorAll('label').forEach(label => tabs.observe(label));""" + source[end:]


def inline_engineering_mobile_frame(output, *, route=UK_ROUTE):
    """Reuse Chrome's existing 640w frame in the initial service HTML."""
    output = generated_root(output)
    if route not in ROUTES:
        raise ValueError('Unexpected engineering route for inline mobile frame')
    page = output / route
    html = page.read_text()
    pictures = list(HERO_SOURCE.finditer(html))
    preloads = list(HERO_PRELOAD.finditer(html))
    if len(pictures) != 1 or len(preloads) != 1 or html.count(DAY_FRAME_SELECTOR) != 1:
        raise ValueError('Expected one responsive engineering frame, preload and day-state selector')
    picture, = pictures
    preload, = preloads
    source = _attributes(picture[1])
    hint = _attributes(preload[0])
    if (source.get('sizes') != HERO_SIZES or hint.get('imagesizes') != HERO_SIZES or
            hint.get('imagesrcset') != source.get('srcset') or
            source.get('type') != 'image/avif' or hint.get('type') != 'image/avif' or
            'media' in source or 'media' in hint):
        raise ValueError('Engineering frame and preload no longer share the reviewed responsive profile')
    references = [entry.strip().split() for entry in source['srcset'].split(',')]
    candidates = [urlsplit(url).path for url, width in references if width == '640w']
    if candidates != ['/' + MOBILE_FRAME.as_posix()]:
        raise ValueError('Expected the existing 640w AVIF of the initial living room')
    image = (output / MOBILE_FRAME).read_bytes()
    if not 0 < len(image) <= 10_500:
        raise ValueError('The initial engineering frame exceeds the inline byte budget')

    # (413 - 48) CSS px at 1.75 DPR still fits the existing 640w candidate.
    inline_media = escape('(width <= 413px) and (resolution <= 1.75dppx)', quote=True)
    native_media = escape('(width > 413px) or (resolution > 1.75dppx)', quote=True)
    uri = asset_data_uri('image/avif', image)
    inline = (f'<source type="image/avif" media="{inline_media}" '
              f'sizes="calc(100vw - 48px)" srcset="{uri} 640w">')
    html = html[:picture.start(1)] + inline + html[picture.start(1):]
    html = html.replace(preload[0], f'{preload[0][:-1]} media="{native_media}">', 1)
    # The lighting picker precedes the frame, but its day/evening controls
    # come later. Paint the default day frame before those controls arrive.
    # A checked non-day state still suppresses it, including without JS.
    html = html.replace(DAY_FRAME_SELECTOR, INITIAL_DAY_FRAME_SELECTOR, 1)
    # Isolate relayout of the story groups. The offscreen figures already have
    # explicit heights, so defer only their contents and keep the surrounding
    # headings, controls and links in the initial accessibility tree.
    html = html.replace('</style>', FILM_FIGURE_STYLE + MOBILE_STORY_STYLE + '</style>', 1)
    page.write_text(html)
    return len(image)


def _mobile_icon(output, html, *, inline=True):
    if inline:
        html = embed_critical_asset(html, 'link', 'href', 'assets/favicon-32.png', 'image/png', output, 1)
    else:
        # Keep the original, versioned PNG available outside the critical HTML.
        version = hashlib.sha256((output / 'assets/favicon-32.png').read_bytes()).hexdigest()[:12]
        if html.count(f'href="/assets/favicon-32.png?v={version}"') != 1:
            raise ValueError('Expected the versioned engineering PNG icon')
    html, icons = DESKTOP_ICON.subn(r'\1 media="(min-width: 701px)"\2', html)
    if icons != 1:
        raise ValueError('Expected one desktop engineering favicon')
    return html


def inline_guide_fonts(output):
    """Keep the text and schematic above the fold independent of font requests."""
    output = generated_root(output)
    controller = (output / 'analytics-consent.js').read_text()
    sizes = {}
    for lang, prefix in (('uk', ''), ('en', 'en/')):
        for slug in ('smart-home-cost', 'before-renovation'):
            route = f'{prefix}engineering-automation/{slug}/index.html'
            page = output / route
            html = page.read_text()
            chars = critical_characters(html, controller, lang, has_notice=False)
            regular = None
            if route in SMART_GUIDE_SCOPES:
                # Strong text, actions and room questions use weight 400.
                # Other text retains the light master and full fallback coverage.
                root = Document(html).root
                titles = [consent_copy(controller, lang, has_notice=False)['title']]
                titles.extend(n.text().upper() for n in root.find(lambda n: n.has_class('eyebrow')))
                titles.extend(n.text() for n in root.find(lambda n: n.tag == 'strong' or n.has_class('primary')))
                for group in root.find(lambda n: n.tag == 'fieldset'):
                    titles.extend(n.text() for n in group.find(lambda n: n.tag == 'p'))
                regular = set(map(ord, ' '.join(titles)))
            html, font, _, _ = inline_critical_roboto(output, html, chars, regular_characters=regular)
            if not VIEWPORT.search(html):
                raise ValueError('Guide missing viewport: ' + route)
            preload = ('<link rel="preload" as="font" type="font/woff2" crossorigin '
                       f'href="{asset_data_uri("font/woff2", font)}">')
            html = VIEWPORT.sub(lambda match: match[0] + preload, html, count=1)
            if route in SMART_GUIDE_SCOPES:
                html = preload_header_logo(output, html, 'data-engineering-logo-preload')
                html = _mobile_icon(output, html)
            page.write_text(html)
            sizes[route] = len(font)
    return sizes


def _uk_initial_characters(document, controller):
    """Match the initially rendered controls and the start of the story."""
    consent = consent_copy(controller, 'uk', has_notice=False)
    # Chromium can shape the native 0:00 timer before the video is on screen.
    regular = [consent['title'], '0:']
    # Other brightness values and the desktop phone use the complementary face.
    light = [*consent.values(), 'UAEN 100%']
    active = set()
    for group in ('engineering-system', 'engineering-scene'):
        selected, = document.find(lambda n: n.attrs.get('name') == group and 'checked' in n.attrs)
        active.add(selected.attrs['aria-controls'])

    def collect(node):
        if ((node.has_class('engineering-mode-controls') or node.has_class('engineering-scene-panel'))
                and node.attrs.get('id') not in active):
            return
        if (node.tag in {'script', 'style', 'template', 'video'} or node.has_class('header-call')
                or node.has_class('engineering-scene-copy')
                or node.has_class('engineering-thermostat-screen') or node.has_class('engineering-demo-loading')):
            return
        if node.has_class('eyebrow'):
            regular.append(node.text().upper())
            return
        if node.tag in {'strong', 'b'}:
            regular.append(node.text())
        for child in node.children:
            if isinstance(child, Node):
                collect(child)
            else:
                light.append(child)

    for node in document.find(lambda n: n.tag == 'header' or n.has_class('skip')
                              or n.has_class('engineering-hero') or n.has_class('engineering-routines')):
        collect(node)
    return set(map(ord, ' '.join(light + regular))), set(map(ord, ' '.join(regular)))


def _engineering_characters(document, html, controller, language):
    if language == 'uk':
        return _uk_initial_characters(document, controller)
    eyebrows = [node.text() for node in document.find(lambda node: node.has_class('eyebrow'))]
    bold = [node.text() for node in document.find(lambda node: node.tag in {'b', 'strong'})]
    consent_title = consent_copy(controller, language, has_notice=False)['title']
    # The video timer and the live thermostat are included in the full story profile.
    regular = set(map(ord, ' '.join([consent_title, '0:', *bold, *(text.upper() for text in eyebrows)])))
    characters = critical_characters(html, controller, language, has_notice=False) | set(map(ord, '°C'))
    return characters, regular


def _uk_phone(html):
    # A zero-size text node still requests the full phone font on mobile.
    # Hide only the digits beside the icon and keep the link's accessible name.
    call = re.compile(r'(<a class="header-call" href="tel:\+[0-9]+")'
                      r'(><svg\b[^>]*>.*?</svg>)(\+[0-9 ]+)(?= <span aria-hidden="true">)')
    mobile = 'header.header .header-call span{display:none}'
    html, count = call.subn(r'\1 aria-label="\3"\2<bdi>\3</bdi>', html)
    if count != 1 or html.count(mobile) != 1:
        raise ValueError('Review the engineering phone label and mobile icon styles')
    return html.replace(mobile, 'header.header .header-call bdi,' + mobile)


def _uk_kerning_text(document, controller):
    # Include all copy, even if initially hidden, plus the CSS uppercase labels.
    pieces = list(consent_copy(controller, 'uk', has_notice=False).values())
    for node in document.find(lambda n: n.tag not in {'style', 'script'}):
        pieces.extend(c for c in node.children if isinstance(c, str))
        pieces.extend(node.attrs.get(attr) or '' for attr in ('alt', 'data-error-label'))
        if node.has_class('eyebrow') or node.tag == 'figcaption':
            pieces.append(node.text().upper())
    return ' '.join(' '.join(pieces).split())


def inline_engineering_first_paint_assets(output, *, route=UK_ROUTE):
    """Keep the initial typography and icon available with the service page."""
    output = generated_root(output)
    if route not in ROUTES:
        raise ValueError('Unexpected engineering route for first-paint assets')
    page = output / route
    html = page.read_text()
    controller = (output / 'analytics-consent.js').read_text()
    document = Document(html).root
    html_node, = document.find(lambda node: node.tag == 'html')
    language = html_node.attrs.get('lang')
    if language != ('uk' if route == UK_ROUTE else 'en'):
        raise ValueError('Unexpected engineering language for ' + route)
    characters, regular = _engineering_characters(document, html, controller, language)
    kerning_text = None
    if route == UK_ROUTE:
        html = _uk_phone(html)
        kerning_text = _uk_kerning_text(document, controller)
        # Create the highlight with its measured position. Otherwise a transition
        # from (0, 0) is visible before the user has selected anything.
        highlight = '.is-enhanced .engineering-system-picker:before'
        if html.count(highlight) != 2:
            raise ValueError('Unexpected engineering picker highlight styles')
        html = html.replace(highlight, '.is-enhanced .engineering-system-picker[style]:before')
        html = html.replace('</style>', UK_STORY_STYLE + '</style>', 1)
    html, font, _, _ = inline_critical_roboto(output, html, characters, regular_characters=regular,
                                            omit_fractions=route == UK_ROUTE, kerning_text=kerning_text)
    if len(font) > 13_200:
        raise ValueError('The exact engineering Roboto subset exceeds the first-paint byte budget')
    # Give the same inline bytes to the preload scanner so Chromium can start
    # decoding the font before the first layout without adding a network request.
    preload = ('<link rel="preload" as="font" type="font/woff2" crossorigin '
               f'href="{asset_data_uri("font/woff2", font)}">')
    html, viewports = VIEWPORT.subn(lambda match: match[0] + preload, html)

    html = _mobile_icon(output, html, inline=route != UK_ROUTE)
    html, logos = LOGO.subn(r'\1 fetchpriority="low"\2', html)
    if viewports != 1 or logos != 2:
        raise ValueError('Expected the engineering viewport, favicon and two logos')
    page.write_text(preload_header_logo(output, html, 'data-engineering-logo-preload'))
    return len(font)


def _localized_consent(source, html):
    # The language switch navigates to a separate canonical document.
    language, = re.findall(r'<html\b[^>]*\blang="(uk|en)"', html)
    controller, count = CONSENT_LOCALE.subn(
        '  const isEnglish = ' + ('true' if language == 'en' else 'false') + ';', source)
    if count != 1:
        raise ValueError('Unknown engineering consent language switch')
    return controller


def validate_engineering_consent(output, html):
    source = (Path(output) / 'analytics-consent.js').read_text()
    if hashlib.sha256(source.encode()).hexdigest() != CONSENT_SHA256:
        raise ValueError('Engineering compilation requires review of the changed consent controller')
    matches = list(CONSENT.finditer(html))
    if len(matches) != 1:
        raise ValueError('Engineering consent coverage differs')
    match = matches[0]
    original = match[1] + source + match[3]
    if match[0] == original:
        return False
    localized = match[1] + _localized_consent(source, html) + match[3]
    if match[0] != minify_fragment(localized):
        raise ValueError('Engineering consent differs from the exact pinned transform')
    return True


def minify_engineering_pages(output):
    output = Path(output)
    if not (output / '.nojekyll').is_file():
        raise ValueError('Engineering compilation only accepts a generated artifact')
    plans = []
    for route in (*ROUTES, *sorted(SMART_GUIDE_SCOPES)):
        page = output / route
        if not page.is_file():
            continue
        html = page.read_text()
        guide = route in SMART_GUIDE_SCOPES
        expected = 'guide' if guide else 'engineering-page'
        if f'<body class="{expected}">' not in html:
            raise ValueError('Engineering route has an unexpected body')
        compiled = validate_engineering_consent(output, html)
        main = re.search(r'<main\b[^>]*\bid="main"[^>]*>', html)
        if not main:
            raise ValueError('Engineering route has no expected main landmark')
        consent = CONSENT.search(html)
        if compiled and consent.start() < main.start():
            continue
        # Keep the localized consent banner in the first layout, ahead of
        # the demo or guide markup. No other controllers move.
        source = (output / 'analytics-consent.js').read_text()
        localized = consent[1] + _localized_consent(source, html) + consent[3]
        html = html[:consent.start()] + html[consent.end():]
        main = re.search(r'<main\b[^>]*\bid="main"[^>]*>', html)
        html = html[:main.start()] + localized + html[main.start():]
        compact = minify_fragment(html)
        validate_engineering_consent(output, compact)
        if compact != html:
            plans.append((page, compact))
    for page, compact in plans:
        page.write_text(compact)
    return len(plans)
