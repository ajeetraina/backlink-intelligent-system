# Backlink Intelligence Agent

An open-source, evidence-first, multi-agent platform for understanding, monitoring and improving backlink
profiles. It discovers legitimate link opportunities, analyses competitor backlink gaps, and investigates
artificially inflated authority metrics (DA/DR), all **without mandatory paid SEO subscriptions**.

> **Principles.** Organic growth over metric inflation. Evidence before conclusions. No fabricated
> metrics: Moz DA, Ahrefs DR and Semrush AS appear only when you import them legitimately; otherwise the
> dashboard says *Not available*. Public datasets are incomplete, so counts are a lower bound. No email is
> ever sent automatically, and no link is ever disavowed or removed automatically.

## What's inside

| Layer | Technology | Path |
|---|---|---|
| Intelligence engine (9 deterministic agents, providers, scoring, forensics) | Python 3.12, SQLite | `backend/` |
| Agent orchestration (coordinator + 9 sub-agents) | [Docker Agent](https://docs.docker.com/ai/docker-agent/) | `agents/team.yaml`, `agents/prompts/` |
| Dashboard (15 pages, static export) | Next.js 16, TypeScript, Tailwind v4, shadcn/ui-style components, Recharts, d3-force | `frontend/` |
| Private routes on Cloudflare | Cloudflare Pages Functions (HMAC session, PBKDF2) | `frontend/functions/` |
| Admin API | FastAPI | `backend/api.py` |
| Automation | GitHub Actions (daily 09:00 IST / 03:30 UTC) | `.github/workflows/` |
| Containers | Dockerfile (multi-stage, non-root), Compose | `Dockerfile`, `compose.yaml` |
| Tests | Pytest (89 tests), Playwright (12 e2e tests) | `tests/`, `frontend/tests/e2e/` |

Monitored sites are configured in [`config/websites.yaml`](config/websites.yaml): healthanswerhub.com,
indiahealthinfo.com, wayhours.com and collabnix.com, each with its own competitors, keywords and topics.
You can add or remove sites without code changes (`bis website add …`, the YAML file, or the admin API).

## The nine agents

| # | Agent | What it does | Code |
|---|---|---|---|
| 1 | Backlink Discovery | GSC/vendor imports, GitHub README links and mentions, candidate URL lists, Common Crawl captures, dedupe, verification, new/lost detection | `backend/agents/discovery.py` |
| 2 | Competitor Intelligence | Competitor profiles from imports, backlink gap matrix, top linked assets, co-citation competitor suggestions | `backend/agents/competitor.py` |
| 3 | Domain Authority Intelligence | Imported DA/DR/AS history with provenance, change alerts versus referring-domain growth, internal BIS history | `backend/agents/authority.py` |
| 4 | Backlink Forensics | 13 detectors across 9 signal families, multi-family rule, network graph (verified vs inferred) | `backend/forensics/` |
| 5 | Link Quality & Spam | Explainable 0–100 score with 11 factors and evidence coverage; 5 classes | `backend/scoring/link_quality.py` |
| 6 | Backlink Opportunity | Seed pages, broken links, unlinked mentions, competitor gaps; contact discovery | `backend/agents/opportunity.py` |
| 7 | Content Gap | Evidence-based plus playbook roadmap, with medical safeguards for health sites | `backend/agents/content_gap.py` |
| 8 | Outreach | Template drafts for validated opportunities only; approval workflow; no sending code | `backend/agents/outreach.py` |
| 9 | Reporting & Validation | Evidence URL checks, unsupported-claim removal, duplicates, stale data, metric provenance; daily, weekly and monthly reports | `backend/agents/validation.py`, `reporting.py` |

Measurement is deterministic and needs no language model, so the whole MVP runs at zero inference cost. The
Docker Agent team uses the same functions through allow-listed `script` tools
(`scripts/bis-tool.sh`) and adds optional explanation and prioritisation on top. Its output is labelled
**[AI-generated]**.

## Quick start (local)

```bash
# 1. Engine
uv venv -p 3.12 && source .venv/bin/activate      # or: python3.12 -m venv .venv
pip install -e ".[dev]"
bis init                                          # creates data/bis.sqlite3 from config/websites.yaml
bis demo seed                                     # optional: synthetic DEMO dataset (separate DB, .example domains)

# 2. Real data: import what you legitimately have, then run the pipeline
bis import gsc imports/collabnix-latest-links.csv --website collabnix
bis import backlinks imports/ahrefs.csv --vendor ahrefs --website collabnix          # optional
bis import metrics imports/moz.csv --vendor moz --domain collabnix.com --as-of 2026-12-01  # optional
bis run daily                                     # discovery → verify → forensics → quality → opportunities → validate → report → export

# 3. Dashboard
cd frontend && npm ci && npm run dev              # http://localhost:3000 (Live/Demo switch in the header)

# 4. Tests
pytest -q && (cd frontend && npm run typecheck && npm run build && npx playwright install chromium && npm run test:e2e)
```

Useful commands: `bis status`, `bis forensics investigate example.com`, `bis outreach list`,
`bis outreach approve <id>`, `bis report weekly`, `bis website add example.org --name Example --category travel_discovery`,
`bis hash-password`, `bis serve` (admin API on 127.0.0.1:8787). Add `--json` for machine output and `--demo`
to target the demonstration database.

### Docker / Compose

```bash
cp .env.example .env                       # optional secrets
docker compose up --build                  # dashboard http://localhost:8080, admin API http://localhost:8787
docker compose run --rm engine run daily   # one-off pipeline run (profile: jobs)
docker compose --profile agent run --rm agent "Investigate the backlink profile of collabnix.com"
```

### Docker Agent

```bash
export OPENAI_API_KEY=...        # optional; or run a local model for zero cost:
docker agent run agents/team.yaml                                   # interactive TUI with the coordinator
docker agent run agents/team.yaml --model dmr/ai/qwen3 --exec "Summarize today's changes for collabnix"
docker agent run agents/team.yaml --agent forensics --exec "Investigate rapid-authority-demo.example offline"
```

The team config is generated from the prompts: edit `agents/prompts/*.md`, then run `python scripts/build_team.py`.
It was checked against Docker Agent v1.157.2 and the docs at docs.docker.com/ai/docker-agent (config `version: 16`,
`models`, `sub_agents`, `script` toolsets, `--exec`, `--safety`, `--dry-run`). See [docs/architecture.md](docs/architecture.md).

## Deployment

Static dashboard on **Cloudflare Pages**. Pages Functions protect `/admin/*` and `/data/private/*`.
GitHub Actions runs the pipelines, commits sanitized snapshots and deploys. Full steps, secrets and the
free-tier limits are in [docs/deployment.md](docs/deployment.md).

## Documentation

- [Architecture & Docker Agent integration](docs/architecture.md)
- [Scoring methodology (BIS and link quality)](docs/scoring.md)
- [Data sources and limitations](docs/data-sources.md)
- [Backlink forensics](docs/forensics.md)
- [Security model](docs/security.md)
- [Deployment, costs and limits](docs/deployment.md)
- [Implementation checklist and known limitations](docs/implementation-checklist.md)
- [Dashboard data contract](docs/data-contract.ts)

## Important disclaimers

- **BIS (Backlink Intelligence Score) is an internal metric.** It is not Moz Domain Authority, Ahrefs Domain
  Rating or any Google ranking signal.
- Coverage is limited to imported exports and public sources; it is never a complete index of the web.
- Forensic indicators are probabilistic. A single signal never labels a site, and every finding lists
  alternative explanations and data limitations.
- Opportunities are never guaranteed links. Outreach drafts require administrator approval and must be sent
  manually by a real person.
- For health sites, content recommendations require authoritative sources and genuine expert review. Never
  fabricate studies, credentials or endorsements.

## License

[Apache License 2.0](LICENSE)
