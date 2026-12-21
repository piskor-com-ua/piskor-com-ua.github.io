"""Build with locked Jekyll, fingerprint resources and validate the public artifact."""
from pathlib import Path
import argparse
import os
import re
import subprocess
import sys
from prepare_public_assets import prepare_public_assets, bundle_catalog_styles
from fingerprint_resources import fingerprint_resources
from agent_catalog import generate_agent_catalog
from agent_discovery import generate_agent_discovery, SKILL_PATH, MANIFEST_PATHS
from optimize_assets import optimize_assets
from first_paint import inline_consent, subset_fonts, inline_catalog_styles, inline_page_styles, inline_critical_scripts
from home_first_paint import optimize_home_first_paint
from agent_content import generate_agent_content, MARKDOWN_ROOT, POPPY_PATH
from agent_api import generate_agent_api, API_PATHS, API_CATALOG_PATH, API_DOC_PATH
from compatibility_pages import prepare_compatibility_pages
from zabava_first_paint import inline_zabava_mobile_favicon, optimize_zabava_en
from zabava_gallery_delivery import defer_zabava_gallery
from deferred_mobile_media import defer_mobile_media
from mobile_lcp_cover_delivery import (prepare_mobile_catalog_delivery_profiles,
                                       prepare_mobile_lcp_covers)
from mobile_image_delivery import prepare_mobile_image_delivery
from case_minification import minify_reviewed_cases
from engineering_minification import (EN_ROUTE, inline_guide_fonts, inline_engineering_first_paint_assets,
                                      inline_engineering_mobile_frame, minify_engineering_pages)
from interior_first_paint import optimize_interior_landings
from commercial_first_paint import optimize_commercial_landings
from landing_minification import minify_landing_pages
from private_house_first_paint import inline_private_house_assets
from portfolio_first_paint import optimize_annual_catalogs, optimize_portfolio_catalogs
from case_cover_first_paint import optimize_case_cover_first_paint
from avalon_first_paint import optimize_avalon_first_paint
from sholts_first_paint import optimize_sholts_first_paint
from dolce_first_paint import optimize_dolce_first_paint
from shenc_first_paint import optimize_shenc_first_paint
from cache_policy import write_report as write_cache_report
from sitemap_lastmod import add_sitemap_lastmod

parser = argparse.ArgumentParser()
parser.add_argument('--build-only', action='store_true', help='Build for deployment; run validation locally before committing')
args = parser.parse_args()
source = Path('concept')
out = Path('_site')
if not args.build_only:
    subprocess.run([sys.executable, 'scripts/style_guide.py'], check=True)
    subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'scripts',
                    '-p', 'test_*.py'], check=True)
subprocess.run(['bundle', 'exec', 'jekyll', 'build', '--trace'], check=True)
subprocess.run(['node', 'scripts/prerender-home.cjs', str(out)], check=True)
print(f'Sitemap dates from committed page changes: {add_sitemap_lastmod(out, release=args.build_only)} URLs')
# Pages receives an already generated artifact; it must not build it a second time.
(out / '.nojekyll').touch()
print(f'Early consent: {inline_consent(out)} pages')
print(f'Font subsets: {subset_fonts(out)}')
print(f'Prepared images: {prepare_public_assets(out)}')
print(f'Private house first-paint assets: {inline_private_house_assets(out)} pages')
print(f'Mobile PSI image-delivery candidates: {prepare_mobile_image_delivery(out)}')
bundle_catalog_styles(out)
generate_agent_catalog(out)
generate_agent_discovery(out)
generate_agent_api(out)
optimization = optimize_assets(out)
print(f"Optimized media: {optimization['unused']} unused files, "
      f"{optimization['duplicates']} exact duplicates removed; "
      f"{optimization['saved_bytes']:,} bytes saved")
print(f'Versioned {fingerprint_resources(out)} media/font resources')
print(f'Inline critical scripts: {inline_critical_scripts(out)}')
print(f'Inline catalog styles: {inline_catalog_styles(out)} pages')
print(f'Inline page styles: {inline_page_styles(out)} stylesheets')
print(f'Interior landing critical assets: {optimize_interior_landings(out)} pages')
print(f'Commercial landing critical assets: {optimize_commercial_landings(out)} pages')
print(f'Zabava EN near-viewport gallery: {defer_zabava_gallery(out)}')
print(f'Zabava EN critical assets: {optimize_zabava_en(out)}')
print(f'Compiled reviewed cases: {minify_reviewed_cases(out)}')
inline_zabava_mobile_favicon(out)
print(f'Compiled engineering service pages: {minify_engineering_pages(out)}')
print(f'Canonical compatibility copies: {prepare_compatibility_pages(out)} pages')
print(f'Mobile LCP cover profiles: {prepare_mobile_lcp_covers(out)}')
print(f'Mobile critical catalog image profiles: {prepare_mobile_catalog_delivery_profiles(out)}')
delivery_optimization = optimize_assets(out)
print(f'Optimized route-scoped LCP media: {delivery_optimization["unused"]} unused files, '
      f'{delivery_optimization["duplicates"]} exact duplicates removed; '
      f'{delivery_optimization["saved_bytes"]:,} bytes saved')
