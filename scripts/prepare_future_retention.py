"""Prepare, but never deploy, old versions threatened by a candidate release.

Inputs must be the exact current published Pages artifact and its inventory. The
operator must verify the resulting Worker is active *before* publishing the
candidate; preparing a bundle alone does not establish production availability.
"""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

EXTENSIONS = {'.avif', '.webp', '.png', '.svg', '.ico', '.woff2', '.js', '.css', '.mp4'}
OBJECT = re.compile(r'^[0-9a-f]{64}\.(?:avif|webp|png|svg|ico|woff2|js|css|mp4)$')
LIMIT = 20_000
MAX_SIZE = 25 * 1024 * 1024


def hash_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def prepare(previous_site, previous, candidate_site, candidate, index, assets, output, worker, history=()):
    previous_site, candidate_site, assets, output = map(lambda p: Path(p).resolve(), (previous_site, candidate_site, assets, output))
    if previous.get('origin') != 'https://piskor.com.ua' or candidate.get('origin') != previous['origin']:
        raise ValueError('Inventories must describe the production origin')
    if not (previous_site / '.nojekyll').is_file() or not (candidate_site / '.nojekyll').is_file() or output.exists():
        raise ValueError('Expected the previous Pages artifact and a new output directory')
    old_index = dict(index)
    additions = {}
    threatened = set()
    for name in set(index.values()):
        file = assets / name
        if not OBJECT.fullmatch(name) or file.is_symlink() or not file.is_file() or hash_file(file) != name[:64]:
            raise ValueError('Previously retained object unavailable: ' + str(name))
    records = []
    for inventory in [previous, *history]:
        if inventory.get('origin') != previous['origin']:
            raise ValueError('History inventory has a different origin')
        records.extend((url, relative, inventory['files'][relative]) for url, relative in inventory['versioned_urls'].items())
    for url, relative, record in records:
        digest = record['sha256']
        parsed = urlsplit(url)
        query = parse_qs(parsed.query, keep_blank_values=True)
        if parsed.scheme or parsed.netloc or not parsed.path.startswith('/') or query.get('v') != [digest[:12]]:
            raise ValueError('Invalid previous version URL: ' + url)
        key = parsed.path + '?v=' + digest[:12]
        extension = Path(relative).suffix.lower()
        name = digest + extension
        if key in old_index:
            if old_index[key] != name:
                raise ValueError('Conflicting historic version key: ' + key)
            continue
        source = previous_site / relative
        if source.is_symlink() or not source.resolve().is_relative_to(previous_site) or not source.is_file() or hash_file(source) != digest:
            raise ValueError('Previous published bytes unavailable: ' + relative)
        current = candidate['files'].get(relative)
        candidate_path = candidate_site / relative
        if not candidate_path.resolve().is_relative_to(candidate_site) or candidate_path.is_symlink():
            raise ValueError('Unsafe candidate path: ' + relative)
        if current and (not candidate_path.is_file() or hash_file(candidate_path) != current['sha256']):
            raise ValueError('Candidate artifact does not match its inventory: ' + relative)
        if not current and candidate_path.exists():
            raise ValueError('Candidate inventory omits asset: ' + relative)
        if not current or current['sha256'] != digest:
            threatened.add(url)
        if extension not in EXTENSIONS or source.stat().st_size > MAX_SIZE:
            raise ValueError('Unsupported changed historical asset: ' + relative)
        old_index[key] = name
        additions[name] = source
    if len(set(old_index.values())) > LIMIT:
        raise ValueError('Static Assets free plan file limit exceeded')
    try:
        target = output / 'assets'
        target.mkdir(parents=True)
        for name in sorted(set(old_index.values())):
            source = additions.get(name, assets / name)
            shutil.copyfile(source, target / name)
        bundle = b'const RETAINED_ASSET_INDEX=' + json.dumps(old_index, sort_keys=True, separators=(',', ':')).encode() + b';\nconst RETAINED_ASSET_LENGTHS=' + json.dumps({name:(target/name).stat().st_size for name in sorted(set(old_index.values()))}, sort_keys=True, separators=(',', ':')).encode() + b';\n' + Path(worker).read_bytes()
        (output / 'worker.mjs').write_bytes(bundle)
        (output / 'index.json').write_text(json.dumps(old_index, sort_keys=True, separators=(',', ':')) + '\n')
        report = {'previous_revision': previous['revision'], 'candidate_revision': candidate['revision'],
                  'worker_sha256': hashlib.sha256(bundle).hexdigest(), 'historical_urls': len(old_index),
                  'new_objects': len(additions), 'threatened_urls': len(threatened),
                  'total_objects': len(set(old_index.values())),
                  'warning': 'Not deployed or verified. Activate and verify before changing Pages.'}
        (output / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
        return report
    except Exception:
        shutil.rmtree(output, ignore_errors=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('previous-site', 'previous-inventory', 'candidate-site', 'candidate-inventory', 'index', 'assets', 'output', 'worker'):
        parser.add_argument('--' + arg, required=True)
    parser.add_argument('--history-inventory', action='append', default=[])
    a = parser.parse_args()
    read = lambda p: json.loads(Path(p).read_text())
    print(json.dumps(prepare(a.previous_site, read(a.previous_inventory), a.candidate_site, read(a.candidate_inventory),
                             read(a.index), a.assets, a.output, a.worker, [read(p) for p in a.history_inventory])))


if __name__ == '__main__':
    main()
