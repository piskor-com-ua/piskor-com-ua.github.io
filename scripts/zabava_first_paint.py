"""Reviewed, generated-artifact delivery profile for the English Zabava case.

This route reuses the versioned header logo, defers the footer logo and includes
static Roboto subsets at weights 300 and 400 and a real 704px AVIF candidate.
The 704w encode prioritizes mobile delivery. Fine textures may be softer;
the larger candidates and full gallery retain their original bytes.
"""
import ast
import base64
import hashlib
import json
import subprocess
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import re

from fontTools import subset
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageOps

from case_cover_first_paint import defer_contact_masks, DESKTOP_ICON_MEDIA, FAVICON_ICO, FAVICON_PNG, LOGO, LOGO_IMAGE
from critical_roboto import prime_case_fonts
from first_paint import generated_root, _critical_payload, SCOPED_CONTROLLER_SHA256
from interior_first_paint import embed_critical_asset
from mobile_lcp_cover_delivery import _attributes

ROUTE = 'en/portfolio/2022/zabava-restaurant-sambir/index.html'
COVER = 'assets/portfolio/zabava-restaurant-sambir/zabava-restaurant-sambir-01-2200.webp'
COVER_QUALITY = 23
FONT_PATHS = {300: 'assets/fonts/roboto-light-subset.woff2',
              400: 'assets/fonts/roboto-regular-subset.woff2'}


