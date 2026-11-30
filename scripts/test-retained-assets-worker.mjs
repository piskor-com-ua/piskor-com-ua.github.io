import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {handle} from '../cloudflare/retained-assets-worker.mjs';

class Cache {
  constructor() { this.items = new Map(); }
  async match(key) { return this.items.get(key.url)?.clone(); }
  async put(key, value) { this.items.set(key.url, value.clone()); }
}
const body = Buffer.from('historical bytes');
const digest = crypto.createHash('sha256').update(body).digest('hex');
const object = digest + '.avif';
const route = '/assets/a.avif?v=' + digest.slice(0, 12);
const index = {[route]: object, ['/assets/b.avif?v=' + digest.slice(0, 12)]: object};
const request = (url = route, init) => new Request('https://piskor.com.ua' + url, init);
const env = {ASSETS: {fetch: async () => new Response(body, {headers: {'Content-Type': 'image/avif'}})}};

test('exact historical bytes are cached with separate path and query keys', async () => {
  const cache = new Cache();
  for (const url of [route, route + '&width=2', route.replace('/a.', '/b.')]) {
    const miss = await handle(request(url), index, env, cache);
    assert.equal(miss.headers.get('X-Retained-Cache'), 'MISS');
    assert.match(miss.headers.get('Cache-Control'), /2678400/);
    assert.deepEqual(Buffer.from(await miss.arrayBuffer()), body);
    const hit = await handle(request(url), index, env, cache);
    assert.equal(hit.headers.get('X-Retained-Cache'), 'HIT');
    assert.deepEqual(Buffer.from(await hit.arrayBuffer()), body);
  }
  assert.equal(cache.items.size, 3);
});

test('purging a retained path prefix leaves a neighboring path intact', async () => {
  const cache = new Cache();
  const neighbor = route.replace('/a.', '/b.');
  for (const url of [route, route + '&width=2', neighbor]) await handle(request(url), index, env, cache);
  const prefix = 'https://piskor.com.ua/.well-known/retained-asset-cache/assets/a.avif/';
  for (const key of cache.items.keys()) if (key.startsWith(prefix)) cache.items.delete(key);
  assert.equal((await handle(request(route), index, env, cache)).headers.get('X-Retained-Cache'), 'MISS');
  assert.equal((await handle(request(route + '&width=2'), index, env, cache)).headers.get('X-Retained-Cache'), 'MISS');
  assert.equal((await handle(request(neighbor), index, env, cache)).headers.get('X-Retained-Cache'), 'HIT');
});

test('HEAD, conditional requests, missing data and cache errors are safe', async () => {
  const cache = new Cache();
  const head = await handle(request(route, {method:'HEAD'}), index, env, cache);
  assert.equal((await head.arrayBuffer()).byteLength, 0);
  const conditional = await handle(request(route, {headers:{'If-None-Match':head.headers.get('ETag')}}), index, env, cache);
  assert.equal(conditional.status, 304);
  const missing = await handle(request(route + '&other=1'), index, {ASSETS:{fetch:async()=>new Response('',{status:404})}}, cache);
  assert.equal(missing.status, 503);
  assert.equal(missing.headers.get('cache-control'), 'no-store');
  const failedCache = {match:async()=>{throw Error('offline')}};
  const safe = await handle(request(), index, env, failedCache);
  assert.equal(safe.headers.get('cache-control'), 'no-store');
  assert.deepEqual(Buffer.from(await safe.arrayBuffer()), body);
  const malformed = await handle(request(), {[route]:'bad'}, env, cache);
  assert.equal(malformed.status, 503);
});

test('unknown, authorized and non-GET requests pass through', async () => {
  for (const req of [request('/assets/unknown.avif?v=aaaaaaaaaaaa'), request(route,{headers:{Authorization:'Bearer test'}}), request(route,{method:'POST'}), request(route+'&v=aaaaaaaaaaaa')]) {
    let observed;
    await handle(req, index, env, new Cache(), async r=>{observed=r; return new Response('pass');});
    assert.equal(observed, req);
  }
});

test('all recovered URLs return their verified original bytes', {skip: !process.env.PISKOR_RETAINED_EVIDENCE}, async () => {
  const root = process.env.PISKOR_RETAINED_EVIDENCE;
  const historical = JSON.parse(fs.readFileSync(new URL('../cloudflare/retained-asset-index.json', import.meta.url)));
  const assets = {ASSETS:{fetch:async req=>new Response(fs.readFileSync(path.join(root, new URL(req.url).pathname)) )}};
  const cache = new Cache();
  for (const [url, name] of Object.entries(historical)) {
    const result = await handle(request(url), historical, assets, cache);
    assert.equal(result.status, 200, url);
    assert.equal(crypto.createHash('sha256').update(Buffer.from(await result.arrayBuffer())).digest('hex'), name.slice(0,64), url);
  }
  assert.equal(Object.keys(historical).length, 2853);
});

test('historical video supports single byte ranges and validators', async () => {
  const video = Buffer.from('0123456789');
  const hash = crypto.createHash('sha256').update(video).digest('hex');
  const key = '/assets/movie.mp4?v=' + hash.slice(0, 12);
  const videos = {[key]: hash + '.mp4'};
  const binding = {ASSETS:{fetch:async()=>new Response(video,{headers:{'Content-Type':'video/mp4'}})}};
  const lengths = {[hash+'.mp4']:video.length};
  const cache = new Cache();
  for (const [range, status, expected, contentRange] of [
    ['bytes=2-5',206,'2345','bytes 2-5/10'], ['bytes=8-',206,'89','bytes 8-9/10'],
    ['bytes=-3',206,'789','bytes 7-9/10'], ['bytes=20-',416,'','bytes */10'],
    ['bytes=-0',416,'','bytes */10'], ['bytes=0-1,3-4',200,'0123456789',null]]) {
    const r = await handle(request(key,{headers:{Range:range}}), videos, binding, cache, fetch, lengths);
    assert.equal(r.status,status,range); assert.equal(await r.text(),expected,range);
    assert.equal(r.headers.get('Content-Range'),contentRange,range);
  }
  const r=await handle(request(key,{headers:{Range:'bytes=2-3','If-Range':'"old"'}}),videos,binding,cache);
  assert.equal(r.status,200);assert.equal(await r.text(),'0123456789');
});
