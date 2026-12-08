import worker from '../output/search-site-dev/worker.mjs';

// Loopback transport keeps the Worker origin check active without a domain route.
export default {
  fetch(request, env, context) {
    const incoming = new URL(request.url);
    if (incoming.hostname !== '127.0.0.1' || incoming.pathname !== '/mcp') {
      return new Response(null, {status: 404});
    }
    const target = new URL('https://piskor.com.ua/mcp');
    target.search = incoming.search;
    return worker.fetch(new Request(target, request), env, context);
  },
};
