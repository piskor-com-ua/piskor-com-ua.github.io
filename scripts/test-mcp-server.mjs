// Independent black-box checks of the public handler: no handler helpers imported.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { handleMcp } from '../cloudflare/mcp-server.mjs';

const contract = JSON.parse(readFileSync('agent-resources/mcp-contract.json'));
const revision = 'a'.repeat(40);
const projects = [
  { id: 'house', language: 'uk', year: 2026, name: 'Будинок', url: '/portfolio/2026/house/', summary: '398 м²', label: 'Проєкт', facts: [{ value: 'Брюховичі' }], sections: [{ title: 'Світло', text: 'Підсвічування ніш та м’яке світло', url: '/portfolio/2026/house/#lighting' }] },
  { id: 'house', language: 'en', year: 2026, name: 'House', url: '/en/portfolio/2026/house/', summary: '398 m²', label: 'Project', facts: [{ value: 'Lviv' }], sections: [{ title: 'Lighting', text: 'Recessed accent illumination', url: '/en/portfolio/2026/house/#lighting' }] }
];
const contacts = [{ name: 'WhatsApp', url: 'https://wa.me/380974781005' }];
const publications = { '/.well-known/mcp/server-card.json': { body: '{"name":"piskor-portfolio"}', contentType: 'application/json' } };
const data = { revision, mcp: { contract, projects, contacts, publications } };
const allowEnv = { MCP_EARLY_RATE_LIMITER: { limit: async () => ({ success: true }) }, MCP_RATE_LIMITER: { limit: async () => ({ success: true }) } };
const serve = (request, snapshot = data, env = allowEnv) => handleMcp(request, snapshot, env);
const version = '2026-07-28';
const meta = () => ({ 'io.modelcontextprotocol/protocolVersion': version, 'io.modelcontextprotocol/clientInfo': { name: 'independent-qa', version: '1' }, 'io.modelcontextprotocol/clientCapabilities': {} });
function request(method = 'tools/list', params = {}, options = {}) {
  const body = options.body ?? { jsonrpc: '2.0', id: 42, method, params: { ...params, _meta: meta() } };
  const headers = new Headers({ Accept: 'application/json, text/event-stream', 'Content-Type': 'application/json', 'MCP-Protocol-Version': version, 'Mcp-Method': method });
  if (method === 'tools/call') headers.set('Mcp-Name', params.name);
  for (const [key, value] of Object.entries(options.headers ?? {})) value === null ? headers.delete(key) : headers.set(key, value);
  return new Request(options.url ?? 'https://piskor.com.ua/mcp', { method: options.method ?? 'POST', headers, body: ['GET', 'HEAD'].includes(options.method) ? undefined : (typeof body === 'string' ? body : JSON.stringify(body)) });
}
async function invoke(method, params = {}, options = {}) {
  const response = await serve(request(method, params, options), data);
  assert.ok(response instanceof Response);
  const raw = await response.text();
  return { response, raw, json: raw ? JSON.parse(raw) : null };
}
function securityHeaders(response, card = false) {
  assert.equal(response.headers.get('Cache-Control'), 'no-store');
  assert.equal(response.headers.get('X-Robots-Tag'), null);
  assert.equal(response.headers.get('Content-Signal'), 'ai-input=yes, ai-train=no, search=yes');
  assert.equal(response.headers.get('X-Piskor-MCP-Version'), revision);
  assert.equal(response.headers.get('Mcp-Session-Id'), null);
  assert.equal(response.headers.get('Set-Cookie'), null);
  if (!card) assert.notEqual(response.headers.get('Access-Control-Allow-Origin'), '*');
}
async function error(method, params, options, status, code) {
  const result = await invoke(method, params, options);
  assert.equal(result.response.status, status, result.raw);
  if (code !== undefined) assert.equal(result.json.error.code, code, result.raw);
  return result;
}
function output(result) {
  assert.equal(result.response.status, 200, result.raw);
  assert.equal(result.json.result.isError, undefined);
  assert.equal(result.json.result.resultType, 'complete');
  return JSON.parse(result.json.result.content[0].text);
}

test('modern discovery, list and result metadata advertise only the implemented read-only contract', async () => {
  const discovered = await invoke('server/discover');
  securityHeaders(discovered.response);
  assert.equal(discovered.json.id, 42);
  assert.equal(discovered.json.result.resultType, 'complete');
  assert.deepEqual(discovered.json.result.supportedVersions, contract.protocolVersions);
  assert.deepEqual(discovered.json.result.capabilities, { tools: {} });
  assert.equal(discovered.json.result._meta['io.modelcontextprotocol/serverInfo'].name, contract.serverInfo.name);
  const listed = await invoke('tools/list');
  assert.deepEqual(listed.json.result.tools, contract.tools);
  assert.equal(listed.json.result.resultType, 'complete');
  assert.ok(listed.json.result.tools.every(t => t.annotations.readOnlyHint && !t.annotations.destructiveHint));
});

