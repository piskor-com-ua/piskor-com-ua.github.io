"""Enforce media, discovery and accessibility contracts on the whole public artifact."""
from base64 import b64decode
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from urllib.parse import urlsplit, parse_qs
import hashlib
import json
import re
from PIL import Image
from agent_catalog import Document
from critical_roboto import MOBILE_ARROW
from first_paint import (ENGINEERING_INLINE_PAGES, SMART_GUIDE_SCOPES, HOME_INLINE_PAGES,
                         HOME_INLINE_MARKER, PAGE_INLINE_MARKER, SCOPED_ANNUAL_CATALOGS,
                         page_critical_profile, validate_home_inline_scripts, validate_page_inline_scripts)
from zabava_gallery_delivery import validate_zabava_gallery
from deferred_mobile_media import validate_deferred_mobile_media
from mobile_lcp_cover_delivery import validate_mobile_lcp_cover
from case_cover_first_paint import validate_case_cover_first_paint
from portfolio_picture_delivery import (ANNUAL_CATALOG_PROFILES, CATALOG_FIRST_PAINT_PROFILES,
                                        expand_portfolio_pictures)
from portfolio_first_paint import (ANNUAL_MAX_COVER_BYTES, ASPECT, COMPACT_MEDIA, COVER_DIRECTORY,
                                   COVER_MARKER, EXTERNAL_MEDIA, FIRST_CARD_LAYOUT, LOGO, LOGO_PRELOAD_MARKER,
                                   MAX_COVER_BYTES, WIDTH, UK_CATALOG, EN_CATALOG, EN_2024, UK_2026, RETAINED_CATALOG_ASSETS)


def card_label_text(node):
    """Keep real text-node boundaries; Node.text() invents spaces between tags."""
    if isinstance(node, str):
        return node
    if node.tag in {'script', 'style'} or 'hidden' in node.attrs or node.attrs.get('aria-hidden') == 'true':
        return ''
    return ''.join(card_label_text(child) for child in node.children)


output = Path('_site')
catalog = json.loads((output / 'project-catalog.json').read_text())
top10_font_preload_routes = {
    route['route'].lstrip('/') + 'index.html' if route['route'].endswith('/')
    else route['route'].lstrip('/')
    for route in json.loads(Path('scripts/mobile-si-top10-routes.json').read_text())['routes']
}
assert catalog['version'] == 1 and catalog['projects']
pairs = {}
assert len({(p['id'], p['language']) for p in catalog['projects']}) == len(catalog['projects'])
for project in catalog['projects']:
    pairs.setdefault(project['id'], set()).add(project['language'])
    target = output / project['url'].lstrip('/') / 'index.html'
    document = Document(target.read_text()).root
    for section in project['sections']:
        fragment = urlsplit(section['url']).fragment
        assert document.find(lambda n: n.attrs.get('id') == fragment), section['url']
    assert project['name'] and project['summary'] and project['sections'], project['url']
assert all(languages == {'uk', 'en'} for languages in pairs.values())
assert (output / 'llms.txt').read_text().startswith('# PISKOR Architect\n')
assert all('https://piskor.com.ua' + p['url'] in (output / 'llms.txt').read_text() for p in catalog['projects'])

expected_catalog_orders = {}
catalog_years = {}
for language, prefix in [('uk', ''), ('en', 'en/')]:
    localized = [project for project in catalog['projects'] if project['language'] == language]
    # Sort a composite unique key; never depend on a second sort preserving ties.
    ordered = sorted(localized, key=lambda project: (project['year'], project['id']), reverse=True)
    expected_catalog_orders[prefix + 'portfolio/index.html'] = [project['id'] for project in ordered]
    catalog_years[prefix] = sorted({str(project['year']) for project in ordered}, reverse=True)
    for year in {project['year'] for project in ordered}:
        expected_catalog_orders[prefix + 'portfolio/' + str(year) + '/index.html'] = [
            project['id'] for project in ordered if project['year'] == year]
checked_catalog_orders = set()

