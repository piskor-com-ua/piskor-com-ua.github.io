import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {brotliCompressSync, brotliDecompressSync, constants} from 'node:zlib';
import {pathToFileURL} from 'node:url';
import {handle, diagnosticParameters, PUBLIC_EDGE_TTL, publicDocumentResponse} from '../cloudflare/markdown-worker.mjs';

const origin = 'https://piskor.com.ua';
const data = {revision: '1'.repeat(40), pages: {'/': {markdown: '/agent-markdown/index.md'}, '/en/': {markdown: '/agent-markdown/en/index.md'}, '/404.html?lang=en': {markdown: '/agent-markdown/404-en.md'}, '/404.html?lang=uk': {markdown: '/agent-markdown/404.md'}}, documents: {}};
for (const [url, body, language] of [['/agent-markdown/index.md', '# Простір\n', 'uk'], ['/agent-markdown/en/index.md', '# Space\n', 'en'], ['/agent-markdown/404.md', '# UK\n', 'uk'], ['/agent-markdown/404-en.md', '# English\n', 'en']]) {
  data.documents[url] = {body, bytes: Buffer.byteLength(body), language};
}
const landingRoutes = ['/private-house-architecture/', '/en/private-house-architecture/',
  '/interior-design/', '/en/interior-design/',
  '/commercial-interiors/', '/en/commercial-interiors/'];
const portfolioRoutes = ['/portfolio/', '/en/portfolio/'];
const annualCatalogRoutes = portfolioRoutes.flatMap(route =>
  Array.from({length: 7}, (_, index) => route + (2020 + index) + '/'));
const routesOutsideSitemap = ['/portfolio/2027/', '/preview/'];
const staticCaseRoutes = [
  '/en/portfolio/2021/vasha-terasa-showroom/',
  '/engineering-automation/',
  '/en/engineering-automation/',
  '/en/portfolio/2022/shingle-house-pidriasne/',
  '/en/portfolio/2024/fitme-fitness-club/',
  '/portfolio/2020/shenc-park-yavoriv/',
  '/en/portfolio/2022/zabava-restaurant-sambir/',
  '/portfolio/2026/roksoliany-apartment/',
  '/en/portfolio/2026/briukhovychi-house/',
];
const canonicalRoutes = ['/', '/en/', ...landingRoutes, ...portfolioRoutes, ...staticCaseRoutes, ...annualCatalogRoutes];
for (const route of [...canonicalRoutes, ...routesOutsideSitemap]) {
  if (Object.hasOwn(data.pages, route)) continue;
  const language = route.startsWith('/en/') ? 'en' : 'uk';
  const path = '/agent-markdown' + route + 'index.md';
  const body = '# ' + route + '\n';
  data.pages[route] = {markdown: path};
  data.documents[path] = {body, bytes: Buffer.byteLength(body), language};
}
for (const route of canonicalRoutes) data.pages[route].servesMarkdownWithQuery = true;
const htmlRoute = '/en/portfolio/2022/zabava-restaurant-sambir/';
const sourceHtml = Buffer.from('<!doctype html><html lang="en"><meta charset="utf-8"><body>Простір · Space 🥁</body></html>\n');
const compressedHtml = brotliCompressSync(sourceHtml, {params: {[constants.BROTLI_PARAM_QUALITY]: 11}});
const digest = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const htmlItem = {bodyBase64: compressedHtml.toString('base64'), encoding: 'br', language: 'en',
  revision: data.revision, sha256: digest(sourceHtml), encodedSha256: digest(compressedHtml),
  bytes: sourceHtml.length, encodedBytes: compressedHtml.length};
const htmlData = {...data, pages: {...data.pages, [htmlRoute]: {markdown: '/agent-markdown/en/index.md'}}, html: {[htmlRoute]: htmlItem}};

test('explicit Brotli HTML is exact source bytes; HEAD and conditional responses preserve representation headers', async () => {
  let etag;
  for (const method of ['GET', 'HEAD']) {
    const response = await handle(new Request(origin + htmlRoute, {method, headers: {'Accept-Encoding': 'BR;Q=0.500', Accept: 'text/html'}}), {}, {}, htmlData,
      {fetch() {throw Error('Unexpected origin request');}});
    assert.equal(response.status, 200);
    assert.equal(response.headers.get('Content-Type'), 'text/html; charset=utf-8');
    assert.equal(response.headers.get('Content-Language'), 'en');
    assert.equal(response.headers.get('Content-Encoding'), 'br');
    assert.equal(response.headers.get('Vary'), 'Accept, Accept-Encoding');
    assert.equal(response.headers.get('Access-Control-Allow-Origin'), '*');
    assert.equal(response.headers.get('Cache-Control'), 'public, max-age=600, no-transform');
    assert.equal(response.headers.get('X-Robots-Tag'), null);
    assert.equal(response.headers.get('Content-Signal'), 'ai-input=yes, ai-train=no, search=yes');
    assert.equal((response.headers.get('Link').match(/rel=/g) || []).length, 4);
    assert.equal(response.headers.get('X-Piskor-HTML-Version'), data.revision);
    assert.equal(response.headers.get('X-Piskor-HTML-SHA256'), digest(sourceHtml));
    assert.equal(response.headers.has('Content-Length'), false);
    etag = response.headers.get('ETag');
    assert.equal(etag, `"sha256-${digest(compressedHtml)}-br"`);
    const bytes = Buffer.from(await response.arrayBuffer());
    if (method === 'GET') assert.deepEqual(brotliDecompressSync(bytes), sourceHtml);
    else assert.equal(bytes.length, 0);
  }
  for (const method of ['GET', 'HEAD']) for (const condition of [etag, `W/${etag}`, `"other", W/${etag}`, '*']) {
    const response = await handle(new Request(origin + htmlRoute, {method, headers: {'Accept-Encoding': 'br', 'If-None-Match': condition}}), {}, {}, htmlData);
    assert.equal(response.status, 304);
    assert.equal(response.headers.get('ETag'), etag);
    assert.equal(response.headers.get('Vary'), 'Accept, Accept-Encoding');
    assert.equal(await response.text(), '');
  }
  for (const encoding of ['br', 'gzip, br;q=1', '*;q=0, br;q=0.1']) {
    const response = await handle(new Request(origin + htmlRoute, {headers: {'Accept-Encoding': encoding, 'If-None-Match': '"different"'}}), {}, {}, htmlData);
    assert.equal(response.status, 200);
  }
});

test('manual encoded response constructor is explicit; native Node does not emulate Cloudflare transport', async () => {
  const OriginalResponse = globalThis.Response;
  let options;
  globalThis.Response = class extends OriginalResponse {constructor(body, init) {super(body, init); options = init;}};
  try {
    await handle(new Request(origin + htmlRoute, {headers: {'Accept-Encoding': 'br'}}), {}, {}, htmlData);
    assert.equal(options.encodeBody, 'manual');
  } finally {globalThis.Response = OriginalResponse;}
});