test('actual browser WebMCP execution and HTTP results match in both languages, Unicode and section-only search', async () => {
  const tools = [];
  let fetches = 0;
  runInNewContext(readFileSync('concept/agent-tools.js', 'utf8'), {
    document: { modelContext: { registerTool: t => tools.push(t) }, documentElement: { lang: 'uk' }, querySelectorAll: () => contacts.map(c => ({ textContent: c.name + '↗', getAttribute: () => c.url })) },
    navigator: {}, fetch: async () => { fetches++; return { ok: true, json: async () => ({ version: 1, projects }) }; }
  });
  for (const args of [{}, { language: 'uk', query: 'Підсвічування ніш' }, { language: 'en', query: 'RECESSED illumination', year: 2026, limit: 1 }, { query: "м'яке" }, { query: 'no match' }, { year: 2025 }, { query: '😀'.repeat(101) }, { query: '😀'.repeat(200) }]) {
    assert.deepEqual(output(await invoke('tools/call', { name: 'search_projects', arguments: args })), JSON.parse(await tools[0].execute(args)));
  }
  for (const language of ['uk', 'en']) assert.deepEqual(output(await invoke('tools/call', { name: 'get_project_details', arguments: { project_id: 'house', language } })), JSON.parse(await tools[1].execute({ project_id: 'house', language })));
  assert.deepEqual(output(await invoke('tools/call', { name: 'get_contact_options', arguments: {} })), JSON.parse(await tools[2].execute({})));
  assert.equal(fetches, 1);
});

test('HTTP default is Ukrainian independently of Accept-Language and repeat calls need no session', async () => {
  const args = { name: 'search_projects', arguments: {} };
  const first = await invoke('tools/call', args, { headers: { 'Accept-Language': 'en' } });
  assert.equal(output(first).projects[0].name, 'Будинок');
  assert.deepEqual(output(await invoke('tools/call', args, { headers: { 'Mcp-Session-Id': 'untrusted' } })), output(first));
  securityHeaders(first.response);
});

test('malformed tool calls are protocol errors and known-tool schema failures are tool results', async () => {
  for (const args of [null, [], 1, 'bad']) await error('tools/call', { name: 'search_projects', arguments: args }, {}, 400, -32602);
  const invalidTool = async (name, args) => {
    const result = await invoke('tools/call', { name, arguments: args });
    assert.equal(result.response.status, 200, result.raw);
    assert.equal(result.json.result.isError, true);
    assert.equal(result.json.result.resultType, 'complete');
    assert.ok(result.json.result.content[0].text);
    assert.equal(result.json.error, undefined);
    securityHeaders(result.response);
  };
  for (const args of [{ extra: true }, { language: 'ru' }, { query: [] }, { query: 'x'.repeat(201) }, { query: '😀'.repeat(201) }, { year: '2026' }, { year: 1899 }, { year: 2101 }, { year: 2026.5 }, { limit: 0 }, { limit: 21 }, { limit: 1.5 }]) await invalidTool('search_projects', args);
  for (const args of [{}, { project_id: '../private' }, { project_id: 'x'.repeat(101) }, { project_id: 'house', language: 'xx' }, { project_id: 'missing' }]) await invalidTool('get_project_details', args);
  await invalidTool('get_contact_options', { send: true });
  const legacy = await invoke('tools/call', {}, { headers: { 'MCP-Protocol-Version': '2025-11-25', 'Mcp-Method': null }, body: { jsonrpc: '2.0', id: 51, method: 'tools/call', params: { name: 'search_projects', arguments: { limit: 21 } } } });
  assert.equal(legacy.response.status, 200);
  assert.equal(legacy.json.result.isError, true);
  assert.equal(legacy.json.result.resultType, undefined);
  await error('tools/call', { name: 'send_message', arguments: {} }, {}, 400, -32602);
});

test('modern required mirrored headers and metadata reject missing, mismatched and duplicate fields', async () => {
  for (const headers of [{ 'Mcp-Method': null }, { 'Mcp-Method': 'ping' }, { 'MCP-Protocol-Version': null }, { 'MCP-Protocol-Version': `${version}, ${version}` }]) await error('tools/list', {}, { headers }, 400, -32020);
  for (const value of [null, 'wrong', 'search_projects, search_projects']) await error('tools/call', { name: 'search_projects', arguments: {} }, { headers: { 'Mcp-Name': value } }, 400, -32020);
  const encoded = `=?base64?${Buffer.from('search_projects').toString('base64')}?=`;
  assert.equal((await invoke('tools/call', { name: 'search_projects', arguments: {} }, { headers: { 'Mcp-Name': encoded } })).response.status, 200);
  await error('tools/list', {}, { body: { jsonrpc: '2.0', id: 42, method: 'tools/list', params: {} } }, 400);
  const bad = { ...meta(), 'io.modelcontextprotocol/protocolVersion': '2099-01-01' };
  const unsupported = await error('tools/list', {}, { body: { jsonrpc: '2.0', id: 42, method: 'tools/list', params: { _meta: bad } }, headers: { 'MCP-Protocol-Version': '2099-01-01' } }, 400, -32022);
  assert.deepEqual(unsupported.json.error.data.supported, contract.protocolVersions);
});

test('JSON-RPC malformed inputs, unknown methods and client responses are protocol errors', async () => {
  await error('tools/list', {}, { body: '{' }, 400, -32700);
  for (const body of [[], null, 42, { jsonrpc: '1.0', id: 1, method: 'tools/list' }, { jsonrpc: '2.0', id: {}, method: 'tools/list' }, { jsonrpc: '2.0', id: 1, result: {} }]) await error('tools/list', {}, { body: JSON.stringify(body) }, 400, -32600);
  await error('unknown/method', {}, {}, 404, -32601);
  await error('resources/list', {}, {}, 404, -32601);
});

