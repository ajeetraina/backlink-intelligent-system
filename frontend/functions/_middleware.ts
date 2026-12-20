/**
 * Protects private paths of the static dashboard:
 *   /data/private/*   (outreach drafts and other private snapshot files)
 *   /admin/*          (except /admin/login/)
 * Unauthenticated requests receive 401 (data) or a redirect to /admin/login/ (pages).
 */
import { COOKIE_NAME, getCookie, verifySession, type Env } from "./_lib/session";

interface Ctx {
  request: Request;
  env: Env;
  next: () => Promise<Response>;
}

function isProtected(pathname: string): boolean {
  if (pathname.startsWith("/data/private/") || pathname === "/data/private") return true;
  if (pathname.startsWith("/admin")) {
    return !(pathname === "/admin/login" || pathname.startsWith("/admin/login/"));
  }
  return false;
}

export const onRequest = async ({ request, env, next }: Ctx): Promise<Response> => {
  const url = new URL(request.url);
  // Normalise to defeat encoded-path tricks such as /data/%70rivate/.
  let pathname: string;
  try {
    pathname = decodeURIComponent(url.pathname).replace(/\/{2,}/g, "/").toLowerCase();
  } catch {
    return new Response("Bad request", { status: 400 });
  }

  if (isProtected(pathname)) {
    const ok = await verifySession(getCookie(request, COOKIE_NAME), env.SESSION_SECRET);
    if (!ok) {
      if (pathname.startsWith("/data/")) {
        return new Response(JSON.stringify({ error: "authentication required" }), {
          status: 401,
          headers: { "content-type": "application/json", "cache-control": "no-store" },
        });
      }
      return Response.redirect(new URL("/admin/login/", url).toString(), 302);
    }
    const res = await next();
    const out = new Response(res.body, res);
    out.headers.set("cache-control", "private, no-store");
    return out;
  }
  return next();
};
