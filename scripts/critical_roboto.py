"""Exact endpoint Roboto subsets and data URLs for scoped first-paint profiles."""
import ast
import base64
from collections import defaultdict
from copy import deepcopy
from html.parser import HTMLParser
from io import BytesIO
import re

from fontTools import subset, varLib
from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, SourceDescriptor
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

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

UPPERCASE_CLASSES = frozenset({'eyebrow', 'house-eyebrow'})

FONT_PATHS = {300: 'assets/fonts/roboto-light-subset.woff2',
              400: 'assets/fonts/roboto-regular-subset.woff2'}


class _VisibleText(HTMLParser):
    """Exclude inert/document metadata; retain inline CSS for generated content."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.text, self.css, self.uppercase = [], [], []
        self.uppercase_paragraph = False
        self.unknown_case_scope = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        has_case_class = bool(UPPERCASE_CLASSES.intersection((attrs.get('class') or '').split()))
        if tag == 'p':
            self.uppercase_paragraph = has_case_class
        elif has_case_class:
            self.unknown_case_scope = True
        if 'text-transform' in (attrs.get('style') or '').lower():
            self.unknown_case_scope = True
        if tag in {'head', 'script', 'style', 'template'}:
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if tag == 'p':
            self.uppercase_paragraph = False
        if tag in {'head', 'script', 'style', 'template'}:
            if not self.hidden or self.hidden.pop() != tag:
                raise ValueError('Malformed page text container')

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)
            if self.uppercase_paragraph:
                self.uppercase.append(data.upper())
        if self.hidden and self.hidden[-1] == 'style':
            self.css.append(data)


def consent_copy(controller, language, *, has_notice=True):
    """Read the verified localized string fields from the consent controller."""
    match = re.search(r'const copy = isEnglish \? \{(.*?)\} : \{(.*?)\};', controller, re.S)
    if not match or language not in {'en', 'uk'}:
        raise ValueError('Unrecognized local consent copy')
    copy = match[1 if language == 'en' else 2]
    fields = re.findall(r"(\w+)\s*:\s*('(?:\\.|[^'\\])*')\s*(?:,|$)", copy.strip())
    expected = {'title', 'description', 'accept', 'reject', 'settings', 'learn', 'label'}
    if has_notice:
        expected.add('notice')
    if len(fields) != len(expected) or {key for key, _ in fields} != expected:
        raise ValueError('Unrecognized local consent fields')
    # Reject expressions, comments and unparsed object members rather than
    # accidentally producing a subset from a partial JavaScript object.
    residue = re.sub(r"\w+\s*:\s*'(?:\\.|[^'\\])*'\s*,?", '', copy).strip()
    if residue:
        raise ValueError('Unparsed local consent expression')
    try:
        return {key: ast.literal_eval(value) for key, value in fields}
    except (ValueError, SyntaxError) as error:
        raise ValueError('Unrecognized consent string escape') from error


def critical_characters(html, controller, language='en', *, has_notice=True):
    """Unknown consent syntax fails before writes; other glyphs keep global coverage.

    The reviewed gallery controller constructs only numeric positions, slash,
    middle dot and existing captions. Native video controls also render a
    numeric timer with a colon. Include those plus the uppercase eyebrow
    text. Styles outside the reviewed selectors retain the full case coverage.
    Inert templates and unvisited dynamic text keep the original fallback.
    """
    parser = _VisibleText()
    parser.feed(html)
    parser.close()
    if parser.hidden:
        raise ValueError('Unclosed page text container')
    consent = ' '.join(consent_copy(controller, language, has_notice=has_notice).values())
    content = re.findall(r'''content\s*:\s*['"]([^'"]*)['"]''', '\n'.join(parser.css))
    css_text = ''.join(re.sub(r'\\([0-9a-fA-F]{1,6})\s?',
                              lambda value: chr(int(value[1], 16)), value)
                       for value in content)
    text = ' '.join(parser.text) + ' ' + consent + ' ' + css_text + ' 0123456789 / · :'
    # Only the reviewed eyebrow styles uppercase these pages. Retain the
    # conservative full-case subset if authored CSS or markup adds a new scope.
    css = '\n'.join(parser.css)
    transform_rules = re.findall(r'([^{}]+)\{[^{}]*?\btext-transform\s*:\s*([^;{}]+)', css, re.I)
    expected_selectors = {'.' + class_name for class_name in UPPERCASE_CLASSES}
    if (parser.unknown_case_scope or
            len(transform_rules) != len(re.findall(r'\btext-transform\s*:', css, re.I)) or
            any(selector.strip() not in expected_selectors or value.strip() != 'uppercase'
                for selector, value in transform_rules)):
        return set(map(ord, text + text.upper()))
    return set(map(ord, text + ''.join(parser.uppercase) + css_text.upper()))


def _unicode_range(codes):
    runs = []
    for value in sorted(codes):
        if runs and value == runs[-1][1] + 1:
            runs[-1][1] = value
        else:
            runs.append([value, value])
    return ','.join(f'U+{a:x}' + (f'-{b:x}' if a != b else '') for a, b in runs)


def _outline(font, name, location=None):
    glyphs = font.getGlyphSet(location=location)
    pen = DecomposingRecordingPen(glyphs)
    glyphs[name].draw(pen)
    return pen.value, glyphs[name].width


def _subset_pair_positions(font, text):
    """Keep explicit kerning pairs for a closed text inventory, including inactive panels."""
    # Class-based kerning, alternates and composite/ambiguous mappings are kept.
    # Numeric controls can change at runtime, even without a reload.
    letters = defaultdict(set)
    for code, glyph in font.getBestCmap().items():
        letters[glyph].add(chr(code))
    pairs = set(zip(text, text[1:]))

    def needed(first, second):
        if len(letters[first]) != 1 or len(letters[second]) != 1:
            return True
        a, b = next(iter(letters[first])), next(iter(letters[second]))
        return (a, b) in pairs or a.isdigit() or b.isdigit()

    for lookup in font['GPOS'].table.LookupList.Lookup:
        if lookup.LookupType != 2:
            continue
        for table in lookup.SubTable:
            if table.Format == 1:
                for first, group in zip(table.Coverage.glyphs, table.PairSet, strict=True):
                    group.PairValueRecord = [pair for pair in group.PairValueRecord
                                             if needed(first, pair.SecondGlyph)]


def _variable_font(output, characters, regular_characters=None, *, omit_fractions=False, kerning_text=None):
    """Rebuild from this build's static masters; never consume an opaque cache."""
    masters = {weight: TTFont(output / path, recalcTimestamp=False)
               for weight, path in FONT_PATHS.items()}
    light = masters[300]
    if any(font.getBestCmap() != light.getBestCmap() or
           font.getGlyphOrder() != light.getGlyphOrder() for font in masters.values()):
        raise ValueError('Roboto masters have different coverage or glyph order')
    designspace = DesignSpaceDocument()
    axis = AxisDescriptor()
    axis.name, axis.tag = 'Weight', 'wght'
    axis.minimum = axis.default = 300
    axis.maximum = 400
    designspace.addAxis(axis)
    for weight, master in masters.items():
        source = SourceDescriptor()
        source.name, source.location, source.font = f'Roboto-{weight}', {'Weight': weight}, master
        designspace.addSource(source)
    # IUP optimization can alter unrounded endpoints by fractional font units.
    font, _, _ = varLib.build(designspace, optimize=False)
    font.recalcTimestamp = False
    font['head'].created, font['head'].modified = light['head'].created, light['head'].modified
    for weight, master in masters.items():
        if any(_outline(master, glyph) != _outline(font, glyph, {'wght': weight})
               for glyph in master.getGlyphOrder()):
            raise ValueError('Variable Roboto changed endpoint outlines or advances')
        instance = instantiateVariableFont(font, {'wght': weight}, inplace=False, optimize=False)
        if instance['hmtx'].metrics != master['hmtx'].metrics:
            raise ValueError('Variable Roboto changed endpoint hmtx')
        for table, fields in [('hhea', ('ascent', 'descent', 'lineGap')),
                              ('OS/2', ('sTypoAscender', 'sTypoDescender', 'sTypoLineGap',
                                        'usWinAscent', 'usWinDescent'))]:
            if any(getattr(instance[table], field) != getattr(master[table], field) for field in fields):
                raise ValueError('Variable Roboto changed vertical metrics')
    available = set(light.getBestCmap())
    critical = characters & available
    if not critical:
        raise ValueError('Empty critical Roboto coverage')
    options = subset.Options()
    options.flavor = 'woff2'
    # Global masters are already unhinted; never introduce a second hinting policy.
    options.hinting = False
    options.layout_features = ['*']
    if omit_fractions:
        # The engineering controls use ordinary digits. Keep kerning and every
        # other layout feature, without the numerator/denominator glyph sets.
        features = {record.FeatureTag for table in ('GSUB', 'GPOS')
                    for record in font[table].table.FeatureList.FeatureRecord}
        options.layout_features = sorted(features - {'frac', 'numr', 'dnom'})
    worker = subset.Subsetter(options=options)
    worker.populate(unicodes=critical)
    worker.subset(font)
    if set(font.getBestCmap()) != critical or not all(tag in font for tag in ('GSUB', 'GPOS', 'GDEF')):
        raise ValueError('Critical Roboto lost coverage or layout tables')
    if regular_characters is not None:
        _retain_regular_variations(font, critical & regular_characters, options)
    if kerning_text is not None:
        _subset_pair_positions(font, kerning_text)
    font.flavor = 'woff2'
    data = BytesIO()
    font.save(data)
    return data.getvalue(), critical, available - critical


