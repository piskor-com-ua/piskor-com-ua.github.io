"""Date significant page changes using rendered content and first-parent Git history."""
import argparse
from datetime import datetime, timezone
from functools import cache
from hashlib import sha1, sha256
from html import unescape
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from agent_catalog import Document
from agent_content import ORIGIN, page_route, render

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'scripts/sitemap-lastmod-baseline.json'
HISTORY_PATHS = ('_config.yml', 'concept', 'scripts/prerender-home.cjs')
SITEMAP_NS = '{http://www.sitemaps.org/schemas/sitemap/0.9}'


def normalized(value):
    return ' '.join(value.split())


def document_signature(root, canonical, asset_id):
    """Follow main content, search metadata and authored media, ahead of delivery transforms."""
    main = root.find(lambda node: node.tag == 'main')
    body = root.find(lambda node: node.tag == 'body')
    content = main[0] if main else body[0]
    media = []
    media_attributes = {'img': ('src', 'data-src'), 'video': ('src', 'poster', 'aria-label'),
                        'source': ('src',), 'button': ('data-full',)}
    for node in content.find(lambda node: node.tag in media_attributes):
        for key in media_attributes[node.tag]:
            value = node.attrs.get(key)
            if not value:
                continue
            path = urlsplit(value).path
            media.append((node.tag, key, value, asset_id(path) if path.startswith('/assets/') else None))
    seo = []
    for node in root.find(lambda node: node.tag in {'title', 'meta', 'link', 'script'}):
        attrs = node.attrs
        if node.tag == 'title':
            seo.append(('title', node.text()))
        elif node.tag == 'meta':
            key = attrs.get('name') or attrs.get('property')
            if key in {'description', 'og:title', 'og:description', 'og:image', 'og:locale'}:
                value = normalized(attrs.get('content', ''))
                image = urlsplit(value).path if key == 'og:image' else ''
                seo.append((key, value, asset_id(image) if image.startswith('/assets/') else None))
        elif node.tag == 'link' and attrs.get('hreflang'):
            seo.append(('hreflang', attrs['hreflang'], attrs['href']))
        elif node.tag == 'script' and attrs.get('type') == 'application/ld+json':
            value = ''.join(part for part in node.children if isinstance(part, str))
            try:
                seo.append(('jsonld', json.loads(value)))
            except ValueError:
                # Historical HTML may predate the current structured-data checks.
                seo.append(('jsonld', normalized(value)))
    value = {'content': normalized(render(content, canonical)), 'media': media, 'seo': seo}
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def signatures(output, asset_id):
    documents = {}
    for path in sorted(output.rglob('index.html')):
        route = page_route(path.relative_to(output))
        canonical = ORIGIN + route
        root = Document(path.read_text()).root
        links = root.find(lambda node: node.tag == 'link' and node.attrs.get('rel') == 'canonical')
        if [link.attrs.get('href') for link in links] == [canonical]:
            documents[canonical] = document_signature(root, canonical, asset_id)
    return documents


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args])


def commit_time(repo, revision):
    value = datetime.fromisoformat(git(repo, 'show', '-s', '--format=%cI', revision).decode().strip())
    return value.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def snapshots(repo, start, end):
    """Include only first-parent commits that may affect the site projection."""
    return git(repo, 'rev-list', '--reverse', '--first-parent',
               f'{start}..{end}', '--', *HISTORY_PATHS).decode().splitlines()


def render_revision(repo, revision):
    files = {}
    for entry in git(repo, 'ls-tree', '-r', '-z', revision, '--', *HISTORY_PATHS).split(b'\0'):
        if not entry:
            continue
        info, path = entry.decode().split('\t', 1)
        files[path] = info.split()[2]
    source_paths = [name for name in files if not name.startswith('concept/assets/')]
    with TemporaryDirectory(prefix='piskor-lastmod-') as tmp:
        snapshot = Path(tmp)
        with tarfile.open(fileobj=BytesIO(git(repo, 'archive', revision, '--', *source_paths))) as archive:
            archive.extractall(snapshot, filter='data')
        output = snapshot / '_site'
        subprocess.run(['bundle', 'exec', 'jekyll', 'build', '--quiet',
                        '--config', str(snapshot / '_config.yml'), '--source', str(snapshot / 'concept'),
                        '--destination', str(output)], cwd=ROOT, check=True)
        pre_render = snapshot / 'scripts/prerender-home.cjs'
        if pre_render.is_file():
            subprocess.run(['node', str(pre_render), str(output)], cwd=ROOT, check=True,
                           stdout=subprocess.DEVNULL)
        return signatures(output, lambda path: files.get('concept' + path))


