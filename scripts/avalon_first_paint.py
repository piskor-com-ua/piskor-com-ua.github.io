"""Scoped first-screen delivery experiment for Avalon Holiday EN."""
import hashlib
import re
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from case_cover_first_paint import _scoped_case_roboto
from critical_roboto import asset_data_uri

ROUTE = Path('en/portfolio/2023/avalon-holiday-apartment/index.html')
EXTERNAL_REGISTER = 'data-avalon-external-register'


def externalize_registration(output, html, *, create=False):
    """Keep the exact reviewed registration, but fetch it as a deferred script."""
    pattern = re.compile(
        r'(<script\b(?=[^>]*\bdata-inline-page-critical="agent-tools\.js")'
        r'(?=[^>]*\bdata-case-executor-tools\b)[^>]*>)([\s\S]*?)(</script>)')
    matches = list(pattern.finditer(html))
    if len(matches) != 1 or EXTERNAL_REGISTER in html:
        raise ValueError('Expected one reviewed Avalon agent registration')
    match = matches[0]
    source = match[2]
    if not source.startswith('document.addEventListener("DOMContentLoaded",'):
        raise ValueError('Expected the reviewed DOM-ready registration')
    digest = hashlib.sha256(source.encode()).hexdigest()[:12]
    asset = Path(output) / 'assets' / f'avalon-agent-register-{digest}.js'
    if create:
        asset.write_text(source)
    elif not asset.is_file() or asset.read_text() != source:
        raise ValueError('Missing or changed Avalon agent registration')
    tag = match[1][:-1] + (f' defer fetchpriority="low" {EXTERNAL_REGISTER}'
                          f' src="/assets/{asset.name}?v={digest}"></script>')
    return html[:match.start()] + tag + html[match.end():]


def optimize_avalon_first_paint(output):
    output = Path(output)
    page = output / ROUTE
    html = page.read_text()
    master = output / 'assets/portfolio/avalon-holiday-apartment/avalon-holiday-apartment-01-2200.webp'
    with Image.open(master) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
        image = image.resize((704, round(image.height * 704 / image.width)), Image.Resampling.LANCZOS)
        variants = {}
        # The previous HTML can remain in browser caches after a CDN purge.
        # Keep its content-addressed cover available alongside the new one.
        for quality in (50, 40):
            buffer = BytesIO()
            image.save(buffer, 'AVIF', quality=quality, speed=0, max_threads=2)
            data = buffer.getvalue()
            digest = hashlib.sha256(data).hexdigest()[:12]
            asset = output / 'assets/responsive/case-cover/portfolio/avalon-holiday-apartment' / f'avalon-holiday-apartment-01-704-{digest}.avif'
            asset.write_bytes(data)
            variants[quality] = (data, digest, asset)
    data, digest, asset = variants[40]
    pattern = r'(/assets/responsive/case-cover/portfolio/avalon-holiday-apartment/avalon-holiday-apartment-01-768\.avif\?v=[a-f0-9]+ 768w)'
    html, count = re.subn(pattern, lambda match: '/' + asset.relative_to(output).as_posix() + '?v=' + digest + ' 704w, ' + match[1], html)
    if count != 2:
        raise ValueError('Avalon preload and cover must both have the reviewed responsive candidate')

    controller = (output / 'analytics-consent.js').read_text()
    html, font, _, _ = _scoped_case_roboto(output, html, controller)
    data_url = asset_data_uri('font/woff2', font)
    font_hash = hashlib.sha256(font).hexdigest()[:12]
    font_asset = output / 'assets/fonts' / f'avalon-en-critical-{font_hash}.woff2'
    font_asset.write_bytes(font)
    if html.count(data_url) != 2:
        raise ValueError('Expected the same verified Roboto font in both faces')
    font_url = '/' + font_asset.relative_to(output).as_posix() + '?v=' + font_hash
    html = html.replace(data_url, font_url)
    html = html.replace('</head>', f'<link rel="preload" as="font" fetchpriority="low" type="font/woff2" crossorigin href="{font_url}"></head>', 1)

    icon = re.compile(r'(<link rel="icon" href="/assets/favicon\.ico\?v=[a-f0-9]+" sizes="any")>')
    html, count = icon.subn(r'\1 media="(min-width: 701px)">', html)
    if count != 1:
        raise ValueError('Expected the standard favicon')
    if len(re.findall(r'/assets/favicon-32\.png\?v=[a-f0-9]+', html)) != 1:
        raise ValueError('Expected one 32-pixel favicon')
    html, count = re.subn(r'(<img src="/assets/piskor-logo\.png\?v=[a-f0-9]+")', r'\1 fetchpriority="low"', html, count=1)
    if count != 1:
        raise ValueError('Expected one studio logo')
    page.write_text(externalize_registration(output, html, create=True))
    return {'cover': len(data), 'font': len(font)}