def _retain_regular_variations(font, regular_characters, options):
    # Keep the full light font. Only the regular outlines that the scoped
    # face advertises need weight-axis deltas, including shaping and composites.
    regular = deepcopy(font)
    closure = subset.Subsetter(options=options)
    closure.populate(unicodes=regular_characters)
    closure.subset(regular)
    retained = set(regular.getGlyphOrder())
    if not regular_characters or set(regular.getBestCmap()) != regular_characters:
        raise ValueError('Unexpected regular Roboto coverage')
    light_outlines = {glyph: _outline(font, glyph, {'wght': 300}) for glyph in font.getGlyphOrder()}
    regular_outlines = {glyph: _outline(font, glyph, {'wght': 400}) for glyph in retained}
    for glyph in font['gvar'].variations.keys() - retained:
        font['gvar'].variations[glyph] = []
    for weight, outlines in [(300, light_outlines), (400, regular_outlines)]:
        if any(_outline(font, glyph, {'wght': weight}) != outline for glyph, outline in outlines.items()):
            raise ValueError('Scoped Roboto changed an advertised glyph outline or advance')


def prime_case_fonts(html, *, separate_weights=False):
    """Prime each distinct inline WOFF2 once, immediately after the cover hint."""
    faces = re.findall(r'@font-face\{font-family:Roboto;src:url\("(data:font/woff2;base64,[^"]+)"\) '
                       r'format\("woff2"\);font-weight:(300|400);', html)
    sources = list(dict.fromkeys(uri for uri, _ in faces))
    if (len(faces) != 2 or len(sources) != (2 if separate_weights else 1) or
            {w for _, w in faces} != {'300', '400'} or 'as="font"' in html or 'PiskorArrow' in html):
        raise ValueError('Unexpected inline Roboto faces or prior hints')
    covers = list(re.finditer(r'<link\b[^>]*data-case-cover-preload[^>]*>', html))
    if len(covers) != 1 or html.count('</head>') != 1 or covers[0].end() > html.index('</head>'):
        raise ValueError('Expected a single responsive case cover preload in the head')
    hint = ''.join(f'<link rel="preload" as="font" type="font/woff2" crossorigin href="{uri}">'
                   for uri in sources)
    offset = covers[0].end()
    html = html[:offset] + hint + html[offset:]
    return html.replace('</head>', f'<style>{MOBILE_ARROW}</style></head>')


