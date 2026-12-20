# Data sources and limitations

All providers live in `backend/providers/`. Every outbound request goes through `backend/http.py`, which
handles SSRF validation of each redirect hop, robots.txt, per-host throttling (default 1 request per 2s
per host), exponential backoff with jitter on 429 and 5xx (honouring `Retry-After`), a 2 MB response cap,
a 24h SQLite cache and a per-run request budget. CAPTCHAs, bot challenges, logins and 401/403 responses are
recorded as `access_restricted` and never bypassed. Documented public APIs (RDAP, Wayback CDX, Common Crawl
index and GitHub API) are called without robots.txt checks, as designed for programmatic access. Everything
else checks robots.txt.

| Source | How it is used | Cost / limits | Limitations |
|---|---|---|---|
| **Google Search Console exports** (`bis import gsc`, `gsc-performance`) | "Latest links"/"More sample links" → backlinks (target/anchor filled by verification); "Top linking sites" → RD counts; Performance "Dates" → private clicks/impressions | Free; manual export | A sample (about 1,000 rows); no anchors; **private**, so never in public snapshots |
| **Common Crawl** (index.commoncrawl.org + data.commoncrawl.org) | Lists captured pages on known referring domains, range-fetches WARC records and extracts links (independent, timestamped evidence) | Free; be gentle (budgeted) | No reverse-link index; sampled crawl; absence ≠ no link |
| **Wayback Machine CDX** | First/last capture, yearly counts, gaps over 12 months (expired-domain signal) | Free; rate-limited | Archive coverage varies with popularity |
| **RDAP** (rdap.org bootstrap) | Registration date, registrar, status | Free | Registrant data often redacted; creation dates can reset |
| **DNS** (dnspython) | A/AAAA/NS/MX for hosting clusters | Free | CDNs and shared hosts are common; known CDN ranges are excluded from clustering |
| **Public HTML** | Verification, anchors, rel, placement, context, outbound counts, template fingerprint, contact pages | Free | JavaScript-injected links are not seen; robots-blocked pages are skipped |
| **Sitemaps / RSS** | Site page inventory (destination suggestions, content gaps), recent items | Free | Often partial |
| **GitHub API** | READMEs mentioning a site, classified as linked (backlink) or unlinked (mention, prose only) | Free; 10 searches/min unauthenticated, higher with `GITHUB_TOKEN` | Public repositories only |
| **Ahrefs / Moz / Semrush CSV** (`bis import backlinks|metrics --vendor`) | Backlinks (own, competitor, or investigated subject) and authority metric history | Your existing account (optional) | The vendor's index at export time; imported as-is with dates |
| **URL lists** (`bis import urls`) | Candidate pages, e.g. from Google Alerts, to check for links and mentions | Free | Only as complete as the list |
| **Commercial APIs** | Optional adapter interface (`providers/commercial.py`) | Your subscription | Not configured by default; none are required |

## What the platform cannot do (by design)

- It has no complete backlink index. Without imports, live discovery finds only links on pages it can
  reach: GitHub READMEs, candidate URLs, Common Crawl captures on known referring domains, and seed
  resource pages.
- It cannot read proprietary DA/DR/AS without your exports. These metrics show *Not available*.
- It does not crawl search engine result pages, does not scrape behind logins, and does not bypass rate
  limits.

## Recommended import cadence (all free)

1. Weekly: GSC → Links → *Latest links* export, then `bis import gsc FILE --website ID`.
2. Monthly: GSC → Performance → Dates export, then `bis import gsc-performance FILE --website ID` (feeds the
   private monthly report).
3. Optional: vendor exports (including free tiers such as Ahrefs Webmaster Tools for verified sites) for
   backlinks and authority history, plus competitor exports for gap analysis.