print(f'Re-versioned {fingerprint_resources(out)} media/font resources')
print(f'Mobile SI cohort offscreen media: {defer_mobile_media(out)}')
print(f'Ukrainian engineering inline frame (bytes): {inline_engineering_mobile_frame(out)}')
print(f'English engineering inline frame (bytes): {inline_engineering_mobile_frame(out, route=EN_ROUTE)}')
print(f'Smart home guide fonts: {inline_guide_fonts(out)}')
print(f'Ukrainian engineering inline Roboto (bytes): {inline_engineering_first_paint_assets(out)}')
print(f'English engineering inline Roboto (bytes): {inline_engineering_first_paint_assets(out, route=EN_ROUTE)}')
print(f'Portfolio compact covers (bytes): {optimize_portfolio_catalogs(out)}')
print(f'Annual catalog compact covers (bytes): {optimize_annual_catalogs(out)}')
print(f'Reviewed case compact covers (bytes): {optimize_case_cover_first_paint(out)}')
print(f'Avalon EN first-screen delivery: {optimize_avalon_first_paint(out)}')
print(f'Sholts EN first-screen delivery: {optimize_sholts_first_paint(out)}')
print(f'Dolce Flower EN first-screen delivery: {optimize_dolce_first_paint(out)}')
print(f'Shenc Park UA first-screen delivery: {optimize_shenc_first_paint(out)}')
print(f"Localized home Roboto (bytes): {optimize_home_first_paint(out)}")
agent_pages = generate_agent_content(out)
print(f'Compiled service landing pages: {minify_landing_pages(out)}')
print(f'Agent content: {len(agent_pages)} HTML-derived Markdown pages and website-only Poppy discovery')
if not args.build_only:
    for path in out.rglob('*'):
        if path.suffix not in {'.html', '.css', '.js', '.json'}:
            continue
        text = path.read_text()
        references = re.findall(r'''(?:src|href)=["']([^"']+)["']''', text) if path.suffix == '.html' else []
        references += re.findall(r'''["'(](/?assets/[^"')\s]+)["')]''', text)
        for reference in references:
            if reference.startswith(('http:', 'https:', '#', 'tel:', 'mailto:', 'viber:', 'data:')):
                continue
            clean = reference.split('#')[0].split('?')[0]
            resource = out / clean.lstrip('/') if clean.startswith('/') else path.parent / clean
            if resource.is_dir():
                resource = resource / 'index.html'
            assert resource.is_file(), f'Missing resource in {path}: {reference}'
    assert 'name="robots" content="index,follow,max-image-preview:large"' in (out / 'index.html').read_text(), 'Public site must allow indexing'
    assert 'name="robots" content="noindex,nofollow"' in (out / '404.html').read_text(), 'Not-found page must stay out of the index'
    expected_markdown = {SKILL_PATH, API_DOC_PATH, *(item['markdown'].lstrip('/') for item in agent_pages)}
    assert {p.relative_to(out).as_posix() for p in out.rglob('*.md')} == expected_markdown
    hidden_files = {p.relative_to(out).as_posix() for p in out.rglob('*')
                    if p.is_file() and any(part.startswith('.') for part in p.relative_to(out).parts)}
    from agent_discovery import SKILLS_INDEX_PATH
    assert hidden_files == {'.nojekyll', *MANIFEST_PATHS, SKILLS_INDEX_PATH, POPPY_PATH, API_CATALOG_PATH}, f'Unexpected hidden public files: {hidden_files}'
    for path in out.rglob('*'):
        if path.is_file():
            assert path.relative_to(out).as_posix() in {*MANIFEST_PATHS, *API_PATHS, SKILLS_INDEX_PATH, POPPY_PATH, *expected_markdown, MARKDOWN_ROOT + '/routes.json'} or path.suffix in {'.html', '.css', '.js', '.webp', '.avif', '.ttf', '.woff2', '.mp4'} or path.name in {'piskor-logo.png', 'favicon.ico', 'favicon-32.png', 'apple-touch-icon.png', 'Roboto-LICENSE.txt', '.nojekyll', 'sitemap.xml', 'robots.txt', 'llms.txt', 'project-catalog.json', 'whatsapp.svg', 'viber.svg'}, f'Non-public file: {path}'
    print(f'Validated {len(list(out.rglob("*")))} artifact entries')
print(f'Publication contains {sum(p.is_file() for p in out.rglob("*"))} files')
if not args.build_only:
    subprocess.run([sys.executable, 'scripts/check-seo.py'], check=True)
    subprocess.run([sys.executable, 'scripts/check-performance.py'], check=True)
print('Cache coverage and exact purge plan: ' + str(write_cache_report(
    out, Path('output/cache-policy'), os.environ.get('GITHUB_SHA', 'local'))))
