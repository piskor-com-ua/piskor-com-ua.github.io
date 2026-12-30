"""Check the generated bilingual page metadata and clean URL contract."""
from hashlib import sha256
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import json
import re
import xml.etree.ElementTree as ET
from urllib.robotparser import RobotFileParser
from agent_catalog import Document
from compatibility_pages import COMPATIBILITY_ROUTES, validate_compatibility_pages

validate_compatibility_pages('_site', markdown_alternatives=True)

class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags = []
        self.titles = []
        self.in_title = False
        self.feed(text)
    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == 'title':
            self.in_title = True
            self.titles.append('')
    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False
    def handle_data(self, value):
        if self.in_title:
            self.titles[-1] += value

routes = {}
for index in Path('_site').rglob('index.html'):
    relative = index.parent.relative_to('_site').as_posix()
    route = '/' if relative == '.' else f'/{relative}/'
    routes[route] = 'en' if route == '/en/' or route.startswith('/en/') else 'uk'
assert {'/commercial-interiors/', '/en/commercial-interiors/'} <= routes.keys(), 'Missing commercial landing language pair'
titles = set()
crawl_links = {}
for route, lang in routes.items():
    page = Page((Path('_site') / route.lstrip('/') / 'index.html').read_text())
    assert len(page.titles) == 1
    title = page.titles[0]
    assert not any(word in title.lower() for word in ['concept', 'концепт'])
    if route not in COMPATIBILITY_ROUTES:
        assert title not in titles
        titles.add(title)
    assert next(a['lang'] for t, a in page.tags if t == 'html') == lang
    meta = {a.get('name', a.get('property')): a.get('content') for t, a in page.tags if t == 'meta'}
    assert meta['description'] and meta['og:title'] == title and meta['twitter:title'] == title
    expected_robots = 'noindex,nofollow' if route in COMPATIBILITY_ROUTES else 'index,follow,max-image-preview:large'
    assert meta['robots'] == expected_robots, f'Unexpected indexing directive for {route}'
    links = [a for t, a in page.tags if t == 'link']
    canonical = [a['href'] for a in links if a.get('rel') == 'canonical']
    refresh = [a['content'] for t, a in page.tags if t == 'meta' and a.get('http-equiv') == 'refresh']
    canonical_route = COMPATIBILITY_ROUTES.get(route, route)
    if refresh:
        assert len(refresh) == 1 and refresh[0].startswith('0;url=/'), route
        canonical_route = refresh[0].removeprefix('0;url=')
        assert canonical_route in routes and canonical_route != route, route
        assert routes[canonical_route] == lang, route
        target = Page((Path('_site') / canonical_route.lstrip('/') / 'index.html').read_text())
        assert not any(t == 'meta' and a.get('http-equiv') == 'refresh' for t, a in target.tags), 'Redirect chain'
    assert canonical == ['https://piskor.com.ua' + canonical_route]
    alternates = {a['hreflang']: a['href'] for a in links if 'hreflang' in a}
    suffix = canonical_route.removeprefix('/en/').lstrip('/')
    assert alternates == {'uk': 'https://piskor.com.ua/' + suffix, 'en': 'https://piskor.com.ua/en/' + suffix, 'x-default': 'https://piskor.com.ua/' + suffix}
    destinations = set()
    for tag, attrs in page.tags:
        if tag != 'a' or not attrs.get('href'):
            continue
        link = urlsplit(attrs['href'])
        if attrs['href'].startswith('/'):
            assert not link.path.endswith('.html'), attrs['href']
        is_internal = link.scheme in {'', 'https'} and link.netloc in {'', 'piskor.com.ua'}
        if is_internal and link.path in routes and 'nofollow' not in (attrs.get('rel') or '').split():
            destinations.add(link.path)
    crawl_links[route] = destinations
for old in ['lviv-apartment.html', 'lviv-apartment-en.html']:
    assert not (Path('_site') / old).exists(), old
project_names = {p['url']: p['name'] for p in json.loads(Path('_site/project-catalog.json').read_text())['projects']}
# Related work is rendered by several templates. Check the actual links in both languages.
project_links = {}
for route in project_names:
    page = Document((Path('_site') / route.lstrip('/') / 'index.html').read_text())
    outcome, = page.root.find(lambda node: node.has_class('case-outcome'))
    targets = set()
    for link in outcome.find(lambda node: node.tag == 'a'):
        href = link.attrs.get('href', '')
        target = urlsplit(href)
        assert link.text() and href.startswith('/') and not target.netloc, (route, href)
        assert target.path in routes and routes[target.path] == routes[route], (route, href)
        assert target.path != route and href not in targets, (route, href)
        if target.fragment:
            destination = Page((Path('_site') / target.path.lstrip('/') / 'index.html').read_text())
            assert sum(a.get('id') == target.fragment for _, a in destination.tags) == 1, (route, href)
        targets.add(href)
    project_links[route] = targets
