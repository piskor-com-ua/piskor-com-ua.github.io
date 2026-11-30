export async function handle(request,index,env,cache,fetcher=fetch) {
  if (!['GET','HEAD'].includes(request.method) || request.headers.has('authorization')) return fetcher(request);
  const url=new URL(request.url), vals=url.searchParams.getAll('v');
  if (url.hostname!=='piskor.com.ua' || vals.length!==1 || !/^[a-f0-9]{12}$/.test(vals[0])) return fetcher(request);
  const lookup=url.pathname+'?v='+vals[0];
  if (!Object.hasOwn(index, lookup)) return fetcher(request);
  const object=index[lookup];
  if (typeof object !== 'string' || !/^[a-f0-9]{64}\.(?:avif|webp|png|svg|ico|woff2|js|css)$/.test(object)) return new Response('Retained asset unavailable',{status:503,headers:{'Cache-Control':'no-store'}});
  const key=new Request('https://piskor.com.ua/.well-known/retained-asset-cache'+url.pathname+'/'+object+url.search);
  const headers={'Cache-Control':'public, max-age=2678400, immutable','X-Retained-SHA256':object.slice(0,64),'ETag':'"'+object.slice(0,64)+'"'};
  let response, hit=false, failed=false;
  try { response=await cache.match(key); if (response && response.headers.get('X-Retained-SHA256')===object.slice(0,64)) hit=true; else response=null; } catch {failed=true;}
  if (!response) {
    try {
      const stored=await env.ASSETS.fetch(new Request('https://piskor.com.ua/'+object,{headers:{'Accept-Encoding':'identity'}}));
      if (!stored.ok) return new Response('Retained asset unavailable',{status:503,headers:{'Cache-Control':'no-store'}});
      const type=stored.headers.get('Content-Type'); if(type)headers['Content-Type']=type;
      const len=stored.headers.get('Content-Length'); if(len)headers['Content-Length']=len;
      response=new Response(stored.body,{status:200,headers});
      if (!failed) try {await cache.put(key,response.clone());} catch {failed=true;}
    } catch {return new Response('Retained asset unavailable',{status:503,headers:{'Cache-Control':'no-store'}});}
  }
  const h=new Headers(response.headers);h.set('X-Retained-Cache',failed?'UNAVAILABLE':hit?'HIT':'MISS'); if(failed)h.set('Cache-Control','no-store');
  const inm=request.headers.get('If-None-Match');
  if (inm && inm.split(',').some(x=>x.trim()==='*'||x.trim().replace(/^W\//,'')===h.get('ETag'))) return new Response(null,{status:304,headers:h});
  if (request.method==='HEAD')return new Response(null,{status:200,headers:h});
  // The platform may legally ignore Range and return the complete representation.
  return new Response(response.body,{status:200,headers:h});
}

export default { fetch: (request, env) => handle(request, RETAINED_ASSET_INDEX, env, caches.default) };