test('Cloudflare original client encoding controls delivery despite its normalized header', async () => {
  for (const cf of [{clientAcceptEncoding: 'gzip'}, {clientAcceptEncoding: 'br;q=0, gzip'},
    {clientAcceptEncoding: ''}, {clientAcceptEncoding: null}, {}, null]) {
    const request = new Request(origin + htmlRoute, {headers: {'Accept-Encoding': 'br, gzip'}});
    Object.defineProperty(request, 'cf', {value: cf});
    const expected = new Response('original origin');
    assert.equal(await handle(request, {}, {}, htmlData, {fetch: seen => {assert.equal(seen, request); return expected;}}), expected);
  }
  for (const original of ['br', 'gzip, BR;q=0.500']) {
    const request = new Request(origin + htmlRoute, {headers: {'Accept-Encoding': 'br, gzip'}});
    Object.defineProperty(request, 'cf', {value: {clientAcceptEncoding: original}});
    const response = await handle(request, {}, {}, htmlData, {fetch() {throw Error('Unexpected origin request');}});
    assert.deepEqual(brotliDecompressSync(Buffer.from(await response.arrayBuffer())), sourceHtml);
  }
});

test('HTML kill switch preserves origin identity including HEAD and conditional requests, without disabling Markdown', async () => {
  const env = {HTML_PRECOMPRESSED_DISABLED: 'true'};
  for (const method of ['GET', 'HEAD']) {
    const request = new Request(origin + htmlRoute, {method, headers: {'Accept-Encoding': 'br', 'If-None-Match': '*'}});
    const expected = new Response(method === 'HEAD' ? null : 'current origin');
    assert.equal(await handle(request, env, {}, htmlData, {fetch: seen => {assert.equal(seen, request); return expected;}}), expected);
  }
  const markdown = await handle(new Request(origin + htmlRoute, {headers: {Accept: 'text/markdown', 'Accept-Encoding': 'br'}}), env, {}, htmlData);
  assert.equal(await markdown.text(), '# Space\n');
  const response = await handle(new Request(origin + htmlRoute, {headers: {'Accept-Encoding': 'br'}}), {HTML_PRECOMPRESSED_DISABLED: 'false'}, {}, htmlData);
  assert.equal(response.headers.get('Content-Encoding'), 'br');
});

test('unsupported encodings, queries, methods, foreign hosts and stale/missing representations pass through identically', async () => {
  const cases = [undefined, '', '*', '*;q=1', '*;q=0', 'gzip', 'br;q=0', 'br;q=0.000', 'br;q=.5',
    'br;q=1.1', 'br;q=0.1234', 'br;q=wat', 'br;q=1;unknown=yes', 'br, br;q=0', 'bravo'];
  for (const encoding of cases) {
    const request = new Request(origin + htmlRoute, {headers: encoding === undefined ? {} : {'Accept-Encoding': encoding}});
    const expected = new Response('origin unchanged');
    assert.equal(await handle(request, {}, {}, htmlData, {fetch: seen => {assert.equal(seen, request); return expected;}}), expected);
  }
  for (const [route, method] of [[htmlRoute + '?x=1', 'GET'], [htmlRoute + 'index.html', 'GET'],
    [htmlRoute, 'POST'], [htmlRoute, 'OPTIONS'], ['https://other.test' + htmlRoute, 'GET'], ['/404.html', 'GET']]) {
    const request = new Request(route.startsWith('https:') ? route : origin + route, {method, headers: {'Accept-Encoding': 'br'}});
    const expected = new Response('origin unchanged');
    assert.equal(await handle(request, {}, {}, htmlData, {fetch: seen => {assert.equal(seen, request); return expected;}}), expected);
  }
  for (const html of [{}, {[htmlRoute]: {...htmlItem, revision: '2'.repeat(40)}},
    {[htmlRoute]: {...htmlItem, sha256: 'bad'}}, {[htmlRoute]: {...htmlItem, bodyBase64: '!!!'}},
    {[htmlRoute]: {...htmlItem, encodedBytes: compressedHtml.length + 1}}]) {
    const expected = new Response('original');
    assert.equal(await handle(new Request(origin + htmlRoute, {headers: {'Accept-Encoding': 'br'}}), {}, {}, {...htmlData, html}, {fetch: () => expected}), expected);
  }
});

test('exact Markdown negotiation preempts selective HTML while HTML remains the default', async () => {
  for (const method of ['GET', 'HEAD']) {
    const response = await handle(new Request(origin + htmlRoute, {method, headers: {Accept: 'text/markdown', 'Accept-Encoding': 'br'}}), {}, {}, htmlData);
    assert.equal(response.headers.get('Content-Type'), 'text/markdown; charset=utf-8');
    assert.equal(response.headers.has('Content-Encoding'), false);
    assert.equal(await response.text(), method === 'HEAD' ? '' : '# Space\n');
  }
});

async function passthrough(route, options = {}, env = {}, response = new Response('<html>same</html>', {headers: {'Content-Type': 'text/html; charset=utf-8'}}), nowSeconds = 1800000001) {
  const request = new Request(origin + route, options);
  let calls = 0;
  const actual = await handle(request, env, {passThroughOnException() {}}, data, {nowSeconds, fetch: async seen => {assert.equal(seen, request); calls++; return response;}});
  assert.equal(calls, 1);
  return {actual, response};
}

test('strict negotiation and direct alternatives preserve exact UTF8/HEAD contract', async () => {
  for (const method of ['GET', 'HEAD']) for (const route of ['/', '/agent-markdown/index.md']) {
    const request = new Request(origin + route, {method, headers: route === '/' ? {Accept: 'text/markdown'} : {Accept: '*/*'}});
    const response = await handle(request, {}, {}, data, {fetch: () => {throw Error('Unexpected origin request');}});
    assert.equal(response.status, 200);
    assert.equal(response.headers.get('Content-Type'), 'text/markdown; charset=utf-8');
    assert.equal(response.headers.get('Content-Length'), String(Buffer.byteLength('# Простір\n')));
    assert.equal(response.headers.get('Cache-Control'), 'no-store');
    assert.equal(response.headers.get('Vary'), 'Accept');
    assert.equal(response.headers.get('X-Robots-Tag'), null);
    assert.equal(response.headers.get('Content-Signal'), 'ai-input=yes, ai-train=no, search=yes');
    assert.equal((response.headers.get('Link').match(/rel=/g) || []).length, 4);
    assert.equal(response.headers.get('X-Piskor-Markdown-Version'), data.revision);
    assert.equal(response.headers.has('x-markdown-tokens'), false);
    assert.equal(await response.text(), method === 'HEAD' ? '' : '# Простір\n');
  }
});

test('only the exact old404 rewrite query aliases serve direct Markdown', async () => {
  for (const [route, expected] of [['/agent-markdown/404-en.md?lang=en', '# English\n'], ['/agent-markdown/404.md?lang=uk', '# UK\n']]) {
    for (const method of ['GET', 'HEAD']) {
      const response = await handle(new Request(origin + route, {method}), {}, {}, data, {fetch: () => {throw Error('Unexpected origin request');}});
      assert.equal(response.headers.get('X-Piskor-Markdown-Version'), data.revision);
      assert.equal(await response.text(), method === 'HEAD' ? '' : expected);
    }
  }
  for (const route of ['/agent-markdown/404.md?lang=en', '/agent-markdown/404-en.md?lang=uk', '/agent-markdown/404-en.md?lang=en&lang=en', '/agent-markdown/404.md?lang=uk&lang=en', '/agent-markdown/404-en.md?%6cang=en', '/agent-markdown/404-en.md?lang=%65n']) {
    for (const method of ['GET', 'HEAD']) {
      const result = await passthrough(route, {method, headers: {Accept: 'text/markdown'}});
      assert.equal(result.actual, result.response);
    }
  }
});

