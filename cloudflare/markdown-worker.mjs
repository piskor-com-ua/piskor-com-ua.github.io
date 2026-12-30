import {handleMcp} from './mcp-server.mjs';
// PUBLIC_PAGE_DATA is prepended by the artifact-only deterministic generator.
const DISCOVERY = '</.well-known/ard.json>; rel="ard"; type="application/ard+json", </.well-known/agent-skills/index.json>; rel="agent-skills"; type="application/json", </.well-known/api-catalog>; rel="api-catalog"; type="application/linkset+json", </llms.txt>; rel="describedby"; type="text/plain"';
const HTML_ROUTE = '/en/portfolio/2022/zabava-restaurant-sambir/';
const ENGINEERING_HTML_ROUTE = '/engineering-automation/';
const ZONE_DISCOVERY_HTML = new Set([ENGINEERING_HTML_ROUTE, '/portfolio/2026/', '/en/portfolio/2024/']);
const ENGINEERING_BROTLI_CACHE_PATH = '/.well-known/piskor-cache/engineering-automation.br';
// Keep the wire header used by the active, shared Cloudflare request rule.
const ORIGINAL_ENCODING_HEADER = 'X-Piskor-Markosoli-Accept-Encoding';
const COMPLETE_HEADERS = 'false:';
const CONTENT_CODING = /^[!#$%&'*+.^_`|~\w-]+(?:\s*;\s*q\s*=\s*(?:0(?:\.\d{0,3})?|1(?:\.0{0,3})?))?$/i;
const PORTFOLIO_CATALOGS = new Set(['/portfolio/', '/en/portfolio/']);
const decodedHtml = new WeakMap();
export const PUBLIC_EDGE_TTL = 2678400;

// The cached object is the public document, never an HTML negotiation URL or
// an RPC response. Rebuild client headers from the current release after a hit.
// Content-hash keys reuse unchanged documents without retaining old revisions.
export async function publicDocumentResponse(request, env, document, headers, cache) {
  const clientHeaders = new Headers(headers);
  const respond = body => new Response(request.method === 'HEAD' ? null : body,
    {status: 200, headers: clientHeaders});
  if (env.PUBLIC_EDGE_CACHE_ENABLED !== 'true' || request.headers.has('Authorization') ||
      request.headers.has('X-Piskor-Authorization-Present') ||
      !['GET', 'HEAD'].includes(request.method)) return respond(document.body);
  if (!cache || typeof cache.match !== 'function' || typeof cache.put !== 'function') {
    clientHeaders.set('X-Piskor-Edge-Cache', 'UNAVAILABLE');
    return respond(document.body);
  }
  try {
    const bytes = new TextEncoder().encode(document.body);
    const digest = [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))]
      .map(value => value.toString(16).padStart(2, '0')).join('');
    const url = new URL(document.path, 'https://piskor.com.ua');
    if (url.origin !== 'https://piskor.com.ua' || url.search || url.hash ||
        !document.path.startsWith('/') || document.path.startsWith('//') ||
        (!/\.(?:md|json)$/.test(url.pathname) && url.pathname !== '/.well-known/api-catalog')) {
      throw Error('Unsupported public document cache key');
    }
    url.searchParams.set('v', digest);
    const key = new Request(url, {method: 'GET'});
    const cached = await cache.match(key);
    let state = 'MISS';
    let selectedBody = document.body;
    if (cached) {
      const body = await cached.text();
      const storedTtl = /(?:^|,)\s*max-age=(\d+)\s*(?:,|$)/.exec(cached.headers.get('Cache-Control') || '');
      if (cached.status === 200 && cached.headers.get('ETag') === `"sha256-${digest}"` &&
          storedTtl && Number(storedTtl[1]) >= PUBLIC_EDGE_TTL && body === document.body) {
        state = 'HIT';
        selectedBody = body;
      } else {
        state = 'REPAIRED';
        await cache.delete?.(key);
      }
    }
    if (state !== 'HIT') {
      // Only this storage copy has a long max-age. Browser no-store and the
      // protocol's current version/negotiation headers remain unchanged.
      await cache.put(key, new Response(document.body, {status: 200, headers: {
        'Content-Type': clientHeaders.get('Content-Type'),
        'Content-Length': String(bytes.byteLength),
        'Cache-Control': `public, max-age=${PUBLIC_EDGE_TTL}`,
        'ETag': `"sha256-${digest}"`,
      }}));
    }
    clientHeaders.set('X-Piskor-Edge-Cache', state);
    clientHeaders.set('X-Piskor-Edge-TTL', String(PUBLIC_EDGE_TTL));
    clientHeaders.set('X-Piskor-Edge-Key', url.pathname + url.search);
    // Prefix purge is required for Cache API keys; do not claim that ordinary
    // single-URL purge can invalidate a Worker-created custom cache key.
    clientHeaders.set('X-Piskor-Edge-Purge-Prefix', url.host + url.pathname);
    return respond(selectedBody);
  } catch {
    clientHeaders.set('X-Piskor-Edge-Cache', 'ERROR');
    return respond(document.body);
  }
}