test('legacy initialize and initialized are stateless and notification responses have no body', async () => {
  const init = await invoke('initialize', {}, { headers: { 'MCP-Protocol-Version': null, 'Mcp-Method': null }, body: { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'qa', version: '1' } } } });
  assert.equal(init.response.status, 200, init.raw);
  assert.equal(init.json.result.protocolVersion, '2025-11-25');
  assert.equal(init.json.result.resultType, undefined);
  securityHeaders(init.response);
  const notified = await invoke('notifications/initialized', {}, { headers: { 'MCP-Protocol-Version': '2025-11-25', 'Mcp-Method': null }, body: { jsonrpc: '2.0', method: 'notifications/initialized' } });
  assert.equal(notified.response.status, 202);
  assert.equal(notified.raw, '');
  const listing = await invoke('tools/list', {}, { headers: { 'MCP-Protocol-Version': '2025-11-25', 'Mcp-Method': null }, body: { jsonrpc: '2.0', id: 2, method: 'tools/list', params: {} } });
  assert.deepEqual(listing.json.result.tools, contract.tools);
  assert.equal(listing.json.result.resultType, undefined);
});

test('transport MIME, quality, Origin, query and verbs are constrained without wildcard CORS', async () => {
  for (const origin of ['null', 'https://evil.example', 'https://piskor.com.ua.evil.example', 'http://piskor.com.ua', 'https://piskor.com.ua/']) await error('tools/list', {}, { headers: { Origin: origin } }, 403);
  assert.equal((await invoke('tools/list', {}, { headers: { Origin: 'https://piskor.com.ua' } })).response.status, 200);
  for (const accept of ['text/html', 'application/json', 'text/event-stream', 'application/json;q=0, text/event-stream', 'application/json, text/event-stream;q=0', 'application/json;q=oops, text/event-stream', 'application/json;q=1.1, text/event-stream', 'application/json;q=0.1234, text/event-stream', 'application/json;q=1;q=0, text/event-stream']) await error('tools/list', {}, { headers: { Accept: accept } }, 406);
  assert.equal((await invoke('tools/list', {}, { headers: { Accept: 'application/json;q=0.5, text/event-stream;q=0.4' } })).response.status, 200);
  for (const mime of ['text/plain', 'application/json, application/json', 'application/jsonx']) await error('tools/list', {}, { headers: { 'Content-Type': mime } }, 415);
  await error('tools/list', {}, { url: 'https://piskor.com.ua/mcp?query=1' }, 400);
  await error('tools/list', {}, { url: 'https://piskor.com.ua/mcp?' }, 400);
  for (const method of ['GET', 'HEAD', 'DELETE', 'PUT']) {
    const response = await serve(new Request('https://piskor.com.ua/mcp', { method }), data);
    assert.equal(response.status, 405);
    if (method === 'HEAD') assert.equal(await response.text(), '');
  }
  assert.equal(await serve(new Request('https://piskor.com.ua/portfolio/'), data), null);
  assert.equal((await serve(new Request('https://elsewhere.example/mcp'), data)).status, 403);
});

test('bounded streaming body reader cancels over-limit input without trusting Content-Length', async () => {
  let pulls = 0, cancelled = false;
  const stream = new ReadableStream({ pull(controller) { pulls++; controller.enqueue(new Uint8Array(1024)); }, cancel() { cancelled = true; } }, { highWaterMark: 0 });
  const base = request();
  const response = await serve(new Request(base.url, { method: 'POST', headers: base.headers, body: stream, duplex: 'half' }), data);
  assert.equal(response.status, 413);
  assert.ok(pulls <= 17, `read ${pulls} KiB`);
  assert.equal(cancelled, true);
  await error('tools/list', {}, { body: 'x'.repeat(16385), headers: { 'Content-Length': '1' } }, 413);
});

test('runtime discovery is exact GET/HEAD, immutable supplied bytes with revision and security headers', async () => {
  const path = '/.well-known/mcp/server-card.json';
  for (const method of ['GET', 'HEAD']) {
    const response = await serve(new Request('https://piskor.com.ua' + path, { method }), data);
    assert.equal(response.status, 200); securityHeaders(response, true);
    assert.match(response.headers.get('Content-Type'), /^application\/json/);
    assert.equal(await response.text(), method === 'HEAD' ? '' : publications[path].body);
  }
  assert.equal(await serve(new Request('https://piskor.com.ua' + path + '?x=1'), data), null);
  const crossOrigin = await serve(new Request('https://piskor.com.ua' + path, { headers: { Origin: 'https://example.org' } }), data);
  assert.equal(crossOrigin.status, 200);
  assert.equal(crossOrigin.headers.get('Access-Control-Allow-Origin'), '*');
});

