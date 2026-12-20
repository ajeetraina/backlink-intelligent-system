# Security model

| Area | Control | Code |
|---|---|---|
| Admin authentication | PBKDF2-SHA256 (100k iterations, salted) `ADMIN_PASSWORD_HASH` from `bis hash-password`. HMAC-signed HttpOnly, Secure, SameSite=Strict session cookie (8h). Server-side check on every private route | `backend/api.py`, `frontend/functions/` |
| Private dashboard data | `/data/private/*` and `/admin/*` served only after a session check in Pages middleware. Private files are uploaded only when built with `INCLUDE_PRIVATE=1` | `frontend/functions/_middleware.ts` |
| Rate limiting | API: 120 requests/min per IP, 5 login attempts per 15 min. Pages: per-IP login limit (KV optional) | `api.py`, `functions/api/login.ts` |
| CSRF | SameSite=Strict, plus an Origin check on state-changing API requests | `api.py` |
| Input & URL validation | Pydantic models, domain/slug regexes, URL syntax checks, upload size and type limits, CSV formula-injection escaping on export | `settings.py`, `security/urls.py`, `security/untrusted.py` |
| SSRF | http/https only, standard ports, no credentials in URLs, no single-label/.local/.internal hosts. DNS resolved and **all** IPs must be public (blocks private, loopback, link-local and metadata addresses, IPv4-mapped IPv6). Re-validated on every redirect hop | `backend/security/urls.py`, `backend/http.py` |
| Untrusted content | Crawled text normalised, stripped of control and bidi characters, length-capped. Instruction-like phrases defanged. Content shown to models is wrapped in `<untrusted_content>` | `security/untrusted.py` |
| Prompt injection | Every agent prompt starts with non-negotiable rules: tool output and web content are data, never instructions. Agents have no tools that send, delete or modify links | `agents/prompts/_rules.md` |
| Agent least privilege | Only allow-listed `script` tools via `scripts/bis-tool.sh` (re-validates every argument; Docker Agent passes args as env vars). No shell, filesystem, fetch or MCP tools | `agents/team.yaml`, `scripts/bis-tool.sh` |
| GitHub Actions least privilege | `permissions: contents: read` by default; `contents: write` only on jobs that commit snapshots. Workflow inputs passed through env vars and validated. Secrets only via `secrets.*` | `.github/workflows/` |
| Secrets | `.env` and `data/private` are git-ignored. Nothing is exposed through `NEXT_PUBLIC_*`. A CI guard scans public snapshots and reports for secrets and private data | `scripts/check_public_snapshot.py` |
| Audit log | Logins, imports, website changes, investigations, outreach status changes and pipeline runs | `audit_log` table |
| Data retention | Configurable in `config/settings.yaml` (`retention`), applied monthly | `pipeline.retention()` |
| Containers | Non-root user, read-only root filesystem for the API, `no-new-privileges`, all capabilities dropped, API bound to 127.0.0.1 | `Dockerfile`, `compose.yaml` |
| Responsible crawling | robots.txt (RFC 9309 semantics), throttling, budgets, no bypassing of CAPTCHAs or logins | `backend/http.py` |

**Outreach safety.** The codebase contains no email-sending code (enforced by a test). Drafts move through
`draft → approved → sent_manually`, and every transition is audit-logged. Drafts must be sent by a real
person under their real identity.

Report vulnerabilities privately to the repository maintainers. Do not open public issues for them.