test('negative Accept, duplicate combined values, query and unknown routes preserve response identity', async () => {
  for (const accept of [undefined, '*/*', 'text/markdown;q=0', 'text/markdown;q=1', 'text/html,text/markdown', 'text/markdown, text/markdown']) {
    const result = await passthrough('/', {headers: accept === undefined ? {} : {Accept: accept}});
    assert.equal(result.actual, result.response);
  }
  const duplicate = new Headers(); duplicate.append('Accept', 'text/markdown'); duplicate.append('Accept', 'text/markdown');
  const result = await passthrough('/', {headers: duplicate}); assert.equal(result.actual, result.response);
  for (const route of ['/?lang=en', '/404.html?lang=en&lang=uk', '/404.html?%6cang=en', '/404.html?lang=%65n', '/unknown/', '/agent-markdown/missing.md', '/agent-markdown/index.md?x=1', '/%65n/']) {
    const result = await passthrough(route, {headers: {Accept: 'text/markdown'}}, {}, new Response('actual404', {status: 404}));
    assert.equal(result.actual, result.response); assert.equal(result.actual.status, 404);
  }
});

test('static page query negotiation preserves exact language, Accept and decoded lang behavior', async () => {
  for (const root of canonicalRoutes) for (const method of ['GET', 'HEAD']) {
    const expected = data.documents[data.pages[root].markdown];
    for (const query of ['?utm_source=test', '?cache=123&other=yes', '?arbitrary=a%20b', '?q=lang%3Den']) {
      const response = await handle(new Request(origin + root + query, {method, headers: {Accept: 'text/markdown', 'Accept-Language': 'en-US'}}), {}, {}, data, {fetch: () => {throw Error('Unexpected origin request');}});
      assert.equal(response.headers.get('Content-Type'), 'text/markdown; charset=utf-8');
      assert.equal(response.headers.get('Content-Length'), String(expected.bytes));
      assert.equal(response.headers.get('Content-Language'), expected.language);
      assert.equal(response.headers.get('X-Piskor-Markdown-Version'), data.revision);
      assert.equal(await response.text(), method === 'HEAD' ? '' : expected.body);
    }
    for (const query of ['?lang=en', '?lang=uk', '?lang=', '?%6cang=en', '?l%61ng=uk', '?lang=en&lang=uk', '?other=1&lang=uk&lang=en']) {
      const result = await passthrough(root + query, {method, headers: {Accept: 'text/markdown'}});
      assert.equal(result.actual, result.response);
    }
    for (const accept of [undefined, 'text/html', '*/*', 'text/markdown;q=0', 'text/markdown;q=1', 'text/html,text/markdown', 'text/markdown, text/markdown']) {
      const result = await passthrough(root + '?utm_source=test', {method, headers: accept === undefined ? {} : {Accept: accept}});
      assert.equal(result.actual, result.response);
    }
  }
  for (const route of [...routesOutsideSitemap, '/404.html', '/agent-markdown/en/index.md', '/unknown/']) {
    const result = await passthrough(route + '?cache=1', {headers: {Accept: 'text/markdown'}});
    assert.equal(result.actual, result.response);
  }
});

test('other methods/hosts and origin exceptions are not swallowed or rewritten', async () => {
  for (const method of ['POST', 'PUT', 'OPTIONS']) {
    const result = await passthrough('/', {method, headers: {Accept: 'text/markdown'}});
    assert.equal(result.actual, result.response);
  }
  let enabled = false;
  const request = new Request(origin + '/', {headers: {Accept: 'text/html'}});
  await assert.rejects(handle(request, {}, {passThroughOnException() {enabled = true;}}, data, {fetch: () => {throw Error('origin failure');}}), /origin failure/);
  assert.equal(enabled, true);
  const foreign = new Request('https://other.test/', {headers: {Accept: 'text/markdown'}});
  const expected = new Response('foreign'); assert.equal(await handle(foreign, {}, {}, data, {fetch: seen => {assert.equal(seen, foreign); return expected;}}), expected);
});

test('bounded root HTML diagnostic adds only fixed Content-Type parameters, no arbitrary data', async () => {
  const env = {MD_DIAGNOSTIC_START: '1800000000'};
  for (const now of [1799999999, 1800000180]) {
    const result = await passthrough('/?secret=not-reflected', {headers: {Accept: 'text/html;secret=not-reflected'}}, env, undefined, now);
    assert.equal(result.actual, result.response);
  }
  const result = await passthrough('/?secret=not-reflected', {headers: {Accept: 'text/html;secret=not-reflected'}}, env);
  assert.equal(await result.actual.text(), '<html>same</html>');
  const ct = result.actual.headers.get('Content-Type');
  assert.match(ct, /query-present=yes; method=GET; accept-class=html; accept-length=\d+$/);
  assert.equal(ct.includes('secret'), false);
  assert.equal(diagnosticParameters(new Request(origin + '/portfolio/2026/'), env, data.revision, 1800000001), null);
  assert.equal(diagnosticParameters(new Request(origin + '/'), {MD_DIAGNOSTIC_START: 'invalid'}, data.revision, 1800000001), null);
});

class PublicDocumentCache {
  entries = new Map();
  matches = 0;
  writes = 0;
  async match(request) {this.matches++; return this.entries.get(request.url)?.clone();}
  async put(request, response) {this.writes++; this.entries.set(request.url, response.clone());}
  async delete(request) {return this.entries.delete(request.url);}
}
const edgeEnv = {PUBLIC_EDGE_CACHE_ENABLED: 'true', HTML_PRECOMPRESSED_DISABLED: 'true'};

test('Ukrainian engineering keeps one discovery Link after the zone transform', async () => {
  const route = '/engineering-automation/';
  const policy = JSON.parse(fs.readFileSync(new URL('../docs/cloudflare-agent-delivery.json', import.meta.url)));
  const {rule} = policy.rules.find(entry => entry.rule.ref === 'piskor-agent-discovery-policy');
  const link = rule.action_parameters.headers.link;
  assert.equal(rule.enabled, true);
  assert.equal(link.operation, 'add');
  assert.equal(link.value.match(/rel=/g).length, 4);
  const source = {...data, pages: {...data.pages, [route]: {markdown: '/agent-markdown/index.md'}},
    html: {[route]: {...htmlItem, quality: 11, language: 'uk'}}};
  const run = async ({encoding = 'br', method = 'GET', pathname = route, cf = true,
    accept = 'text/html', field = link.value, status = 200, etag} = {}) => {
    const headers = {Accept: accept, 'Accept-Encoding': encoding};
    if (etag) headers['If-None-Match'] = etag;
    const request = new Request(origin + pathname, {method, headers});
    if (cf) Object.defineProperty(request, 'cf', {value: {clientAcceptEncoding: encoding}});
    return handle(request, edgeEnv, {}, source, {cache: new PublicDocumentCache(), fetch: () =>
      new Response(method === 'GET' ? 'origin' : null, {status, headers: {
        'Content-Type': 'text/html; charset=utf-8', Link: field, 'X-Origin': 'preserved'}})});
  };
  for (const method of ['GET', 'HEAD']) for (const encoding of ['br', 'gzip', 'identity']) {
    const response = await run({method, encoding});
    const headers = new Headers(response.headers);
    assert.equal(response.status, 200);
    assert.match(headers.get('Content-Type'), /^text\/html/);
    headers.append('Link', link.value);
    assert.equal(headers.get('Link'), link.value);
    if (encoding !== 'br') assert.equal(headers.get('X-Origin'), 'preserved');
    const body = Buffer.from(await response.arrayBuffer());
    assert.deepEqual(body, method === 'HEAD' ? Buffer.alloc(0) :
      encoding === 'br' ? compressedHtml : Buffer.from('origin'));
  }
  const etag = (await run()).headers.get('ETag');
  for (const options of [{etag}, {cf: false}, {accept: 'text/markdown'},
    {encoding: 'gzip', status: 404}, {encoding: 'gzip', pathname: '/en/engineering-automation/'}]) {
    assert.equal((await run(options)).headers.get('Link'), link.value);
  }
  const field = '</logo.webp>; rel=preload; as=image';
  assert.equal((await run({encoding: 'gzip', field})).headers.get('Link'), field);
});

