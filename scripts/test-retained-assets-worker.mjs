import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {retainedAssetFetch} from '../cloudflare/retained-assets-worker.mjs';
const bytes = Buffer.from('old asset');
const digest = crypto.createHash('sha256').update(bytes).digest('hex');
const url = 'https://piskor.com.ua/assets/example.avif?v=' + digest.slice(0, 12);
const index = {['/assets/example.avif?v=' + digest.slice(0, 12)]: digest + '.avif'};

test('historical request fetches the exact object, preserving query and request headers', async () => {
  let observed;
  const response = await retainedAssetFetch(new Request(url + '&width=2', {headers: {Range: 'bytes=0-3'}}), index, async request => {
    observed = request;
    return new Response(bytes.subarray(0, 4), {status: 206, headers: {'Content-Type': 'image/avif', 'Content-Range': 'bytes 0-3/9'}});
  });
  assert.equal(new URL(observed.url).pathname, '/retained-asset-objects/' + digest + '.avif');
  assert.equal(new URL(observed.url).search, new URL(url + '&width=2').search);
  assert.equal(observed.headers.get('range'), 'bytes=0-3');
  assert.equal(response.status, 206);
  assert.deepEqual(Buffer.from(await response.arrayBuffer()), bytes.subarray(0, 4));
});

test('new, unknown, duplicate-version and authorized requests pass through untouched', async () => {
  for (const [target, init] of [[url.replace(digest.slice(0, 12), 'aaaaaaaaaaaa'), {}],
    [url + '&v=aaaaaaaaaaaa', {}], [url, {headers: {Authorization: 'Bearer test'}}],
    [url, {method: 'POST'}], [url.replace('piskor.com.ua', 'elsewhere.test'), {}]]) {
    const request = new Request(target, init); let observed;
    const response = await retainedAssetFetch(request, index, async incoming => { observed = incoming; return new Response('original'); });
    assert.equal(observed, request);
    assert.equal(await response.text(), 'original');
  }
});

test('HEAD and 304 retain origin semantics; missing historical bytes fail closed', async () => {
  let observed;
  const head = await retainedAssetFetch(new Request(url, {method:'HEAD'}), index, async request => {observed=request;return new Response(null, {status:200});});
  assert.equal(observed.method, 'HEAD'); assert.equal((await head.arrayBuffer()).byteLength, 0);
  const notModified = await retainedAssetFetch(new Request(url), index, async () => new Response(null, {status:304}));
  assert.equal(notModified.status, 304);
  const unsatisfiable = await retainedAssetFetch(new Request(url), index, async () => new Response(null, {status:416}));
  assert.equal(unsatisfiable.status, 416);
  for (const fetcher of [async () => new Response('missing', {status:404}), async () => {throw new Error('offline');}]) {
    const failed = await retainedAssetFetch(new Request(url), index, fetcher);
    assert.equal(failed.status,503); assert.equal(failed.headers.get('cache-control'),'no-store');
  }
});

test('all indexed versions address verified staged objects when the evidence artifact is present', {skip: !process.env.PISKOR_RETAINED_EVIDENCE}, async () => {
  const root = process.env.PISKOR_RETAINED_EVIDENCE;
  const historical = JSON.parse(fs.readFileSync(new URL('../cloudflare/retained-asset-index.json', import.meta.url)));
  let matched = 0;
  for (const [url, object] of Object.entries(historical)) {
    const contents = fs.readFileSync(path.join(root, 'retained-asset-objects', object));
    assert.equal(crypto.createHash('sha256').update(contents).digest('hex'), object.slice(0, 64));
    const response = await retainedAssetFetch(new Request('https://piskor.com.ua' + url), historical, async request => {
      assert.equal(new URL(request.url).pathname, '/retained-asset-objects/' + object);
      return new Response(contents);
    });
    assert.deepEqual(Buffer.from(await response.arrayBuffer()), contents);
    matched++;
  }
  assert.equal(matched, 2853);
});
