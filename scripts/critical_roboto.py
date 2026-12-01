"""Exact endpoint Roboto subsets and data URLs for scoped first-paint profiles."""
import ast
import base64
from html.parser import HTMLParser
from io import BytesIO
import re

from fontTools import subset, varLib
from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, SourceDescriptor
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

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
        consent = ' '.join(ast.literal_eval(value) for _, value in fields)
    except (ValueError, SyntaxError) as error:
        raise ValueError('Unrecognized consent string escape') from error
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


def _variable_font(output, characters):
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
    worker = subset.Subsetter(options=options)
    worker.populate(unicodes=critical)
    worker.subset(font)
    if set(font.getBestCmap()) != critical or not all(tag in font for tag in ('GSUB', 'GPOS', 'GDEF')):
        raise ValueError('Critical Roboto lost coverage or layout tables')
    font.flavor = 'woff2'
    data = BytesIO()
    font.save(data)
    return data.getvalue(), critical, available - critical


def asset_data_uri(kind, data):
    return 'data:' + kind + ';base64,' + base64.b64encode(data).decode('ascii')


def inline_critical_roboto(output, html, critical_text):
    font, critical, remaining = _variable_font(output, critical_text)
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
              '") format("woff2");font-weight:{weight};font-display:swap;unicode-range:' +
              _unicode_range(critical) + '}')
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
        html = html.replace(face, inline.replace('{weight}', str(weight)) + fallback, 1)
    if weights != {300, 400}:
        raise ValueError('Missing Roboto weight')
    # Remove only these fonts' preloads. The complementary faces remain demand-loaded.
    html = re.sub(r'<link\b[^>]*>', lambda match: '' if
                  re.search(r'\brel="preload"', match[0]) and
                  re.search(r'\bas="font"', match[0]) and
                  any(path in match[0] for path in FONT_PATHS.values()) else match[0], html)
    return html, font, critical, remaining