test('engineering Brotli 11 stores only public binary bytes in a separate month cache', async () => {
  const route = '/engineering-automation/';
  const cache = new PublicDocumentCache();
  const body = Buffer.from('<html lang="uk"><p>Інженерна автоматизація</p></html>');
  const encoded = brotliCompressSync(body, {params: {[constants.BROTLI_PARAM_QUALITY]: 11}});
  const item = {...htmlItem, bodyBase64: encoded.toString('base64'), quality: 11, language: 'uk',
    bytes: body.length, sha256: digest(body), encodedBytes: encoded.length, encodedSha256: digest(encoded)};
  const source = {...data, pages: {...data.pages, [route]: {markdown: '/agent-markdown/index.md'}}, html: {[route]: item}};
  const request = new Request(origin + route, {headers: {'Accept-Encoding': 'br', Accept: 'text/html'}});
  const noOrigin = () => {throw Error('Unexpected origin request');};
  const expectedKey = '/.well-known/piskor-cache/engineering-automation.br?v=' + digest(encoded);
  for (const state of ['MISS', 'HIT']) {
    const result = await handle(request, edgeEnv, {}, source, {cache, fetch: noOrigin});
    assert.equal(result.status, 200);
    assert.equal(result.headers.get('Content-Language'), 'uk');
    assert.equal(result.headers.get('Content-Encoding'), 'br');
    assert.equal(result.headers.get('X-Piskor-HTML-Brotli-Quality'), '11');
    assert.equal(result.headers.get('Cache-Control'), 'public, max-age=0, must-revalidate, no-transform');
    assert.equal(result.headers.get('X-Piskor-Edge-Cache'), state);
    assert.equal(result.headers.get('X-Piskor-Edge-TTL'), '2678400');
    assert.equal(result.headers.has('X-Piskor-Edge-Key'), false);
    assert.equal(result.headers.has('X-Piskor-Edge-Purge-Prefix'), false);
    assert.deepEqual(Buffer.from(await result.arrayBuffer()), encoded);
  }
  const stored = cache.entries.get(origin + expectedKey);
  assert.equal(stored.headers.get('Content-Encoding'), null);
  assert.equal(stored.headers.get('Content-Type'), 'application/octet-stream');
  assert.equal(stored.headers.get('Cache-Control'), 'public, max-age=2678400, no-transform');
  assert.equal(cache.writes, 1);
  const inaccessible = await handle(new Request(origin + expectedKey), edgeEnv, {}, source, {cache, fetch: noOrigin});
  assert.equal(inaccessible.status, 404);
  assert.equal(inaccessible.headers.get('Cache-Control'), 'no-store');

  const hits = cache.matches;
  const fallback = () => new Response('origin');
  for (const [path, headers, environment] of [
    [route, {Authorization: 'Bearer test'}, edgeEnv],
    [route, {Authorization: ''}, edgeEnv],
    [route, {'X-Piskor-Authorization-Present': '1'}, edgeEnv],
    [route + '?v=1', {}, edgeEnv],
    [route, {'Accept-Encoding': 'gzip, br;q=0'}, edgeEnv],
    [route, {}, {...edgeEnv, ENGINEERING_HTML_PRECOMPRESSED_DISABLED: 'true'}],
  ]) {
    const control = await handle(new Request(origin + path, {headers: {'Accept-Encoding': 'br', ...headers}}),
      environment, {}, source, {cache, fetch: fallback});
    assert.equal(await control.text(), 'origin');
  }
  assert.equal(cache.matches, hits);
  const markdown = await handle(new Request(origin + route, {headers: {Accept: 'text/markdown', 'Accept-Encoding': 'br'}}),
    edgeEnv, {}, source, {cache, fetch: noOrigin});
  assert.equal(markdown.headers.get('Content-Type'), 'text/markdown; charset=utf-8');
  assert.equal(markdown.headers.get('X-Piskor-Edge-Key'), '/agent-markdown/index.md?v=' + digest(Buffer.from('# Простір\n')));
  assert.equal(markdown.headers.get('X-Piskor-Edge-Purge-Prefix'), 'piskor.com.ua/agent-markdown/index.md');
});

const deliveryProfiles = JSON.parse(fs.readFileSync(new URL('../cloudflare/markosoli-html-delivery.json', import.meta.url))).profiles;
function scopedGet(route, cache, context, extra = {}) {
  const profile = deliveryProfiles[route];
  const env = {...edgeEnv, SCOPED_HTML_ENABLED: profile.enableVar};
  const request = new Request(origin + route, {headers: {
    'Accept-Encoding': 'br', 'X-Piskor-Markosoli-Accept-Encoding': 'false:br', ...extra,
  }});
  Object.defineProperty(request, 'cf', {value: {clientAcceptEncoding: 'br'}});
  const source = {...data, scopedHtml: {[route]: profile},
    html: {[route]: {...htmlItem, quality: 11, language: profile.language}}};
  return handle(request, env, context, source, {cache, fetch: () => new Response('origin')});
}

test('Zabava serves exact cold bytes before storage completes, then verifies a genuine cache HIT', async () => {
  const cache = new PublicDocumentCache();
  let finish;
  const pending = new Promise(resolve => {finish = resolve;});
  const put = cache.put.bind(cache);
  cache.put = async (...args) => {await pending; await put(...args);};
  const jobs = [];
  const ctx = {waitUntil(promise) {jobs.push(promise);}};
  const request = scopedGet(htmlRoute, cache, ctx);
  try {
    const cold = await Promise.race([request, new Promise(resolve => setImmediate(() => resolve(null)))]);
    assert.ok(cold, 'the response must not wait for cache.put');
    assert.equal(cold.headers.get('X-Piskor-Edge-Cache'), 'MISS');
    assert.equal(cold.headers.get('X-Piskor-Edge-TTL'), String(PUBLIC_EDGE_TTL));
    assert.deepEqual(Buffer.from(await cold.arrayBuffer()), compressedHtml);
    assert.equal(jobs.length, 1);
    assert.equal(cache.entries.size, 0);
  } finally {
    finish();
  }
  await Promise.all(jobs);
  assert.equal(cache.entries.size, 1);
  assert.match([...cache.entries.values()][0].headers.get('Cache-Control'), /max-age=2678400/);
  const warm = await scopedGet(htmlRoute, cache, ctx);
  assert.equal(warm.headers.get('X-Piskor-Edge-Cache'), 'HIT');
  assert.deepEqual(Buffer.from(await warm.arrayBuffer()), compressedHtml);
  assert.equal(cache.writes, 1);
  assert.equal(jobs.length, 1);
});

