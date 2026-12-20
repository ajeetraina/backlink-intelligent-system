# Architecture

```mermaid
flowchart LR
  subgraph Sources["Data providers (backend/providers)"]
    GSC[GSC exports]:::imp; VEN[Ahrefs/Moz/Semrush CSV]:::imp; URLS[URL lists]:::imp
    GH[GitHub API]; CC[Common Crawl index + WARC]; WB[Wayback CDX]; RDAP; DNS; HTML[Public HTML / sitemaps / RSS]
  end
  subgraph Engine["Python intelligence engine (bis)"]
    D1[1 Discovery + verification] --> D5[5 Link quality]
    D2[2 Competitor] --> D6[6 Opportunity] --> D9a[9 Validation] --> D8[8 Outreach drafts]
    D3[3 Authority] --> D4[4 Forensics] --> D5
    D7[7 Content gap]
    D9a --> D9b[9 Reporting]
  end
  Sources --> Engine
  Engine --> DB[(SQLite: live / demo<br/>separate files)]
  DB --> EXP[export.py] --> PUB[data/public/&lt;mode&gt;/*.json<br/>committed snapshot]
  EXP --> PRIV[data/private/&lt;mode&gt;<br/>git-ignored]
  PUB --> UI[Next.js static dashboard<br/>Cloudflare Pages]
  PRIV -. auth middleware .-> UI
  DA[Docker Agent team<br/>agents/team.yaml] -- script tools<br/>scripts/bis-tool.sh --> Engine
  GA[GitHub Actions<br/>daily 03:30 UTC] --> Engine
  classDef imp fill:#eef4ff,stroke:#1D63ED
```

## Design decisions

1. **Deterministic core, optional AI layer.** All measurements, scores and findings come from the Python
   engine (`bis`), which is reproducible and testable and costs nothing to run. Docker Agent orchestrates the
   same steps through tools and adds explanation and prioritisation. Language models never produce metrics.
   Anything they write is labelled **[AI-generated]**.
2. **Provenance everywhere.** Records carry `evidence_source` and `provenance` (`observed`, `imported`,
   `inferred` or `ai_generated`). Proprietary metrics are stored only from imports (`provenance=imported`),
   and the validator deletes any that lack import provenance.
3. **Live and demo are physically separate.** Live data goes to `data/bis.sqlite3` and demo data to
   `data/demo.sqlite3`. Opening the live file as demo raises an error. Demo snapshots set `data_mode: "demo"`,
   use only `.example` domains and RFC 5737 IPs, and trigger a permanent banner in the UI.
4. **Public and private snapshots.** Search Console-derived source URLs, outreach drafts and Search Console
   performance data are written only to `data/private/` (git-ignored). Public snapshots contain aggregates
   only. `scripts/check_public_snapshot.py` enforces this in CI.
5. **Incremental processing.** An HTTP cache (24h TTL) and per-source refresh windows for domain metadata
   (RDAP and Wayback 30 days, DNS 7, HTML 14) mean unchanged sites are not re-crawled. Verification picks only
   links whose last check is older than `reverify_after_days`. A per-run request budget caps crawling.
6. **Lost means lost.** A link is marked `lost` only after N (default 2) consecutive *successful* fetches
   without it, or an HTTP 404/410. Timeouts, 5xx, 429, robots blocks and bot challenges are
   inconclusive and never count.

## Docker Agent integration (verified)

The following was checked against Docker Agent v1.157.2 (installed locally) and the official docs at
https://docs.docker.com/ai/docker-agent/ (configuration overview, agents, models, tools, script tool,
multi-agent, CLI and headless guides):

| Feature used | Where | Verified by |
|---|---|---|
| `version: "16"`, `metadata`, `models` (`provider`, `model`, `max_tokens`), `agents` | `agents/team.yaml` | Docs + `docker agent run --dry-run` |
| `sub_agents` (auto-enables `transfer_task`; the parent waits for the child) | `root` coordinator | Docs (multi-agent) |
| `instruction` as a list (shared rules + agent prompt), `description`, `add_date`, `max_iterations` | every agent | Docs (agents) + dry-run |
| `script` toolset: `shell.<name>.cmd/description/args/required/working_dir` | every sub-agent | Docs + dry-run (unknown fields are rejected) |
| `think`, `todo` toolsets | coordinator | Docs |
| Providers `openai` (`OPENAI_API_KEY`) and `dmr` (Docker Model Runner, local, no key) | `models.cloud`, `models.local` | Docs (providers) |
| `docker agent run … --exec`, `--agent`, `--model provider/model`, `--json`, `--safety`, `--dry-run` | README, CI scripts | `docker agent run --help` |
| Linux binary `docker-agent-linux-<arch>` from GitHub releases | Dockerfile, CI | HTTP 200 on the v1.157.2 release assets |

**Tool argument safety.** In the script toolset, tool arguments are passed to the command as *environment
variables* (`${param}` is expanded by the shell; there is no textual substitution). The source is
`pkg/tools/builtin/shell/script_shell.go`. Docker Agent does **not** enforce `enum` or `pattern` at
runtime, so every tool calls `scripts/bis-tool.sh`. That wrapper re-validates each argument against
strict allow-list patterns before invoking `bis`. Tests cover the injection cases
(`tests/test_agents_config.py`).

**Least privilege.** Agents get only `script` (the wrapper), `think` and `todo` toolsets: no `shell`,
`filesystem`, `fetch` or `mcp`. This is why the CI and Compose runs can use `--safety autonomous`, since
the only callable actions are validated `bis` subcommands. There is no tool that sends email or modifies
links.

**End-to-end check.** The `forensics` sub-agent was run headlessly with a local model
(`docker agent run agents/team.yaml --agent forensics --model dmr/ai/qwen3 --exec --safety autonomous --json …`).
It called `investigate_domain {"domain": "collabnix.com", "mode": "offline"}` through the wrapper and
produced a labelled summary. Token usage is emitted as `token_usage` events (per-call counts in
`usage.last_message`), which `scripts/agent_usage.py` sums into Agent Activity.
**Caveat observed:** the small local model paraphrased the tool's `insufficient_evidence` assessment as "no
significant indicators". This is why AI text is always labelled, stored separately (`reports/ai/`), and never
replaces the deterministic assessment. Use a stronger model for narrative summaries.

**Models.** The default is `openai/gpt-5-mini` (paid and optional). For zero-cost local inference use
`--model dmr/ai/qwen3` (Docker Model Runner) or edit `models.local`. When no `OPENAI_API_KEY` is configured
in GitHub Actions, the AI steps are skipped and the deterministic pipeline still runs.

## Repository layout

```
agents/            Docker Agent team (generated team.yaml) + prompts/*.md
backend/           Python engine: cli.py, pipeline.py, db.py, http.py, export.py, api.py, demo.py, persistence.py
backend/providers/ csv_imports, commoncrawl, wayback, rdap, dns_provider, sitemap, rss, github, html_page, commercial
backend/scoring/   link_quality.py, bis.py
backend/forensics/ collect.py, signals.py, engine.py
backend/security/  urls.py (SSRF), untrusted.py (prompt-injection hygiene)
config/            websites.yaml, settings.yaml, opportunity_sources.yaml
data/public/       committed sanitized snapshots (live, demo)
frontend/          Next.js dashboard + Cloudflare Pages Functions
reports/           daily / weekly / monthly Markdown + JSON (reports/demo for demo data)
scripts/           bis-tool.sh, build_team.py, ci-docker-agent.sh, agent_usage.py, check_public_snapshot.py
tests/             pytest suite
.github/workflows/ CI, daily/weekly/monthly pipelines, deployment
```