test('read-only runtime does not fetch, mutate embedded facts, log, or create credentials', async () => {
  const before = JSON.stringify(data), originalFetch = globalThis.fetch;
  const originals = Object.fromEntries(['log', 'warn', 'error', 'info', 'debug'].map(key => [key, console[key]]));
  for (const key of Object.keys(originals)) console[key] = () => { throw Error('Runtime logs forbidden'); };
  globalThis.fetch = () => { throw Error('Runtime network forbidden'); };
  try {
    for (const name of contract.tools.map(t => t.name)) {
      const result = await invoke('tools/call', { name, arguments: name === 'get_project_details' ? { project_id: 'house' } : {} });
      assert.equal(result.response.status, 200); securityHeaders(result.response);
    }
    assert.equal(JSON.stringify(data), before);
  } finally { globalThis.fetch = originalFetch; Object.assign(console, originals); }
});

test('exact 16 KiB request boundary is accepted and overlarge published results fail boundedly', async () => {
  const base = request();
  const body = await base.text();
  const bytes = Buffer.byteLength(body);
  const accepted = await serve(new Request(base.url, { method: 'POST', headers: base.headers, body: body + ' '.repeat(16384 - bytes) }), data);
  assert.equal(accepted.status, 200);
  const tooLarge = structuredClone(data);
  tooLarge.mcp.projects[0].sections[0].text = 'x'.repeat(256 * 1024);
  const response = await serve(request('tools/call', { name: 'get_project_details', arguments: { project_id: 'house' } }), tooLarge);
  assert.equal(response.status, 500);
  const raw = await response.text();
  assert.ok(Buffer.byteLength(raw) < 1024);
  assert.equal(JSON.parse(raw).error.code, -32603);
});

test('tools require a real limiter binding and fail closed on denial or outage before data execution', async () => {
  const noExecution = { ...data, mcp: { ...data.mcp } };
  Object.defineProperty(noExecution.mcp, 'projects', { get() { throw Error('Tool executed during denied/outage request'); } });
  const call = () => request('tools/call', { name: 'search_projects', arguments: {} });
  const cases = [
    [{}, 503],
    [{ MCP_RATE_LIMITER: {} }, 503],
    [{ MCP_RATE_LIMITER: { limit: async () => { throw Error('Binding unavailable'); } } }, 503],
    [{ MCP_RATE_LIMITER: { limit: async () => undefined } }, 503],
    [{ MCP_RATE_LIMITER: { limit: async () => ({}) } }, 503],
    [{ MCP_RATE_LIMITER: { limit: async () => ({ success: 'true' }) } }, 503],
    [{ MCP_RATE_LIMITER: { limit: async () => ({ success: false }) } }, 429]
  ];
  for (const [env, status] of cases) {
    const response = await handleMcp(call(), noExecution, { ...env, MCP_EARLY_RATE_LIMITER: allowEnv.MCP_EARLY_RATE_LIMITER });
    assert.equal(response.status, status);
    securityHeaders(response);
    if (status === 429) assert.equal(response.headers.get('Retry-After'), '60');
    assert.ok((await response.json()).error);
  }
});

test('only tool execution consumes the per-client tool budget', async () => {
  const calls = [];
  const env = { MCP_EARLY_RATE_LIMITER: allowEnv.MCP_EARLY_RATE_LIMITER, MCP_RATE_LIMITER: { limit: async options => { calls.push(options); return { success: true }; } } };
  for (const method of ['server/discover', 'tools/list']) {
    assert.equal((await handleMcp(request(method), data, env)).status, 200);
    assert.equal((await handleMcp(request(method), data, { MCP_EARLY_RATE_LIMITER: allowEnv.MCP_EARLY_RATE_LIMITER })).status, 200);
  }
  const initialize = request('initialize', {}, { headers: { 'MCP-Protocol-Version': null, 'Mcp-Method': null }, body: { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'qa', version: '1' } } } });
  assert.equal((await handleMcp(initialize, data, env)).status, 200);
  assert.equal(await handleMcp(new Request('https://piskor.com.ua/portfolio/'), data, env), null);
  assert.equal((await handleMcp(new Request('https://piskor.com.ua/.well-known/mcp/server-card.json'), data, env)).status, 200);
  for (const params of [{ name: 'unknown_tool', arguments: {} }, { name: 'search_projects', arguments: null }, { name: 'search_projects', arguments: { limit: 21 } }]) {
    await handleMcp(request('tools/call', params), data, env);
  }
  const invalidOrigin = await handleMcp(request('tools/call', { name: 'search_projects', arguments: {} }, { headers: { Origin: 'https://invalid.example' } }), data, env);
  assert.equal(invalidOrigin.status, 403);
  assert.equal(calls.length, 0);
  for (const name of contract.tools.map(tool => tool.name)) {
    const response = await handleMcp(request('tools/call', { name, arguments: name === 'get_project_details' ? { project_id: 'house' } : {} }, { headers: { 'CF-Connecting-IP': '192.0.2.1', 'User-Agent': 'fixture' } }), data, env);
    assert.equal(response.status, 200);
  }
  assert.equal(calls.length, 3);
  assert.deepEqual(calls, Array.from({ length: 3 }, () => ({ key: 'mcp:tools:v2:192.0.2.1' })));
});


