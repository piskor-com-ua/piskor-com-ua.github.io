"""Build a self-contained Worker from the exact generated Pages Markdown artifact.

No source HTML modifications, network, credentials, logs, tokens or deployment.
"""
import argparse
import base64
import brotli
import gzip
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from mcp_discovery import generate_mcp_data, CONTRACT_PATH
from scoped_html_delivery import CONFIG as HTML_DELIVERY_CONFIG, load_profiles
from sitemap_lastmod import sitemap_urls

ROOT = Path(__file__).resolve().parents[1]
HANDLER = ROOT / 'cloudflare/markdown-worker.mjs'
MCP_HANDLER = ROOT / 'cloudflare/mcp-server.mjs'
MCP_DISCOVERY = ROOT / 'scripts/mcp_discovery.py'
MCP_IMPORT = b"import {handleMcp} from './mcp-server.mjs';\n"
# Local review thresholds for source (including base64 HTML) and deployment size.
# Reserve 31 KiB for the EN 2024 catalog (23,000 Brotli bytes in base64 plus metadata).
MAX_BUNDLE_BYTES = 5325 * 1024
MAX_GZIP_BYTES = 2880 * 1024
MARKDOWN_PREFIX = 'https://piskor.com.ua/'
HTML_ROUTE = '/en/portfolio/2022/zabava-restaurant-sambir/'
ENGINEERING_HTML_ROUTE = '/engineering-automation/'
ENGINEERING_FIRST_FRAME = re.compile(
    rb'<div class="engineering-demo-frame is-active" data-demo-frame="living-day">'
    rb'<picture>[^<]*(?:<(?!/div>)[^<]*)*</div>(?=<div class="engineering-demo-frame" data-demo-frame=)'
)
# Local guard for the measured Zabava payload/model; not a production timing
# guarantee. Raising it requires renewed performance verification.
MAX_HTML_BROTLI_BYTES = 43_200
HTML_PROFILES = {
    HTML_ROUTE: ('en', MAX_HTML_BROTLI_BYTES),
    # Reserve 1,800 bytes for production response headers under 43,800.
    # Includes the first frame flush. Check transfer size separately in PSI.
    ENGINEERING_HTML_ROUTE: ('uk', 42_000),
}


def sha(body):
    return hashlib.sha256(body).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def compress_html(body, route):
    options = {'quality': 11, 'mode': brotli.MODE_TEXT}
    if route != ENGINEERING_HTML_ROUTE:
        return brotli.compress(body, **options)

    frames = list(ENGINEERING_FIRST_FRAME.finditer(body))
    if len(frames) != 1:
        raise ValueError('Expected the initial living-room frame before the remaining engineering controls')
    boundary = frames[0].end()
    compressor = brotli.Compressor(**options)
    initial = compressor.process(body[:boundary]) + compressor.flush()
    return initial + compressor.process(body[boundary:]) + compressor.finish()


def html_representation(site, route, language, byte_budget, revision):
    """Freeze the exact final canonical bytes within the reviewed Brotli budget."""
    from html.parser import HTMLParser

    relative = route.lstrip('/') + 'index.html'
    path = (site / relative).resolve()
    if not path.is_relative_to(site) or not path.is_file():
        raise ValueError('Missing/escaping precompressed HTML artifact')
    body = path.read_bytes()

    class Metadata(HTMLParser):
        def __init__(self):
            super().__init__()
            self.languages, self.canonicals, self.robots = [], [], []
            self.redirect = False

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == 'html':
                self.languages.append(attrs.get('lang'))
            if tag == 'link' and attrs.get('rel') == 'canonical':
                self.canonicals.append(attrs.get('href'))
            if tag == 'meta' and attrs.get('name', '').lower() == 'robots':
                self.robots.append({part.strip().lower() for part in attrs.get('content', '').split(',')})
            if tag == 'meta' and attrs.get('http-equiv', '').lower() == 'refresh':
                self.redirect = True

    metadata = Metadata()
    metadata.feed(body.decode('utf-8'))
    if (metadata.languages != [language] or metadata.canonicals != ['https://piskor.com.ua' + route]
            or metadata.robots != [{'index', 'follow', 'max-image-preview:large'}] or metadata.redirect):
        raise ValueError(f'Precompressed HTML must be the indexable canonical page for {route}')
    encoded = compress_html(body, route)
    if len(encoded) > byte_budget:
        raise ValueError(f'Precompressed HTML for {route} exceeds the {byte_budget:,}-byte local Brotli budget; '
                         'renew performance verification before changing this guard')
    if brotli.decompress(encoded) != body:
        raise ValueError('Precompressed HTML bytes must round-trip exactly')
    return {'bodyBase64': base64.b64encode(encoded).decode('ascii'),
            'encoding': 'br', 'quality': 11, 'language': language,
            'bytes': len(body), 'sha256': sha(body),
            'encodedBytes': len(encoded), 'encodedSha256': sha(encoded),
            'sourcePath': relative, 'revision': revision}