test('Zabava background fills do not mask storage faults or affect repairs and other routes', async () => {
  const jobs = [];
  const context = {waitUntil(job) {jobs.push(job);}};
  const cache = new PublicDocumentCache();
  cache.put = async () => {throw new Error('store unavailable');};
  const cold = await scopedGet(htmlRoute, cache, context);
  await assert.rejects(jobs[0], /store unavailable/);
  assert.deepEqual(Buffer.from(await cold.arrayBuffer()), compressedHtml);
  assert.equal(cold.headers.get('X-Piskor-Edge-Cache'), 'MISS');
  assert.equal(cache.entries.size, 0);
  assert.equal((await scopedGet(htmlRoute, cache, {})).headers.get('X-Piskor-Edge-Cache'), 'ERROR');
  assert.equal((await scopedGet('/en/portfolio/2024/', cache, context)).headers.get('X-Piskor-Edge-Cache'), 'ERROR');
  const repair = new PublicDocumentCache();
  repair.match = async () => new Response('bad copy');
  assert.equal((await scopedGet(htmlRoute, repair, context)).headers.get('X-Piskor-Edge-Cache'), 'REPAIRED');
  assert.equal(repair.writes, 1);
  for (const extra of [{Authorization: ''}, {Range: 'bytes=1-8'}]) {
    assert.equal(await (await scopedGet(htmlRoute, cache, context, extra)).text(), 'origin');
  }
  assert.equal(jobs.length, 1);
});

test('Scoped profiles use one default-off binding and fit the Worker limits', () => {
  const {vars} = JSON.parse(fs.readFileSync(new URL('../cloudflare/wrangler.jsonc', import.meta.url)));
  assert.equal(vars.SCOPED_HTML_ENABLED, '');
  assert.ok(Object.keys(vars).length <= 64);
  const flags = Object.values(deliveryProfiles).map(p => p.enableVar);
  assert.ok(flags.every(flag => !Object.hasOwn(vars, flag)));
  assert.ok(Buffer.byteLength(flags.join(',')) <= 5 * 1024);
});

for (const route of ['/portfolio/2026/', '/en/portfolio/2024/']) {
  test(`${route} uses zone discovery only on HTML 200 and keeps Link on 304`, async () => {
    const profile = deliveryProfiles[route];
    const env = {...edgeEnv, SCOPED_HTML_ENABLED: profile.enableVar};
    const source = {...data, scopedHtml: {[route]: profile},
      html: {[route]: {...htmlItem, quality: 11, language: profile.language}}};
    const run = async (encoding, extra = {}, link) => {
      const request = new Request(origin + route, {headers: {'Accept-Encoding': encoding,
        'X-Piskor-Markosoli-Accept-Encoding': 'false:' + encoding, ...extra}});
      Object.defineProperty(request, 'cf', {value: {clientAcceptEncoding: encoding}});
      return handle(request, env, {}, source, {cache: new PublicDocumentCache(),
        fetch: () => new Response('origin', {headers: {'Content-Type': 'text/html', Link: link}})});
    };
    const cold = await run('br');
    assert.equal(cold.headers.get('X-Piskor-Edge-Cache'), 'MISS');
    assert.equal(cold.headers.get('Link'), null);
    const conditional = await run('br', {'If-None-Match': cold.headers.get('ETag')});
    assert.equal(conditional.status, 304);
    const discovery = conditional.headers.get('Link');
    assert.equal(discovery.match(/rel=/g).length, 4);
    assert.equal((await run('gzip', {}, discovery)).headers.get('Link'), null);
    const preload = '</cover.avif>; rel=preload; as=image';
    assert.equal((await run('gzip', {}, preload)).headers.get('Link'), preload);
  });
}

for (const [route, profile] of Object.entries(deliveryProfiles)) {
  test(`Scoped Brotli delivery honors encoding and cache boundaries for ${route}`, async () => {
  const prefix = profile.cachePath;
  const marker = 'X-Piskor-Markosoli-Accept-Encoding';
  const cache = new PublicDocumentCache();
  const env = {...edgeEnv, SCOPED_HTML_ENABLED: Object.values(deliveryProfiles).map(p => p.enableVar).join(',')};
  const item = {...htmlItem, quality: 11, language: profile.language};
  const source = {...data, pages: {...data.pages, [route]: {markdown: '/agent-markdown/index.md'}},
    scopedHtml: {[route]: profile},
    html: {[route]: item}};
  const fallback = () => new Response('origin');
  const makeRequest = (path, clientEncoding, headerValue, options = {}) => {
    const headers = new Headers({'Accept-Encoding': 'br, gzip', ...options.headers});
    if (headerValue !== undefined) headers.set(marker, (options.markerPrefix ?? 'false:') + headerValue);
    const request = new Request(origin + path, {method: options.method, headers});
    Object.defineProperty(request, 'cf', {value: {clientAcceptEncoding: clientEncoding}});
    return request;
  };
  for (const value of [undefined, '', '*', 'gzip', 'br;q=0', 'br;q=x', 'br,br;q=0', 'br,gzip;q=bad']) {
    const response = await handle(makeRequest(route, 'br,gzip', value), env, {}, source, {
      cache, fetch: seen => {
        assert.equal(seen.headers.has(marker), false);
        return fallback();
      },
    });
    assert.equal(await response.text(), 'origin');
  }
  const fallbackCases = [
    [makeRequest(route, 'gzip', 'br'), env],
    [makeRequest(route, 'br', 'br', {markerPrefix: 'true:'}), env],
    [makeRequest(route, 'br', 'br', {markerPrefix: ''}), env],
    [new Request(origin + route, {headers: {'Accept-Encoding': 'br', [marker]: 'br'}}), env],
    [makeRequest(route, 'br', 'br'), edgeEnv],
    [makeRequest(route, 'br', 'br'), {...edgeEnv, SCOPED_HTML_ENABLED: true}],
    [makeRequest(route, 'br', 'br'), {...edgeEnv, SCOPED_HTML_ENABLED: '*'}],
    [makeRequest(route, 'br', 'br'), {...edgeEnv, SCOPED_HTML_ENABLED: 'X' + profile.enableVar}],
    [makeRequest(route, 'br', 'br'), {...edgeEnv, SCOPED_HTML_ENABLED:
      Object.values(deliveryProfiles).filter(p => p !== profile).map(p => p.enableVar).join(',')}],
    [makeRequest(route, 'br', 'br', {headers: {Authorization: ''}}), env],
    [makeRequest(route, 'br', 'br', {headers: {'X-Piskor-Authorization-Present': '1'}}), env],
    [makeRequest(route, 'br', 'br', {headers: {Range: 'bytes=0-29'}}), env],
    [makeRequest(route, 'br', 'br', {headers: {'If-Match': '"other"'}}), env],
    [makeRequest(route, 'br', 'br', {headers: {'If-Unmodified-Since': 'Fri, 11 Dec 2026 10:00:00 GMT'}}), env],
    [makeRequest(route + '?utm_source=probe', 'br', 'br'), env],
    [makeRequest(route, 'br', 'br', {method: 'POST'}), env],
  ];
  for (const [request, environment] of fallbackCases) {
    const response = await handle(request, environment, {}, source, {cache, fetch: fallback});
    assert.equal(await response.text(), 'origin');
  }
  assert.equal(cache.writes, 0);
  assert.equal(cache.matches, 0);
  for (const state of ['MISS', 'HIT']) {
    const response = await handle(makeRequest(route, 'br,gzip', 'br;q=0.5,gzip'), env, {}, source,
      {cache, fetch: () => assert.fail('Unexpected origin request for ' + route)});
    assert.equal(response.headers.get('X-Piskor-Edge-Cache'), state);
    assert.equal(response.headers.get('X-Piskor-Edge-TTL'), '2678400');
    assert.equal(response.headers.get('Content-Encoding'), 'br');
    assert.equal(response.headers.get('Content-Language'), profile.language);
    assert.deepEqual(brotliDecompressSync(Buffer.from(await response.arrayBuffer())), sourceHtml);
  }
  const storedKey = origin + prefix + '?v=' + item.encodedSha256;
  assert.equal(cache.entries.get(storedKey).headers.get('Content-Encoding'), null);
  const head = await handle(makeRequest(route, 'br', 'br', {method: 'HEAD'}), env, {}, source,
    {cache, fetch: fallback});
  assert.equal(head.headers.get('Content-Encoding'), 'br');
  assert.equal(await head.text(), '');
  const conditional = makeRequest(route, 'br', 'br', {headers: {'If-None-Match': head.headers.get('ETag')}});
  assert.equal((await handle(conditional, env, {}, source, {cache, fetch: fallback})).status, 304);
  const markdown = makeRequest(route, 'br', 'br', {headers: {Accept: 'text/markdown'}});
  const document = await handle(markdown, env, {}, source, {cache, fetch: fallback});
  assert.equal(document.headers.get('Content-Type'), 'text/markdown; charset=utf-8');
  const inaccessible = await handle(new Request(storedKey), env, {}, source, {cache, fetch: fallback});
  assert.equal(inaccessible.status, 404);
  assert.equal(inaccessible.headers.get('Cache-Control'), 'no-store');
});
}

