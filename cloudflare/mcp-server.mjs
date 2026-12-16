// Public, stateless JSON-only Streamable HTTP MCP. The optional site search queries
// a bound private index. The portfolio and contacts read the matching Pages artifact.
const MCP_ORIGIN = 'https://piskor.com.ua';
const MCP_CURRENT = '2026-07-28';
const MCP_LEGACY = '2025-11-25';
const MCP_VERSIONS = [MCP_CURRENT, MCP_LEGACY];
const MCP_BODY_LIMIT = 16 * 1024;
const MCP_RESULT_LIMIT = 256 * 1024;
const MCP_META_PREFIX = 'io.modelcontextprotocol/';
const mcpObject = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const mcpId = value => typeof value === 'string' || Number.isSafeInteger(value);

function mcpHeaders(data, type = 'application/json; charset=utf-8') {
  return new Headers({'Content-Type': type, 'Cache-Control': 'no-store',
    'Content-Signal': 'ai-input=yes, ai-train=no, search=yes',
    'X-Piskor-MCP-Version': data.revision});
}
function mcpResponse(data, status, body, extra = {}) {
  const headers = mcpHeaders(data);
  for (const [key, value] of Object.entries(extra)) headers.set(key, value);
  return new Response(body === undefined ? null : JSON.stringify(body), {status, headers});
}
function mcpError(data, id, code, message, status = 400, details, extra = {}) {
  return mcpResponse(data, status, {jsonrpc: '2.0', ...(mcpId(id) ? {id} : {}),
    error: {code, message, ...(details === undefined ? {} : {data: details})}}, extra);
}
function mcpResult(data, id, version, result) {
  const complete = version === MCP_CURRENT ? {...result, resultType: 'complete',
    _meta: {[MCP_META_PREFIX + 'serverInfo']: {...data.mcp.contract.serverInfo, version: data.mcp.contract.serverInfo.version + '+' + data.revision}}} : result;
  const body = {jsonrpc: '2.0', id, result: complete};
  if (new TextEncoder().encode(JSON.stringify(body)).byteLength > MCP_RESULT_LIMIT) {
    return mcpError(data, id, -32603, 'Published result exceeds the response limit.', 500);
  }
  return mcpResponse(data, 200, body);
}
async function mcpReadBody(request) {
  const length = request.headers.get('Content-Length');
  if (length !== null && (!/^\d+$/.test(length) || Number(length) > MCP_BODY_LIMIT)) {
    // Do not buffer a declared oversized body, including a misleading stream.
    request.body?.cancel().catch(() => {});
    throw 413;
  }
  if (!request.body) throw 400;
  const reader = request.body.getReader();
  const chunks = [];
  let size = 0;
  try {
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > MCP_BODY_LIMIT) {
        reader.cancel().catch(() => {});
        throw 413;
      }
      chunks.push(value);
    }
    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
    return JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes));
  } finally { reader.releaseLock(); }
}
function mcpHeaderName(value) {
  if (value === null || /[^\x20-\x7e]/.test(value)) return null;
  if (value.startsWith('=?base64?') && value.endsWith('?=')) {
    const encoded = value.slice(9, -2);
    if (!/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(encoded)) return null;
    try {
      return new TextDecoder('utf-8', {fatal: true}).decode(Uint8Array.from(atob(encoded), char => char.charCodeAt(0)));
    } catch { return null; }
  }
  return value;
}
function mcpArgumentError(input, schema) {
  if (Object.keys(input).some(key => !Object.hasOwn(schema.properties, key))) {
    return 'Unknown tool argument. Use only the fields documented by tools/list.';
  }
  const missing = (schema.required || []).find(key => !Object.hasOwn(input, key));
  if (missing) return `Provide the required ${missing} argument.`;
  for (const [key, value] of Object.entries(input)) {
    const rule = schema.properties[key];
    if (rule.type === 'string' && typeof value !== 'string') return `${key} must be a string.`;
    if (rule.type === 'integer' && !Number.isSafeInteger(value)) return `${key} must be an integer.`;
    if (rule.maxLength !== undefined && Array.from(value).length > rule.maxLength) return `${key} must contain at most ${rule.maxLength} characters.`;
    if (rule.enum && !rule.enum.includes(value)) return `${key} must be one of: ${rule.enum.join(', ')}.`;
    if (rule.minimum !== undefined && value < rule.minimum) return `${key} must be at least ${rule.minimum}.`;
    if (rule.maximum !== undefined && value > rule.maximum) return `${key} must be at most ${rule.maximum}.`;
    if (rule.pattern && !new RegExp(rule.pattern).test(value)) return `${key} must match the format documented by tools/list.`;
  }
  return null;
}
function mcpRunTool(mcp, name, input) {
  const language = input.language || 'uk';
  if (name === 'get_contact_options') return {contacts: mcp.contacts};
  if (name === 'get_project_details') {
    const project = mcp.projects.find(p => p.id === input.project_id && p.language === language);
    return project || null;
  }
  const text = value => value.toLocaleLowerCase().normalize('NFKC').replace(/[’‘]/g, "'");
  const terms = text(input.query || '').split(/\s+/).filter(Boolean);
  const projects = mcp.projects.filter(project => {
    if (project.language !== language || (input.year !== undefined && input.year !== project.year)) return false;
    if (!terms.length) return true;
    const haystack = text([project.name, project.summary, project.label,
      ...project.facts.map(f => f.value), ...project.sections.map(s => s.text)].join(' '));
    return terms.every(term => haystack.includes(term));
  });
  return {total: projects.length, projects: projects.slice(0, input.limit ?? 10)
    .map(({id, name, url, year, summary, label}) => ({id, name, url, year, summary, label}))};
}

