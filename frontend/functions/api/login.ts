/**
 * POST /api/login  {"password": "..."}
 * Verifies against ADMIN_PASSWORD_HASH ("pbkdf2_sha256$..." from `bis hash-password`, preferred;
 * legacy "sha256:<hex>" accepted) or ADMIN_PASSWORD.
 * Rate limit: 5 failed attempts / 15 min per IP. Uses RATE_LIMIT_KV when bound,
 * otherwise a best-effort in-memory map (per isolate; not durable).
 */
import { createSession, json, sessionCookie, sha256Hex, timingSafeEqual, SESSION_TTL_SECONDS, type Env } from "../_lib/session";

const WINDOW_S = 15 * 60;
const MAX_FAILS = 5;
const memory = new Map<string, { count: number; reset: number }>();

async function getFails(env: Env, ip: string): Promise<number> {
  const now = Date.now() / 1000;
  if (env.RATE_LIMIT_KV) return Number((await env.RATE_LIMIT_KV.get(`fail:${ip}`)) ?? 0);
  const e = memory.get(ip);
  if (!e || e.reset < now) return 0;
  return e.count;
}
async function addFail(env: Env, ip: string): Promise<void> {
  const now = Date.now() / 1000;
  if (env.RATE_LIMIT_KV) {
    const n = Number((await env.RATE_LIMIT_KV.get(`fail:${ip}`)) ?? 0) + 1;
    await env.RATE_LIMIT_KV.put(`fail:${ip}`, String(n), { expirationTtl: WINDOW_S });
    return;
  }
  const e = memory.get(ip);
  if (!e || e.reset < now) memory.set(ip, { count: 1, reset: now + WINDOW_S });
  else e.count += 1;
}

function b64ToBytes(s: string): Uint8Array<ArrayBuffer> {
  const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(new ArrayBuffer(bin.length));
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

/** "pbkdf2_sha256$<iterations>$<salt_b64>$<hash_b64>" - produced by `bis hash-password` (recommended). */
async function pbkdf2Matches(stored: string, password: string): Promise<boolean> {
  const [, iterStr, saltB64, hashB64] = stored.split("$");
  const iterations = Number(iterStr);
  if (!iterations || iterations > 100_000 || !saltB64 || !hashB64) return false; // Workers caps PBKDF2 at 100k
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits(
    { name: "PBKDF2", hash: "SHA-256", salt: b64ToBytes(saltB64), iterations },
    key,
    256,
  );
  const got = btoa(String.fromCharCode(...new Uint8Array(bits)));
  const want = btoa(String.fromCharCode(...b64ToBytes(hashB64)));
  return timingSafeEqual(got, want);
}

async function passwordMatches(env: Env, password: string): Promise<boolean> {
  if (env.ADMIN_PASSWORD_HASH?.startsWith("pbkdf2_sha256$")) {
    return pbkdf2Matches(env.ADMIN_PASSWORD_HASH, password);
  }
  if (env.ADMIN_PASSWORD_HASH?.startsWith("sha256:")) {
    // Legacy/unsalted format - prefer pbkdf2_sha256 from `bis hash-password`.
    const expected = env.ADMIN_PASSWORD_HASH.slice(7).toLowerCase();
    return timingSafeEqual(await sha256Hex(password), expected);
  }
  if (env.ADMIN_PASSWORD) {
    // Hash both sides so comparison is constant-length.
    return timingSafeEqual(await sha256Hex(password), await sha256Hex(env.ADMIN_PASSWORD));
  }
  return false;
}

export const onRequestPost = async ({ request, env }: { request: Request; env: Env }): Promise<Response> => {
  if (!env.SESSION_SECRET || env.SESSION_SECRET.length < 32 || (!env.ADMIN_PASSWORD_HASH && !env.ADMIN_PASSWORD)) {
    return json({ error: "admin authentication is not configured" }, 503);
  }
  const origin = request.headers.get("origin");
  if (origin && new URL(origin).host !== new URL(request.url).host) return json({ error: "cross-origin request rejected" }, 403);

  const ip = request.headers.get("cf-connecting-ip") ?? "unknown";
  if ((await getFails(env, ip)) >= MAX_FAILS) return json({ error: "too many attempts" }, 429, { "retry-after": String(WINDOW_S) });

  let password = "";
  try {
    const body = (await request.json()) as { password?: unknown };
    password = typeof body.password === "string" ? body.password : "";
  } catch {
    return json({ error: "invalid request" }, 400);
  }
  if (!password || password.length > 512) return json({ error: "invalid request" }, 400);

  if (!(await passwordMatches(env, password))) {
    await addFail(env, ip);
    return json({ error: "invalid credentials" }, 401);
  }
  const token = await createSession(env.SESSION_SECRET);
  return json({ ok: true }, 200, { "set-cookie": sessionCookie(token, SESSION_TTL_SECONDS) });
};

export const onRequest = async (): Promise<Response> => json({ error: "method not allowed" }, 405, { allow: "POST" });