def update_records(records, current, when, revision):
    return {
        url: records[url] if url in records and records[url]['digest'] == digest else
        {'digest': digest, 'lastmod': when, 'revision': revision}
        for url, digest in current.items()
    }


def track_history(repo, revisions, records):
    for revision in revisions:
        records = update_records(records, render_revision(repo, revision),
                                 commit_time(repo, revision), revision)
    return records


def sitemap_urls(path):
    urls = [item.findtext(SITEMAP_NS + 'loc') for item in ET.parse(path).getroot().findall(SITEMAP_NS + 'url')]
    if None in urls or len(urls) != len(set(urls)):
        raise ValueError('Expected one distinct loc per sitemap URL')
    return urls


def write_dates(path, dates):
    """Insert only lastmod, preserving namespaces, alternates, media and ordering."""
    source = path.read_text()
    source = re.sub(r'(?m)^[ \t]*<lastmod>[^<]*</lastmod>\n', '', source)
    def add_date(match):
        when = dates.get(unescape(match[2]))
        return match[0] + ('\n' + match[1] + '<lastmod>' + when + '</lastmod>' if when else '')
    path.write_text(re.sub(r'(?m)^([ \t]*)<loc>([^<]+)</loc>', add_date, source))


def add_sitemap_lastmod(output, *, release=False):
    path = output / 'sitemap.xml'
    urls = sitemap_urls(path)
    if not urls:
        return 0
    baseline = json.loads(BASELINE.read_text())
    repo = Path(os.environ.get('PISKOR_LASTMOD_REPOSITORY', ROOT))
    revision = git(repo, 'rev-parse', 'HEAD').decode().strip()
    subprocess.run(['git', '-C', str(repo), 'merge-base', '--is-ancestor',
                    baseline['revision'], revision], check=True)
    revisions = snapshots(repo, baseline['revision'], revision)

    @cache
    def asset_id(path):
        file = ROOT / 'concept' / path.lstrip('/')
        if not file.is_file():
            return None
        body = file.read_bytes()
        return sha1(f'blob {len(body)}\0'.encode() + body).hexdigest()

    current = signatures(output, asset_id)
    # Always replay the relevant committed history. Returning to an earlier
    # signature is also a content change and must receive the revert commit date.
    records = track_history(repo, revisions, baseline['pages'])
    dates = {url: records[url]['lastmod'] for url in urls
             if url in records and url in current and records[url]['digest'] == current[url]}
    undated = sorted(set(urls) - dates.keys())
    if undated and release:
        raise ValueError('No verified committed content date for: ' + ', '.join(undated))
    if undated:
        print('Preview pages with uncommitted content have no lastmod: ' + ', '.join(undated))
    write_dates(path, dates)
    report = ROOT / 'output/sitemap-lastmod'
    report.mkdir(parents=True, exist_ok=True)
    (report / 'dates.json').write_text(json.dumps({
        'revision': revision, 'pages': {url: records[url] for url in dates}, 'undatedPreview': undated,
    }, indent=2, ensure_ascii=False) + '\n')
    return len(dates)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Generate the reviewed lastmod baseline from Git.')
    parser.add_argument('--start', required=True, help='First Jekyll snapshot in the audit')
    parser.add_argument('--revision', default='HEAD')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    end = git(ROOT, 'rev-parse', args.revision).decode().strip()
    start = git(ROOT, 'rev-parse', args.start).decode().strip()
    revisions = [start, *snapshots(ROOT, start, end)]
    records = {}
    for index, revision in enumerate(revisions, 1):
        print(f'{index}/{len(revisions)} {revision[:10]}', flush=True)
        records = track_history(ROOT, [revision], records)
    # Keep only URLs published in this exact snapshot.
    args.out.write_text(json.dumps({'revision': end, 'pages': records},
                                   indent=2, sort_keys=True, ensure_ascii=False) + '\n')
