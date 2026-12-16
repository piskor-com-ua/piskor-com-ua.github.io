"""Scoped first-screen delivery experiment for Sholts EN."""
import hashlib
import re
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from case_cover_first_paint import _scoped_case_roboto
from critical_roboto import asset_data_uri

ROUTE = Path('en/portfolio/2020/sholts-restaurant-drohobych/index.html')


def optimize_sholts_first_paint(output):
    output = Path(output)
    page = output / ROUTE
    html = page.read_text()
    master = output / 'assets/portfolio/sholts-restaurant-drohobych/vaults-01-2200.webp'
    with Image.open(master) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
        image = image.resize((800, round(image.height * 800 / image.width)), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, 'AVIF', quality=32, speed=0, max_threads=2)
    data = buffer.getvalue()
    digest = hashlib.sha256(data).hexdigest()[:12]
    asset = output / 'assets/responsive/case-cover/portfolio/sholts-restaurant-drohobych' / f'vaults-01-800-{digest}.avif'
    asset.write_bytes(data)
    pattern = r'(/assets/responsive/case-cover/portfolio/sholts-restaurant-drohobych/vaults-01-832\.avif\?v=[a-f0-9]+ 832w)'
    html, count = re.subn(pattern, lambda match: '/' + asset.relative_to(output).as_posix() + '?v=' + digest + ' 800w, ' + match[1], html)
    if count != 2:
        raise ValueError('Sholts preload and cover must both have the reviewed responsive candidate')

    controller = (output / 'analytics-consent.js').read_text()
    html, font, _, _ = _scoped_case_roboto(output, html, controller)
    data_url = asset_data_uri('font/woff2', font)
    font_hash = hashlib.sha256(font).hexdigest()[:12]
    font_asset = output / 'assets/fonts' / f'sholts-en-critical-{font_hash}.woff2'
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
    page.write_text(html)
    return {'cover': len(data), 'font': len(font)}