test('early per-client limit precedes body parsing and isolates client budgets', async () => {
  const keys = [];
  const env = { ...allowEnv, MCP_EARLY_RATE_LIMITER: { limit: async ({key}) => { keys.push(key); return {success: !key.endsWith('192.0.2.1')}; } } };
  for (const options of [
    { body: '{broken', headers: {'CF-Connecting-IP': '192.0.2.1'} },
    { url: 'https://piskor.com.ua/mcp?bad=1', headers: {'CF-Connecting-IP': '192.0.2.1'} },
    { headers: {'CF-Connecting-IP': '192.0.2.1', Origin: 'https://bad.example'} }
  ]) {
    const incoming = request('tools/list', {}, options);
    const response = await handleMcp(incoming, data, env);
    assert.equal(incoming.bodyUsed, false);
    assert.equal(response.status, 429); securityHeaders(response);
    assert.equal(response.headers.get('Retry-After'), '60');
  }
  assert.equal((await handleMcp(request('tools/list', {}, {headers: {'CF-Connecting-IP': '192.0.2.2'}}), data, env)).status, 200);
  assert.deepEqual(keys, ['mcp:post:v1:192.0.2.1', 'mcp:post:v1:192.0.2.1', 'mcp:post:v1:192.0.2.1', 'mcp:post:v1:192.0.2.2']);
  for (const limiter of [undefined, {}, {limit: async () => {throw Error('offline');}}, {limit: async () => ({})}]) {
    const response = await handleMcp(request(), data, {...allowEnv, MCP_EARLY_RATE_LIMITER: limiter});
    assert.equal(response.status, 503); securityHeaders(response);
  }
  const fallback = [];
  await handleMcp(request('tools/list', {}, {headers: {'X-Forwarded-For': '192.0.2.44'}}), data, {...allowEnv, MCP_EARLY_RATE_LIMITER: {limit: async ({key}) => { fallback.push(key); return {success:true}; }}});
  assert.deepEqual(fallback, ['mcp:post:v1:missing']);
});

test('tool budget is isolated per Cloudflare client address', async () => {
  const keys = [];
  const env = {...allowEnv, MCP_RATE_LIMITER: {limit: async ({key}) => {keys.push(key); return {success: true};}}};
  for (const ip of ['192.0.2.1', '192.0.2.2']) {
    assert.equal((await handleMcp(request('tools/call', {name:'get_contact_options', arguments:{}}, {headers: {'CF-Connecting-IP':ip}}), data, env)).status, 200);
  }
  assert.deepEqual(keys, ['mcp:tools:v2:192.0.2.1', 'mcp:tools:v2:192.0.2.2']);
});


test('Free WAF rule and Worker bindings retain the documented bounded scope', () => {
  const rule = JSON.parse(readFileSync('cloudflare/mcp-rate-limit.json'));
  assert.equal(rule.expression, 'http.request.uri.path eq \"/mcp\"');
  assert.equal(rule.action, 'block');
  assert.deepEqual(rule.ratelimit, {characteristics:['cf.colo.id', 'ip.src'], period:10, requests_per_period:100, mitigation_timeout:10});
  const config = JSON.parse(readFileSync('cloudflare/wrangler.jsonc'));
  assert.equal(config.observability.redact_query_string, true);
  assert.equal(config.observability.logs.invocation_logs, false);
  assert.equal(config.observability.logs.head_sampling_rate, 0.05);
  assert.equal(config.observability.logs.persist, true);
  assert.equal(config.observability.traces.enabled, false);
  assert.equal(config.observability.head_sampling_rate, 0.05);
  assert.deepEqual(config.ai_search, [{
    binding: 'MCP_SITE_SEARCH', instance_name: 'piskor-search-language-pilot-20261208'
  }]);
  assert.equal(config.workers_dev, false);
  assert.equal(config.preview_urls, false);
  assert.deepEqual(config.ratelimits.map(({name, namespace_id, simple}) => ({name, namespace_id, simple})), [
    {name:'MCP_EARLY_RATE_LIMITER', namespace_id:'1782407602', simple:{limit:120, period:60}},
    {name:'MCP_RATE_LIMITER', namespace_id:'1782407601', simple:{limit:120, period:60}},
    {name:'MCP_SITE_SEARCH_RATE_LIMITER', namespace_id:'1782407603', simple:{limit:30, period:60}}
  ]);
});


test('query-bearing denied and unavailable requests never emit a custom log', async () => {
  const original = console.log;
  const messages = [];
  console.log = message => messages.push(message);
  try {
    for (const query of ['?', '?token=PISKOR_QUERY_CANARY_123', '?%74oken=PISKOR_QUERY_CANARY_123']) {
      for (const [limiter, status] of [[{limit: async () => ({success: false})}, 429], [{limit: async () => { throw Error('offline'); }}, 503]]) {
        const incoming = request('tools/list', {}, {url: `https://piskor.com.ua/mcp${query}`, body: 'PISKOR_BODY_CANARY_123', headers: {'X-Test-Canary': 'PISKOR_HEADER_CANARY_123'}});
        const response = await handleMcp(incoming, data, {...allowEnv, MCP_EARLY_RATE_LIMITER: limiter});
        assert.equal(response.status, status);
        assert.equal(incoming.bodyUsed, false);
      }
    }
    assert.deepEqual(messages, []);
    const response = await handleMcp(request('tools/list', {}, {body:'PISKOR_BODY_CANARY_123', headers: {'X-Test-Canary':'PISKOR_HEADER_CANARY_123'}}), data, {...allowEnv, MCP_EARLY_RATE_LIMITER: {limit: async () => ({success: false})}});
    assert.equal(response.status, 429);
    assert.deepEqual(messages.map(JSON.parse), [{event:'mcp_limit', scope:'post', outcome:'denied'}]);
  } finally { console.log = original; }
});

