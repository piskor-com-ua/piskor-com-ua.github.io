"""Embed existing critical media on the two residential landing pages."""
import hashlib
import re
from urllib.parse import urlsplit

from critical_roboto import asset_data_uri, critical_characters, inline_critical_roboto
from first_paint import generated_root
from interior_consent import INTERIOR_LANDING_PAGES, interior_consent
from landing_cover import compact_inline_cover


def embed_critical_asset(html, tag, attribute, path, mime, output, expected_count):
    pattern = (r'(<'+ tag + r'\b[^>]*?\b' + attribute + r'=")/'
               + re.escape(path) + r'(?:\?v=[0-9a-f]+)?"')
    uri = asset_data_uri(mime, (output / path).read_bytes())
    amended, count = re.subn(pattern, lambda match: match[1] + uri + '"', html)
    if count != expected_count:
        raise ValueError('Unexpected interior critical resource count: ' + path)
    return amended


def preload_header_logo(output, html, marker):
    """Let the scanner discover the existing WebP before the inline font."""
    path = 'assets/responsive/piskor-logo.webp'
    version = hashlib.sha256((output / path).read_bytes()).hexdigest()[:12]
    url = f'/{path}?v={version}'
    if html.count(f'srcset="{url}"') != 2 or marker in html:
        raise ValueError('Expected two matching versioned logo sources')
    link = (f'<link rel="preload" as="image" href="{url}" type="image/webp" '
            f'fetchpriority="low" {marker}>')
    html, count = re.subn(r'<meta name="viewport"[^>]*>', lambda m: m[0] + link, html)
    if count != 1:
        raise ValueError('Expected a single viewport before the logo preload')
    return html


def _embed_mobile_hero(output, html, *, inline_quality):
    preload, = re.finditer(r'<link\b[^>]*\bdata-interior-hero-preload\b[^>]*>', html)
    srcset_match = re.search(r'\bimagesrcset="([^"]+)"', preload[0])
    if not srcset_match:
        raise ValueError('Missing interior mobile preload candidates')
    srcset = srcset_match[1]
    candidate, = re.findall(r'(?:^|, )(/assets/responsive/case-cover/interior-hero/[^, ]+) 768w(?:,|$)', srcset)
    picture, = re.finditer(r'<picture>\s*<source\b[^>]*>\s*<img\b[^>]*\bdata-interior-hero\b[^>]*>\s*</picture>',
                           html)
    if f'srcset="{srcset}"' not in picture[0] or 'fetchpriority="high"' not in picture[0]:
        raise ValueError('Interior hero no longer matches its priority and responsive sources')
    relative = urlsplit(candidate).path.lstrip('/')
    crop = re.fullmatch(r'assets/responsive/case-cover/interior-hero/portfolio/'
                        r'vienna-classic-apartment/view-16-crop-(\d+)-(\d+)-(\d+)-(\d+)-768\.avif', relative)
    if not crop:
        raise ValueError('Unexpected Vienna cover source or crop')
    source = output / 'assets/portfolio/vienna-classic-apartment/view-16-2200.webp'
    crop_box = tuple(map(int, crop.groups()))
    baseline = output / relative
    # Prepare both representations before replacing the generated 768px file.
    inline_width = 656
    inline = compact_inline_cover(source, baseline, quality=inline_quality, crop=crop_box, width=inline_width)
    responsive = compact_inline_cover(source, baseline, quality=24, crop=crop_box)
    resource = f"{asset_data_uri('image/avif', inline)} {inline_width}w, {candidate}"
    embedded = picture[0].replace(candidate, resource, 1)
    baseline.write_bytes(responsive)
    # Keep 768px and wider candidates available when the actual viewport or DPR
    # needs them. The eager picture is the sole discovery point on mobile.
    return html.replace(picture[0], embedded, 1).replace(preload[0], '', 1)


def optimize_interior_landings(output):
    output = generated_root(output)
    pages = []
    controller = interior_consent((output / 'analytics-consent.js').read_text())
    for relative in sorted(INTERIOR_LANDING_PAGES):
        page = output / relative
        if not page.is_file():
            continue
        html = page.read_text()
        lang = 'en' if relative.startswith('en/') else 'uk'
        html, _, _, _ = inline_critical_roboto(output, html, critical_characters(html, controller, lang))
        if lang == 'en':
            # Share one cacheable WebP between header and footer. Keep the
            # mobile cover inline and at high priority.
            html = preload_header_logo(output, html, 'data-interior-logo-preload')
        else:
            html = embed_critical_asset(html, 'source', 'srcset', 'assets/responsive/piskor-logo.webp',
                                        'image/webp', output, 2)
        html = embed_critical_asset(html, 'link', 'href', 'assets/favicon.ico',
                          'image/x-icon', output, 1)
        # Keep the reviewed crop and large candidates. Only EN sends a smaller
        # embedded rendition with the HTML on the standard mobile profile.
        inline_quality = 21 if lang == 'en' else 24
        pages.append((page, _embed_mobile_hero(output, html, inline_quality=inline_quality)))
    for page, html in pages:
        page.write_text(html)
    return len(pages)