class _VisibleText(HTMLParser):
    """Exclude inert/document metadata; retain inline CSS for generated content."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.text, self.css = [], []

    def handle_starttag(self, tag, attrs):
        if tag in {'head', 'script', 'style', 'template'}:
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if tag in {'head', 'script', 'style', 'template'}:
            if not self.hidden or self.hidden.pop() != tag:
                raise ValueError('Malformed Zabava text container')

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)
        if self.hidden and self.hidden[-1] == 'style':
            self.css.append(data)


def _critical_characters(html, controller):
    """Unknown consent syntax fails before writes; other glyphs keep global coverage.

    The reviewed gallery controller constructs only numeric positions, slash,
    middle dot and existing captions. Native video controls also render a
    numeric timer with a colon. Include those plus all uppercase text as
    a conservative bound for CSS text-transform. Inert templates and unvisited
    dynamic text can still use the complementary original global font faces.
    """
    parser = _VisibleText()
    parser.feed(html)
    parser.close()
    if parser.hidden:
        raise ValueError('Unclosed Zabava text container')
    match = re.search(r'const copy = isEnglish \? \{(.*?)\} : \{', controller, re.S)
    if not match:
        raise ValueError('Unrecognized English consent copy')
    fields = re.findall(r"(\w+)\s*:\s*('(?:\\.|[^'\\])*')\s*(?:,|$)", match[1].strip())
    expected = {'title', 'description', 'accept', 'reject', 'settings', 'learn', 'label'}
    if len(fields) != len(expected) or {key for key, _ in fields} != expected:
        raise ValueError('Unrecognized English consent fields')
    # Reject expressions, comments and unparsed object members rather than
    # accidentally producing a subset from a partial JavaScript object.
    residue = re.sub(r"\w+\s*:\s*'(?:\\.|[^'\\])*'\s*,?", '', match[1]).strip()
    if residue:
        raise ValueError('Unparsed English consent expression')
    try:
        consent = ' '.join(ast.literal_eval(value) for _, value in fields)
    except (ValueError, SyntaxError) as error:
        raise ValueError('Unrecognized consent string escape') from error
    content = re.findall(r'''content\s*:\s*['"]([^'"]*)['"]''', '\n'.join(parser.css))
    css_text = ''.join(re.sub(r'\\([0-9a-fA-F]{1,6})\s?',
                              lambda value: chr(int(value[1], 16)), value)
                       for value in content)
    text = ' '.join(parser.text) + ' ' + consent + ' ' + css_text + ' 0123456789 / · :'
    return set(map(ord, text + text.upper()))


def _unicode_range(codes):
    runs = []
    for value in sorted(codes):
        if runs and value == runs[-1][1] + 1:
            runs[-1][1] = value
        else:
            runs.append([value, value])
    return ','.join(f'U+{a:x}' + (f'-{b:x}' if a != b else '') for a, b in runs)


def _outline(font, name):
    glyphs = font.getGlyphSet()
    pen = DecomposingRecordingPen(glyphs)
    glyphs[name].draw(pen)
    return pen.value, glyphs[name].width


def _static_fonts(output, characters):
    """Subset each master directly so the browser need not instantiate variable weights."""
    masters = {weight: TTFont(output / path, recalcTimestamp=False)
               for weight, path in FONT_PATHS.items()}
    available = set(masters[300].getBestCmap())
    critical = characters & available
    if not critical:
        raise ValueError('Empty Zabava critical font coverage')

    fonts = {}
    for weight, master in masters.items():
        if set(master.getBestCmap()) != available or master['OS/2'].usWeightClass != weight:
            raise ValueError('Unexpected Roboto master coverage or weight')
        # Leave the original WOFF2 available for complementary characters.
        font = TTFont(output / FONT_PATHS[weight], recalcTimestamp=False)
        options = subset.Options()
        options.hinting = False
        options.layout_features = ['*']
        worker = subset.Subsetter(options=options)
        worker.populate(unicodes=critical)
        worker.subset(font)
        font.flavor = 'woff2'
        data = BytesIO()
        font.save(data)
        fonts[weight] = data.getvalue()
        _verify_subset(master, fonts[weight], critical)
    return fonts, critical, available - critical


def _verify_subset(master, data, critical):
    """Check the serialized WOFF2, including glyphs renumbered by subsetting."""
    font = TTFont(BytesIO(data))
    cmap, original = font.getBestCmap(), master.getBestCmap()
    if ('fvar' in font or set(cmap) != critical or
            not all(tag in font for tag in ('GSUB', 'GPOS', 'GDEF'))):
        raise ValueError('Expected static Roboto with full critical coverage and layout tables')
    for code, glyph in cmap.items():
        source = original[code]
        if (_outline(master, source) != _outline(font, glyph) or
                master['hmtx'][source] != font['hmtx'][glyph]):
            raise ValueError('Static Roboto changed outlines or metrics')
    for table, fields in [('head', ('unitsPerEm',)),
                          ('hhea', ('ascent', 'descent', 'lineGap')),
                          ('OS/2', ('usWeightClass', 'sTypoAscender', 'sTypoDescender',
                                    'sTypoLineGap', 'usWinAscent', 'usWinDescent'))]:
        if any(getattr(font[table], field) != getattr(master[table], field) for field in fields):
            raise ValueError('Static Roboto changed weight or vertical metrics')


def _data_uri(kind, data):
    return 'data:' + kind + ';base64,' + base64.b64encode(data).decode('ascii')


def _inline_smallest_candidate(tag, attribute, candidate):
    match = re.search(r'\b' + attribute + r'="([^"]+)"', tag)
    if not match or len(re.findall(r'\s640w(?:,|$)', match[1])) != 1 or re.search(r'\s704w(?:,|$)', match[1]):
        raise ValueError('Unrecognized Zabava cover candidates')
    # The embedded image is already available when Chromium selects a source.
    # Keeping the 640w URL in the hint triggers a second, unused fetch on narrow screens.
    value = re.sub(r'^\S+\s640w,', lambda _: candidate + ',', match[1], count=1)
    if value == match[1]:
        raise ValueError('Expected the 640w candidate first')
    return tag[:match.start(1)] + value + tag[match.end(1):]



def _lazy_tools(output):
    """Derive immediate registration and lazy executors from one reviewed source."""
    source = (output / 'agent-tools.js').read_text()
    digest = hashlib.sha256(source.encode()).hexdigest()
    if digest != SCOPED_CONTROLLER_SHA256['agent-tools.js']:
        raise ValueError('Unreviewed shared agent tools source')
    helper = Path(__file__).with_name('zabava-agent-tools.cjs')
    result = subprocess.run(['node', str(helper)], input=source, text=True,
                            capture_output=True, check=True)
    data = json.loads(result.stdout)
    module = output / data['filename']
    if module.exists() and module.read_text() != data['implementation']:
        raise ValueError('Stale generated Zabava agent tools module')
    data['source_sha256'] = digest
    return data


def transform_critical_payload(output, payload, marker="data-zabava-agent-tools"):
    """Exact route payload transform; keeps the canonical once/DOM-ready wrapper.

    The caller limits this to the reviewed routes and validates the marker. Existing
    shared schemas, source hashes, source order and every other script survive.
    No asset is emitted by this pure transformation (also used by validators).
    """
    output = generated_root(output)
    data = _lazy_tools(output)
    sources, canonical = _critical_payload(output, ('agent-tools.js',), 'data-inline-page-critical')
    if payload.count(canonical) != 1 or marker in payload:
        raise ValueError('Expected one canonical untransformed agent tools payload')
    source = sources['agent-tools.js'][0]
    transformed = canonical.replace(' data-source-sha256=', f' {marker} data-source-sha256=', 1)
    if transformed.count(source) != 1:
        raise ValueError('Ambiguous shared agent tools source')
    transformed = transformed.replace(source, data['script'], 1)
    return payload.replace(canonical, transformed, 1)

def _optimize_logos(html, logo):
    reference = '/' + LOGO + '?v=' + hashlib.sha256(logo).hexdigest()[:12]
    picture = re.compile(
        r'(<picture\b[^>]*>\s*<source\b[^>]*\bsrcset="' + re.escape(reference) +
        r'"[^>]*>\s*)' + LOGO_IMAGE.pattern)
    matches = tuple(picture.finditer(html))
    if len(matches) != 2 or any('fetchpriority' in _attributes(match[2] + match[3]) for match in matches):
        raise ValueError('Expected both original Zabava logo pictures without priority hints')
    header, separator, rest = html.partition('</header>')
    if not separator or len(picture.findall(header)) != 1:
        raise ValueError('Expected one logo in the Zabava header')
    header = picture.sub(r'\1\2 fetchpriority="low"\3', header)
    return header + separator + picture.sub(r'\1\2 fetchpriority="low" loading="lazy"\3', rest)


def optimize_zabava_en(output):
    output = generated_root(output)
    page = output / ROUTE
    if not page.is_file():
        return None
    html = page.read_text()
    critical_text = _critical_characters(html, (output / 'analytics-consent.js').read_text())
    fonts, critical, remaining = _static_fonts(output, critical_text)
    if not remaining:
        raise ValueError('Expected complementary global Roboto coverage')
    faces = [face for face in re.findall(r'@font-face\{[^{}]*\}', html)
             if re.search(r'font-family:\s*[\'"]?Roboto(?:[\'"]?\s*;)', face)]
    if len(faces) != 2:
        raise ValueError('Expected two original Roboto faces')
    # Keep the critical and complementary faces paired at each fixed CSS weight.
    weights = set()
    for face in faces:
        weight_match = re.search(r'font-weight:\s*(300|400)\s*;', face)
        if not weight_match or 'unicode-range' in face:
            raise ValueError('Unrecognized original Roboto face')
        weight = int(weight_match[1])
        if FONT_PATHS[weight] not in face:
            raise ValueError('Unexpected original Roboto source')
        weights.add(weight)
        fallback = face[:-1].rstrip(';') + ';unicode-range:' + _unicode_range(remaining) + '}'
        inline = ('@font-face{font-family:Roboto;src:url("' + _data_uri('font/woff2', fonts[weight]) +
                  '") format("woff2");font-weight:' + str(weight) + ';font-display:swap;unicode-range:' +
                  _unicode_range(critical) + '}')
        html = html.replace(face, inline + fallback, 1)
    if weights != {300, 400}:
        raise ValueError('Missing Roboto weight')
    # Remove only these fonts' preloads. The complementary faces remain demand-loaded.
    html = re.sub(r'<link\b[^>]*>', lambda match: '' if
                  re.search(r'\brel="preload"', match[0]) and
                  re.search(r'\bas="font"', match[0]) and
                  any(path in match[0] for path in FONT_PATHS.values()) else match[0], html)
    original_cover = (output / COVER).read_bytes()
    with Image.open(BytesIO(original_cover)) as opened:
        image = ImageOps.exif_transpose(opened).convert('RGB')
        if image.size != (2200, 1650):
            raise ValueError('Unexpected original Zabava cover dimensions')
        image = image.resize((704, 528), Image.Resampling.LANCZOS)
        encoded = BytesIO()
        image.save(encoded, 'AVIF', quality=COVER_QUALITY, speed=0, max_threads=1)
    cover = encoded.getvalue()
    candidate = _data_uri('image/avif', cover) + ' 704w'
    cover_match = re.search(r'(<figure\b[^>]*class="project-cover"[^>]*>\s*<picture>\s*)(<source\b[^>]*>)', html)
    if not cover_match or 'type="image/avif"' not in cover_match[2]:
        raise ValueError('Missing mobile Zabava cover source')
    # Present the first image with its text. Keep the gallery's asynchronous decoding.
    picture_end = html.index('</picture>', cover_match.end())
    rest = html[cover_match.end():picture_end]
    images = re.findall(r'<img\b[^>]*>', rest)
    attrs = _attributes(images[0]) if len(images) == 1 else {}
    if attrs.get('fetchpriority') != 'high' or 'decoding' in attrs:
        raise ValueError('Expected a high-priority Zabava cover without a decoding hint')
    rest = rest.replace(images[0], images[0][:-1] + ' decoding="sync">', 1)
    amended = _inline_smallest_candidate(cover_match[2], 'srcset', candidate)
    html = html[:cover_match.start(2)] + amended + rest + html[picture_end:]
    preloads = list(re.finditer(r'<link\b[^>]*data-case-cover-preload[^>]*>', html))
    if len(preloads) != 1 or 'type="image/avif"' not in preloads[0][0]:
        raise ValueError('Expected one mobile AVIF cover preload')
    preload = preloads[0]
    html = html[:preload.start()] + _inline_smallest_candidate(preload[0], 'imagesrcset', candidate) + html[preload.end():]
    logo = (output / LOGO).read_bytes()
    html = _optimize_logos(html, logo)
    tools = None
    if 'data-inline-page-critical="agent-tools.js"' in html:
        html = transform_critical_payload(output, html)
        tools = _lazy_tools(output)
    if tools:
        module = output / tools['filename']
        module.parent.mkdir(parents=True, exist_ok=True)
        module.write_text(tools['implementation'])
    page.write_text(html)
    digest = lambda data: hashlib.sha256(data).hexdigest()
    return {'page': ROUTE, 'html_bytes': len(html.encode()),
            'font_bytes': sum(map(len, fonts.values())),
            'font_sha256_by_weight': {str(weight): digest(data) for weight, data in fonts.items()},
            'critical_codepoints': sorted(critical), 'fallback_codepoints': sorted(remaining),
            'font_masters': {str(weight): digest((output / path).read_bytes()) for weight, path in FONT_PATHS.items()},
            'cover_bytes': len(cover), 'cover_sha256': digest(cover),
            'cover_source_sha256': digest(original_cover), 'cover_recipe': f'704x528:AVIF:q{COVER_QUALITY}:speed0:threads1:LANCZOS',
            'logo_bytes': len(logo), 'logo_sha256': digest(logo),
            'agent_tools': None if tools is None else {
                'module': tools['filename'], 'module_bytes': len(tools['implementation'].encode()),
                'module_sha256': tools['implementation_sha256'],
                'inline_bytes': len(tools['script'].encode()), 'source_sha256': tools['source_sha256']}}



def _combine_adjacent_styles(html):
    """Reduce stylesheet setup without moving rules across other head elements."""
    head, end, rest = html.partition('</head>')
    if not end:
        raise ValueError('Expected a closed Zabava head')
    block = r'<style data-page-styles="[0-9a-f]{12}">[^<]*</style>'

    def combine(match):
        parts = re.findall(r'>([^<]*)</style>', match[0])
        # These at-rules depend on being at the start of a stylesheet or on its scope.
        if any(re.search(r'@(charset|import|namespace)\b', css, re.I) or
               not css.rstrip().endswith('}') for css in parts):
            return match[0]
        css = ''.join(parts)
        digest = hashlib.sha256(css.encode()).hexdigest()[:12]
        return f'<style data-page-styles="{digest}">{css}</style>'

    return re.sub(block + r'(?:\s*' + block + ')+', combine, head) + end + rest


def _mobile_rendering(html):
    """Keep mobile rendering rules local to this case and its existing media query."""
    # The diagonal arrow isn't in Roboto. Use the same local faces as the
    # messengers before checking Arial, which remains a fallback. The story
    # link uses a different glyph (U+2193) and must keep its original stack.
    arrow_links = ('.analytics-consent__copy a,.gallery-grid button::after,.contact-phone,'
                   '.footer-project-links a,.header-call'
                   '{font-family:Roboto,"DejaVu Sans",PiskorArrow,Arial,sans-serif}')
    # The original aspect ratio reserves the full frame even without JS or metadata.
    # Keep the figure and caption in normal flow, including during anchor navigation.
    # Contain only the pending mobile picture at its exact ratio. Skipping the
    # whole subtree with content-visibility would hide its image from Chrome AX.
    style = ('<style>picture[data-zabava-gallery]{display:block}'
             '@media screen and (max-width:700px){'
             '.case-video>video[loading=lazy]:not(:fullscreen):not(:focus){content-visibility:auto}'
             '.case-images picture[data-zabava-gallery]{width:100%;aspect-ratio:4/3;contain:strict}'
             + arrow_links + '}</style>')
    if (html.count('</head>') != 1 or arrow_links in html or
            html.count('<figure class="case-video"><video controls playsinline loading="lazy"') != 1 or
            '.case-video video{display:block;width:100%;height:auto;aspect-ratio:1280/704;' not in html):
        raise ValueError('Expected one sized, lazy Zabava player with native controls')
    return html.replace('</head>', style + '</head>', 1)


def finish_zabava_mobile_assets(output):
    """Keep the original PNG and start Roboto decoding after the inline cover hint."""
    output = generated_root(output)
    page = output / ROUTE
    html = embed_critical_asset(page.read_text(), 'link', 'href', FAVICON_PNG, 'image/png', output, 1)
    html, icons = FAVICON_ICO.subn(lambda tag: f'{tag[1]} media="{DESKTOP_ICON_MEDIA}">', html)
    if icons != 1:
        raise ValueError('Zabava EN is missing its original desktop icon')
    html = _combine_adjacent_styles(html)
    html = prime_case_fonts(html, separate_weights=True)
    page.write_text(_mobile_rendering(defer_contact_masks(html)))
