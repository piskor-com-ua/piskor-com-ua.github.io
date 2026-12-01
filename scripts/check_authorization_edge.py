#!/usr/bin/env python3
"""Bounded post-rollout verification of the Authorization WAF block.

Uses only synthetic credentials. Checks observable responses, not WAF origin logs.
Run after deployment, alongside a Cloudflare Trace/origin isolation check.
"""
import argparse
import hashlib
import http.client
import json
import secrets
import subprocess
from pathlib import Path

HOST = 'piskor.com.ua'
UA = 'Piskor-authorization-acceptance/1.0'


def compare_public_body(body, expected, known_injection=None, html=False):
    """Compare all artifact bytes, allowing only one separately verified blob."""
    compared = body
    transformation = None
    if (body != expected and html and known_injection and
            body.count(known_injection) == 1 and known_injection not in expected):
        compared = body.replace(known_injection, b'', 1)
        transformation = 'remove-one-exact-known-html-injection'
    return {'raw_sha256': hashlib.sha256(body).hexdigest(),
            'artifact_sha256': hashlib.sha256(expected).hexdigest(),
            'compared_sha256': hashlib.sha256(compared).hexdigest(),
            'raw_byte_equal': body == expected, 'compared_byte_equal': compared == expected,
            'transformation': transformation}


def request_http1(path, method, value):
    connection = http.client.HTTPSConnection(HOST, timeout=30)
    try:
        connection.putrequest(method, path)
        connection.putheader('User-Agent', UA)
        connection.putheader('aUtHoRiZaTiOn', value)
        if method == 'POST':
            connection.putheader('Content-Length', '0')
        connection.endheaders()
        response = connection.getresponse()
        response.read()
        return response.status, dict((k.lower(), v) for k, v in response.getheaders())
    finally:
        connection.close()


def request_curl(path, method, value, protocol):
    command = ['curl', '--silent', '--show-error', '--max-time', '30', '--' + protocol,
               '--user-agent', UA, '--dump-header', '-', '--output', '/dev/null']
    if method == 'HEAD':
        command.append('--head')
    elif method == 'POST':
        command += ['--request', 'POST', '--data', '']
    if value is not None:
        command += ['--header', 'Authorization;' if value == '' else 'Authorization: ' + value]
    raw = subprocess.run(command + ['https://' + HOST + path], capture_output=True, text=True, check=True).stdout
    blocks = [block for block in raw.replace('\r\n', '\n').strip().split('\n\n') if block.startswith('HTTP/')]
    if not blocks:
        raise ValueError('missing HTTP status')
    lines = blocks[-1].splitlines()
    if protocol == 'http2' and not lines[0].startswith('HTTP/2 '):
        raise ValueError('HTTP/2 was not negotiated')
    status = int(lines[0].split()[1])
    headers = {}
    for line in lines[1:]:
        if ':' in line:
            name, value = line.split(':', 1)
            headers[name.lower()] = value.strip()
    return status, headers