def build(site, out, revision):
    site, out = Path(site).resolve(), Path(out).resolve()
    scoped_html = load_profiles()
    html_profiles = HTML_PROFILES | {route: (item['language'], item['maxBytes']) for route, item in scoped_html.items()}
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Revision must be the exact40-character Git commit SHA')
    if not (site / '.nojekyll').is_file() or not (site / 'agent-markdown/routes.json').is_file():
        raise ValueError('Only a generated Pages artifact may supply Worker content')
    if out == site or out.is_relative_to(site):
        raise ValueError('Worker output must remain outside the public Pages artifact')
    if out.exists():
        raise ValueError('New output directory required; never overwrite a release bundle')
    route_file = site / 'agent-markdown/routes.json'
    if not route_file.resolve().is_relative_to(site) or (site / '.nojekyll').is_symlink():
        raise ValueError('Artifact marker/inventory must remain inside artifact')
    inventory = json.loads(route_file.read_text())
    if inventory.get('version') != 1 or not isinstance(inventory.get('pages'), list):
        raise ValueError('Unsupported generated route inventory')
    pages, documents, files = {}, {}, {}
    expected_html_routes = {'/' + p.relative_to(site).as_posix()[:-10] if p.name == 'index.html'
                            else '/' + p.relative_to(site).as_posix() for p in site.rglob('*.html')}
    for row in inventory['pages']:
        route, markdown, language = row['url'], row['markdown'], row['language']
        parsed = urlsplit(route)
        if (parsed.scheme or parsed.netloc or parsed.fragment or '%' in route or
                not route.startswith('/') or route.startswith('//') or
                (parsed.query and route != '/404.html?lang=en')):
            raise ValueError('Unsupported authored route: ' + route)
        if route in pages or language not in ('uk', 'en'):
            raise ValueError('Duplicate route or unsupported language')
        if route in html_profiles and language != html_profiles[route][0]:
            raise ValueError(f'Precompressed route has the wrong inventory language: {route}')
        html = parsed.path.lstrip('/') + ('index.html' if parsed.path.endswith('/') else '')
        expected_md = '/agent-markdown/' + str(Path(html).with_suffix('.md'))
        if route == '/404.html?lang=en':
            expected_md = '/agent-markdown/404-en.md'
        if markdown != expected_md:
            raise ValueError('Markdown path does not match authored route')
        html_path = (site / html).resolve()
        path = (site / markdown.lstrip('/')).resolve()
        if not html_path.is_relative_to(site) or not html_path.is_file() or not path.is_relative_to(site) or not path.is_file():
            raise ValueError('Missing/escaping artifact resource')
        if markdown in documents:
            raise ValueError('Duplicate Markdown resource')
        body = path.read_bytes()
        text = body.decode('utf-8')
        if text.encode('utf-8') != body:
            raise ValueError('Markdown UTF8 bytes must round-trip exactly')
        pages[route] = {'markdown': markdown}
        # Keep the repeated site prefix once in the bundle. Hash and serve the
        # original UTF-8 bytes, including absolute links and trailing newlines.
        documents[markdown] = {'parts': text.split(MARKDOWN_PREFIX), 'bytes': len(body),
                               'sha256': sha(body), 'language': language}
        files[markdown] = {'bytes': len(body), 'sha256': sha(body)}
    if not pages or set(pages) - {'/404.html?lang=en'} != expected_html_routes:
        raise ValueError('Inventory must cover every generated HTML document exactly')
    sitemap = site / 'sitemap.xml'
    if not sitemap.resolve().is_relative_to(site):
        raise ValueError('Sitemap must remain inside artifact')
    canonical_urls = sitemap_urls(sitemap)
    if not canonical_urls:
        raise ValueError('Expected published canonical URLs for Markdown negotiation')
    for url in canonical_urls:
        parsed = urlsplit(url)
        if (url != 'https://piskor.com.ua' + parsed.path or not parsed.path.endswith('/') or
                parsed.path not in pages):
            raise ValueError('Sitemap URL must map to an authored canonical Markdown route: ' + url)
        pages[parsed.path]['servesMarkdownWithQuery'] = True
    for route in scoped_html:
        if not pages.get(route, {}).get('servesMarkdownWithQuery'):
            raise ValueError(f'Expected a scoped HTML delivery route in the published canonical inventory: {route}')
    if '/404.html' in pages:
        pages['/404.html?lang=uk'] = pages['/404.html'].copy()
    mcp = generate_mcp_data(site, revision)
    html = {route: html_representation(site, route, language, budget, revision)
            for route, (language, budget) in html_profiles.items() if route in pages}
    data = {'revision': revision, 'pages': pages, 'documents': documents, 'mcp': mcp, 'html': html,
            'scopedHtml': scoped_html, 'markdownPrefix': MARKDOWN_PREFIX}
    handler, mcp_handler = HANDLER.read_bytes(), MCP_HANDLER.read_bytes()
    # Exact, checked composition keeps the deployed module self-contained without a
    # bundler or runtime dependency. Fail closed if either module gains an import.
    if handler.count(MCP_IMPORT) != 1:
        raise ValueError('Expected exactly one MCP handler import')
    composed_handler = handler.replace(MCP_IMPORT, b'', 1)
    for source in (composed_handler, mcp_handler):
        if re.search(rb'^\s*import\b|\bimport\s*\(', source, re.MULTILINE):
            raise ValueError('Worker modules must not introduce runtime imports')
    bundle = b'const PUBLIC_PAGE_DATA=' + canonical(data) + b';\n' + mcp_handler + b'\n' + composed_handler
    if len(bundle) > MAX_BUNDLE_BYTES:
        raise ValueError('Worker exceeds local source budget')
    gzip_size = len(gzip.compress(bundle, mtime=0))
    if gzip_size > MAX_GZIP_BYTES:
        raise ValueError('Worker exceeds local gzip budget')
    source_paths = {'markdown_handler': HANDLER, 'mcp_handler': MCP_HANDLER,
                    'mcp_discovery': MCP_DISCOVERY, 'mcp_contract': CONTRACT_PATH,
                    'worker_builder': Path(__file__).resolve(),
                    'scoped_html_delivery': HTML_DELIVERY_CONFIG,
                    'scoped_html_reader': Path(__file__).resolve().with_name('scoped_html_delivery.py'),
                    'sitemap_reader': ROOT / 'scripts/sitemap_lastmod.py',
                    'mcp_design_contract': ROOT / 'docs/public-http-mcp.md',
                    'wrangler_config': ROOT / 'cloudflare/wrangler.jsonc',
                    'cache_policy': ROOT / 'cloudflare/cache-policy.json'}
    source_hashes = {name: sha(path.read_bytes()) for name, path in source_paths.items()}
    artifact_hashes = {name: sha((site / name).read_bytes()) for name in
                       ('project-catalog.json', 'index.html', '.well-known/api-catalog', 'sitemap.xml')}
    if (site / 'en/index.html').is_file():
        artifact_hashes['en/index.html'] = sha((site / 'en/index.html').read_bytes())
    for representation in html.values():
        artifact_hashes[representation['sourcePath']] = representation['sha256']
    manifest = {'version': 1, 'revision': revision, 'routes_sha256': sha(route_file.read_bytes()),
                'public_document_cache': {'enabled_variable': 'PUBLIC_EDGE_CACHE_ENABLED',
                                          'edge_ttl': 2678400, 'mechanism': 'Cache API',
                                          'key': 'document-path-and-content-sha256',
                                          'global_purge': 'document-path-prefix',
                                          'browser_cache_control': 'no-store', 'mcp_post_cache': False},
                'source_sha256': source_hashes, 'artifact_source_sha256': artifact_hashes,
                'mcp_data_sha256': sha(canonical(mcp)),
                'mcp_server_version': mcp['contract']['serverInfo']['version'] + '+' + revision,
                'mcp_protocol_versions': mcp['contract']['protocolVersions'],
                'mcp_project_records': len(mcp['projects']),
                'mcp_publications': {path: {'sha256': sha(item['body'].encode('utf-8')),
                                          'bytes': len(item['body'].encode('utf-8')),
                                          'content_type': item['contentType']}
                                     for path, item in mcp['publications'].items()},
                'handler_sha256': sha(handler), 'mcp_handler_sha256': sha(mcp_handler), 'bundle_sha256': sha(bundle),
                'bundle_bytes': len(bundle), 'bundle_gzip9_bytes': gzip_size,
                'source_page_states': len(inventory['pages']), 'routing_keys_with_uk404_alias': len(pages),
                'markdown_files': files, 'markdown_total_bytes': sum(x['bytes'] for x in files.values()),
                'scoped_html_delivery': scoped_html,
                'html_representations': {route: {key: value for key, value in item.items() if key != 'bodyBase64'}
                                         for route, item in html.items()},
                'local_budget_bytes': MAX_BUNDLE_BYTES, 'local_gzip_budget_bytes': MAX_GZIP_BYTES,
                'token_headers': 'omitted-no-model-independent-token-count',
                'deployment': 'Not deployed; Pages artifact unchanged; no logging configuration is enabled by this module'}
    out.mkdir(parents=True)
    (out / 'worker.mjs').write_bytes(bundle)
    (out / 'manifest.json').write_bytes(canonical(manifest) + b'\n')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--revision', required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.site, args.out, args.revision), ensure_ascii=False))


if __name__ == '__main__':
    main()