test('site search is listed only with its private binding and validates arguments before retrieval', async () => {
  let calls = 0;
  const env = {
    ...allowEnv,
    MCP_SITE_SEARCH: {search: async () => { calls++; return {chunks: []}; }},
    MCP_SITE_SEARCH_RATE_LIMITER: allowEnv.MCP_RATE_LIMITER,
  };
  const plain = await serve(request());
  assert.deepEqual((await plain.json()).result.tools, contract.tools);
  const configured = await serve(request(), data, env);
  assert.deepEqual((await configured.json()).result.tools, [...contract.tools, contract.siteSearchTool]);
  for (const args of [
    {query: 'Vienna'},
    {query: 'Vienna', language: 'de'},
    {query: '  \n ', language: 'uk'},
    {query: '🙂'.repeat(201), language: 'uk'},
    {query: 'Vienna', language: 'en', locale: 'uk_UA'},
  ]) {
    const response = await serve(request('tools/call', {name: 'search_site', arguments: args}), data, env);
    assert.equal((await response.json()).result.isError, true);
  }
  assert.equal(calls, 0);
});

test('site search sends an exact locale filter and returns three unique current pages in Cloudflare order', async () => {
  const origin = 'https://piskor.com.ua';
  const paths = ['/first/', '/en/wrong-language/', '/second/', '/third/', '/fourth/'];
  const site = {
    ...data,
    pages: Object.fromEntries(paths.map(path => [path, {markdown: path}])),
    documents: Object.fromEntries(paths.map(path => [path, {language: path.startsWith('/en/') ? 'en' : 'uk'}])),
  };
  const chunk = (key, text, locale = 'uk_UA') => ({item: {key, metadata: {'og:locale': locale}}, text, score: 0.9});
  const requests = [], rateCalls = [];
  const env = {
    ...allowEnv,
    MCP_SITE_SEARCH_RATE_LIMITER: {limit: async value => { rateCalls.push(value); return {success: true}; }},
    MCP_SITE_SEARCH: {search: async value => {
      requests.push(value);
      return {chunks: [
        chunk(origin + '/en/wrong-language/', 'Other language injected'),
        chunk(origin + '/first/', '🙂'.repeat(601)),
        chunk(origin + '/first/', 'Second chunk for the same page'),
        chunk(origin + '/second/#anchor', 'A noncanonical key'),
        chunk(origin + '/removed/', 'A stale result from the index'),
        chunk(origin + '/second/', 'Wrong metadata', 'en_GB'),
        chunk(origin + '/second/', 'From the second page'),
        chunk(origin + '/third/', 'From the third page'),
        chunk(origin + '/fourth/', 'From the fourth page'),
      ]};
    }},
  };
  const response = await serve(request('tools/call', {name: 'search_site', arguments: {query: '  Львів  ', language: 'uk'}}), site, env);
  securityHeaders(response);
  const {result} = await response.json();
  assert.deepEqual(result.structuredContent.results, [
    {url: origin + '/first/', excerpt: '🙂'.repeat(600), score: 0.9},
    {url: origin + '/second/', excerpt: 'From the second page', score: 0.9},
    {url: origin + '/third/', excerpt: 'From the third page', score: 0.9},
  ]);
  assert.deepEqual(rateCalls, [{key: 'mcp:search-site:v1:missing'}]);
  assert.deepEqual(requests, [{
    messages: [{role: 'user', content: 'Львів'}],
    ai_search_options: {
      retrieval: {max_num_results: 10, filters: {'og:locale': {$eq: 'uk_UA'}}},
      cache: {enabled: false},
    },
  }]);
});

test('site search isolates empty results, upstream failure and its own rate limit', async () => {
  const invocation = () => request('tools/call', {name: 'search_site', arguments: {query: 'Vienna', language: 'en'}});
  const env = {
    ...allowEnv,
    MCP_SITE_SEARCH_RATE_LIMITER: allowEnv.MCP_RATE_LIMITER,
    MCP_SITE_SEARCH: {search: async options => {
      assert.deepEqual(options.ai_search_options.retrieval.filters, {'og:locale': {$eq: 'en_GB'}});
      return {chunks: []};
    }},
  };
  const empty = await serve(invocation(), data, env);
  assert.deepEqual((await empty.json()).result.structuredContent, {results: []});
  const failure = await serve(invocation(), data, {
    ...env, MCP_SITE_SEARCH: {search: async () => { throw Error('Private upstream details'); }},
  });
  assert.equal(failure.status, 200);
  const {result} = await failure.json();
  assert.equal(result.isError, true);
  assert.deepEqual(result.content, [{type: 'text', text: 'Site search is temporarily unavailable.'}]);
  const limited = {...env, MCP_SITE_SEARCH_RATE_LIMITER: {limit: async () => ({success: false})}};
  assert.equal((await serve(invocation(), data, limited)).status, 429);
  const normal = await serve(request('tools/call', {name: 'search_projects', arguments: {language: 'en'}}), data, limited);
  assert.equal((await normal.json()).result.structuredContent.total, 1);
});

