// The build prepends const RETAINED_ASSET_INDEX with the verified archive index.
export async function retainedAssetFetch(request, index, fetcher = fetch) {
  if (request.method !== 'GET' && request.method !== 'HEAD') return fetcher(request);
  if (request.headers.has('authorization')) return fetcher(request);
  const url = new URL(request.url);
  const values = url.searchParams.getAll('v');
  if (url.hostname !== 'piskor.com.ua' || values.length !== 1 || !/^[a-f0-9]{12}$/.test(values[0])) return fetcher(request);
  const key = url.pathname + '?v=' + values[0];
  const object = Object.hasOwn(index, key) ? index[key] : undefined;
  if (!object) return fetcher(request);
  if (!/^[a-f0-9]{64}\.(?:avif|woff2|js|css)$/.test(object)) return unavailable();
  const target = new URL('/retained-asset-objects/' + object, url.origin);
  target.search = url.search;
  try {
    const response = await fetcher(new Request(target, request));
    // A missing archive object must never fall back to different bytes at the
    // original path. A conditional response is valid for this exact object.
    return response.ok || response.status === 304 || response.status === 416 ? response : unavailable();
  } catch {
    return unavailable();
  }
}
function unavailable() {
  return new Response('Retained asset unavailable', {status: 503, headers: {'Cache-Control': 'no-store'}});
}
export default {fetch: request => retainedAssetFetch(request, RETAINED_ASSET_INDEX)};
