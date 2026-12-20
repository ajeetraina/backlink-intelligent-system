# Backlink Intelligence Agent — Dashboard

Next.js 16 (App Router, static export) + Tailwind CSS v4 + Recharts 3 + d3-force, deployed to Cloudflare Pages with
Pages Functions for admin authentication.

## Scripts

| Script | What it does |
| --- | --- |
| `npm run sync-data` | Copies `../data/public` → `public/data`, `../reports` → `public/reports`; copies `../data/private` → `public/data/private` only when `INCLUDE_PRIVATE=1`. Runs automatically before `dev` and `build`. Missing dirs are tolerated. |
| `npm run dev` | Local dev server. |
| `npm run build` | Static export to `out/`. |
| `npm run serve` | Serves `out/` on http://localhost:4173 (no auth functions). |
| `npm run typecheck` | `tsc` for the app and for `functions/`. |
| `npm run test:e2e` | Playwright tests against `out/` (run `npm run build` first; `npx playwright install chromium` once). |

## Data

The dashboard is purely static. It fetches `/data/<live|demo>/<file>.json` at runtime (contract:
`src/lib/types.ts`, a copy of `../docs/data-contract.ts`). Live is the default; Demo shows a persistent
"DEMONSTRATION DATA" banner. The mode can be set by `?mode=demo` and is remembered in `localStorage`.

For UI development without engine output: `node scripts/make-fixture.mjs --to-public` (writes a deterministic demo
fixture; Playwright always uses `tests/fixtures/` via request interception, so tests don't depend on engine data).

## Private data & authentication (Cloudflare Pages)

`functions/_middleware.ts` protects `/data/private/*` and `/admin/*` (except `/admin/login/`) with an HMAC-signed,
HttpOnly, `SameSite=Strict` session cookie (8 h). `functions/api/login.ts` checks `ADMIN_PASSWORD_HASH`
(`pbkdf2_sha256$...` from `bis hash-password`, preferred; legacy `sha256:<hex>` accepted) or `ADMIN_PASSWORD`, with a 5-failures / 15-minute per-IP limit (in-memory, or durable
with an optional `RATE_LIMIT_KV` binding). Private files are only uploaded when built with `INCLUDE_PRIVATE=1`.

```bash
npm run build                                    # or: INCLUDE_PRIVATE=1 npm run build
npx wrangler pages secret put SESSION_SECRET     # openssl rand -hex 32
npx wrangler pages secret put ADMIN_PASSWORD_HASH  # paste the output of `bis hash-password`
npx wrangler pages deploy                        # run from frontend/ so ./functions is included
```

Security headers (CSP, frame denial, HSTS, etc.) are in `public/_headers`. No secrets are ever placed in
`NEXT_PUBLIC_*` variables; the only public variable is the optional `NEXT_PUBLIC_REPO_URL` (docs links on Settings).