test('Ukrainian apartment searches promote the matching case or service beyond catalogue chunks', async () => {
  const paths = {
    catalogue: '/portfolio/',
    year: '/portfolio/2026/',
    commercial: '/commercial-interiors/',
    vienna: '/portfolio/2026/vienna-apartment/',
    lviv: '/portfolio/2026/lviv-apartment/',
    service: '/interior-design/',
  };
  const site = {
    ...data,
    pages: Object.fromEntries(Object.values(paths).map(path => [path, {markdown: path}])),
    documents: Object.fromEntries(Object.values(paths).map(path => [path, {language: 'uk'}])),
  };
  const chunk = (path, title, description, locale = 'uk_UA') => ({
    item: {key: 'https://piskor.com.ua' + path, metadata: {'og:locale': locale, title, description}},
    text: title,
    score: 0.9,
  });
  const catalogue = chunk(paths.catalogue, 'Портфоліо', 'Дизайн квартири у Львові та Відні');
  const chunks = [
    catalogue,
    chunk(paths.year, 'Проєкти 2026', 'Дизайн квартири у Відні'),
    chunk(paths.commercial, 'Дизайн комерційних інтер’єрів у Львові', 'Дизайн закладів'),
    chunk(paths.vienna, 'Класика', 'Дизайн квартири у Відні', 'en_GB'),
    chunk(paths.lviv, 'Світла квартира у Львові', 'Дизайн квартири'),
    ...Array(20).fill(catalogue),
    chunk(paths.service, 'Дизайн інтер’єру у Львові: квартири й будинки', 'Перегляньте кейс квартири у Відні'),
    chunk(paths.vienna, 'Віденська класика', 'Дизайн квартири у Відні'),
  ];
  for (const [query, first, maxResults] of [
    ['Квартира в столиці Австрії з каміном і кам’яним кухонним островом', paths.vienna, 40],
    ['Квартира в столиці Австрії та у Львові', paths.catalogue, 10],
    ['Квартира в Австрії', paths.catalogue, 10],
    ['Інтер’єр квартири Відень', paths.vienna, 40],
    ['Інтер’єр квартири у Відні', paths.vienna, 40],
    ['Інтер’єр квартири з Відня', paths.vienna, 40],
    ['Дизайн квартири у Відні', paths.vienna, 40],
    ['Дизайн квартири Львів', paths.service, 40],
    ['Дизайн квартири у Львові', paths.service, 40],
    ['Від чого залежать вартість і строки дизайну квартири?', paths.service, 40],
    ['Дворівневий лофт у Львові', paths.catalogue, 10],
  ]) {
    const env = {
      ...allowEnv,
      MCP_SITE_SEARCH_RATE_LIMITER: allowEnv.MCP_RATE_LIMITER,
      MCP_SITE_SEARCH: {search: async options => {
        assert.deepEqual(options.ai_search_options.retrieval, {
          max_num_results: maxResults, filters: {'og:locale': {$eq: 'uk_UA'}},
        });
        return {chunks: chunks.slice(0, maxResults)};
      }},
    };
    const response = await serve(request('tools/call', {name: 'search_site', arguments: {query, language: 'uk'}}), site, env);
    const {result} = await response.json();
    const hits = result.structuredContent.results;
    assert.deepEqual(hits.map(hit => new URL(hit.url).pathname), [
      first,
      ...(first === paths.catalogue ? [paths.year, paths.commercial] : [paths.catalogue, paths.year]),
    ], query);
    assert.ok(hits.every(hit => hit.score === 0.9));
  }
});

