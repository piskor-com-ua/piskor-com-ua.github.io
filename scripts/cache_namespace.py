"""Prepare an isolated Cloudflare query namespace without changing client URLs.

The token is generated only immediately before an approved rollout. This file
never contacts Cloudflare or changes a deployed ruleset.
"""
import argparse
import json
import secrets
from pathlib import Path

STATIC_EXTENSIONS = frozenset('css js webp png jpg jpeg avif gif svg ico woff2 woff ttf mp4'.split())
SAFE_EXTENSIONS = STATIC_EXTENSIONS | {'html', 'json', 'txt', 'xml'}


def rule_for_token(token):
    if len(token) != 64 or any(c not in '0123456789abcdef' for c in token):
        raise ValueError('epoch must be a freshly generated 256-bit lowercase hex token')
    ext = ' '.join('"' + name + '"' for name in sorted(STATIC_EXTENSIONS))
    safe_ext = ' '.join('"' + name + '"' for name in sorted(SAFE_EXTENSIONS))
    safe_path = '(ends_with(http.request.uri.path, "/") or http.request.uri.path.extension in {' + safe_ext + '})'
    accepts_md = 'any(http.request.headers["accept"][*] contains "text/markdown")'
    versioned = ('(http.request.uri.path.extension in {' + ext + '} and '
                 '(starts_with(http.request.uri.query, "v=") or http.request.uri.query contains "&v="))')
    # Exclude all requests accepting Markdown: the Worker contract deliberately
    # distinguishes exact Accept values and some exact query representations.
    condition = ('(http.host eq "piskor.com.ua" and http.request.method in {"GET" "HEAD"} '
                 'and http.request.uri.query ne "" and not has_key(http.request.headers, "authorization") '
                 'and ' + safe_path + ' and not ' + accepts_md + ' '
                 'and not (starts_with(http.request.uri.path, "/agent-markdown/") and ends_with(http.request.uri.path, ".md")) '
                 'and http.request.uri.path ne "/mcp" and not starts_with(http.request.uri.path, "/mcp/") '
                 'and not starts_with(http.request.uri.path, "/agent-api/") '
                 'and not starts_with(http.request.uri.path, "/.well-known/mcp/") '
                 'and not ' + versioned + ')')
    return {'description': 'Isolate new public query cache entries', 'action': 'rewrite',
            'expression': condition, 'action_parameters': {'uri': {'query': {
                'expression': 'concat(http.request.uri.query, "&__piskor_cache_epoch=' + token + '")'}}}}


def public_cache_expression(token):
    # Start from the deployed rule, preserving its existing safety exclusions.
    rule_for_token(token)  # validates the token
    policy = json.loads((Path(__file__).resolve().parents[1] / 'cloudflare/cache-policy.json').read_text())
    old = policy['public_rule']['expression']
    previous = 'http.request.uri.query eq ""'
    if old.count(previous) != 1:
        raise ValueError('Expected the exact pre-migration public rule')
    safe_ext = ' '.join('"' + name + '"' for name in sorted(SAFE_EXTENSIONS))
    marker = '&__piskor_cache_epoch=' + token
    new = ('(http.request.uri.query eq "" or (ends_with(http.request.uri.query, "' + marker + '") '
           'and not any(http.request.headers["accept"][*] contains "text/markdown") '
           'and not (starts_with(http.request.uri.path, "/agent-markdown/") and ends_with(http.request.uri.path, ".md")) '
           'and not starts_with(http.request.uri.path, "/agent-api/") '
           'and not starts_with(http.request.uri.path, "/.well-known/mcp/") '
           'and (ends_with(http.request.uri.path, "/") or http.request.uri.path.extension in {' + safe_ext + '})))')
    versioned = ('(http.request.uri.path.extension in {' + ' '.join('"' + name + '"' for name in sorted(STATIC_EXTENSIONS)) + '} '
                 'and (starts_with(http.request.uri.query, "v=") or http.request.uri.query contains "&v="))')
    return old.replace(previous, new)[:-1] + ' and not ' + versioned + ')'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, help='New private rollout plan; must not already exist')
    args = parser.parse_args()
    plan = {'epoch': secrets.token_hex(32), 'note': 'Never create until immediately before approved rollout; keep this plan for rollback.'}
    plan['rule'] = rule_for_token(plan['epoch'])
    plan['public_cache_expression'] = public_cache_expression(plan['epoch'])
    with open(args.out, 'x', encoding='utf-8') as output:
        json.dump(plan, output, indent=2)
        output.write('\n')


if __name__ == '__main__':
    main()
