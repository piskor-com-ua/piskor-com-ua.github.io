"""Prepare precise URL-purge batches for obsolete published asset versions.

This script never contacts Cloudflare, deletes files or modifies an artifact.
The current manifest must describe the actual matching published Pages artifact.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

ORIGIN = 'https://piskor.com.ua'
BATCH_SIZE = 30
ASSET_EXTENSIONS = {'.css', '.js', '.webp', '.avif', '.png', '.svg', '.woff2', '.ttf', '.mp4', '.ico'}


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as source:
        for part in iter(lambda: source.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def plan(site, current, previous):
    site = Path(site).resolve()
    if not (site / '.nojekyll').is_file() or current.get('origin') != ORIGIN or current.get('version') != 1:
        raise ValueError('Expected a matching published Pages artifact and inventory')
    if not previous:
        raise ValueError('At least one actual previous published inventory is required')
    checked, candidates, unique = {}, {}, {}
    for inventory in previous:
        if inventory.get('origin') != ORIGIN or inventory.get('version') != 1:
            raise ValueError('Incompatible previous inventory')
        versions = dict(inventory['versioned_urls'])
        # Some old outputs remained public despite being absent from the latest
        # HTML. Their content-hash URL is still predictable from the published
        # artifact and may be cached by an older page or external referrer.
        for relative, record in inventory['files'].items():
            if Path(relative).suffix.lower() in ASSET_EXTENSIONS:
                for path in record.get('urls', []):
                    url = path + '?v=' + record['sha256'][:12]
                    if url in versions and versions[url] != relative:
                        raise ValueError('Conflicting inventory URL: ' + url)
                    versions[url] = relative
        for url, relative in versions.items():
            parsed = urlsplit(url)
            record = inventory['files'][relative]
            digest = record['sha256']
            if (parsed.scheme or parsed.netloc or not parsed.path.startswith('/') or parsed.fragment or
                unquote(parsed.path).lstrip('/') != relative or
                len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest) or
                parse_qs(parsed.query, keep_blank_values=True).get('v') != [digest[:12]]):
                raise ValueError('Invalid versioned URL: ' + url)
            if url in unique and unique[url] != (relative, digest):
                raise ValueError('Conflicting URL history: ' + url)
            unique[url] = (relative, digest)
            path = site / relative
            if path.is_symlink() or not path.resolve().is_relative_to(site):
                raise ValueError('Unsafe path in inventory')
            if relative not in checked:
                actual = sha(path) if path.is_file() else None
                present = current['files'].get(relative)
                if (present and actual != present['sha256']) or (not present and actual is not None):
                    raise ValueError('Current inventory does not match the artifact: ' + relative)
                checked[relative] = actual
            if checked[relative] and checked[relative] != digest and checked[relative][:12] == digest[:12]:
                raise ValueError('Content-version hash collision: ' + relative)
            if checked[relative] != digest:
                candidates[ORIGIN + url] = {'previous_sha256': digest, 'current_sha256': checked[relative]}
    ordered = sorted(candidates)
    return {'origin': ORIGIN, 'current_revision': current['revision'],
            'historical_inventories': len(previous), 'known_versioned_urls': len(unique),
            'obsolete_urls': len(ordered), 'url_batches': [ordered[i:i+BATCH_SIZE] for i in range(0,len(ordered),BATCH_SIZE)],
            'evidence': {url:candidates[url] for url in ordered}, 'purge_everything': False,
            'limitations': ['Only URLs present in provided inventories are covered.',
                            'Browser caches and open tabs cannot be purged by Cloudflare.',
                            'Other query variants or custom cache keys require separate verification.']}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--site', required=True)
    p.add_argument('--current-inventory', required=True)
    p.add_argument('--previous-inventory', action='append', required=True)
    p.add_argument('--out', required=True)
    a = p.parse_args()
    read = lambda f: json.loads(Path(f).read_text())
    result = plan(a.site, read(a.current_inventory), [read(f) for f in a.previous_inventory])
    out = Path(a.out)
    if out.exists():
        raise ValueError('Refusing to overwrite an existing purge plan')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k:result[k] for k in ('current_revision','historical_inventories','known_versioned_urls','obsolete_urls')}))

if __name__ == '__main__':
    main()