function explicitlyAcceptsBrotli(value) {
  if (typeof value !== 'string' || !value) return false;
  const entries = value.split(',').map(part => part.trim()).filter(part => /^br(?:\s*;|$)/i.test(part));
  if (entries.length !== 1) return false;
  // RFC 9110 qvalue: at most three decimals, 0..1. Explicit coding
  // overrides wildcard preference; a wildcard alone never opts this route in.
  const match = /^br(?:\s*;\s*q\s*=\s*(0(?:\.\d{0,3})?|1(?:\.0{0,3})?))?$/i.exec(entries[0]);
  return Boolean(match) && (match[1] === undefined || Number(match[1]) > 0);
}

async function cachedEncodedHtml(body, item, etag, headers, cache, cachePath, fillContext) {
  if (!cache || typeof cache.match !== 'function' || typeof cache.put !== 'function') {
    headers.set('X-Piskor-Edge-Cache', 'UNAVAILABLE');
    return body;
  }
  const url = new URL(cachePath, 'https://piskor.com.ua');
  url.searchParams.set('v', item.encodedSha256);
  const key = new Request(url, {method: 'GET'});
  let state = 'MISS';
  try {
    const hit = await cache.match(key);
    if (hit) {
      const stored = new Uint8Array(await hit.arrayBuffer());
      const maxAge = /(?:^|,)\s*max-age=(\d+)(?:\s*,|$)/.exec(hit.headers.get('Cache-Control') || '');
      if (hit.status === 200 && hit.headers.get('ETag') === etag && Number(maxAge?.[1]) >= PUBLIC_EDGE_TTL &&
          stored.length === body.length && stored.every((byte, index) => byte === body[index])) {
        body = stored;
        state = 'HIT';
      } else {
        state = 'REPAIRED';
        await cache.delete?.(key);
      }
    }
    if (state !== 'HIT') {
      // Store the exact Brotli bytes as binary. Rebuild negotiated HTML headers
      // for the current release on each response, including when Cache API hits.
      const write = cache.put(key, new Response(body, {headers: {
        'Content-Type': 'application/octet-stream', 'ETag': etag,
        'Cache-Control': `public, max-age=${PUBLIC_EDGE_TTL}, no-transform`,
      }}));
      // The versioned bytes are already in this Worker. A cold lookup is a MISS,
      // even if persistence fails. Never declare a HIT until the next verified read.
      if (state === 'MISS' && typeof fillContext?.waitUntil === 'function') {
        fillContext.waitUntil(write);
      } else {
        await write;
      }
    }
    headers.set('X-Piskor-Edge-Cache', state);
    headers.set('X-Piskor-Edge-TTL', String(PUBLIC_EDGE_TTL));
  } catch {
    headers.set('X-Piskor-Edge-Cache', 'ERROR');
  }
  return body;
}