def asset_data_uri(kind, data):
    return 'data:' + kind + ';base64,' + base64.b64encode(data).decode('ascii')


def inline_critical_roboto(output, html, critical_text, *, regular_characters=None, omit_fractions=False,
                           kerning_text=None):
    # The active language pill uses Roboto 400 on every page. Include both
    # labels so an in-place locale switch never waits for a complementary face.
    if regular_characters is not None:
        regular_characters = regular_characters | set(map(ord, 'UAEN'))
    font, critical, remaining = _variable_font(output, critical_text, regular_characters,
                                               omit_fractions=omit_fractions, kerning_text=kerning_text)
    coverage = critical | remaining
    if not remaining:
        raise ValueError('Expected complementary global Roboto coverage')
    faces = [face for face in re.findall(r'@font-face\{[^{}]*\}', html)
             if re.search(r'font-family:\s*[\'"]?Roboto(?:[\'"]?\s*;)', face)]
    if len(faces) != 2:
        raise ValueError('Expected two original Roboto faces')
    # Fixed-weight declarations must match each complementary static face.
    # A 300–400 range can suppress same-family Cyrillic fallback in Chromium;
    # both declarations intentionally reuse one identical variable payload.
    inline = ('@font-face{font-family:Roboto;src:url("' + asset_data_uri('font/woff2', font) +
              '") format("woff2");font-weight:{weight};font-display:swap;unicode-range:{range}}')
    weights = set()
    for face in faces:
        weight_match = re.search(r'font-weight:\s*(300|400)\s*;', face)
        if not weight_match or 'unicode-range' in face:
            raise ValueError('Unrecognized original Roboto face')
        weight = int(weight_match[1])
        if FONT_PATHS[weight] not in face:
            raise ValueError('Unexpected original Roboto source')
        weights.add(weight)
        included = critical if weight == 300 or regular_characters is None else critical & regular_characters
        fallback = face[:-1].rstrip(';') + ';unicode-range:' + _unicode_range(coverage - included) + '}'
        local = inline.replace('{weight}', str(weight)).replace('{range}', _unicode_range(included))
        html = html.replace(face, local + fallback, 1)
    if weights != {300, 400}:
        raise ValueError('Missing Roboto weight')
    # Remove only these fonts' preloads. The complementary faces remain demand-loaded.
    html = re.sub(r'<link\b[^>]*>', lambda match: '' if
                  re.search(r'\brel="preload"', match[0]) and
                  re.search(r'\bas="font"', match[0]) and
                  any(path in match[0] for path in FONT_PATHS.values()) else match[0], html)
    return html, font, critical, remaining
