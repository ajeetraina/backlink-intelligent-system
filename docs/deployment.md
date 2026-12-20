# Deployment, costs and limits

## 1. Local

See the README quick start. Requires Python ≥ 3.11 (3.12 recommended) and Node 24 (Node 20+ should work).
Docker Desktop 4.63+ includes `docker agent`. Otherwise run `brew install docker-agent` or download the
release binary.

## 2. GitHub repository setup

1. Push the repository to GitHub. The workflows run on the default branch `main`.
2. **Settings → Actions → General → Workflow permissions**: leave the default as *read*. Jobs that commit
   snapshots request `contents: write` themselves.
3. **Secrets** (Settings → Secrets and variables → Actions). All are optional:

| Secret / variable | Purpose |
|---|---|
| `OPENAI_API_KEY` (secret) | Enables the optional Docker Agent AI summaries (paid inference on your account). Without it, AI steps are skipped |
| `CLOUDFLARE_API_TOKEN` (secret) | Pages deploy. Create the token with the *Cloudflare Pages: Edit* permission only |
| `CLOUDFLARE_ACCOUNT_ID` (secret) | Pages deploy |
| `CF_PAGES_PROJECT` (variable) | Pages project name (default `backlink-intelligence`) |
| `OUTREACH_SENDER_NAME`, `OUTREACH_SENDER_ROLE` (variables) | Your real identity in drafts |

`GITHUB_TOKEN` is provided automatically and raises GitHub API limits for README discovery.

### Workflows

| Workflow | Schedule | What it does |
|---|---|---|
| `daily-backlinks.yml` | 03:30 UTC (09:00 IST) daily + manual | Discovery, verification, competitors (Mondays), forensics, quality, snapshot, report, export, commit |
| `daily-opportunities.yml` | after daily-backlinks + manual | Opportunities → validation → outreach drafts → optional AI summary → commit → deploy |
| `weekly-competitors.yml` | Mon 04:00 UTC | Competitor gaps and assets |
| `weekly-forensics.yml` | Mon 05:00 UTC + manual (optional domain) | Forensics, quality, weekly report |
| `weekly-content.yml` | Mon 06:00 UTC | Content roadmap (+ optional AI commentary) |
| `monthly-report.yml` | 1st of month 05:30 UTC | Monthly report + retention policy |
| `deploy.yml` | push to main (frontend/data/reports) + after daily run | Build static export, deploy to Cloudflare Pages |
| `ci.yml` | push / PR | Ruff, pytest (+ Docker Agent `--dry-run` config validation), Playwright e2e |

All data workflows share the concurrency group `bis-data`, so they never write the database concurrently.

**Persistence.** The SQLite database moves between runs through the Actions cache (`bis-db-*`). The
sanitized public snapshot (`data/public/live`) and reports are committed to git, which gives versioned JSON
snapshots. If the cache is evicted (after 7 days without access), `bis hydrate` rebuilds the database from
the committed snapshot automatically. Private imports (Search Console) then need to be re-imported, because
they are never committed. Cloudflare D1 is a possible future backend. It is not needed for the MVP.

**Private Search Console data in CI.** By design, CI never sees your GSC exports. Run imports locally (or on
a private runner) and run `bis export` there. Public snapshots include only aggregate counts derived from
private data.

## 3. Cloudflare Pages

```bash
cd frontend
npm ci && npm run build                     # static export to frontend/out (copies ../data/public + ../reports)
npx wrangler pages project create backlink-intelligence --production-branch main
npx wrangler pages secret put SESSION_SECRET --project-name backlink-intelligence       # ≥32 random chars
npx wrangler pages secret put ADMIN_PASSWORD_HASH --project-name backlink-intelligence  # output of `bis hash-password`
npx wrangler pages deploy out --project-name backlink-intelligence                      # functions/ is picked up from frontend/
```

- `frontend/functions/` (Pages Functions) protects `/admin/*` and `/data/private/*` and provides
  `/api/login` and `/api/logout`.
- Private data is uploaded only when you build with `INCLUDE_PRIVATE=1 npm run build` from a machine that has
  `data/private`. Do this only for a deployment protected by the middleware.
- Optional: bind a KV namespace as `RATE_LIMIT_KV` for durable login rate limiting.
- Verify the deployment: open `/` (the overview loads), `/data/live/meta.json` (200),
  `/data/private/live/outreach_drafts.json` (401 without a session), then `/admin/login`.

## 4. Docker

`docker compose up --build` serves the dashboard on 127.0.0.1:8080 and the admin API on 127.0.0.1:8787.
Use `docker compose run --rm engine run daily` for one-off runs. The `agent` profile runs the Docker Agent
team inside the engine image. Docker Model Runner (`dmr`) needs Docker Desktop with Model Runner enabled.

## 5. Costs and free-tier limits (as documented by the providers; verify current values)

| Service | Free allowance relevant here | Expected usage |
|---|---|---|
| GitHub Actions | Free for public repos; private repos include a monthly minutes quota | About 5–15 min/day (daily) + about 30 min/week |
| Actions cache | 10 GB per repo; entries evicted after 7 days unused | DB is typically < 50 MB |
| Cloudflare Pages | Free plan: 500 builds/month, unlimited static requests | 1–2 deploys/day |
| Cloudflare Pages Functions | Billed as Workers (free plan: 100k requests/day) | Only login and private routes |
| Common Crawl, Wayback, RDAP | Free public services; be gentle | Budgeted per run (default 400 requests) |
| GitHub REST API | 60 req/h unauthenticated, 1,000/h with `GITHUB_TOKEN` in Actions; search 10–30/min | A few dozen per day |
| OpenAI (optional) | Paid per token | `gpt-5-mini` summaries: a few thousand tokens per run, typically cents per month. See the Agent Activity page |
| Local models via Docker Model Runner | Free (your hardware) | — |

No Ahrefs, Moz or Semrush subscription is required. Their exports are optional inputs.
