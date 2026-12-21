"""Validate exactly the staged tree in an isolated temporary checkout."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]).resolve()
modules = root / 'node_modules'
if not (modules / 'playwright').is_dir():
    sys.exit('Missing local npm dependencies. Run npm ci --ignore-scripts and npx playwright install chromium.')

def run(command, cwd, env):
    print('\n+ ' + ' '.join(map(str, command)), flush=True)
    subprocess.run(command, cwd=cwd, env=env, check=True)

revision = subprocess.check_output(['git', 'write-tree'], cwd=root, text=True).strip()
env = os.environ.copy()
env['GITHUB_SHA'] = revision  # Staged tree identity, not a deployable commit.
env['PISKOR_LASTMOD_REPOSITORY'] = str(root)  # Keep committed dates available to the isolated staged tree.
cache = root / 'output' / 'image-cache'
cache.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='piskor-precommit-') as directory:
    stage = Path(directory)
    subprocess.run(['git', 'checkout-index', '--all', '--prefix=' + str(stage) + '/'], cwd=root, check=True)
    (stage / 'node_modules').symlink_to(modules, target_is_directory=True)
    (stage / 'output').mkdir()
    (stage / 'output' / 'image-cache').symlink_to(cache, target_is_directory=True)
    for executable in ('node', 'npm', 'bundle', 'python3'):
        if not shutil.which(executable):
            sys.exit('Missing required tool: ' + executable)
    run(['python3', 'scripts/style_guide.py', '--check'], stage, env)
    run(['bundle', 'check'], stage, env)
    for path in sorted((stage / 'concept').glob('*.js')):
        run(['node', '--check', str(path.relative_to(stage))], stage, env)
    run(['node', '--test', 'scripts/test-style-guide.cjs', 'scripts/test-agent-tools.js', 'scripts/test-prerender-home.cjs',
         'scripts/test-zabava-gallery-delivery.mjs', 'scripts/test-deferred-mobile-media.mjs',
         'scripts/test-cloudflare-html-compare.mjs'], stage, env)
    run(['python3', 'scripts/build-site.py'], stage, env)
    run(['python3', 'scripts/check_agent_api.py', '--site', '_site', '--revision', revision,
         '--out', 'output/agent-api-gate'], stage, env)
    run(['python3', 'scripts/build_markdown_worker.py', '--site', '_site',
         '--out', 'output/markdown-worker', '--revision', revision], stage, env)
    run(['node', '--test', 'scripts/test-markdown-worker.mjs'], stage, env)
    for script in ('test:mcp', 'test:browser', 'test:discovery'):
        run(['npm', 'run', script], stage, env)
    reports = root / 'output' / 'precommit' / revision
    reports.mkdir(parents=True, exist_ok=True)
    for name in ('browser', 'agent-api-gate', 'markdown-worker', 'cache-policy'):
        source = stage / 'output' / name
        if source.is_dir():
            shutil.copytree(source, reports / name, dirs_exist_ok=True)
    print('Validation evidence: ' + str(reports), flush=True)
print('\nStaged-tree pre-commit validation passed.', flush=True)