test('portfolio diagnostic marks a query on the negotiated response without changing the edge copy', async () => {
  const cache = new PublicDocumentCache();
  const env = {...edgeEnv, MD_DIAGNOSTIC_START: '1800000000'};
  for (const route of portfolioRoutes) {
    const request = new Request(origin + route + '?probe=not-reflected', {headers: {
      Accept: 'text/markdown', 'Cache-Control': 'no-cache',
    }});
    const noOrigin = () => { throw Error('Unexpected origin request'); };
    const active = await handle(request, env, {}, data, {cache, fetch: noOrigin, nowSeconds: 1800000001});
    assert.match(active.headers.get('Content-Type'), /^text\/markdown; charset=utf-8; piskor-md-version=1{40}; query-present=yes; method=GET; accept-class=exact; accept-length=13$/);
    assert.equal(await active.text(), data.documents[data.pages[route].markdown].body);
    const stored = cache.entries.get(origin + active.headers.get('X-Piskor-Edge-Key'));
    assert.equal(stored.headers.get('Content-Type'), 'text/markdown; charset=utf-8');
    const canonical = new Request(origin + route, {headers: {Accept: 'text/markdown'}});
    const later = await handle(canonical, env, {}, data, {cache, fetch: noOrigin, nowSeconds: 1800000180});
    assert.equal(later.headers.get('Content-Type'), 'text/markdown; charset=utf-8');
    assert.equal(later.headers.get('X-Piskor-Edge-Cache'), 'HIT');
  }
});

test('public Markdown uses a month edge copy, shared GET/HEAD key and fresh release headers', async () => {
  const cache = new PublicDocumentCache();
  assert.equal(PUBLIC_EDGE_TTL, 2678400);
  const request = new Request(origin + '/', {headers: {Accept: 'text/markdown'}});
  const first = await handle(request, edgeEnv, {}, data, {cache});
  assert.equal(first.headers.get('X-Piskor-Edge-Cache'), 'MISS');
  assert.equal(first.headers.get('X-Piskor-Edge-TTL'), String(PUBLIC_EDGE_TTL));
  assert.equal(first.headers.get('Cache-Control'), 'no-store');
  assert.equal(await first.text(), '# Простір\n');
  const key = first.headers.get('X-Piskor-Edge-Key');
  assert.equal(key, '/agent-markdown/index.md?v=' + digest(Buffer.from('# Простір\n')));
  assert.equal(first.headers.get('X-Piskor-Edge-Purge-Prefix'), 'piskor.com.ua/agent-markdown/index.md');
  const stored = cache.entries.get(origin + key);
  assert.equal(stored.headers.get('Cache-Control'), 'public, max-age=2678400');
  assert.equal(stored.headers.has('X-Piskor-Markdown-Version'), false);
  assert.equal(stored.headers.has('Vary'), false);
  const updated = {...data, revision: '2'.repeat(40)};
  const head = await handle(new Request(origin + '/agent-markdown/index.md', {method: 'HEAD'}), edgeEnv, {}, updated, {cache});
  assert.equal(head.headers.get('X-Piskor-Edge-Cache'), 'HIT');
  assert.equal(head.headers.get('X-Piskor-Markdown-Version'), updated.revision);
  assert.equal(head.headers.get('Content-Length'), String(Buffer.byteLength('# Простір\n')));
  assert.equal(await head.text(), '');
  assert.equal(cache.writes, 1);
});

test('languages, document paths and changed content cannot collide; old cache never supplies new facts', async () => {
  const cache = new PublicDocumentCache();
  const get = (route, current = data) => handle(new Request(origin + route, {headers: {Accept: 'text/markdown'}}), edgeEnv, {}, current, {cache});
  const uk = await get('/');
  const en = await get('/en/');
  assert.notEqual(uk.headers.get('X-Piskor-Edge-Key'), en.headers.get('X-Piskor-Edge-Key'));
  const changedBody = '# Оновлений простір\n';
  const changed = {...data, documents: {...data.documents, '/agent-markdown/index.md': {
    body: changedBody, language: 'uk', bytes: Buffer.byteLength(changedBody),
  }}};
  const next = await get('/', changed);
  assert.equal(next.headers.get('X-Piskor-Edge-Cache'), 'MISS');
  assert.notEqual(next.headers.get('X-Piskor-Edge-Key'), uk.headers.get('X-Piskor-Edge-Key'));
  assert.equal(await next.text(), changedBody);
  const sameText = {...data, documents: {...data.documents, '/agent-markdown/en/index.md': {...data.documents['/agent-markdown/index.md'], language: 'en'}}};
  const same = await get('/en/', sameText);
  assert.notEqual(same.headers.get('X-Piskor-Edge-Key'), uk.headers.get('X-Piskor-Edge-Key'));
  assert.equal(same.headers.get('Content-Language'), 'en');
});

test('a poisoned or corrupt cache entry is repaired instead of being reported as a valid HIT', async () => {
  const cache = new PublicDocumentCache();
  const request = new Request(origin + '/', {headers: {Accept: 'text/markdown'}});
  const first = await handle(request, edgeEnv, {}, data, {cache});
  const key = origin + first.headers.get('X-Piskor-Edge-Key');
  const headers = new Headers(cache.entries.get(key).headers);
  cache.entries.set(key, new Response('# Incorrect content\n', {headers}));
  const repaired = await handle(request, edgeEnv, {}, data, {cache});
  assert.equal(repaired.headers.get('X-Piskor-Edge-Cache'), 'REPAIRED');
  assert.equal(await repaired.text(), '# Простір\n');
  assert.equal(await cache.entries.get(key).clone().text(), '# Простір\n');
});