def blocked(status, headers):
    directives = {item.strip().split('=', 1)[0].lower() for item in headers.get('cache-control', '').split(',')}
    return (status == 403 and 'no-store' in directives and 'age' not in headers
            and headers.get('cf-cache-status', '').upper() != 'HIT'
            and headers.get('x-piskor-edge-cache', '').upper() != 'HIT'
            and 'x-cache' not in headers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', required=True, type=Path, help='exact deployed Pages artifact')
    parser.add_argument('--known-html-injection', type=Path,
                        help='one exact, independently verified Cloudflare beacon, including its inserted newline')
    parser.add_argument('--evidence-dir', type=Path, help='new directory for raw public responses and JSON report')
    args = parser.parse_args()
    known = args.known_html_injection.read_bytes() if args.known_html_injection else None
    if known is not None and not known:
        parser.error('--known-html-injection must not be empty')
    if args.evidence_dir:
        args.evidence_dir.mkdir(parents=True, exist_ok=False)
    asset_hash = hashlib.sha256((args.site / 'assets/viber.svg').read_bytes()).hexdigest()
    asset_path = '/assets/viber.svg?v=' + asset_hash[:12]
    routes = ('/portfolio/', '/en/portfolio/', asset_path,
              '/agent-markdown/portfolio/index.md', '/agent-markdown/en/portfolio/index.md',
              '/.well-known/mcp/server-card.json')
    failures = []
    observations = []
    total = 0
    for path in routes:
        for method in ('GET', 'HEAD'):
            for protocol in ('http1.1', 'http2'):
                for label, value in (('empty', ''), ('fake', 'Bearer piskor-synthetic')):
                    total += 1
                    try:
                        status, headers = request_curl(path, method, value, protocol)
                        if not blocked(status, headers):
                            failures.append(f'{protocol} {method} {path} {label}: status={status}, cache-control={headers.get("cache-control")}, cf={headers.get("cf-cache-status")}, worker={headers.get("x-piskor-edge-cache")}, age={headers.get("age")}, x-cache={headers.get("x-cache")}')
                    except (ValueError, OSError, subprocess.SubprocessError) as exc:
                        failures.append(f'{protocol} {method} {path} {label}: {exc}')
            total += 1
            try:
                status, headers = request_http1(path, method, '   ')
                if not blocked(status, headers):
                    failures.append(f'http1.1 {method} {path} whitespace: status={status}, cache-control={headers.get("cache-control")}')
            except OSError as exc:
                failures.append(f'http1.1 {method} {path} whitespace: {exc}')
    for protocol in ('http1.1', 'http2'):
        total += 1
        try:
            status, headers = request_curl('/mcp', 'POST', '', protocol)
            if not blocked(status, headers):
                failures.append(f'{protocol} POST /mcp empty: status={status}, cache-control={headers.get("cache-control")}')
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            failures.append(f'{protocol} POST /mcp empty: {exc}')
    # Use distinct query keys and verify actual public bytes; a blocked request
    # must not pre-populate the public key. GET only; HEAD is tested above.
    for path, local in (('/portfolio/', 'portfolio/index.html'), (asset_path, 'assets/viber.svg')):
        test_path = path + ('&' if '?' in path else '?') + 'auth_check=' + secrets.token_hex(12)
        expected = (args.site / local).read_bytes()
        try:
            status, headers = request_curl(test_path, 'GET', '', 'http1.1')
            if not blocked(status, headers):
                failures.append(f'isolated authorized {path}: status={status}')
            results = []
            for attempt in range(2):
                c = http.client.HTTPSConnection(HOST, timeout=30)
                c.request('GET', test_path, headers={'User-Agent': UA})
                response = c.getresponse(); body = response.read()
                comparison = compare_public_body(body, expected, known, html=local.endswith('.html'))
                row = {'path': test_path, 'attempt': attempt + 1, 'status': response.status,
                       'cf_cache_status': response.getheader('CF-Cache-Status'),
                       'content_type': response.getheader('Content-Type', ''), **comparison}
                results.append(row)
                observations.append(row)
                if args.evidence_dir:
                    (args.evidence_dir / f'public-{len(observations):02d}.body').write_bytes(body)
                c.close()
            expected_type = 'text/html' if local.endswith('.html') else 'image/svg+xml'
            if ([x['cf_cache_status'] for x in results] != ['MISS', 'HIT'] or
                    any(x['status'] != 200 or not x['compared_byte_equal'] or
                        not x['content_type'].startswith(expected_type) for x in results)):
                failures.append(f'public isolation {path}: {results}')
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            failures.append(f'public isolation {path}: {exc}')
    report = {'authorization_cases': total, 'public_isolation_cases': 2,
              'known_html_injection_sha256': hashlib.sha256(known).hexdigest() if known else None,
              'public_observations': observations, 'failures': failures}
    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.evidence_dir:
        (args.evidence_dir / 'report.json').write_text(output + '\n')
    print(output)
    return int(bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())