function mcpSearchWords(value) {
  return typeof value === 'string'
    ? value.normalize('NFKC').toLowerCase().replace(/[’‘ʼ]/g, "'").match(/[\p{L}\p{N}']+/gu) ?? []
    : [];
}

function mcpApartmentCity(word) {
  if (/^льв(?:ів|ова|ову|овом|ові)$/u.test(word)) return 'львів';
  if (/^від(?:ень|ня|ню|нем|ні)$/u.test(word)) return 'відень';
  return null;
}

function mcpApartmentIntent(words) {
  if (words.some(word => /^дизайн(?:у|ом|і)?$/u.test(word)) &&
      words.some(word => /^квартир[аиуі]?$/u.test(word)) &&
      words.some(word => /^(?:вартіст|цін[аиуі]|строк|термін|триваліст|кошту)/u.test(word))) {
    return {service: true, city: words.map(mcpApartmentCity).find(Boolean)};
  }

  const cities = new Set(words.map(mcpApartmentCity).filter(Boolean));
  const austrianCapital = /(?:^| )столиц(?:я|і|ю|ею) австрі(?:я|ї|ю|єю)(?: |$)/u.test(words.join(' '));
  if (austrianCapital && words.some(word => /^квартир[а-яіїєґ]*$/u.test(word)) &&
      [...cities].every(city => city === 'відень')) {
    return {service: false, city: 'відень'};
  }

  const short = words.join(' ').match(/^(дизайн|інтер'єр) (?:інтер'єру )?квартир[аиуі]?(?: (?:(?:у|в|з|зі|із) )?([а-яіїєґ]+))?$/u);
  if (!short) return null;
  const city = short[2] ? mcpApartmentCity(short[2]) : null;
  const service = short[1] === 'дизайн';
  return city || (service && !short[2]) ? {service, city} : null;
}

const MCP_SEARCH_INTENTS = {
  uk: {
    examples: /^(?:кейс|портфоліо|приклад|реалізован|реконструкц|проєктів|проекти|проєкти)/u,
    design: /^дизайн/u,
    interior: /^інтер'єр/u,
    residential: /^(?:житлов|квартир|будин)/u,
    residentialLabel: /^житлов/u,
    commercial: /^(?:комерційн|ресторан|кав'ярн|кафе|бар(?:и|у|ів)?$|магазин|шоурум|салон|ритейл)/u,
    commercialLabel: /^комерційн/u,
    architecture: /^(?:архітектур|архітектор|про[єе]ктув)/u,
    house: /^(?:будин|котедж|особняк|вілл)/u,
    project: /^про[єе]кт/u,
    commissioning: /^(?:приватн|вартіст|цін|кошту|замов|строк|термін)/u,
    smartHome: /(?:^| )розумн\p{L}* (?:дім|дом\p{L}+|будин\p{L}+)(?: |$)/u,
    automation: /^(?:автоматиз|knx$)/u,
    buildingSystems: /^(?:інженерн|будин|дім$|дом\p{L}*|освітлен|світл|опален|клімат|вентиляц|безпек|штор|жалюз)/u,
    titles: {
      'interior-design': /^дизайн інтер'єр/u,
      'commercial-interiors': /^дизайн комерційн/u,
      'private-house-architecture': /^архітектура приватних будинків/u,
      'engineering-automation': /(?:розумний дім|інженерна автоматизація)/u,
    },
  },
  en: {
    examples: /^(?:cases?|portfolios?|examples?|completed|realised|realized|renovations?|reconstruction|projects)$/u,
    design: /^design(?:s|ers?)?$/u,
    interior: /^interiors?$/u,
    residential: /^(?:residential|apartments?|flats?|homes?|houses?)$/u,
    residentialLabel: /^residential$/u,
    commercial: /^(?:commercial|restaurants?|cafés?|cafes?|bars?|retail|shops?|stores?|showrooms?|salons?)$/u,
    commercialLabel: /^commercial$/u,
    architecture: /^(?:architecture|architectural|plans?|planning|blueprints?)$/u,
    house: /^(?:homes?|houses?|cottages?|villas?)$/u,
    project: /^projects?$/u,
    commissioning: /^(?:custom|private|costs?|fees?|prices?|pricing|quotes?|commission|hire|services?|timeline)$/u,
    smartHome: /(?:^| )smart (?:homes?|buildings?)(?: |$)/u,
    automation: /^(?:automation|automated?|automating|knx)$/u,
    buildingSystems: /^(?:engineering|buildings?|homes?|lighting|lights?|heating|climate|ventilation|hvac|security|curtains?|blinds?)$/u,
    titles: {
      'interior-design': /^(?:residential )?interior design/u,
      'commercial-interiors': /^commercial interior design/u,
      'private-house-architecture': /^private house architecture/u,
      'engineering-automation': /(?:smart home|building automation)/u,
    },
  },
};

function mcpNamesProject(text, language, projects) {
  const query = ' ' + text + ' ';
  const mentions = words => query.includes(' ' + words.join(' ') + ' ');
  return projects.some(project => {
    if (project.language !== language) return false;
    const quotedNames = Array.from(project.name.matchAll(/[«“"]([^»”"]+)[»”"]/gu), match => match[1]);
    if ([project.name, project.id, ...quotedNames].some(value => {
      const name = mcpSearchWords(value);
      return name.length > 1 && mentions(name);
    })) return true;

    // Keep abbreviated names only when two public fields support the alias.
    const idWords = mcpSearchWords(project.id);
    const summaryName = mcpSearchWords(project.summary?.match(/^\p{Lu}[\p{L}\p{N}]+ \p{Lu}[\p{L}\p{N}]+/u)?.[0]);
    if (summaryName.length === 2 && summaryName.every((word, index) => word === idWords[index]) &&
        mentions(summaryName)) return true;

    return (project.name.match(/[\p{L}\p{N}]+/gu) ?? []).some(token => {
      const brand = mcpSearchWords(token);
      return /\p{Ll}\p{Lu}|^\p{Lu}{4,}$/u.test(token) && idWords.includes(brand[0]) && mentions(brand);
    });
  });
}

function mcpServiceIntent(words, language, projects) {
  const vocabulary = MCP_SEARCH_INTENTS[language];
  const contains = pattern => words.some(word => pattern.test(word));
  if (contains(vocabulary.examples)) return null;

  const text = words.join(' ');
  const interior = contains(vocabulary.interior);
  const design = contains(vocabulary.design);
  const residential = contains(vocabulary.residentialLabel) || (design && contains(vocabulary.residential));
  const lvivInteriorDesign = language === 'en' && /^interior design (?:in )?lviv$/u.test(text);
  const commissioning = contains(vocabulary.commissioning);
  const houseDesign = contains(vocabulary.architecture) ||
    (!interior && commissioning && (design || contains(vocabulary.project)));
  const automation = vocabulary.smartHome.test(text) ||
    (contains(vocabulary.automation) && contains(vocabulary.buildingSystems));
  const services = [
    (lvivInteriorDesign || (interior && residential)) && 'interior-design',
    interior && (contains(vocabulary.commercialLabel) || (design && contains(vocabulary.commercial))) && 'commercial-interiors',
    houseDesign && contains(vocabulary.house) && 'private-house-architecture',
    automation && 'engineering-automation',
  ].filter(Boolean);
  if (services.length !== 1 || mcpNamesProject(text, language, projects)) return null;

  const [service] = services;
  return {
    service,
    path: (language === 'en' ? '/en/' : '/') + service + '/',
    title: vocabulary.titles[service],
  };
}

function mcpApartmentPriority({service, city}, pathname, metadata) {
  const title = mcpSearchWords(metadata?.title);
  const description = mcpSearchWords(metadata?.description);
  const matchesCity = word => mcpApartmentCity(word) === city;
  const isService = pathname === '/interior-design/' &&
    title.includes('дизайн') && title.some(word => word.startsWith("інтер'єр")) &&
    title.some(word => /^(?:квартир|житлов)/u.test(word));
  if (service && isService && (!city || title.some(matchesCity))) return 2;
  if (city && /^\/portfolio\/\d{4}\/[^/]+\/$/u.test(pathname) &&
      [title, description].some(words => words.some(matchesCity) &&
        words.some(word => word.startsWith('квартир')))) return 1;
  return 0;
}

async function mcpSearchSite(binding, data, {query, language}) {
  const locale = language === 'uk' ? 'uk_UA' : 'en_GB';
  const words = mcpSearchWords(query);
  const apartment = language === 'uk' ? mcpApartmentIntent(words) : null;
  const service = apartment ? null : mcpServiceIntent(words, language, data.mcp.projects);
  const searchQuery = language === 'uk' && service?.service === 'engineering-automation'
    ? query.trim().replace(/(?<!\p{L})розумний\s+будинок(?!\p{L})/giu, 'розумний дім')
    : query.trim();
  // A recognised intent can match repeated catalogue excerpts before the intended page.
  const maxResults = apartment || service ? 40 : 10;
  let deadline;
  try {
    const timeout = new Promise((_, reject) => {
      deadline = setTimeout(() => reject(new Error('Site search timed out')), 8000);
    });
    const response = await Promise.race([timeout, binding.search({
      messages: [{role: 'user', content: searchQuery}],
      ai_search_options: {
        retrieval: {max_num_results: maxResults, filters: {'og:locale': {$eq: locale}}},
        cache: {enabled: false},
      },
    })]);
    if (!Array.isArray(response?.chunks)) throw new Error('Invalid site search response');

    const results = new Map();
    let preferredUrl;
    let bestPriority = 0;
    for (const chunk of response.chunks.slice(0, maxResults)) {
      const key = chunk?.item?.key;
      if (typeof key !== 'string' || typeof chunk.text !== 'string' ||
          !Number.isFinite(chunk.score) || chunk.score < 0 || chunk.score > 1) continue;
      const url = URL.parse(key);
      if (!url || url.href !== key || url.origin !== MCP_ORIGIN || url.username || url.password ||
          url.search || url.hash || results.has(key)) continue;
      const page = data.pages?.[url.pathname];
      const indexedLocale = chunk.item.metadata?.['og:locale'];
      if (data.documents?.[page?.markdown]?.language !== language ||
          indexedLocale !== locale) continue;
      const excerpt = Array.from(chunk.text.trim()).slice(0, 600).join('');
      if (!excerpt) continue;
      results.set(key, {url: key, excerpt, score: chunk.score});
      if (!apartment && !service && results.size === 3) break;
      const metadata = chunk.item.metadata;
      const matchesService = service && url.pathname === service.path &&
        service.title.test(mcpSearchWords(metadata.title).join(' '));
      const priority = apartment ? mcpApartmentPriority(apartment, url.pathname, metadata) : Number(Boolean(matchesService));
      if (priority > bestPriority) {
        bestPriority = priority;
        preferredUrl = key;
      }
    }
    if (!preferredUrl) return {results: [...results.values()].slice(0, 3)};
    const preferred = results.get(preferredUrl);
    results.delete(preferredUrl);
    return {results: [preferred, ...results.values()].slice(0, 3)};
  } finally {
    clearTimeout(deadline);
  }
}

function mcpAcceptsJson(request) {
  const accepted = new Set();
  for (const item of (request.headers.get('Accept') || '').split(',')) {
    const [type, ...parameters] = item.trim().toLowerCase().split(';');
    const quality = parameters.filter(parameter => parameter.trim().startsWith('q='));
    if (quality.length > 1) return false;
    const q = quality.length ? quality[0].trim().slice(2) : '1';
    if (!/^(?:0(?:\.[0-9]{0,3})?|1(?:\.0{0,3})?)$/.test(q)) return false;
    if (Number(q) > 0) accepted.add(type.trim());
  }
  return accepted.has('application/json') && accepted.has('text/event-stream');
}

// CF-Connecting-IP is supplied by Cloudflare on the public route. Missing IPs
// deliberately share a separate fallback; never use client-controlled forwarding headers.
function mcpClientKey(request) {
  const ip = request.headers.get('CF-Connecting-IP');
  return ip && ip.length <= 45 && /^[0-9a-fA-F:.]+$/.test(ip) ? ip.toLowerCase() : 'missing';
}
async function mcpLimit(binding, key) {
  if (typeof binding?.limit !== 'function') throw new Error('Unavailable limiter');
  const result = await binding.limit({key});
  if (!mcpObject(result) || typeof result.success !== 'boolean') throw new Error('Invalid limiter result');
  return result.success;
}
function mcpLimitEvent(scope, outcome) {
  // No request, URL, address, body, or credential is written by application code.
  console.log(JSON.stringify({event: 'mcp_limit', scope, outcome}));
}

export async function handleMcp(request, data, env = {}) {
  // Keep old Markdown fixtures and unrelated routes byte-for-byte compatible.
  if (!data.mcp) return null;
  const url = new URL(request.url);
  const hasQuery = url.href.split('#', 1)[0].includes('?');
  const publication = !hasQuery && Object.hasOwn(data.mcp.publications, url.pathname)
    ? data.mcp.publications[url.pathname] : null;
  if (url.pathname !== '/mcp' && !publication) return null;
  if (url.origin !== MCP_ORIGIN) return mcpError(data, undefined, -32600, 'Production origin required.', 403);
  if (url.pathname === '/mcp' && request.method === 'POST') {
    let allowed;
    try { allowed = await mcpLimit(env.MCP_EARLY_RATE_LIMITER, 'mcp:post:v1:' + mcpClientKey(request)); }
    catch {
      // Cloudflare may attach the request URL to a custom event. Do not emit
      // events for any query-bearing request, even before platform redaction.
      if (!hasQuery) mcpLimitEvent('post', 'unavailable');
      return mcpError(data, undefined, -32603, 'Request limiting is temporarily unavailable.', 503);
    }
    if (!allowed) {
      if (!hasQuery) mcpLimitEvent('post', 'denied');
      return mcpError(data, undefined, -42901, 'Request rate limit exceeded. Retry after 60 seconds.', 429, undefined, {'Retry-After': '60'});
    }
  }
  const origin = request.headers.get('Origin');
  const publicCard = publication && url.pathname === '/.well-known/mcp/server-card.json';
  if (!publicCard && origin !== null && origin !== MCP_ORIGIN) return mcpError(data, undefined, -32600, 'Origin is not allowed.', 403);
  if (publication) {
    if (!['GET', 'HEAD'].includes(request.method)) return mcpResponse(data, 405, undefined, {Allow: 'GET, HEAD'});
    const headers = mcpHeaders(data, publication.contentType);
    headers.set('Content-Length', String(new TextEncoder().encode(publication.body).byteLength));
    // SEP-2127 requires public cross-origin retrieval of the Server Card, without credentials.
    if (url.pathname === '/.well-known/mcp/server-card.json') headers.set('Access-Control-Allow-Origin', '*');
    return new Response(request.method === 'HEAD' ? null : publication.body, {headers});
  }
  if (hasQuery) return mcpError(data, undefined, -32600, 'The MCP endpoint does not accept a query.');
  if (request.method === 'OPTIONS') {
    const allowed = ['accept', 'content-type', 'mcp-protocol-version', 'mcp-method', 'mcp-name'];
    const requested = (request.headers.get('Access-Control-Request-Headers') || '').split(',').map(x => x.trim().toLowerCase()).filter(Boolean);
    if (origin !== MCP_ORIGIN || request.headers.get('Access-Control-Request-Method') !== 'POST' || requested.some(x => !allowed.includes(x))) {
      return mcpError(data, undefined, -32600, 'Only a same-origin POST preflight is supported.');
    }
    return mcpResponse(data, 204, undefined, {'Access-Control-Allow-Origin': MCP_ORIGIN,
      'Access-Control-Allow-Methods': 'POST', 'Access-Control-Allow-Headers': allowed.join(', '), Vary: 'Origin'});
  }
  if (request.method !== 'POST') return mcpResponse(data, 405, undefined, {Allow: 'POST, OPTIONS'});
  if (request.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase() !== 'application/json') {
    return mcpError(data, undefined, -32600, 'Content-Type must be application/json.', 415);
  }
  if (!mcpAcceptsJson(request)) return mcpError(data, undefined, -32600, 'Accept must include application/json and text/event-stream.', 406);
  let message;
  try { message = await mcpReadBody(request); }
  catch (error) { return mcpError(data, undefined, error === 413 ? -32600 : -32700,
    error === 413 ? 'Request body exceeds 16 KiB.' : 'Invalid UTF-8 JSON body.', error === 413 ? 413 : 400); }
  if (!mcpObject(message) || message.jsonrpc !== '2.0' || typeof message.method !== 'string' ||
      (Object.hasOwn(message, 'id') && !mcpId(message.id)) ||
      (message.params !== undefined && !mcpObject(message.params)) ||
      Object.keys(message).some(key => !['jsonrpc', 'id', 'method', 'params'].includes(key))) {
    return mcpError(data, undefined, -32600, 'Expected one JSON-RPC request or notification.');
  }
  const {id, method} = message;
  const params = message.params || {};
  const headerVersion = request.headers.get('MCP-Protocol-Version');
  const meta = params._meta;
  const bodyVersion = mcpObject(meta) ? meta[MCP_META_PREFIX + 'protocolVersion'] : undefined;
  // Legacy initialize is the only handshake and may omit its HTTP version header.
  const version = method === 'initialize' && !bodyVersion ? params.protocolVersion : (headerVersion || bodyVersion);
  if (headerVersion && bodyVersion && headerVersion !== bodyVersion) return mcpError(data, id, -32020, 'Protocol version header/body mismatch.');
  if (!MCP_VERSIONS.includes(version)) {
    if (!version) return mcpError(data, id, -32020, 'MCP-Protocol-Version header is required.');
    return mcpError(data, id, -32022, 'Unsupported protocol version.', 400, {requested: String(version), supported: MCP_VERSIONS});
  }
  if (version === MCP_CURRENT) {
    const methodHeader = request.headers.get('Mcp-Method');
    if (!headerVersion || headerVersion !== bodyVersion || methodHeader !== method || /[^\x20-\x7e]/.test(methodHeader || '')) {
      return mcpError(data, id, -32020, 'Required metadata headers are missing or do not match the request.');
    }
    if (!mcpObject(meta) || !mcpObject(meta[MCP_META_PREFIX + 'clientCapabilities'])) {
      return mcpError(data, id, -32602, 'Per-request clientCapabilities metadata must be an object.');
    }
    const clientInfo = meta[MCP_META_PREFIX + 'clientInfo'];
    if (clientInfo !== undefined && (!mcpObject(clientInfo) || typeof clientInfo.name !== 'string' || typeof clientInfo.version !== 'string')) {
      return mcpError(data, id, -32602, 'Invalid clientInfo metadata.');
    }
    if (['tools/call', 'prompts/get', 'resources/read'].includes(method)) {
      const expected = method === 'resources/read' ? params.uri : params.name;
      if (typeof expected !== 'string' || mcpHeaderName(request.headers.get('Mcp-Name')) !== expected) {
        return mcpError(data, id, -32020, 'Mcp-Name header is missing, malformed or does not match the request.');
      }
    }
  } else if (method !== 'initialize' && headerVersion !== MCP_LEGACY) {
    return mcpError(data, id, -32020, 'Legacy requests after initialize require MCP-Protocol-Version.');
  }
  if (!Object.hasOwn(message, 'id')) {
    if (version === MCP_LEGACY && method === 'notifications/initialized') return mcpResponse(data, 202);
    return mcpError(data, undefined, -32601, 'Unsupported notification.', 400);
  }
  const invalidParams = () => mcpError(data, id, -32602, 'Parameters do not match the documented schema.');
  const only = fields => Object.keys(params).every(key => key === '_meta' || fields.includes(key));
  if (method === 'initialize' && version === MCP_LEGACY) {
    if ((headerVersion && headerVersion !== MCP_LEGACY) || !only(['protocolVersion', 'capabilities', 'clientInfo']) ||
        params.protocolVersion !== MCP_LEGACY || !mcpObject(params.capabilities) || !mcpObject(params.clientInfo) ||
        typeof params.clientInfo.name !== 'string' || typeof params.clientInfo.version !== 'string') return invalidParams();
    return mcpResult(data, id, version, {protocolVersion: MCP_LEGACY, capabilities: {tools: {}},
      serverInfo: {...data.mcp.contract.serverInfo, version: data.mcp.contract.serverInfo.version + '+' + data.revision}});
  }
  if (method === 'server/discover' && version === MCP_CURRENT) {
    if (!only([])) return invalidParams();
    return mcpResult(data, id, version, {supportedVersions: MCP_VERSIONS, capabilities: {tools: {}}, ttlMs: 0, cacheScope: 'public'});
  }
  if (method === 'ping' && version === MCP_LEGACY) {
    if (!only([])) return invalidParams();
    return mcpResult(data, id, version, {});
  }
  const {tools, siteSearchTool} = data.mcp.contract;
  const siteSearch = typeof env.MCP_SITE_SEARCH?.search === 'function' ? siteSearchTool : undefined;
  if (method === 'tools/list') {
    // The bounded catalog has no pagination cursor or continuation state.
    if (!only(['cursor']) || params.cursor !== undefined) return invalidParams();
    return mcpResult(data, id, version, {tools: siteSearch ? [...tools, siteSearch] : tools,
      ...(version === MCP_CURRENT ? {ttlMs: 0, cacheScope: 'public'} : {})});
  }
  if (method === 'tools/call') {
    if (!only(['name', 'arguments']) || typeof params.name !== 'string') return invalidParams();
    const usesSiteSearch = siteSearch?.name === params.name;
    const tool = usesSiteSearch ? siteSearch : tools.find(tool => tool.name === params.name);
    if (!tool) return mcpError(data, id, -32602, 'Unknown tool name.');
    const input = params.arguments === undefined ? {} : params.arguments;
    if (!mcpObject(input)) return invalidParams();
    const argumentError = mcpArgumentError(input, tool.inputSchema);
    if (argumentError) return mcpResult(data, id, version, {isError: true,
      content: [{type: 'text', text: argumentError}]});
    // A separate per-client budget limits actual tool execution, per location.
    const scope = usesSiteSearch ? 'search_site' : 'tools';
    const limiter = usesSiteSearch ? env.MCP_SITE_SEARCH_RATE_LIMITER : env.MCP_RATE_LIMITER;
    const key = (usesSiteSearch ? 'mcp:search-site:v1:' : 'mcp:tools:v2:') + mcpClientKey(request);
    let allowed;
    try { allowed = await mcpLimit(limiter, key); }
    catch {
      mcpLimitEvent(scope, 'unavailable');
      return mcpError(data, id, -32603, 'Tool invocation limiting is temporarily unavailable.', 503);
    }
    if (!allowed) {
      mcpLimitEvent(scope, 'denied');
      return mcpError(data, id, -42901, 'Tool invocation rate limit exceeded. Retry after 60 seconds.',
        429, undefined, {'Retry-After': '60'});
    }
    let value;
    if (usesSiteSearch) {
      try { value = await mcpSearchSite(env.MCP_SITE_SEARCH, data, input); }
      catch {
        return mcpResult(data, id, version, {isError: true,
          content: [{type: 'text', text: 'Site search is temporarily unavailable.'}]});
      }
    } else {
      value = mcpRunTool(data.mcp, tool.name, input);
    }
    if (value === null) return mcpResult(data, id, version, {isError: true,
      content: [{type: 'text', text: 'Project not found in the selected language.'}]});
    return mcpResult(data, id, version, {content: [{type: 'text', text: JSON.stringify(value)}], structuredContent: value});
  }
  return mcpError(data, id, -32601, 'Method not found.', version === MCP_CURRENT ? 404 : 200);
}
