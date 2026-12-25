"""Retain the responsive AVIF and archived font for Dolce Flower EN."""
import hashlib
import re
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from case_cover_first_paint import _scoped_case_roboto

ROUTE = Path('en/portfolio/2020/dolce-flower-lviv/index.html')


def optimize_dolce_first_paint(output):
    output = Path(output)
    page = output / ROUTE
    html = page.read_text()
    master = output / 'assets/portfolio/dolce-flower-lviv/dolce-flower-01-1440.webp'
    with Image.open(master) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
        image = image.resize((704, round(image.height * 704 / image.width)), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, 'AVIF', quality=40, speed=0, max_threads=2)
    data = buffer.getvalue()
    digest = hashlib.sha256(data).hexdigest()[:12]
    asset = output / 'assets/responsive/case-cover/portfolio/dolce-flower-lviv' / f'dolce-flower-01-704-{digest}.avif'
    asset.write_bytes(data)
    pattern = r'(/assets/responsive/case-cover/portfolio/dolce-flower-lviv/dolce-flower-01-768\.avif\?v=[a-f0-9]+ 768w)'
    html, count = re.subn(pattern, lambda match: '/' + asset.relative_to(output).as_posix() + '?v=' + digest + ' 704w, ' + match[1], html)
    if count != 2:
        raise ValueError('Dolce Flower preload and cover must both have the reviewed responsive candidate')

    controller = (output / 'analytics-consent.js').read_text()
    _, font, _, _ = _scoped_case_roboto(output, html, controller)
    font_hash = hashlib.sha256(font).hexdigest()[:12]
    font_asset = output / 'assets/fonts' / f'dolce-en-critical-{font_hash}.woff2'
    font_asset.write_bytes(font)
    # Older cached documents still reference the file. New pages share the inline font policy.
    page.write_text(html)
    return {'cover': len(data), 'font': len(font)}
