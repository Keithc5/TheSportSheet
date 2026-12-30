// Read-only R2 proxy. The bucket remains private; only known public snapshots are exposed.
const FILE = /^\/snapshots\/[a-f0-9]{64}\/(events\.json|competitions\.json|data-health\.json|score-version\.json)$/;
export async function read(request, env) {
  const path = new URL(request.url).pathname;
  const allowed = path === "/current.json" || FILE.test(path);
  const headers = {"Access-Control-Allow-Origin":"*", "X-Content-Type-Options":"nosniff"};
  if (!allowed) return new Response("Not found", {status:404,headers});
  if (request.method === "OPTIONS") {
    return new Response(null,{status:204,headers:{...headers,"Access-Control-Allow-Methods":"GET, HEAD, OPTIONS","Access-Control-Allow-Headers":"If-None-Match","Access-Control-Max-Age":"3600"}});
  }
  if (!["GET","HEAD"].includes(request.method)) return new Response("Method not allowed",{status:405,headers});
  const obj = request.method === "HEAD" ? await env.SPORT_DATA.head(path.slice(1)) : await env.SPORT_DATA.get(path.slice(1));
  if (!obj) return new Response("Not found",{status:404,headers:{...headers,"Cache-Control":"no-store"}});
  const output = new Headers({...headers,"Content-Type":"application/json; charset=utf-8",
    "Cache-Control":path === "/current.json" ? "no-store" : "public, max-age=31536000, immutable",
    "ETag":obj.httpEtag,"Access-Control-Expose-Headers":"ETag"});
  if (request.headers.get("If-None-Match") === obj.httpEtag) return new Response(null,{status:304,headers:output});
  return new Response(request.method==="HEAD" ? null : obj.body,{headers:output});
}
export default {fetch:read};