cards = 0
for page in output.rglob('*.html'):
    html = expand_portfolio_pictures(output, page, page.read_text())
    validate_zabava_gallery(output, page, html)
    validate_deferred_mobile_media(output, page, html)
    validate_mobile_lcp_cover(output, page, html)
    validate_case_cover_first_paint(output, page, html)
    semantic_html = re.sub(
        r'<noscript data-piskor-deferred-media-fallback>.*?</noscript>',
        '', html, flags=re.S)
    root = Document(semantic_html).root
    external_agents = root.find(lambda n: n.tag == 'script' and urlsplit(n.attrs.get('src', '')).path == '/agent-tools.js')
    inline_controllers = root.find(lambda n: n.tag == 'script' and (HOME_INLINE_MARKER in n.attrs or PAGE_INLINE_MARKER in n.attrs))
    inline_agents = [node for node in inline_controllers if node.attrs.get(HOME_INLINE_MARKER, node.attrs.get(PAGE_INLINE_MARKER)) == 'agent-tools.js']
    if page.relative_to(output).as_posix() in HOME_INLINE_PAGES:
        validate_home_inline_scripts(output, page.read_text(), compact=True)
        assert all(HOME_INLINE_MARKER in node.attrs for node in inline_controllers), str(page) + ': wrong home inline marker'
        assert not external_agents and len(inline_agents) == 1, str(page) + ': home agent execution coverage'
    elif page_critical_profile(output, page, page.read_text()):
        validate_page_inline_scripts(output, page, page.read_text())
        assert all(PAGE_INLINE_MARKER in node.attrs for node in inline_controllers), str(page) + ': wrong page inline marker'
        assert not external_agents and len(inline_agents) == 1, str(page) + ': page agent execution coverage'
    else:
        assert not inline_controllers, str(page) + ': unmeasured page must retain external controllers'
        assert len(external_agents) <= 1, str(page) + ': duplicate external agent controller'
    agents = external_agents + inline_agents
    for rel, href in [('ard', '/.well-known/ard.json'), ('ai-catalog', '/.well-known/ai-catalog.json')]:
        discovery = root.find(lambda n: n.tag == 'link' and n.attrs.get('rel') == rel)
        assert len(discovery) == (1 if agents else 0), str(page) + ': discovery coverage'
        if discovery:
            assert discovery[0].attrs.get('href') == href
    early = root.find(lambda n: n.tag == 'script' and 'data-consent-inline' in n.attrs)
    assert len(early) == 1, str(page) + ': missing early consent controller'
    assert not root.find(lambda n: n.tag == 'script' and urlsplit(n.attrs.get('src', '')).path == '/analytics-consent.js')
    font_preloads = root.find(lambda n: n.tag == 'link' and n.attrs.get('rel') == 'preload' and n.attrs.get('as') == 'font')
    assert all(not n.attrs.get('media') for n in font_preloads), str(page) + ': original Roboto must remain available in both viewport modes'
    relative_page = page.relative_to(output).as_posix()
    if relative_page in ENGINEERING_INLINE_PAGES | SMART_GUIDE_SCOPES:
        from engineering_minification import validate_engineering_consent
        assert validate_engineering_consent(output, html), str(page) + ': uncompiled consent'
        assert html.index('data-consent-inline') < html.index('<main'), str(page) + ': late consent'
        logo, = root.find(lambda n: n.tag == 'link' and 'data-engineering-logo-preload' in n.attrs)
        assert logo.attrs.get('fetchpriority') == 'low' and logo.attrs.get('as') == 'image'
        assert logo.attrs.get('type') == 'image/webp' and html.count('srcset="' + logo.attrs['href'] + '"') == 2
        assert html.index('data-engineering-logo-preload') < html.index('data:font/woff2')
    if relative_page in HOME_INLINE_PAGES:
        # The first paint no longer depends on a cross-request font preload.
        # Both declarations must embed the same WOFF2 and preserve fallback.
        faces = re.findall(
            r'@font-face\{font-family:Roboto;src:url\("(data:font/woff2;base64,[^"]+)"\) '
            r'format\("woff2"\);font-weight:(300|400);font-display:swap;unicode-range:[^}]+\}', html)
        assert len(faces) == 2 and {w for _, w in faces} == {'300', '400'}
        arrow, = re.findall(r'@font-face\{font-family:PiskorArrow;([^}]+)\}', html)
        assert 'unicode-range:u+2197' in arrow.lower() and 'src:local(' in arrow and 'url(' not in arrow
        preload, = font_preloads
        assert preload.attrs['href'] == faces[0][0] and 'crossorigin' in preload.attrs
        assert html.rindex('data-home-hero-preload') < html.index('as="font"') < html.index('@font-face')
        assert faces[0][0] == faces[1][0] and html.index(faces[0][0]) < html.index('</head>')
        assert b64decode(faces[0][0].split(',', 1)[1], validate=True).startswith(b'wOF2')
        for weight in ('light', 'regular'):
            assert f'/assets/fonts/roboto-{weight}-subset.woff2?v=' in html
    elif relative_page in top10_font_preload_routes:
        if relative_page in {
            'en/portfolio/2020/bartativ-house-reconstruction/index.html',
            'en/portfolio/2020/family-house-solonka/index.html',
            'en/portfolio/2020/meduza-lounge-lviv/index.html',
            'portfolio/2020/sholts-restaurant-drohobych/index.html',
            'en/portfolio/2021/davydiv-house/index.html',
            'portfolio/2023/avalon-holiday-apartment/index.html',
            'portfolio/2025/zamartynivska-apartment/index.html',
            'portfolio/2026/briukhovychi-house/index.html',
        }:
            inline_fonts = re.findall(
                r'@font-face\{font-family:Roboto;src:url\("(data:font/woff2;base64,[^"]+)"\) '
                r'format\("woff2"\);font-weight:(300|400);font-display:swap;unicode-range:[^}]+\}', html)
            assert len(inline_fonts) == 2 and {weight for _, weight in inline_fonts} == {'300', '400'}
            assert (len({source for source, _ in inline_fonts}) == 1 and len(font_preloads) == 1
                    and font_preloads[0].attrs.get('href') == inline_fonts[0][0]
                    and 'crossorigin' in font_preloads[0].attrs), (
                        str(page) + ': preload both original inline Roboto weights')
        else:
            regular_font = [node for node in font_preloads
                            if urlsplit(node.attrs.get('href', '')).path == '/assets/fonts/roboto-regular-subset.woff2']
            assert len(regular_font) == 1 and 'crossorigin' in regular_font[0].attrs, (
                str(page) + ': PSI critical request chain font must be preloaded once with CORS')
    case_font_hint = relative_page in {
        'portfolio/2020/shenc-park-yavoriv/index.html',
        'en/portfolio/2022/zabava-restaurant-sambir/index.html',
    }
    if case_font_hint:
        for name in ('whatsapp', 'viber'):
            mask = ('<span class="messenger-mark" aria-hidden="true">'
                    f'<span class="messenger-icon messenger-icon--{name}" aria-hidden="true"></span></span>')
            assert html.count(mask) == 1, relative_page
        assert html.count('class="messenger-mark"') == 2, relative_page
        assert html.count(MOBILE_ARROW) == 1, relative_page
        assert html.index('data-case-cover-preload') < html.index('as="font"') < html.index('@font-face'), relative_page
    if case_font_hint or relative_page in {'engineering-automation/index.html', 'en/engineering-automation/index.html'}:
        inline_roboto = re.findall(
            r'@font-face\{font-family:Roboto;src:url\("(data:font/woff2;base64,[^"]+)"\) '
            r'format\("woff2"\);font-weight:(300|400);font-display:swap;unicode-range:[^}]+\}', html)
        assert len(inline_roboto) == 2 and {weight for _, weight in inline_roboto} == {'300', '400'}, (
            str(page) + ': use both exact inline Roboto weights')
        sources = list(dict.fromkeys(source for source, _ in inline_roboto))
        separate = relative_page == 'en/portfolio/2022/zabava-restaurant-sambir/index.html'
        assert len(sources) == (2 if separate else 1), str(page) + ': unexpected Roboto payload count'
        assert [node.attrs.get('href') for node in font_preloads] == sources, str(page) + ': Roboto preload mismatch'
        assert all('crossorigin' in node.attrs and node.attrs.get('type') == 'font/woff2'
                   for node in font_preloads), str(page) + ': preload Roboto with CORS'
        for weight in ('light', 'regular'):
            assert re.search(r'/assets/fonts/roboto-' + weight + r'-subset\.woff2\?v=[a-f0-9]+', html), (
                str(page) + ': preserve the original Roboto coverage outside the inline subset')
    images = root.find(lambda n: n.tag == 'img' and
                       (n.attrs.get('src', '').startswith('/assets/') or
                        n.attrs.get('data-piskor-src', '').startswith('/assets/')))
    for image in images:
        attrs = image.attrs
        source = attrs.get('data-piskor-src', attrs.get('src', ''))
        path = output / urlsplit(source).path.lstrip('/')
        width, height = int(attrs['width']), int(attrs['height'])
        if path.suffix == '.svg':
            svg = ElementTree.parse(path).getroot()
            assert svg.tag == '{http://www.w3.org/2000/svg}svg', source
            _, _, view_width, view_height = map(float, svg.attrib['viewBox'].split())
            assert min(width, height, view_width, view_height) > 0, source
            assert width * view_height == height * view_width, str(page) + ': SVG aspect ratio'
        else:
            with Image.open(path) as opened:
                assert (width, height) == opened.size, str(page) + ': intrinsic dimensions'
        srcset = attrs.get('data-piskor-srcset', attrs.get('srcset'))
        if srcset:
            descriptors = set()
            for entry in srcset.split(','):
                reference, descriptor = entry.strip().split()
                assert descriptor not in descriptors, str(page) + ': repeated srcset width'
                descriptors.add(descriptor)
                with Image.open(output / urlsplit(reference).path.lstrip('/')) as opened:
                    assert descriptor == str(opened.width) + 'w', str(page) + ': false srcset descriptor'
        if image.has_class('portfolio-card-cover'):
            assert attrs.get('data-piskor-srcset', attrs.get('srcset')) and attrs.get('sizes')
            cards += 1
        if attrs.get('fetchpriority') == 'high':
            assert attrs.get('loading') != 'lazy', str(page) + ': lazy LCP image'
    page_cards = root.find(lambda n: n.has_class('portfolio-card-cover'))
    if page_cards:
        relative = page.relative_to(output).as_posix()
        assert relative in expected_catalog_orders, str(page) + ': unexpected catalog route'
        ordered_links = root.find(lambda n: n.tag == 'a' and n.has_class('portfolio-card'))
        assert [card.attrs.get('data-project-id') for card in ordered_links] == expected_catalog_orders[relative], str(page) + ': catalog must sort year DESC, project_id DESC'
        checked_catalog_orders.add(relative)
        assert page_cards[0].attrs.get('loading') == 'eager'
        assert page_cards[0].attrs.get('fetchpriority') == 'high'
        assert all(c.attrs.get('loading') == 'lazy' for c in page_cards[1:])
        links = root.find(lambda n: n.tag == 'a' and n.has_class('portfolio-card'))
        for card in links:
            heading = card.find(lambda n: n.tag == 'h3')
            label = ' '.join(card_label_text(card).split())
            assert len(heading) == 1 and card.attrs.get('aria-label') == label, str(page) + ': card accessible name must match its real text-node boundaries'
        sheets = root.find(lambda n: n.tag == 'link' and n.attrs.get('rel') == 'stylesheet')
        assert not sheets, str(page) + ': render-blocking catalog stylesheet'
        styles = root.find(lambda n: n.tag == 'style' and 'data-catalog-styles' in n.attrs)
        assert len(styles) == 1, str(page) + ': missing shared inline catalog styles'
        fonts = root.find(lambda n: n.tag == 'link' and n.attrs.get('rel') == 'preload' and n.attrs.get('as') == 'font')
        if relative in {UK_CATALOG, EN_CATALOG, UK_2026, EN_2024}:
            assert html.count(MOBILE_ARROW) == 1 and ''.join(styles[0].children).endswith(MOBILE_ARROW), relative
        else:
            assert 'PiskorArrow' not in html, relative
        assert html.count(FIRST_CARD_LAYOUT) == int(relative == UK_CATALOG), relative
        compact = relative in CATALOG_FIRST_PAINT_PROFILES
        prefix = 'en/' if relative.startswith('en/') else ''
        if relative != prefix + 'portfolio/index.html':
            nav, = root.find(lambda n: n.tag == 'nav' and n.has_class('catalog-years'))
            years = nav.find(lambda n: n.tag == 'a')
            assert [(a.text().strip(), a.attrs.get('href')) for a in years] == [
                (year, f'/{prefix}portfolio/{year}/') for year in catalog_years[prefix]], relative
            assert [(a.text().strip(), a.attrs['aria-current']) for a in years if 'aria-current' in a.attrs] == [
                (page.parent.name, 'page')], relative
            assert '.catalog-years-label{' in html and '.catalog-years a[aria-current]' in html, relative
        if relative == UK_CATALOG or relative in SCOPED_ANNUAL_CATALOGS:
            intro = html.index('class="catalog-intro"')
            assert html.index('</section>', intro) < html.index('data-consent-inline') < html.index('class="catalog-navigation"')
        if relative in {UK_CATALOG, EN_2024}:
            hint, = (node.attrs for node in fonts)
            url = hint['href']
            assert hint['type'] == 'font/woff2' and 'crossorigin' in hint
            assert url.startswith('data:font/woff2;base64,') and html.count(url) == 3
            font = b64decode(url.split(',', 1)[1], validate=True)
            digest = hashlib.sha256(font).hexdigest()[:12]
            assert font.startswith(b'wOF2')
            if relative == UK_CATALOG:
                assert (output / f'assets/fonts/catalog-uk-critical-{digest}.woff2').read_bytes() == font
            else:
                assert 'new ResizeObserver(' in html and '.disconnect()' in html, relative
            marker = 'data-portfolio-compact-preload' if relative == UK_CATALOG else 'data-catalog-cover-preload'
            assert html.index(marker) < html.index(url) < html.index('@font-face')
        else:
            assert {urlsplit(n.attrs['href']).path for n in fonts} == (set() if compact else {
                '/assets/fonts/roboto-light-subset.woff2', '/assets/fonts/roboto-regular-subset.woff2'})
        if relative == EN_2024 or relative in SCOPED_ANNUAL_CATALOGS:
            faces = re.findall(r'data:font/woff2;base64,([A-Za-z0-9+/=]+)', html)
            assert len(faces) == (3 if relative == EN_2024 else 2) and len(set(faces)) == 1, 'Share one inline Roboto subset'
            assert 'data-portfolio-lazy-agent-tools' in html and 'data-catalog-en-2024-agent-loader' not in html
            for asset in RETAINED_CATALOG_ASSETS:
                assert asset not in html and (output / asset).is_file(), asset
        pictures = root.find(lambda n: n.tag == 'picture' and n.find(lambda child: child.has_class('portfolio-card-cover')))
        assert len(pictures) == len(page_cards), str(page) + ': missing responsive format fallback'
        preloads = root.find(lambda n: n.tag == 'link' and n.attrs.get('rel') == 'preload' and n.attrs.get('as') == 'image')
        assert len(root.find(lambda n: n.tag == 'source' and COVER_MARKER in n.attrs)) == int(compact), (
            str(page) + ': compact cover source must stay route-scoped')
        assert len(preloads) == (2 if compact else 1), str(page) + ': unexpected catalog image preloads'
        preload, = (node.attrs for node in preloads if 'data-catalog-cover-preload' in node.attrs)
        first_sources = pictures[0].find(lambda n: n.tag == 'source')
        assert len(first_sources) == (2 if compact else 1), str(page) + ': first-card source count'
        if compact:
            attrs = first_sources[0].attrs
            assert COVER_MARKER in attrs and attrs.get('media') == COMPACT_MEDIA
            assert attrs.get('sizes') == first_sources[1].attrs.get('sizes') and attrs.get('type') == 'image/avif'
            uri, descriptor = attrs['srcset'].split()
            assert descriptor == f'{WIDTH}w'
            if relative == UK_CATALOG:
                hint, = (n.attrs for n in preloads if 'data-portfolio-compact-preload' in n.attrs)
                assert (hint['media'], hint['type'], hint['fetchpriority'], hint['href']) == (
                    COMPACT_MEDIA, 'image/avif', 'high', uri)
                assert re.fullmatch(f'/{COVER_DIRECTORY}/[a-f0-9]{{12}}[.]avif[?]v=[a-f0-9]{{12}}', uri)
                payload = (output / urlsplit(uri).path.lstrip('/')).read_bytes()
                expected = hashlib.sha256(payload).hexdigest()[:12]
                assert uri == f'/{COVER_DIRECTORY}/{expected}.avif?v={expected}'
            else:
                assert uri.startswith('data:image/avif;base64,')
                payload = b64decode(uri.split(',', 1)[1], validate=True)
            digest = hashlib.sha256(payload).hexdigest()[:12]
            assert (output / COVER_DIRECTORY / f'{digest}.avif').read_bytes() == payload
            max_bytes = ANNUAL_MAX_COVER_BYTES if relative in ANNUAL_CATALOG_PROFILES else MAX_COVER_BYTES
            assert len(payload) <= max_bytes, str(page) + ': compact cover byte budget'
            with Image.open(BytesIO(payload)) as opened:
                assert opened.format == 'AVIF' and opened.size == (WIDTH, round(WIDTH / ASPECT))
                opened.verify()
            icon, = root.find(lambda n: n.tag == 'link' and n.attrs.get('rel') == 'icon')
            if relative == EN_CATALOG or (relative in ANNUAL_CATALOG_PROFILES and relative != EN_2024):
                kind, encoded = icon.attrs['href'].split(',', 1)
                assert kind == 'data:image/png;base64'
                assert b64decode(encoded, validate=True) == (output / 'assets/favicon-32.png').read_bytes()
            else:
                assert urlsplit(icon.attrs['href']).path == '/assets/favicon-32.png'
                if relative == EN_2024:
                    digest = hashlib.sha256((output / 'assets/favicon-32.png').read_bytes()).hexdigest()[:12]
                    assert parse_qs(urlsplit(icon.attrs['href']).query) == {'v': [digest]}
            if relative == UK_CATALOG:
                assert LOGO_PRELOAD_MARKER not in html
                logos = re.findall(r'srcset="data:image/webp;base64,([^"]+)"', html)
                assert len(logos) == 2 and all(b64decode(data, validate=True) == (output / LOGO).read_bytes()
                                               for data in logos)
            else:
                logo, = (node.attrs for node in preloads if LOGO_PRELOAD_MARKER in node.attrs)
                assert urlsplit(logo['href']).path == f'/{LOGO}' and logo.get('type') == 'image/webp'
                assert html.count(f'srcset="{logo["href"]}"') == 2 and 'media' not in logo
                assert logo.get('fetchpriority') == 'low'
            logo_images = root.find(lambda n: n.tag == 'img' and urlsplit(n.attrs.get('src', '')).path
                                    == '/assets/piskor-logo.png')
            assert len(logo_images) == 2 and all(n.attrs.get('fetchpriority') == 'low' for n in logo_images)
        first_source = first_sources[-1].attrs
        for link_key, source_key in [('imagesrcset', 'srcset'), ('imagesizes', 'sizes'), ('type', 'type'), ('media', 'media')]:
            assert preload.get(link_key) == first_source[source_key], str(page) + ': preload does not match selected cover'
        assert preload.get('fetchpriority') == 'high' and 'href' not in preload
        assert html.index('name="viewport"') < html.index('data-catalog-cover-preload')
        if not compact:
            assert html.index('data-catalog-cover-preload') < html.index('as="font"')
        for index, picture in enumerate(pictures):
            sources = picture.find(lambda n: n.tag == 'source' and COVER_MARKER not in n.attrs)
            fallback = picture.find(lambda n: n.tag == 'img')[0]
            expected_media = EXTERNAL_MEDIA if compact and index == 0 else '(max-width: 700px)'
            assert len(sources) == 1 and sources[0].attrs.get('type') == 'image/avif'
            assert sources[0].attrs.get('media') == expected_media
            assert sources[0].attrs.get('sizes') == fallback.attrs['sizes']
            alternatives = sources[0].attrs.get(
                'data-piskor-srcset', sources[0].attrs.get('srcset', '')).split(',')
            webp_candidates = []
            webp_srcset = fallback.attrs.get(
                'data-piskor-srcset', fallback.attrs.get('srcset', ''))
            for webp in webp_srcset.split(','):
                with Image.open(output / urlsplit(webp.strip().split()[0]).path.lstrip('/')) as original:
                    webp_candidates.append(original.size)
            native_width, native_height = max(webp_candidates)
            descriptors = set()
            for entry in alternatives:
                reference, descriptor = entry.strip().split()
                assert descriptor not in descriptors, str(page) + ': repeated AVIF candidate'
                descriptors.add(descriptor)
                target = output / urlsplit(reference).path.lstrip('/')
                with Image.open(target) as opened:
                    assert opened.format == 'AVIF' and descriptor == str(opened.width) + 'w'
                    assert opened.width <= native_width, str(page) + ': upscaled overview'
                    assert abs(opened.height - round(native_height * opened.width / native_width)) <= 1, str(page) + ': overview must retain its full source frame'
                assert parse_qs(urlsplit(reference).query).get('v') == [hashlib.sha256(target.read_bytes()).hexdigest()[:12]]
    for node in root.find(lambda n: n.tag in {'img', 'script', 'link', 'button', 'video', 'source'}):
        for key in ['src', 'href', 'data-full', 'poster', 'data-piskor-src']:
            value = node.attrs.get(key, '')
            url = urlsplit(value)
            if not value.startswith('/') or url.scheme or url.netloc:
                continue
            target = output / url.path.lstrip('/')
            if target.is_file() and target.suffix in {'.webp', '.avif', '.png', '.svg', '.ico', '.woff2', '.mp4', '.css', '.js'}:
                assert parse_qs(url.query).get('v') == [hashlib.sha256(target.read_bytes()).hexdigest()[:12]], value
        for key in ['srcset', 'data-piskor-srcset']:
            for candidate in node.attrs.get(key, '').split(','):
                reference = candidate.strip().split()[0] if candidate.strip() else ''
                url = urlsplit(reference)
                if not reference.startswith('/') or url.scheme or url.netloc:
                    continue
                target = output / url.path.lstrip('/')
                if target.is_file() and target.suffix in {'.webp', '.avif', '.png'}:
                    assert parse_qs(url.query).get('v') == [
                        hashlib.sha256(target.read_bytes()).hexdigest()[:12]], reference

assert checked_catalog_orders == set(expected_catalog_orders), 'Missing UA/EN full or year catalog order verification'

css = (output / 'style.css').read_text()
background = re.search(r'\.contact\{background:(#[a-f0-9]{6});', css)[1]
def luminance(color):
    values = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    values = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
    return sum(v * weight for v, weight in zip(values, [.2126, .7152, .0722]))
for selector in [r'\.contact-top \.eyebrow', r'\.contact-main p']:
    foreground = re.search(selector + r'\{[^}]*color:(#[a-f0-9]{6})', css)[1]
    low, high = sorted([luminance(foreground), luminance(background)])
    assert (high + .05) / (low + .05) >= 4.5
assert '.ttf' not in css and 'font-display:swap' in css
subsets = [output / 'assets/fonts' / (name + '-subset.woff2') for name in ('roboto-light', 'roboto-regular')]
assert sum(path.stat().st_size for path in subsets) <= 26000, 'Recheck the first-paint font budget before expanding character coverage'
print(f'Performance contracts: {len(pairs)} bilingual projects, {cards} responsive cards, actual image dimensions, resource versions and contact contrast verified')
