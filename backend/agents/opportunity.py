"""Agent 6 - Backlink Opportunity: verified, evidence-backed, legitimate opportunities.

Sources: seed pages in config/opportunity_sources.yaml (resource pages, communities, directories,
podcasts, publications...), unlinked brand mentions, competitor backlink gaps and GitHub lists.
Each candidate page is fetched (robots.txt respected), checked for an existing link, scored for
topical relevance and scanned for broken outbound links and a contact page. No opportunity is a
guarantee that a link will be given.
"""

from __future__ import annotations

import json
import re

from ..http import BudgetExceeded
from ..providers.html_page import parse_html, relevance_for_text, tokenize
from ..settings import WebsiteConfig
from ..util import canonical_url, domain_of, now_iso, registrable_domain, stable_id

EFFORT = {
    "broken_link": "medium",
    "unlinked_mention": "low",
    "resource_page": "low",
    "guest_article": "high",
    "education": "medium",
    "open_source_docs": "medium",
    "community": "medium",
    "directory": "low",
    "research_citation": "high",
    "digital_pr": "high",
    "podcast_interview": "medium",
    "competitor_gap": "medium",
}
NEXT_ACTION = {
    "broken_link": "Confirm the dead link, prepare an equivalent or better resource, then contact the editor with the "
    "specific broken URL and your replacement.",
    "unlinked_mention": "Thank the author for the mention and politely ask whether linking the mention would help "
    "their readers.",
    "resource_page": "Check the page's inclusion criteria and suggest the single most relevant resource.",
    "guest_article": "Read the contributor guidelines and pitch 2-3 original topic ideas that fit their audience.",
    "education": "Identify the course or librarian page owner and suggest the resource only if it supports their "
    "curriculum.",
    "open_source_docs": "Open an issue or PR following CONTRIBUTING guidelines; disclose your affiliation.",
    "community": "Participate genuinely first; share the resource only where it answers a real question.",
    "directory": "Verify the directory has editorial review (not pay-to-list) before submitting.",
    "research_citation": "Offer your original data/methodology to the author for citation where relevant.",
    "digital_pr": "Pitch a newsworthy, data-backed angle to the relevant journalist or editor.",
    "podcast_interview": "Pitch a specific episode topic matched to the show's past episodes.",
    "competitor_gap": "Review why this site links to competitors and whether you have an equally useful resource.",
}
CONTACT_RE = re.compile(r"contact|about|write-for-us|contribut|submit|guidelines|pitch|team|editorial", re.I)


def _site_pages(db, site: WebsiteConfig) -> list[str]:
    raw = db.get_meta(f"site_pages:{site.id}")
    return json.loads(raw) if raw else []


def best_destination(pages: list[str], text: str, site: WebsiteConfig) -> str:
    want = set(tokenize(text))
    best, score = f"https://{site.domain}/", 0
    for p in pages:
        toks = set(tokenize(re.sub(r"[/_\-.]", " ", p.split("//", 1)[-1])))
        s = len(want & toks)
        if s > score:
            best, score = p, s
    return best


def _contact(page) -> str | None:
    own = registrable_domain(domain_of(page.url))
    for l in page.links:
        if registrable_domain(l.domain) == own and (CONTACT_RE.search(l.href) or CONTACT_RE.search(l.anchor)):
            return l.href
    if "github.com" in page.url:
        parts = page.url.split("/")
        if len(parts) >= 5:
            return "/".join(parts[:5]) + "/issues"
    return None


def _priority(relevance: float, effort: str) -> str:
    s = relevance - {"low": 0, "medium": 10, "high": 20}[effort]
    return "high" if s >= 55 else "medium" if s >= 30 else "low"


def save(db, site: WebsiteConfig, opp: dict) -> bool:
    oid = stable_id(site.id, canonical_url(opp["source_url"]), opp["category"])
    existing = db.one("SELECT status, discovered_at FROM opportunities WHERE id=?", (oid,))
    opp = {
        **opp,
        "id": oid,
        "website_id": site.id,
        "status": existing["status"] if existing else "new",
        "discovered_at": existing["discovered_at"] if existing else now_iso(),
        "validated": False,
        "validation_notes": [],
        "is_demo": bool(db.is_demo),
    }
    opp.setdefault("provenance", "observed")
    with db.tx() as c:
        c.execute(
            """INSERT INTO opportunities(id, website_id, data, status, discovered_at, updated_at) VALUES (?,?,?,?,?,?)
                     ON CONFLICT(id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at""",
            (oid, site.id, json.dumps(opp), opp["status"], opp["discovered_at"], now_iso()),
        )
    return existing is None