test('cache outage, unavailable API, kill switch and authorization preserve the exact public response', async () => {
  const request = new Request(origin + '/', {headers: {Accept: 'text/markdown'}});
  const failing = {match: async () => {throw Error('Cache unavailable');}, put: async () => {throw Error('Must not write');}};
  for (const [cache, expected] of [[failing, 'ERROR'], [{}, 'UNAVAILABLE']]) {
    const response = await handle(request, edgeEnv, {}, data, {cache});
    assert.equal(response.headers.get('X-Piskor-Edge-Cache'), expected);
    assert.equal(await response.text(), '# Простір\n');
    assert.equal(response.headers.get('Cache-Control'), 'no-store');
  }
  const cache = new PublicDocumentCache();
  for (const [headers, env] of [[{Accept: 'text/markdown', Authorization: 'Bearer test-only'}, edgeEnv], [{Accept: 'text/markdown'}, {}]]) {
    const response = await handle(new Request(origin + '/', {headers}), env, {}, data, {cache});
    assert.equal(response.headers.get('X-Piskor-Edge-Cache'), null);
    assert.equal(await response.text(), '# Простір\n');
  }
  assert.equal(cache.matches, 0);
  assert.equal(cache.writes, 0);
});

test('empty authorization and presence marker bypass an already warm public document cache', async () => {
  const cache = new PublicDocumentCache();
  const publicRequest = new Request(origin + '/', {headers: {Accept: 'text/markdown'}});
  assert.equal((await handle(publicRequest, edgeEnv, {}, data, {cache})).headers.get('X-Piskor-Edge-Cache'), 'MISS');
  assert.equal((await handle(publicRequest, edgeEnv, {}, data, {cache})).headers.get('X-Piskor-Edge-Cache'), 'HIT');
  const before = [cache.matches, cache.writes];
  for (const headers of [
    {Accept: 'text/markdown', Authorization: ''},
    {Accept: 'text/markdown', 'X-Piskor-Authorization-Present': '1'},
    {Accept: 'text/markdown', 'X-Piskor-Authorization-Present': ''},
  ]) {
    const result = await handle(new Request(origin + '/', {headers}), edgeEnv, {}, data, {cache});
    assert.equal(result.headers.get('X-Piskor-Edge-Cache'), null);
    assert.equal(await result.text(), '# Простір\n');
    assert.deepEqual([cache.matches, cache.writes], before);
  }
  assert.equal((await handle(publicRequest, edgeEnv, {}, data, {cache})).headers.get('X-Piskor-Edge-Cache'), 'HIT');
});

test('strict negotiation runs before caching; negative Accept and query variants remain origin responses', async () => {
  const cache = new PublicDocumentCache();
  for (const [route, accept] of [['/', 'text/markdown;q=1'], ['/', 'text/markdown, text/markdown'], [routesOutsideSitemap[0] + '?x=1', 'text/markdown']]) {
    const original = new Response('<html>Origin</html>');
    const response = await handle(new Request(origin + route, {headers: {Accept: accept}}), edgeEnv, {}, data, {cache, fetch: () => original});
    assert.equal(response, original);
  }
  assert.equal(cache.matches, 0);
});

test('public MCP documents can cache, while RPC POST, errors and preflight never use the document cache', async () => {
  const publications = {
    '/.well-known/mcp/server-card.json': {body: '{"public":true}', contentType: 'application/mcp-server-card+json'},
    '/agent-api/mcp.md': {body: '# Public MCP guide\n', contentType: 'text/markdown; charset=utf-8'},
    '/.well-known/api-catalog': {body: '{"linkset":[]}', contentType: 'application/linkset+json'},
  };
  const current = {...data, mcp: {publications}};
  const cache = new PublicDocumentCache();
  for (const [route, item] of Object.entries(publications)) {
    for (const method of ['GET', 'HEAD']) {
      const response = await handle(new Request(origin + route, {method}), edgeEnv, {}, current, {cache});
      assert.equal(response.headers.get('X-Piskor-Edge-Cache'), method === 'GET' ? 'MISS' : 'HIT');
      assert.equal(response.headers.get('Cache-Control'), 'no-store');
      assert.equal(await response.text(), method === 'HEAD' ? '' : item.body);
    }
  }
  const before = cache.matches;
  for (const [route, method] of [['/mcp', 'POST'], ['/mcp', 'GET'], ['/mcp', 'OPTIONS'], ['/agent-api/mcp.md', 'POST']]) {
    const response = await handle(new Request(origin + route, {method}), edgeEnv, {}, current, {cache});
    assert.ok(response.status >= 400);
    assert.equal(response.headers.get('Cache-Control'), 'no-store');
    assert.equal(response.headers.get('X-Piskor-Edge-Cache'), null);
  }
  assert.equal(cache.matches, before);
});

test('unreviewed cache paths cannot introduce foreign-origin or HTML cache entries', async () => {
  const cache = new PublicDocumentCache();
  for (const path of ['https://other.test/a.md', '//other.test/a.md', '/index.html', '/a.md?x=1', '/a.md#x']) {
    const response = await publicDocumentResponse(new Request(origin + '/'), edgeEnv, {path, body: 'public'}, {'Content-Type': 'text/markdown'}, cache);
    assert.equal(response.headers.get('X-Piskor-Edge-Cache'), 'ERROR');
    assert.equal(await response.text(), 'public');
  }
  assert.equal(cache.matches, 0);
});

