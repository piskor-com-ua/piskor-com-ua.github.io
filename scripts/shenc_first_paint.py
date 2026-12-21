"""Scoped first-screen delivery for the Ukrainian Shenc Park case."""
import hashlib
import re
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from case_cover_first_paint import _scoped_case_roboto
from critical_roboto import asset_data_uri
from interior_first_paint import embed_critical_asset
from mobile_lcp_cover_delivery import _attributes, _cover_tags, _replace_attribute

ROUTE = Path('portfolio/2020/shenc-park-yavoriv/index.html')
INLINE_MEDIA = '(width <= 413px) and (resolution <= 1.75dppx)'
PRELOAD_MEDIA = '(width <= 700px) and ((width > 413px) or (resolution > 1.75dppx))'


def _inline_mobile_cover(html, data):
    # 640px covers the real 365px frame at 413 CSS px and DPR <= 1.75.
    # All other viewports retain the original responsive AVIF and preload.
    _, source, _, preload, _ = _cover_tags(html)
    source_attrs, preload_attrs = _attributes(source), _attributes(preload)
    if (source_attrs.get('media') != '(max-width: 700px)' or
            preload_attrs.get('media') != '(max-width: 700px)' or
            source_attrs.get('srcset') != preload_attrs.get('imagesrcset') or
            source_attrs.get('sizes') != preload_attrs.get('imagesizes')):
        raise ValueError('Shenc Park cover or preload changed')
    uri = asset_data_uri('image/avif', data)
    inline = (f'<source type="image/avif" media="{INLINE_MEDIA}" '
              f'srcset="{uri} 640w" sizes="{source_attrs["sizes"]}" data-shenc-inline-cover>')
    html = html.replace(source, inline + source, 1)
    return html.replace(preload, _replace_attribute(preload, 'media', PRELOAD_MEDIA), 1)


FONT_ACTIVATION = (
    '<script data-shenc-font-activation>(()=>{'
    'const e=document.querySelector("style[data-shenc-deferred-fonts]"),'
    'n=["pointerdown","keydown","focusin"];'
    'function a(){e.media="all";for(const t of n)window.removeEventListener(t,a)}'
    'window.addEventListener("load",a,{once:true});'
    'for(const t of n)window.addEventListener(t,a,{once:true})'
    '})()</script>'
)


def _defer_complementary_fonts(html):
    """Keep verified page glyphs immediate; restore other glyphs on load/input."""
    faces = [face for face in re.findall(r'@font-face\{[^{}]*\}', html)
             if 'font-family:Roboto;' in face]
    if len(faces) != 4 or 'data-shenc-deferred-fonts' in html:
        raise ValueError('Expected the four reviewed Roboto faces')
    fallback = []
    for weight, path in [(300, 'assets/fonts/roboto-light-subset.woff2'),
                         (400, 'assets/fonts/roboto-regular-subset.woff2')]:
        selected = [face for face in faces if path in face and
                    f'font-weight:{weight};' in face and 'unicode-range:' in face]
        if len(selected) != 1 or html.count(selected[0]) != 1:
            raise ValueError('Expected one complementary Roboto face per weight')
        fallback.append(selected[0])
    critical = [face for face in faces if 'data:font/woff2;base64,' in face]
    weights = [re.search(r'font-weight:(300|400);', face) for face in critical]
    if len(critical) != 2 or any(match is None for match in weights) or {match[1] for match in weights} != {'300', '400'}:
        raise ValueError('Expected two immediate subset faces')
    for face in fallback:
        html = html.replace(face, '', 1)
    deferred = ''.join(fallback)
    additional = ('<style media="not all" data-shenc-deferred-fonts>' + deferred + '</style>'
                  '<noscript><style>' + deferred + '</style></noscript>' + FONT_ACTIVATION)
    if html.count('</head>') != 1:
        raise ValueError('Expected a single document head')
    return html.replace('</head>', additional + '</head>', 1)


def optimize_shenc_first_paint(output):
    output = Path(output)
    page = output / ROUTE
    html = page.read_text()
    master = output / 'assets/portfolio/shenc-park-yavoriv/restaurant-02-1440.webp'
    with Image.open(master) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
        image = image.resize((640, round(image.height * 640 / image.width)), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, 'AVIF', quality=42, speed=0, max_threads=2)
    data = buffer.getvalue()
    compact = BytesIO()
    image.save(compact, 'AVIF', quality=25, speed=0, max_threads=2)
    compact_data = compact.getvalue()
    digest = hashlib.sha256(data).hexdigest()[:12]
    asset = output / 'assets/responsive/case-cover/portfolio/shenc-park-yavoriv' / f'restaurant-02-640-{digest}.avif'
    asset.write_bytes(data)
    pattern = r'/assets/responsive/case-cover/portfolio/shenc-park-yavoriv/restaurant-02-640\.avif\?v=[a-f0-9]+ 640w'
    replacement = '/' + asset.relative_to(output).as_posix() + '?v=' + digest + ' 640w'
    html, count = re.subn(pattern, lambda _: replacement, html)
    if count != 2:
        raise ValueError('Expected the same reviewed 640w cover in preload and source')

    html = _inline_mobile_cover(html, compact_data)
    _, _, image_tag, _, _ = _cover_tags(html)
    if 'decoding=' in image_tag:
        raise ValueError('Unexpected existing Shenc Park cover decoding hint')
    html = html.replace(image_tag, image_tag[:-1] + ' decoding="sync">', 1)
    controller = (output / 'analytics-consent.js').read_text()
    html, font, _, _ = _scoped_case_roboto(output, html, controller)
    html = _defer_complementary_fonts(html)
    data_url = asset_data_uri('font/woff2', font)
    font_hash = hashlib.sha256(font).hexdigest()[:12]
    font_asset = output / 'assets/fonts' / f'shenc-uk-critical-{font_hash}.woff2'
    # Keep previous hashed URLs available to cached versions of the page.
    for asset in Path(__file__).with_name('retained-fonts').glob('shenc-uk-critical-*.woff2'):
        archived = asset.read_bytes()
        if asset.name != f'shenc-uk-critical-{hashlib.sha256(archived).hexdigest()[:12]}.woff2':
            raise ValueError('Archived Shenc Park font hash does not match its name')
        (font_asset.parent / asset.name).write_bytes(archived)
    font_asset.write_bytes(font)
    if html.count(data_url) != 2:
        raise ValueError('Expected the same verified Roboto font in both faces')
    # Reuse the exact font in both declarations; a third data-URL preload
    # delays parsing without a network benefit. Retain the old asset for cached HTML.
    icon = re.compile(r'(<link rel="icon" href="/assets/favicon\.ico\?v=[a-f0-9]+" sizes="any")>')
    html, count = icon.subn(r'\1 media="(min-width: 701px)">', html)
    if count != 1 or len(re.findall(r'/assets/favicon-32\.png\?v=[a-f0-9]+', html)) != 1:
        raise ValueError('Expected the original favicon pair')
    html = embed_critical_asset(html, 'link', 'href', 'assets/favicon-32.png', 'image/png', output, 1)
    html, count = re.subn(r'(<img src="/assets/piskor-logo\.png\?v=[a-f0-9]+")', r'\1 fetchpriority="low"', html, count=1)
    if count != 1:
        raise ValueError('Expected the original studio logo')
    page.write_text(html)
    return {'cover': len(data), 'inline_cover': len(compact_data), 'font': len(font)}
