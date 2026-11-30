"""Prune generated media and share byte-identical images, never source assets."""
from pathlib import Path
import hashlib
import re

TEXT_SUFFIXES = {'.html', '.css', '.js', '.json'}
MEDIA_SUFFIXES = {'.webp', '.avif', '.png', '.svg', '.ttf', '.woff2', '.mp4'}
# Immutable published bytes still referenced by cached HTML from retired routes.
RETAINED_PUBLISHED_ASSETS = {
    'assets/responsive/case-cover/portfolio/bedroom-lighting-automation/dining-table-832.avif':
        'd4a451a91f5279410801648d27c244fd5925b2c142c0c36da5c73cf65e3fdec4',
}
# Includes srcset, data-full, posters, JSON-LD and literal JS/CSS asset URLs.
ASSET_URL = re.compile(
    r'(?P<prefix>(?:\.\./)*|\./|/)?'
    r'(?P<asset>assets/[\w./%-]+\.(?:webp|avif|png|svg|ico|ttf|woff2|mp4))'
    r'(?=$|[\s\"\'<>(),?#`\\])'
)


def optimize_assets(output):
    output = Path(output).resolve()
    if not (output / '.nojekyll').is_file():
        raise ValueError('Only an already generated Pages artifact may be optimized')
    assets = output / 'assets'
    texts = {p: p.read_text() for p in output.rglob('*')
             if p.is_file() and p.suffix in TEXT_SUFFIXES}
    referenced = {m['asset'] for text in texts.values()
                  for m in ASSET_URL.finditer(text)}
    # New picture derivatives must not displace an already published card URL:
    # cached HTML can still request that URL after this deployment.
    def canonical_order(path):
        relative = path.relative_to(output).as_posix()
        # New mobile cover profiles must also come after the existing gallery
        # derivatives, preserving their URLs when bytes happen to be identical.
        family = (2 if relative.startswith('assets/responsive/case-cover/') else
                  1 if relative.startswith(('assets/responsive/case-media/', 'assets/responsive/home-media/')) else 0)
        return family, relative
    candidates = sorted((p for p in assets.rglob('*')
                         if p.is_file() and p.suffix in MEDIA_SUFFIXES), key=canonical_order)
    # Fail before removing anything if the artifact already has broken media URLs.
    for reference in referenced:
        target = output / reference
        if not target.is_file() or not target.resolve().is_relative_to(assets):
            raise ValueError(f'Missing or unsafe generated asset: {reference}')
    for path in candidates:
        if path.is_symlink() or not path.resolve().is_relative_to(assets):
            raise ValueError(f'Unsafe generated asset: {path}')

    # Retain exact previously published bytes for cached HTML, even if no current
    # page references them. Verify before pruning; never deduplicate these URLs.
    retained = set()
    for reference, expected_hash in RETAINED_PUBLISHED_ASSETS.items():
        asset = output / reference
        # Fixture builds need not contain every production legacy asset.
        if asset.exists():
            if hashlib.sha256(asset.read_bytes()).hexdigest() != expected_hash:
                raise ValueError('Retained published asset has changed: ' + reference)
            retained.add(asset)

    # A first catalog card can switch to a compact profile while month-cached
    # HTML still requests its original AVIF. Keep the generated legacy family,
    # even when unreferenced or byte-identical to another current image. Do not
    # add these paths to `referenced`: unused names must not become new dedup
    # canonical URLs and displace a previously referenced path.
    legacy_avif = {p for p in candidates if p.suffix == '.avif'
                   and p.relative_to(output).as_posix().startswith('assets/responsive/')
                   and not p.relative_to(output).as_posix().startswith((
                       'assets/responsive/case-media/', 'assets/responsive/home-media/',
                       'assets/responsive/case-cover/'))}
    unused = [p for p in candidates if p.relative_to(output).as_posix() not in referenced
              and p not in legacy_avif and p not in retained
              and p.name not in {'roboto-light.ttf', 'roboto-regular.ttf',
                                 'roboto-light.woff2', 'roboto-regular.woff2'}]
    aliases, fingerprints = {}, {}
    for path in candidates:
        reference = path.relative_to(output).as_posix()
        if reference not in referenced or path.suffix not in {'.webp', '.avif', '.png'}:
            continue
        digest = (path.suffix, hashlib.sha256(path.read_bytes()).digest())
        if digest in fingerprints:
            aliases[reference] = fingerprints[digest]
        else:
            fingerprints[digest] = reference

    for path, text in texts.items():
        rewritten = ASSET_URL.sub(
            lambda m: (m['prefix'] or '') + aliases.get(m['asset'], m['asset']), text)
        if rewritten != text:
            path.write_text(rewritten)

    removed_aliases = [output / reference for reference in aliases if output / reference not in legacy_avif and output / reference not in retained]
    removed = unused + removed_aliases
    saved_bytes = sum(p.stat().st_size for p in removed)
    for path in removed:
        path.unlink()
    # Check every static media reference again, including gallery and srcset URLs.
    for path in texts:
        for match in ASSET_URL.finditer(path.read_text()):
            if not (output / match['asset']).is_file():
                raise ValueError(f'Broken optimized media URL in {path}: {match[0]}')
    return {'unused': len(unused), 'duplicates': len(removed_aliases), 'saved_bytes': saved_bytes}