for route, targets in project_links.items():
    if routes[route] == 'uk':
        assert {'/en' + href for href in targets} == project_links['/en' + route], route
    for other in targets & project_names.keys():
        assert route in project_links[other], (route, other)
for path in Path('_site').rglob('*.html'):
    text = path.read_text()
    parsed = Page(text)
    robots = [a['content'] for t, a in parsed.tags if t == 'meta' and a.get('name') == 'robots']
    alias_files = {Path('_site') / route.lstrip('/') / 'index.html' for route in COMPATIBILITY_ROUTES}
    expected_robots = 'noindex,nofollow' if path == Path('_site/404.html') or path in alias_files else 'index,follow,max-image-preview:large'
    assert len(robots) == 1 and robots[0] == expected_robots, f'Indexability policy: {path}'
    graphs = [json.loads(value) for value in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)]
    assert len(graphs) == 1 and graphs[0]['@context'] == 'https://schema.org', path
    types = {node['@type'] for node in graphs[0]['@graph']}
    assert {'Organization', 'WebSite'} <= types, path
    assert 'VideoObject' not in types, f'Unexpected video structured data: {path}'
    if 'portfolio' in path.parts:
        canonical, = (a['href'] for tag, a in parsed.tags if tag == 'link' and a.get('rel') == 'canonical')
        trail, = (n['itemListElement'] for n in graphs[0]['@graph'] if n['@type'] == 'BreadcrumbList')
        assert trail[-1]['item'] == canonical, path
        if path.parent.name.isdigit():
            assert len(trail) == 3 and trail[-1]['name'] == path.parent.name, path
    if 'CollectionPage' in types:
        collection, = (node for node in graphs[0]['@graph'] if node['@type'] == 'CollectionPage')
        description, = (a['content'] for t, a in parsed.tags if t == 'meta' and a.get('name') == 'description')
        assert collection['description'] == description, path
        listing = collection['mainEntity']
        cards = [a['href'] for t, a in parsed.tags if t == 'a' and 'data-project-id' in a]
        assert listing['numberOfItems'] == len(cards) > 0, path
        assert [item['url'] for item in listing['itemListElement']] == [
            'https://piskor.com.ua' + href for href in cards], path
    if re.fullmatch(r'(?:en/)?portfolio/(?:\d{4}/)?index.html', path.relative_to('_site').as_posix()):
        prefix = '/en' if 'en' in path.parts else ''
        panel, = Document(text).root.find(lambda node: node.has_class('catalog-navigation'))
        topics, = panel.find(lambda node: node.tag == 'nav' and node.has_class('catalog-topics'))
        links = topics.find(lambda node: node.tag == 'a')
        expected = [
            ('Private houses' if prefix else 'Приватні будинки', prefix + '/private-house-architecture/#projects'),
            ('Lviv apartments' if prefix else 'Квартири у Львові', prefix + '/interior-design/#lviv-projects'),
            ('Commercial interiors' if prefix else 'Комерційні інтер’єри', prefix + '/commercial-interiors/#projects'),
            ('Smart home' if prefix else 'Розумний дім', prefix + '/engineering-automation/'),
        ]
        assert [(link.text(), link.attrs.get('href')) for link in links] == expected, path
        for _, href in expected:
            target = urlsplit(href)
            assert target.path in routes, href
            if target.fragment:
                destination = Page((Path('_site') / target.path.lstrip('/') / 'index.html').read_text())
                assert sum(a.get('id') == target.fragment for _, a in destination.tags) == 1, href
    if path.parent.name == 'engineering-automation':
        assert {'Service', 'BreadcrumbList'} <= types, path
        assert 'id="automation-areas"' in text and 'id="contact"' in text, path
    if path.parent.name in {'private-house-architecture', 'interior-design', 'commercial-interiors'}:
        service, = (node for node in graphs[0]['@graph'] if node['@type'] == 'Service')
        breadcrumbs, = (node for node in graphs[0]['@graph'] if node['@type'] == 'BreadcrumbList')
        canonical, = (a['href'] for tag, a in parsed.tags if tag == 'link' and a.get('rel') == 'canonical')
        assert service['url'] == canonical == breadcrumbs['itemListElement'][-1]['item'], path
        assert service['serviceType'] not in {'Building and smart-home automation planning',
                                              'Проєктування інженерної та розумної автоматизації'}, path
    if 'CollectionPage' in types:
        assert {'CollectionPage', 'BreadcrumbList'} <= types, path
    elif 'portfolio' in path.parts:
        assert {'CreativeWork', 'BreadcrumbList'} <= types, path
        work, = (n for n in graphs[0]['@graph'] if n['@type'] == 'CreativeWork')
        assert work['url'] == canonical and work['alternateName'] == project_names[urlsplit(canonical).path], path
robots_text = Path('_site/robots.txt').read_text()
robots = RobotFileParser()
robots.parse(robots_text.splitlines())
for agent in ['Googlebot', 'bingbot', 'OAI-SearchBot', 'Claude-SearchBot']:
    assert all(robots.can_fetch(agent, route) for route in routes), f'{agent} cannot crawl a public route'
