"""Stage verified historical assets and a matching Worker; never deploys."""
import argparse
import hashlib
import json
import re
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX_PATH = ROOT / 'cloudflare/retained-asset-index.json'
WORKER_PATH = ROOT / 'cloudflare/retained-assets-worker.mjs'
ARCHIVE_SHA256 = 'bf9122de69bee4787b86dde9f63c99b6dc3083a770a2f8bc33d5d1f5e7d25e9c'
OBJECT = re.compile(r'^[a-f0-9]{64}\.(?:avif|woff2|js|css)$')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(site, archive, out, *, expected_archive_sha=ARCHIVE_SHA256, index_path=INDEX_PATH, worker_path=WORKER_PATH):
    site, archive, out = Path(site).resolve(), Path(archive).resolve(), Path(out).resolve()
    if not (site / '.nojekyll').is_file() or out.is_relative_to(site):
        raise ValueError('Expected a final Pages artifact and a nonpublic output directory')
    digest = hashlib.sha256()
    with archive.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    if digest.hexdigest() != expected_archive_sha:
        raise ValueError('Historical archive SHA-256 mismatch')
    index = json.loads(index_path.read_text())
    if not isinstance(index, dict) or not index:
        raise ValueError('Historical index is empty')
    for key, name in index.items():
        if not isinstance(key, str) or not key.startswith('/') or not isinstance(name, str) or not OBJECT.fullmatch(name):
            raise ValueError('Invalid historical asset index entry')
    destination = out / 'assets'
    if destination.exists():
        raise ValueError('Refusing to overwrite an existing retained object directory')
    destination.mkdir(parents=True)
    written = {}
    try:
        with tarfile.open(archive, 'r:gz') as tar:
            manifest_member = tar.getmember('manifest.json')
            if not manifest_member.isfile() or manifest_member.size > 4_000_000:
                raise ValueError('Invalid archive manifest')
            manifest = json.load(tar.extractfile(manifest_member))
            if manifest.get('missing') or set(manifest.get('versions', {})) != set(index):
                raise ValueError('Archive inventory does not match the index')
            objects = {}
            for url, name in index.items():
                record = manifest['versions'][url]
                digest_hex, ext = name.rsplit('.', 1)
                if record.get('sha256') != digest_hex or not record.get('path', '').endswith('.' + ext):
                    raise ValueError('Archive metadata mismatch for ' + url)
                objects.setdefault('objects/' + digest_hex[:2] + '/' + digest_hex, []).append((name, record['bytes']))
            for member in tar:
                targets = objects.pop(member.name, None)
                if targets is None:
                    continue
                if not member.isfile() or member.size > 25 * 1024 * 1024 or any(member.size != size for _, size in targets):
                    raise ValueError('Unsafe or incorrect archive member')
                body = tar.extractfile(member).read()
                digest_hex = member.name.rsplit('/', 1)[-1]
                if len(body) != member.size or sha(body) != digest_hex:
                    raise ValueError('Archive member hash mismatch')
                for name, _ in targets:
                    if name not in written:
                        (destination / name).write_bytes(body)
                        written[name] = len(body)
            if objects:
                raise ValueError('Historical archive is missing indexed objects')
        worker = b'const RETAINED_ASSET_INDEX=' + json.dumps(index, sort_keys=True, separators=(',', ':')).encode() + b';\nconst RETAINED_ASSET_LENGTHS=' + json.dumps(written, sort_keys=True, separators=(',', ':')).encode() + b';\n' + worker_path.read_bytes()
        out.mkdir(parents=True, exist_ok=True)
        (out / 'worker.mjs').write_bytes(worker)
        report = {'index_sha256': sha(index_path.read_bytes()), 'archive_sha256': expected_archive_sha,
                  'worker_sha256': sha(worker), 'urls': len(index), 'objects': len(written), 'bytes': sum(written.values())}
        (out / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
        return report
    except Exception:
        import shutil
        shutil.rmtree(destination)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', required=True)
    parser.add_argument('--archive', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.site, args.archive, args.out)))


if __name__ == '__main__':
    main()