def inspect_page(
    client, db, site: WebsiteConfig, url: str, category: str, pages: list[str], broken_checks: int = 6
) -> list[dict]:
    r = client.get(url, source="html")
    if not r.ok:
        return []
    page = parse_html(r.body, r.final_url)
    from .discovery import record_outlinks

    record_outlinks(db, page)
    if page.links_to(site.domain):
        return []  # already links to the site: not an opportunity
    relevance = relevance_for_text(page.text, page.top_terms, site.topics, site.keywords)
    if relevance is None or relevance < 15:
        return []  # unrelated, or relevance cannot be assessed (non-English) - not a validated opportunity
    domain = domain_of(r.final_url)
    if category == "resource_page" and re.search(r"\.(edu|ac\.[a-z]{2}|edu\.[a-z]{2})$", domain):
        category = "education"
    contact = _contact(page)
    out = []
    base = {"site_name": page.title or domain, "source_url": r.final_url, "contact_url": contact, "relevance": relevance}
    # Broken outbound links on the page that are topically related
    vocab = {t for x in site.topics + site.keywords for t in tokenize(x)}
    candidates = [
        l
        for l in page.links
        if l.domain
        and registrable_domain(l.domain) != registrable_domain(domain)
        and set(tokenize(l.anchor + " " + l.href)) & vocab
    ][:broken_checks]
    for l in candidates:
        chk = client.get(l.href, use_cache=True, source="html")
        if chk.status in (404, 410) and not chk.error:
            effort = EFFORT["broken_link"]
            out.append(
                {
                    **base,
                    "category": "broken_link",
                    "destination_url": best_destination(pages, l.anchor + " " + l.href, site),
                    "effort": effort,
                    "priority": _priority(relevance + 10, effort),
                    "evidence": [
                        {
                            "description": f"Page links to {l.href} (anchor '{l.anchor}') which returned HTTP {chk.status}",
                            "url": r.final_url,
                        },
                        {"description": "Dead URL", "url": l.href},
                    ],
                    "next_action": NEXT_ACTION["broken_link"],
                }
            )
    effort = EFFORT.get(category, "medium")
    out.append(
        {
            **base,
            "category": category,
            "destination_url": best_destination(pages, " ".join(page.top_terms[:10]), site),
            "effort": effort,
            "priority": _priority(relevance, effort),
            "evidence": [
                {
                    "description": f"Page is publicly accessible, topical relevance {relevance:.0f}/100, "
                    f"{page.outbound_links} external links, does not currently link to "
                    f"{site.domain}.",
                    "url": r.final_url,
                }
            ]
            + ([{"description": "Contact/guidelines page found", "url": contact}] if contact else []),
            "next_action": NEXT_ACTION.get(category, NEXT_ACTION["resource_page"]),
        }
    )
    return out


def discover(db, client, site: WebsiteConfig, state, sources_cfg: dict, max_pages: int = 20) -> dict:
    pages = _site_pages(db, site)
    cfg = sources_cfg.get(site.id, {}) or {}
    seeds = [(u, "resource_page") for u in cfg.get("resource_pages", []) or []]
    seeds += [(s["url"], s.get("category", "resource_page")) for s in cfg.get("seeds", []) or [] if s.get("url")]
    stats = {"new": 0, "checked": 0}
    try:
        for url, category in seeds[:max_pages]:
            stats["checked"] += 1
            for opp in inspect_page(client, db, site, url, category, pages):
                stats["new"] += save(db, site, opp)
        # Unlinked brand mentions
        for m in db.q("SELECT * FROM mentions WHERE website_id=? AND linked=0", (site.id,)):
            effort = EFFORT["unlinked_mention"]
            stats["new"] += save(
                db,
                site,
                {
                    "site_name": m["source_domain"],
                    "source_url": m["source_url"],
                    "contact_url": None,
                    "category": "unlinked_mention",
                    "destination_url": f"https://{site.domain}/",
                    "relevance": 70.0,
                    "effort": effort,
                    "priority": "high",
                    "evidence": [
                        {"description": f"Brand mentioned without a link: “{m['snippet'][:200]}”", "url": m["source_url"]}
                    ],
                    "next_action": NEXT_ACTION["unlinked_mention"],
                },
            )
        # Competitor backlink gaps with strong evidence
        view = json.loads(db.get_meta(f"competitor_view:{site.id}") or "{}")
        for g in [g for g in view.get("gap", []) if g["priority"] == "high"][:15]:
            effort = EFFORT["competitor_gap"]
            stats["new"] += save(
                db,
                site,
                {
                    "site_name": g["referring_domain"],
                    "source_url": g["evidence_urls"][0] if g["evidence_urls"] else f"https://{g['referring_domain']}/",
                    "contact_url": None,
                    "category": "competitor_gap",
                    "destination_url": best_destination(pages, " ".join(g["evidence_urls"]), site),
                    "relevance": g["relevance"],
                    "effort": effort,
                    "priority": _priority(g["relevance"], effort),
                    "evidence": [
                        {
                            "description": f"Links to {', '.join(d for d, v in g['links_to'].items() if v)} "
                            f"but not to {site.domain}",
                            "url": u,
                        }
                        for u in g["evidence_urls"][:3]
                    ],
                    "next_action": NEXT_ACTION["competitor_gap"],
                    "provenance": "inferred",
                },
            )
    except BudgetExceeded as exc:
        state.error(str(exc))
    state.findings += stats["new"]
    return stats