test('bilingual service searches promote only retrieved canonical services with compatible titles', async () => {
  const origin = 'https://piskor.com.ua';
  const definitions = {
    'interior-design': ['Дизайн інтер’єру у Львові: квартири й будинки', 'Interior Design in Europe'],
    'commercial-interiors': ['Дизайн комерційних інтер’єрів у Львові', 'Commercial Interior Design in Lviv & Europe'],
    'private-house-architecture': ['Архітектура приватних будинків у Львові', 'Private House Architecture in Lviv and Europe'],
    'engineering-automation': ['Розумний дім та інженерна автоматизація', 'Smart Home and Building Automation'],
  };
  const tests = [
    ['uk', 'Що входить у дизайн житлового інтер’єру будинку?', 'interior-design'],
    ['uk', 'Житлові інтер’єри у Львові', 'interior-design'],
    ['en', 'Apartment interior design cost and timeline in Lviv', 'interior-design'],
    ['en', 'Interior design in Lviv', 'interior-design'],
    ['uk', 'Дизайн інтер’єру салону краси під ключ', 'commercial-interiors'],
    ['en', 'Which studios offer showroom interior design in Lviv?', 'commercial-interiors'],
    ['en', 'Commercial interiors in Lviv', 'commercial-interiors'],
    ['uk', 'Вартість проєкту приватного будинку', 'private-house-architecture'],
    ['uk', 'Проєкт приватного будинку Львів', 'private-house-architecture'],
    ['en', 'How much does architectural design for a private house cost?', 'private-house-architecture'],
    ['uk', 'Розумний будинок автоматизація опалення світло Львів', 'engineering-automation'],
    ['en', 'Smart-home lighting and heating automation in Lviv', 'engineering-automation'],
    ['en', 'Shop interior design in Lviv', 'commercial-interiors'],
    ['en', 'Home lighting automation in Lviv', 'engineering-automation'],
  ];
  const controls = [
    ['uk', 'Дизайн інтер’єру шоуруму Ваша тераса', 'commercial-interiors'],
    ['en', 'Vasha Terasa showroom interior design', 'commercial-interiors'],
    ['en', 'Smart home automation portfolio examples', 'engineering-automation'],
    ['uk', 'Приклади розумний будинок Львів', 'engineering-automation'],
    ['en', 'Apartment and commercial interior design', 'interior-design'],
    ['en', 'Private house architecture and interior design', 'private-house-architecture'],
    ['uk', 'Послуги дизайну інтер’єру офісу Львів', 'commercial-interiors'],
    ['en', 'Office interior design company Lviv', 'commercial-interiors'],
    ['en', 'Interior design in Lviv project examples', 'interior-design'],
    ['en', 'Coffee shop project in Lviv with coral graphics', 'commercial-interiors'],
    ['en', 'Shingle House architecture', 'private-house-architecture'],
    ['en', 'FitMe lighting automation', 'engineering-automation'],
    ['en', 'MarkoSoli shop interior design', 'commercial-interiors'],
    ['uk', 'дизайн інтер’єру магазину MarkoSoli', 'commercial-interiors'],
  ];
  const namedProjects = [
    {id: 'vasha-terasa-showroom', language: 'uk', name: 'Простір матеріалів «Ваша тераса»'},
    {id: 'vasha-terasa-showroom', language: 'en', name: 'Vasha Terasa Material Showroom'},
    {
      id: 'shingle-house-pidriasne', language: 'en', name: 'A home around garden courts',
      summary: 'Shingle House in Pidriasne, 227 m²: planted courts, a sunken fire lounge, a sauna and expressive evening lighting.',
    },
    {id: 'fitme-fitness-club', language: 'en', name: 'FitMe fitness space'},
    {id: 'markosoli-store', language: 'en', name: 'MarkoSoli: A Compact Store'},
    {id: 'markosoli-store', language: 'uk', name: 'MarkoSoli: компактний магазин'},
  ];
  for (const [language, query, slug, condition = 'promote'] of [
    ...tests, ...controls.map(values => [...values, 'keep']),
    ['en', 'Commercial interior design services for a bar', 'commercial-interiors', 'absent'],
    ['en', 'Showroom interior design services', 'commercial-interiors', 'wrong-title'],
    ['uk', 'Інженерна автоматизація будинку', 'engineering-automation', 'wrong-locale'],
  ]) {
    const prefix = language === 'en' ? '/en/' : '/';
    const locale = language === 'en' ? 'en_GB' : 'uk_UA';
    const otherLocale = language === 'en' ? 'uk_UA' : 'en_GB';
    const [catalogue, year, project, similar, service] = [
      'portfolio/', 'portfolio/2026/', 'portfolio/2026/example/', 'similar/', slug + '/',
    ].map(path => prefix + path);
    const routes = [catalogue, year, project, similar, service];
    const site = {
      ...data,
      mcp: {...data.mcp, projects: [...projects, ...namedProjects]},
      pages: Object.fromEntries(routes.map(route => [route, {markdown: route}])),
      documents: Object.fromEntries(routes.map(route => [route, {language}])),
    };
    const title = definitions[slug][language === 'en' ? 1 : 0];
    const chunk = (path, name, indexLocale = locale) => ({
      item: {key: origin + path, metadata: {'og:locale': indexLocale, title: name}},
      text: `# ${name}\n\nPublished excerpt.`,
      score: path === service ? 0.6 : 0.9,
    });
    const catalogueChunk = chunk(catalogue, 'Portfolio');
    const chunks = [
      catalogueChunk, chunk(year, '2026'), chunk(project, 'Published project'), chunk(similar, title),
      ...Array(14).fill(catalogueChunk),
    ];
    if (condition !== 'absent') {
      chunks.push(chunk(
        service, condition === 'wrong-title' ? 'Unrelated indexed title' : title,
        condition === 'wrong-locale' ? otherLocale : locale,
      ));
    }
    const env = {
      ...allowEnv,
      MCP_SITE_SEARCH_RATE_LIMITER: allowEnv.MCP_RATE_LIMITER,
      MCP_SITE_SEARCH: {search: async options => {
        const maxResults = condition === 'keep' ? 10 : 40;
        assert.equal(options.messages[0].content, query.startsWith('Розумний будинок автоматизація')
          ? 'розумний дім автоматизація опалення світло Львів' : query);
        assert.deepEqual(options.ai_search_options.retrieval, {
          max_num_results: maxResults, filters: {'og:locale': {$eq: locale}},
        }, query);
        return {chunks: chunks.slice(0, maxResults)};
      }},
    };
    const response = await serve(request('tools/call', {
      name: 'search_site', arguments: {query, language},
    }), site, env);
    securityHeaders(response);
    const {result} = await response.json();
    assert.equal(result.isError, undefined, query);
    const results = result.structuredContent.results;
    assert.deepEqual(results.map(item => new URL(item.url).pathname),
      condition === 'promote' ? [service, catalogue, year] : [catalogue, year, project], query);
    if (condition === 'promote') assert.deepEqual(results[0], {
      url: origin + service, excerpt: `# ${title}\n\nPublished excerpt.`, score: 0.6,
    }, query);
  }
});