assert robots.site_maps() == ['https://piskor.com.ua/sitemap.xml'], 'Advertise the public sitemap'
tree = ET.parse('_site/sitemap.xml')
assert tree.getroot().tag == '{http://www.sitemaps.org/schemas/sitemap/0.9}urlset'
video_ns = '{http://www.google.com/schemas/sitemap-video/1.1}'
locations = [item.find('{http://www.sitemaps.org/schemas/sitemap/0.9}loc').text for item in tree.getroot()]
expected_locations = {'https://piskor.com.ua' + route for route in routes if route not in COMPATIBILITY_ROUTES}
assert len(locations) == len(expected_locations) and set(locations) == expected_locations, 'Sitemap must contain canonical routes only'

for home, language in [('/', 'uk'), ('/en/', 'en')]:
    canonical = {route for route, lang in routes.items()
                 if lang == language and route not in COMPATIBILITY_ROUTES}
    seen = set()
    pending = {home}
    while pending:
        route = pending.pop()
        seen.add(route)
        pending.update((crawl_links[route] & canonical) - seen)
    assert seen == canonical, f'Unreachable {language} canonical pages: {sorted(canonical - seen)}'
assert all(url.startswith('https://piskor.com.ua/') for url in locations)
assert not any(url.endswith('/404.html') for url in locations)
assert not tree.findall('.//' + video_ns + 'video'), 'Sitemap must not submit videos'
lastmods = json.loads(Path('output/sitemap-lastmod/dates.json').read_text())
assert set(lastmods['pages']) | set(lastmods['undatedPreview']) == expected_locations
sitemap_ns = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
for item, canonical in zip(tree.getroot(), locations, strict=True):
    dates = [date.text for date in item.findall(sitemap_ns + 'lastmod')]
    if canonical in lastmods['undatedPreview']:
        assert not dates, f'Uncommitted page has a published lastmod: {canonical}'
        continue
    date = lastmods['pages'][canonical]['lastmod']
    assert dates == [date], f'Expected one committed lastmod: {canonical}'
    datetime.strptime(date, '%Y-%m-%dT%H:%M:%SZ')
image_ns = '{http://www.google.com/schemas/sitemap-image/1.1}'
image_paths = json.loads(Path('concept/_data/case_sitemap_images.json').read_text())
image_routes = {route for route in routes if route.strip('/').split('/')[-1] in image_paths}
assert len(image_routes) == 2 * len(image_paths), 'Each image sitemap case requires a language pair'
seen_image_routes = set()
site_origin = 'https://piskor.com.ua'
for item, canonical in zip(tree.getroot(), locations, strict=True):
    image_urls = [entry.findtext(image_ns + 'loc') for entry in item.findall(image_ns + 'image')]
    if not image_urls:
        continue
    route = canonical.removeprefix(site_origin)
    assert route in image_routes, f'Unexpected sitemap image route: {route}'
    seen_image_routes.add(route)
    page = Page((Path('_site') / route.lstrip('/') / 'index.html').read_text())
    img_sources = {a.get('src') for tag, a in page.tags if tag == 'img' and a.get('alt')}
    expected_paths = image_paths[route.strip('/').split('/')[-1]]
    assert len(image_urls) == len(set(image_urls)), f'Duplicate image URL: {route}'
    assert [urlsplit(url).path for url in image_urls] == expected_paths, f'Unexpected images: {route}'
    for url in image_urls:
        reference = urlsplit(url)
        assert url.startswith(site_origin + '/assets/portfolio/') and not reference.fragment, url
        assert url.removeprefix(site_origin) in img_sources, f'Missing image in case HTML: {url}'
        assert robots.can_fetch('Googlebot-Image', url), f'Image blocked by robots.txt: {url}'
        asset = Path('_site') / reference.path.lstrip('/')
        version = sha256(asset.read_bytes()).hexdigest()[:12]
        assert parse_qs(reference.query) == {'v': [version]}, f'Invalid image version: {url}'
assert seen_image_routes == image_routes, 'Image sitemap must cover both languages for each case'
for route in ('/portfolio/2026/bedroom-lighting-automation/',
              '/en/portfolio/2026/bedroom-lighting-automation/',
              '/dyzajn-interyeru/', '/feed/'):
    assert not (Path('_site') / route.lstrip('/') / 'index.html').exists(), f'Retired route exists: {route}'
    assert 'https://piskor.com.ua' + route not in locations, f'Retired route in sitemap: {route}'
error_page = Page(Path('_site/404.html').read_text())
error_robots = [attrs['content'] for tag, attrs in error_page.tags if tag == 'meta' and attrs.get('name') == 'robots']
assert error_robots == ['noindex,nofollow'], 'Not-found page must stay out of the index'
print(f'SEO metadata, language pairs and clean routes verified for all {len(routes)} pages')
