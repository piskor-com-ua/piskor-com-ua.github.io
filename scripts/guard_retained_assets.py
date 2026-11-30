"""Fail a release if a previous published version cannot be served exactly.

The previous manifest must come from the actual current Pages deployment. This
check proves artifact bytes only; Worker activation and rollout order need their
own production verification before publishing changed resources.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
INDEX_PATH = ROOT / 'cloudflare/retained-asset-index.json'


def verify(site, previous, index):
    site = Path(site).resolve()
    if not (site / '.nojekyll').is_file() or previous.get('origin') != 'https://piskor.com.ua':
        raise ValueError('Expected a final site and the actual previous published inventory')
    failures = []
    checked = {}
    for url, relative in previous['versioned_urls'].items():
        expected = previous['files'][relative]['sha256']
        path = site / relative
        if not path.resolve().is_relative_to(site) or path.is_symlink():
            raise ValueError('Unsafe previous asset path')
        if relative not in checked:
            checked[relative] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        if checked[relative] == expected:
            continue
        parsed = urlsplit(url)
        versions = parse_qs(parsed.query, keep_blank_values=True).get('v', [])
        key = parsed.path + '?v=' + versions[0] if len(versions) == 1 else None
        name = index.get(key)
        archive = site / 'retained-asset-objects' / (name or '')
        if (name and re.fullmatch(re.escape(expected) + r'\.(?:avif|woff2|js|css)', name)
                and archive.is_file() and not archive.is_symlink() and archive.resolve().is_relative_to(site)):
            if hashlib.sha256(archive.read_bytes()).hexdigest() == expected:
                continue
        failures.append({'url': url, 'expected_sha256': expected})
    if failures:
        raise ValueError('Previous published versions not retained: ' + json.dumps(failures[:10]))
    return {'previous_revision': previous['revision'], 'urls': len(previous['versioned_urls']), 'missing': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', required=True)
    parser.add_argument('--previous', required=True)
    parser.add_argument('--index', default=str(INDEX_PATH))
    args = parser.parse_args()
    print(json.dumps(verify(args.site, json.loads(Path(args.previous).read_text()), json.loads(Path(args.index).read_text()))))


if __name__ == '__main__':
    main()
