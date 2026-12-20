# Implementation checklist

Status as of the initial release (0.1.0). ✅ done and tested · 🟡 implemented with known limitations · ⬜ not yet.

## Milestone 1 — Foundation
- ✅ Monorepo structure, Apache-2.0 license, `.env.example`, `.gitignore`
- ✅ Website configuration (`config/websites.yaml`, 4 sites; add/remove via CLI, YAML or admin API)
- ✅ SQLite schema (live and demo DBs kept separate; refuses to mix)
- ✅ Provider interface, provenance and per-source limitations
- ✅ Dockerfile (multi-stage, non-root) and `compose.yaml`
- ✅ Dashboard with clearly labelled demonstration data (`bis demo seed`; `.example` domains; banner)

## Milestone 2 — Data collection
- ✅ Search Console imports (links, top linking sites, performance [private])
- ✅ Ahrefs / Moz / Semrush CSV imports (backlinks + metrics, header-alias based)
- ✅ Link verification, new/lost detection (lost only after repeated successful checks)
- ✅ Domain metadata: RDAP, Wayback CDX, DNS, homepage HTML (incremental refresh)
- ✅ Historical snapshots (`history`, authority snapshots, versioned JSON + hydrate)
- 🟡 Common Crawl: checks captures on known referring domains. There is no reverse index, so it cannot discover unknown referrers
- 🟡 Unlinked brand mentions: GitHub READMEs + candidate URL lists. No general web search API (none is free)

## Milestone 3 — Multi-agent intelligence
- ✅ Docker Agent team (coordinator + 9 sub-agents), verified against v1.157.2 docs and `--dry-run`
- ✅ Link quality scoring with explanations; BIS with confidence
- ✅ Competitor gap analysis, top assets, co-citation suggestions
- ✅ Opportunity discovery (seed pages, broken links, unlinked mentions, competitor gaps, contact pages)
- ✅ Evidence validation (reachability, duplicates, unsupported claims, metric provenance, stale data)
- 🟡 Guest posts, podcasts, digital PR, directories, research citations: supported as **seed categories**
  in `config/opportunity_sources.yaml` and verified automatically, but not discovered from the open web

## Milestone 4 — Backlink forensics
- ✅ 13 detectors across 9 families, multi-family rule, alternatives and limitations on every finding
- ✅ Shared referring-domain analysis, domain history, redirects, interlinking (tiered structures)
- ✅ Interactive d3-force network graph (verified vs inferred edges)

## Milestone 5 — Automation
- ✅ Daily (03:30 UTC), weekly and monthly workflows plus manual dispatch; deploy; CI
- ✅ Persistent reports (Markdown + JSON), execution monitoring (`agent_runs`, Agent Activity page)
- ✅ Token usage parsed from `docker agent --json` `token_usage` events (format observed with v1.157.2; falls
  back to "unknown" if the format changes)
- ✅ End-to-end agent run with a local model (`dmr/ai/qwen3`): tool call through the wrapper, recorded in Agent Activity
- 🟡 Narrative quality depends on the model. Small local models can misparaphrase tool output, so AI text is
  advisory and labelled

## Milestone 6 — Production readiness
- ✅ Password-protected admin (PBKDF2), server-side sessions (API and Pages Functions), rate limiting, audit log
- ✅ SSRF protection, URL/input validation, prompt-injection hygiene, least-privilege agents and workflows
- ✅ Tests: pytest (backend, security, agents config, tool-wrapper injection) and Playwright (dashboard)
- ✅ Documentation (architecture, scoring, data sources, forensics, security, deployment)
- ⬜ Live Cloudflare deployment verification requires your Cloudflare account (steps in docs/deployment.md)
- ⬜ Multi-tenant user accounts (single admin today). The schema is per-website, ready for tenant scoping
- ⬜ Optional Cloudflare D1 persistence backend

## Known limitations
- Without imports, live coverage is limited to what public sources reveal. The first real run on
  2026-12-19 found 6 third-party backlinks to collabnix.com (from public GitHub READMEs) and none for the
  other three sites. Those need a Search Console export.
- Lexical relevance is English-only (non-English pages are reported as "not observed").
- Shared-hosting detection excludes well-known CDN ranges, but the list is not exhaustive.
- The admin API runs one pipeline at a time per process.
