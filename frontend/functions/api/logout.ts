/** POST /api/logout — clears the session cookie. */
import { json, sessionCookie } from "../_lib/session";

export const onRequestPost = async (): Promise<Response> => json({ ok: true }, 200, { "set-cookie": sessionCookie("", 0) });
export const onRequest = async (): Promise<Response> => json({ error: "method not allowed" }, 405, { allow: "POST" });