const bundle = process.env.PISKOR_WORKER_BUNDLE || 'output/markdown-worker/worker.mjs';
const site = process.env.PISKOR_WORKER_SITE || '_site';
test('actual generated artifact: every generated route/mode and direct MD matches exact saved bytes', {skip: !fs.existsSync(bundle) && !fs.existsSync(site)}, async () => {
  assert.ok(fs.existsSync(bundle), 'Generate Worker first');
  assert.ok(fs.existsSync(site), 'Actual Pages artifact required');
  const module = await import(pathToFileURL(path.resolve(bundle)));
  const manifest = JSON.parse(fs.readFileSync(path.join(path.dirname(bundle), 'manifest.json')));
  assert.equal(crypto.createHash('sha256').update(fs.readFileSync(bundle)).digest('hex'), manifest.bundle_sha256);
  const rows = JSON.parse(fs.readFileSync(path.join(site, 'agent-markdown/routes.json'))).pages;
  assert.equal(rows.length, manifest.source_page_states);
  for (const row of rows) for (const method of ['GET', 'HEAD']) for (const direct of [false, true]) {
    const request = new Request(origin + (direct ? row.markdown : row.url), {method, headers: {Accept: direct ? '*/*' : 'text/markdown'}});
    const response = await module.default.fetch(request, {}, {});
    const expected = fs.readFileSync(path.join(site, row.markdown));
    assert.equal(response.headers.get('Content-Length'), String(expected.length));
    assert.equal(response.headers.get('Content-Language'), row.language);
    assert.equal(response.headers.get('X-Piskor-Markdown-Version'), manifest.revision);
    assert.deepEqual(Buffer.from(await response.arrayBuffer()), method === 'HEAD' ? Buffer.alloc(0) : expected);
  }
  const cache = new PublicDocumentCache();
  for (const row of rows) for (const method of ['GET', 'HEAD']) {
    // The generated default export owns its data; inject the cache through the
    // public platform API rather than constructing a second content fixture.
    const originalCaches = globalThis.caches;
    globalThis.caches = {default: cache};
    try {
      const cached = await module.default.fetch(new Request(origin + row.url,
        {method, headers: {Accept: 'text/markdown'}}), edgeEnv, {});
      assert.equal(cached.headers.get('X-Piskor-Edge-Cache'), method === 'GET' ? 'MISS' : 'HIT');
      assert.equal(cached.headers.get('X-Piskor-Markdown-Version'), manifest.revision);
      assert.deepEqual(Buffer.from(await cached.arrayBuffer()), method === 'HEAD' ? Buffer.alloc(0) : fs.readFileSync(path.join(site, row.markdown)));
    } finally {
      if (originalCaches === undefined) delete globalThis.caches;
      else globalThis.caches = originalCaches;
    }
  }
  const sitemap = fs.readFileSync(path.join(site, 'sitemap.xml'), 'utf8');
  const publishedRoutes = [...sitemap.matchAll(/<loc>(https:\/\/piskor\.com\.ua[^<]*)<\/loc>/g)]
    .map(match => new URL(match[1]).pathname);
  assert.ok(publishedRoutes.length);
  for (const root of publishedRoutes) for (const method of ['GET', 'HEAD']) {
    const request = new Request(origin + root + '?arbitrary=opaque&another=1', {method, headers: {Accept: 'text/markdown'}});
    const response = await module.default.fetch(request, {}, {});
    const row = rows.find(row => row.url === root);
    const expected = fs.readFileSync(path.join(site, row.markdown));
    assert.equal(response.headers.get('Content-Type'), 'text/markdown; charset=utf-8');
    assert.equal(response.headers.get('Content-Language'), row.language);
    assert.deepEqual(Buffer.from(await response.arrayBuffer()), method === 'HEAD' ? Buffer.alloc(0) : expected);
  }
  const uk = await module.default.fetch(new Request(origin + '/404.html?lang=uk', {headers: {Accept: 'text/markdown'}}), {}, {});
  assert.deepEqual(Buffer.from(await uk.arrayBuffer()), fs.readFileSync(path.join(site, 'agent-markdown/404.md')));
  const service = '/engineering-automation/';
  const serviceHtml = fs.readFileSync(path.join(site, service, 'index.html'));
  const selected = new Request(origin + service, {headers: {Accept: 'text/html', 'Accept-Encoding': 'br'}});
  Object.defineProperty(selected, 'cf', {value: {clientAcceptEncoding: 'br'}});
  const serviceResponse = await module.default.fetch(selected, edgeEnv, {});
  assert.equal(serviceResponse.status, 200);
  assert.equal(serviceResponse.headers.get('Link'), null, 'The zone supplies discovery for HTML 200');
  const serviceBytes = Buffer.from(await serviceResponse.arrayBuffer());
  assert.ok(serviceBytes.length <= 42000);
  assert.equal(serviceBytes.length, manifest.html_representations[service].encodedBytes);
  assert.deepEqual(brotliDecompressSync(serviceBytes), serviceHtml);

  const expectedHtml = fs.readFileSync(path.join(site, htmlRoute, 'index.html'));
  const metadata = manifest.html_representations[htmlRoute];
  assert.equal(metadata.sha256, digest(expectedHtml));
  assert.equal(metadata.bytes, expectedHtml.length);
  assert.equal(metadata.revision, manifest.revision);
  const zabavaProfile = manifest.scoped_html_delivery[htmlRoute];
  assert.equal(zabavaProfile.language, 'en');
  const zabavaEnv = {...edgeEnv, SCOPED_HTML_ENABLED: zabavaProfile.enableVar, HTML_PRECOMPRESSED_DISABLED: 'true'};
  for (const method of ['GET', 'HEAD']) {
    const headers = {'Accept-Encoding': 'br', 'X-Piskor-Markosoli-Accept-Encoding': 'false:br'};
    const request = new Request(origin + htmlRoute, {method, headers});
    Object.defineProperty(request, 'cf', {value: {clientAcceptEncoding: 'br'}});
    const response = await module.default.fetch(request, zabavaEnv, {});
    assert.equal(response.headers.get('X-Piskor-HTML-Version'), manifest.revision);
    assert.equal(response.headers.get('X-Piskor-HTML-SHA256'), metadata.sha256);
    const encoded = Buffer.from(await response.arrayBuffer());
    if (method === 'GET') {
      assert.deepEqual(brotliDecompressSync(encoded), expectedHtml);
      assert.equal(digest(encoded), metadata.encodedSha256);
      assert.equal(encoded.length, metadata.encodedBytes);
    } else assert.equal(encoded.length, 0);
  }
  for (const [markosoli, profile] of Object.entries(manifest.scoped_html_delivery)) {
    const markosoliHtml = fs.readFileSync(path.join(site, markosoli, 'index.html'));
    const markosoliRelease = manifest.html_representations[markosoli];
    const workerVersion = '00000000-0000-4000-8000-000000000001';
    const markosoliEnv = {...edgeEnv, SCOPED_HTML_ENABLED: profile.enableVar, PISKOR_WORKER_VERSION: {id: workerVersion}};
    for (const override of [false, true]) {
      const headers = {'Accept-Encoding': 'br', 'X-Piskor-Markosoli-Accept-Encoding': 'false:br'};
      if (override) headers['Cloudflare-Workers-Version-Overrides'] = `piskor-markdown="${workerVersion}"`;
      const request = new Request(origin + markosoli, {headers});
      Object.defineProperty(request, 'cf', {value: {clientAcceptEncoding: 'br'}});
      const response = await module.default.fetch(request, markosoliEnv, {});
      assert.equal(response.headers.get('Vary'), 'Accept, Accept-Encoding');
      assert.equal(response.headers.get('Content-Language'), profile.language);
      assert.equal(response.headers.get('X-Piskor-Worker-Version'), override ? workerVersion : null);
      const encoded = Buffer.from(await response.arrayBuffer());
      assert.equal(digest(encoded), markosoliRelease.encodedSha256);
      assert.deepEqual(brotliDecompressSync(encoded), markosoliHtml);
    }
    const originalFetch = globalThis.fetch;
    const partial = new Response(Buffer.alloc(16), {status: 206, headers: {
      'Content-Encoding': 'gzip', 'Content-Length': '16', 'Content-Range': 'bytes 0-15/1000',
    }});
    const partialRequest = new Request(origin + markosoli, {headers: {
      'Accept-Encoding': 'br', 'X-Piskor-Markosoli-Accept-Encoding': 'false:br',
      'Cloudflare-Workers-Version-Overrides': `piskor-markdown="${workerVersion}"`, Range: 'bytes=0-15',
    }});
    Object.defineProperty(partialRequest, 'cf', {value: {clientAcceptEncoding: 'br'}});
    globalThis.fetch = request => {
      assert.equal(request.headers.get('Range'), 'bytes=0-15');
      assert.equal(request.headers.has('X-Piskor-Markosoli-Accept-Encoding'), false);
      return partial;
    };
    try {
      assert.equal(await module.default.fetch(partialRequest, markosoliEnv, {}), partial);
    } finally {
      globalThis.fetch = originalFetch;
    }
  }
});
