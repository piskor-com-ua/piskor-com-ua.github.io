"""Package the prerendered home fonts without changing interactive scripts."""
from hashlib import sha256
from io import BytesIO
import re

from PIL import Image, ImageOps

from agent_catalog import Document
from case_minification import minify_fragment
from critical_roboto import consent_copy, critical_characters, inline_critical_roboto
from first_paint import HOME_INLINE_PAGES, generated_root, validate_home_inline_scripts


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
        labels = root.find(lambda node: node.tag in {'b', 'strong'} or
                           node.has_class('eyebrow') or node.has_class('story-brand'))
        title = consent_copy(controller, language, has_notice=False)['title']
        regular = ' '.join([title, *(node.text() for node in labels)])
        characters = critical_characters(html, controller, language, has_notice=False)
        html, font, _, _ = inline_critical_roboto(
            output, html, characters, regular_characters=set(map(ord, regular + regular.upper())))
        # Compile only these inline styles, preserving the SSR DOM and the
        # source-verified controllers. The minifier refreshes each style digest.
        styles = re.findall(r'<style data-page-styles="[^"]+">.*?</style>', html, re.S)
        if not styles or not any('data:font/woff2' in tag for tag in styles):
            raise ValueError('Missing inline home styles or Roboto subset')
        compact = minify_fragment(''.join(styles))
        replacements = re.findall(r'<style data-page-styles="[^"]+">.*?</style>', compact, re.S)
        for before, after in zip(styles, replacements, strict=True):
            html = html.replace(before, after, 1)
        validate_home_inline_scripts(output, html)
        page.write_text(html)
        sizes[language] = len(font)
    return sizes
