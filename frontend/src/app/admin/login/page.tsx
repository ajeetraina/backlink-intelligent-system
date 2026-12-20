"use client";

import { Lock } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export default function AdminLoginPage() {
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState<"idle" | "loading" | "ok" | "error">("idle");
  const [message, setMessage] = useState("");

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setStatus("loading");
    try {
      const r = await fetch("/api/login", {
        method: "POST",
        headers: { "content-type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ password }),
      });
      if (r.ok) {
        setStatus("ok");
        setMessage("Signed in. Private views (outreach drafts) are now available.");
        setPassword("");
        return;
      }
      setStatus("error");
      setMessage(r.status === 429 ? "Too many attempts. Try again later." : r.status === 404 ? "Login endpoint not available (static preview without Pages Functions)." : "Invalid password.");
    } catch {
      setStatus("error");
      setMessage("Login endpoint unreachable. Admin authentication requires the Cloudflare Pages Functions deployment.");
    }
  }

  async function logout() {
    await fetch("/api/logout", { method: "POST", credentials: "same-origin" }).catch(() => undefined);
    setStatus("idle");
    setMessage("Signed out.");
  }

  return (
    <div className="mx-auto max-w-sm pt-10">
      <Card>
        <CardHeader>
          <div className="mb-2 flex size-10 items-center justify-center rounded-full bg-primary/10 text-primary"><Lock className="size-5" /></div>
          <CardTitle className="text-base">Administrator sign in</CardTitle>
          <CardDescription>Server-side authentication via Cloudflare Pages Functions. Sessions are HMAC-signed cookies.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} className="space-y-3">
            <Input type="password" autoComplete="current-password" required placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} aria-label="Password" />
            <Button type="submit" className="w-full" disabled={status === "loading" || !password}>{status === "loading" ? "Signing in…" : "Sign in"}</Button>
          </form>
          {message && <p className={`mt-3 text-sm ${status === "error" ? "text-red-600" : "text-emerald-600"}`} role="status">{message}</p>}
          <button onClick={logout} className="mt-4 text-xs text-muted-foreground hover:underline">Sign out</button>
        </CardContent>
      </Card>
    </div>
  );
}