async function precompressedHtml(request, data, env, cache, context) {
  const url = new URL(request.url);
  if (url.origin !== 'https://piskor.com.ua' || url.search || !['GET', 'HEAD'].includes(request.method) ||
      request.headers.get('Accept') === 'text/markdown') return null;
  const engineering = url.pathname === ENGINEERING_HTML_ROUTE;
  const profile = data.scopedHtml?.[url.pathname];
  const cachePath = engineering ? ENGINEERING_BROTLI_CACHE_PATH : profile?.cachePath;
  if (engineering && env.ENGINEERING_HTML_PRECOMPRESSED_DISABLED === 'true') return null;
  if (profile) {
    // One binding for the exact enableVar names keeps each route independently switchable.
    const enabled = env.SCOPED_HTML_ENABLED;
    if (typeof enabled !== 'string' || !enabled.split(',').includes(profile.enableVar) ||
        ['Range', 'If-Match', 'If-Unmodified-Since'].some(header => request.headers.has(header))) return null;
    const signal = request.headers.get(ORIGINAL_ENCODING_HEADER);
    if (!signal?.startsWith(COMPLETE_HEADERS)) return null;
    const originalEncoding = signal.slice(COMPLETE_HEADERS.length);
    if (!explicitlyAcceptsBrotli(originalEncoding) ||
        !originalEncoding.split(',').every(coding => CONTENT_CODING.test(coding.trim()))) return null;
  }
  if (cachePath) {
    if (env.PUBLIC_EDGE_CACHE_ENABLED !== 'true' || request.headers.has('Authorization') ||
        request.headers.has('X-Piskor-Authorization-Present')) return null;
  } else if (url.pathname !== HTML_ROUTE || env.HTML_PRECOMPRESSED_DISABLED === 'true') return null;
  // Cloudflare normalizes the header to br,gzip. Only its original client
  // value establishes consent to Brotli; missing/null/empty CF values do not.
  // Plain Fetch Request environments have no cf property and use the header.
  const clientEncoding = request.cf === undefined && !profile
    ? request.headers.get('Accept-Encoding') : request.cf?.clientAcceptEncoding;
  if (!explicitlyAcceptsBrotli(clientEncoding)) return null;
  const item = data.html?.[url.pathname];
  const language = profile?.language ?? (engineering ? 'uk' : 'en');
  if (!item || item.encoding !== 'br' || item.language !== language || item.revision !== data.revision ||
      (cachePath && item.quality !== 11) ||
      !/^[a-f0-9]{64}$/.test(item.sha256) || !/^[a-f0-9]{64}$/.test(item.encodedSha256) ||
      !Number.isSafeInteger(item.bytes) || item.bytes <= 0 ||
      !Number.isSafeInteger(item.encodedBytes) || item.encodedBytes <= 0 ||
      (profile && item.encodedBytes > profile.maxBytes) ||
      typeof item.bodyBase64 !== 'string') return null;
  const etag = `"sha256-${item.encodedSha256}-br"`;
  const headers = new Headers({
    'Content-Type': 'text/html; charset=utf-8', 'Content-Language': language,
    'Content-Encoding': 'br', 'Cache-Control': cachePath ?
      'public, max-age=0, must-revalidate, no-transform' : 'public, max-age=600, no-transform',
    'Vary': 'Accept, Accept-Encoding', 'ETag': etag,
    'Access-Control-Allow-Origin': '*',
    'Content-Signal': 'ai-input=yes, ai-train=no, search=yes',
    'Link': DISCOVERY, 'X-Piskor-HTML-Version': data.revision, 'X-Piskor-HTML-SHA256': item.sha256,
  });
  if (cachePath) headers.set('X-Piskor-HTML-Brotli-Quality', String(item.quality));
  const condition = request.headers.get('If-None-Match');
  const unchanged = condition?.split(',').some(part => part.trim() === '*' || part.trim().replace(/^W\//, '') === etag);
  const status = unchanged ? 304 : 200;
  // piskor-agent-discovery-policy appends DISCOVERY to HTML 200 responses
  // after the Worker. Keep the local and conditional responses self-contained.
  if (request.cf && status === 200 && ZONE_DISCOVERY_HTML.has(url.pathname)) headers.delete('Link');
  let body = null;
  if (request.method === 'GET' && status === 200) {
    body = decodedHtml.get(item);
    if (!body) {
      try {body = Uint8Array.from(atob(item.bodyBase64), character => character.charCodeAt(0));}
      catch {return null;}
      if (body.byteLength !== item.encodedBytes) return null;
      decodedHtml.set(item, body);
    }
    if (cachePath) {
      const fillContext = url.pathname === HTML_ROUTE ? context : undefined;
      body = await cachedEncodedHtml(body, item, etag, headers, cache, cachePath, fillContext);
    }
  }
  // Cloudflare requires manual for already encoded bytes. No Content-Length:
  // Workers derives the actual transmitted size from this fixed Uint8Array.
  return new Response(body, {status, headers, encodeBody: 'manual'});
}

export function diagnosticParameters(request, env, revision, nowSeconds) {
  const raw = env.MD_DIAGNOSTIC_START;
  if (typeof raw !== 'string' || !/^\d{10}$/.test(raw) || request.method !== 'GET') return null;
  const start = Number(raw);
  if (nowSeconds < start || nowSeconds >= start + 180) return null;
  const url = new URL(request.url);
  if (url.origin !== 'https://piskor.com.ua' ||
      (url.pathname !== '/' && !PORTFOLIO_CATALOGS.has(url.pathname))) return null;
  const accept = request.headers.get('Accept');
  const classification = accept === null ? 'missing' : accept === 'text/markdown' ? 'exact' :
    accept.includes('text/html') ? 'html' : 'other';
  return `; piskor-md-version=${revision}; query-present=${url.search ? 'yes' : 'no'}; method=GET; accept-class=${classification}; accept-length=${accept?.length ?? 0}`;
}

export async function handle(request, env, context, data, dependencies = {}) {
  context?.passThroughOnException?.();
  const documentCache = dependencies.cache ?? globalThis.caches?.default;
  const mcp = await handleMcp(request, data, env);
  if (mcp) {
    const url = new URL(request.url);
    const publication = data.mcp?.publications?.[url.pathname];
    if (mcp.status === 200 && !url.search && publication && ['GET', 'HEAD'].includes(request.method)) {
      return publicDocumentResponse(request, env, {path: url.pathname, body: publication.body},
        mcp.headers, documentCache);
    }
    return mcp;
  }
  const originFetch = dependencies.fetch ?? fetch;
  const nowSeconds = dependencies.nowSeconds ?? Date.now() / 1000;
  const url = new URL(request.url);
  if (url.origin === 'https://piskor.com.ua' &&
      (url.pathname === ENGINEERING_BROTLI_CACHE_PATH ||
       Object.values(data.scopedHtml ?? {}).some(profile => profile.cachePath === url.pathname))) {
    return new Response(null, {status: 404, headers: {'Cache-Control': 'no-store'}});
  }
  const readable = request.method === 'GET' || request.method === 'HEAD';
  let markdown = null;
  if (url.origin === 'https://piskor.com.ua' && readable) {
    // Headers combines duplicate fields. Only this exact resulting value is accepted.
    if (request.headers.get('Accept') === 'text/markdown') {
      let page = data.pages[url.pathname + url.search];
      // These routes have the same public content with or without tracking queries.
      // Preserve language-dependent HTML behavior for every decoded `lang` query.
      if (!page && !url.searchParams.has('lang')) {
        const canonicalPage = data.pages[url.pathname];
        if (canonicalPage?.servesMarkdownWithQuery === true) page = canonicalPage;
      }
      if (page) markdown = page.markdown;
    }
    // Direct alternatives retain their ordinary any-Accept behavior, no query aliases.
    const direct404Query = (url.pathname === '/agent-markdown/404-en.md' && url.search === '?lang=en') ||
      (url.pathname === '/agent-markdown/404.md' && url.search === '?lang=uk');
    if ((!url.search || direct404Query) && Object.hasOwn(data.documents, url.pathname)) markdown = url.pathname;
  }
  if (markdown) {
    const document = data.documents[markdown];
    const headers = new Headers({
      'Content-Type': 'text/markdown; charset=utf-8',
      'Content-Language': document.language,
      'Content-Length': String(document.bytes),
      'Cache-Control': 'no-store',
      'Vary': 'Accept',
      'Content-Signal': 'ai-input=yes, ai-train=no, search=yes',
      'Link': DISCOVERY,
      'X-Piskor-Markdown-Version': data.revision,
    });
    const body = document.parts ? document.parts.join(data.markdownPrefix) : document.body;
    const response = await publicDocumentResponse(request, env, {path: markdown, body},
      headers, documentCache);
    // The diagnostic belongs to the client response, never the stored copy.
    if (PORTFOLIO_CATALOGS.has(url.pathname)) {
      const diagnostic = diagnosticParameters(request, env, data.revision, nowSeconds);
      if (diagnostic) response.headers.set('Content-Type', headers.get('Content-Type') + diagnostic);
    }
    return response;
  }
  const html = await precompressedHtml(request, data, env, documentCache, context);
  if (html) return html;
  let originRequest = request;
  if (url.origin === 'https://piskor.com.ua' && data.scopedHtml?.[url.pathname] &&
      request.headers.has(ORIGINAL_ENCODING_HEADER)) {
    originRequest = new Request(request);
    originRequest.headers.delete(ORIGINAL_ENCODING_HEADER);
  }
  const response = await originFetch(originRequest);
  // The gzip/identity origin can already carry the same discovery field.
  // Only omit that exact value when the zone rule will supply it again.
  if (request.cf && readable && url.origin === 'https://piskor.com.ua' &&
      ZONE_DISCOVERY_HTML.has(url.pathname) && response.status === 200 &&
      response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase() === 'text/html' &&
      response.headers.get('Link') === DISCOVERY) {
    const html = new Response(response.body, response);
    html.headers.delete('Link');
    return html;
  }
  const diagnostic = diagnosticParameters(request, env, data.revision, nowSeconds);
  if (!diagnostic || response.status !== 200 ||
      response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase() !== 'text/html') return response;
  const headers = new Headers(response.headers);
  headers.set('Content-Type', headers.get('Content-Type') + diagnostic);
  return new Response(response.body, {status: response.status, statusText: response.statusText, headers});
}

export default {
  async fetch(request, env, context) {
    const response = await handle(request, env, context, PUBLIC_PAGE_DATA);
    // A partial origin response can contain only part of an encoded stream.
    if (response.status === 206) return response;
    const version = request.headers.has('Cloudflare-Workers-Version-Overrides') ? env.PISKOR_WORKER_VERSION?.id : null;
    const brotli = response.headers.get('X-Piskor-HTML-Brotli-Quality') === '11';
    if (!version && !brotli) return response;
    const url = new URL(request.url);
    if (url.origin !== 'https://piskor.com.ua' || !PUBLIC_PAGE_DATA.scopedHtml?.[url.pathname]) return response;
    const headers = new Headers(response.headers);
    if (version) headers.set('X-Piskor-Worker-Version', version);
    // Use the same encoded stream for ordinary and version-selected requests.
    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers,
      encodeBody: headers.has('Content-Encoding') ? 'manual' : 'automatic',
    });
  },
};
