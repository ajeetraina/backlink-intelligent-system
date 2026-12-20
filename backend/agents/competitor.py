"""Agent 2 - Competitor Intelligence: competitor backlink profiles (from imports and observed pages),
backlink gaps, top linked assets and co-citation competitor suggestions."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from ..providers.base import DiscoveredLink
from ..settings import WebsiteConfig
from ..util import canonical_url, domain_of, now_iso, registrable_domain, stable_id

ASSET_PATTERNS = [
    ("calculator", r"calculat|estimator|checker|bmi|cost-?of"),
    ("tool", r"tool|generator|converter|playground|validator"),
    ("statistics", r"statistic|stats|data|survey|report|study|research|index"),
    ("dataset", r"dataset|download|csv|api"),
    ("guide", r"guide|how-to|tutorial|handbook|cheat-?sheet|101|explained|what-is"),
    ("comparison", r"-vs-|versus|compar|alternatives|best-"),
    ("glossary", r"glossary|dictionary|terms|definitions"),
    ("open_source", r"github\.com|/repo|open-source"),
]
IGNORE_CO_CITATION = {
    "google.com",
    "facebook.com",
    "twitter.com",
    "x.com",
    "linkedin.com",
    "youtube.com",
    "github.com",
    "instagram.com",
    "wikipedia.org",
    "pinterest.com",
    "reddit.com",
    "t.co",
    "bit.ly",
    "amazon.com",
    "apple.com",
    "medium.com",
    "whatsapp.com",
    "tiktok.com",
    "gravatar.com",
    "wordpress.org",
    "w3.org",
    "cloudflare.com",
    "googleapis.com",
    "gstatic.com",
    "doubleclick.net",
    "schema.org",
}


def asset_type(url: str) -> str:
    u = url.lower()
    for name, pat in ASSET_PATTERNS:
        if re.search(pat, u):
            return name
    return "homepage" if re.match(r"^https?://[^/]+/?$", u) else "article"


def store_competitor_links(db, site: WebsiteConfig, competitor: str, links: list[DiscoveredLink]) -> int:
    n = 0
    with db.tx() as c:
        for l in links:
            if registrable_domain(domain_of(l.target_url)) != registrable_domain(competitor):
                continue
            src = canonical_url(l.source_url)
            n += c.execute(
                """INSERT OR IGNORE INTO competitor_links(id, website_id, competitor_domain, source_url, source_domain,
                   target_url, anchor, rel, evidence_source, observed_at, is_demo) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    stable_id(site.id, competitor, src, canonical_url(l.target_url)),
                    site.id,
                    competitor,
                    src,
                    domain_of(src),
                    canonical_url(l.target_url),
                    l.anchor,
                    "nofollow" if "nofollow" in l.rel_raw else "follow",
                    l.evidence_source,
                    l.last_seen or l.first_seen or now_iso()[:10],
                    1 if db.is_demo else 0,
                ),
            ).rowcount
    return n


def analyze(db, site: WebsiteConfig, state) -> dict:
    own_rds = {
        registrable_domain(r["source_domain"])
        for r in db.q("SELECT DISTINCT source_domain FROM backlinks WHERE website_id=? AND status != 'lost'", (site.id,))
    }
    comp_rows = db.q("SELECT * FROM competitor_links WHERE website_id=?", (site.id,))
    by_comp: dict[str, set[str]] = defaultdict(set)
    rd_links: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    asset_counter: dict[tuple[str, str], set[str]] = defaultdict(set)
    for r in comp_rows:
        rd = registrable_domain(r["source_domain"])
        by_comp[r["competitor_domain"]].add(rd)
        rd_links[rd][r["competitor_domain"]].append(r["source_url"])
        asset_counter[(r["target_url"], r["competitor_domain"])].add(rd)

    # Topical relevance of gap domains when we have fetched their pages (domains.lang_topics)
    from ..forensics.collect import domain_row
    from ..providers.html_page import topical_relevance

    gap = []
    for rd, comps in rd_links.items():
        if rd in own_rds or rd in (registrable_domain(site.domain),):
            continue
        info = domain_row(db, rd)
        rel = (
            topical_relevance(info.get("lang_topics") or [], site.topics, site.keywords) if info.get("lang_topics") else None
        )
        n = len(comps)
        relevance = rel if rel is not None else min(100.0, 30 + 15 * n)
        evidence_quality = "high" if n >= 2 and rel is not None else "medium" if n >= 2 or rel is not None else "low"
        score = relevance * 0.6 + min(n, 4) * 10
        priority = "high" if score >= 60 else "medium" if score >= 40 else "low"
        gap.append(
            {
                "referring_domain": rd,
                "links_to": {site.domain: False, **{c: c in comps for c in site.competitors}},
                "competitor_count": n,
                "relevance": round(relevance, 1),
                "evidence_quality": evidence_quality,
                "priority": priority,
                "evidence_urls": [u for urls in comps.values() for u in urls][:5],
                "relevance_observed": rel is not None,
            }
        )
    gap.sort(key=lambda g: ({"high": 0, "medium": 1, "low": 2}[g["priority"]], -g["competitor_count"], -g["relevance"]))

    top_assets = sorted(
        (
            {"url": u, "competitor": c, "referring_domains": len(rds), "asset_type": asset_type(u)}
            for (u, c), rds in asset_counter.items()
        ),
        key=lambda a: -a["referring_domains"],
    )[:25]

    # Co-citation: domains frequently linked from the same pages that link to this site
    co = Counter()
    src_urls = [
        r["source_url"] for r in db.q("SELECT source_url FROM backlinks WHERE website_id=? AND status='active'", (site.id,))
    ]
    for u in src_urls:
        for r in db.q("SELECT target_domain FROM page_outlinks WHERE source_url=?", (u,)):
            co[r["target_domain"]] += 1
    exclude = IGNORE_CO_CITATION | {registrable_domain(site.domain)} | {registrable_domain(c) for c in site.competitors}
    suggested = [{"domain": d, "co_citations": n} for d, n in co.most_common(30) if d not in exclude and n >= 2][:8]

    competitors = [
        {
            "domain": c,
            "source": "configured",
            "known_referring_domains": len(by_comp.get(c, set())),
            "overlap_with_site": len(by_comp.get(c, set()) & own_rds),
        }
        for c in site.competitors
    ]
    competitors += [
        {"domain": s["domain"], "source": "suggested", "known_referring_domains": 0, "overlap_with_site": s["co_citations"]}
        for s in suggested
    ]
    state.findings += len(gap)
    view = {
        "competitors": competitors,
        "gap": gap[:300],
        "top_assets": top_assets,
        "matrix_domains": [site.domain] + site.competitors,
        "notes": []
        if comp_rows
        else [
            "No competitor backlink data yet. Import competitor exports, e.g. "
            f"`bis import backlinks FILE --vendor ahrefs --website {site.id} "
            f"--competitor {site.competitors[0] if site.competitors else 'DOMAIN'}`."
        ],
    }
    db.set_meta(f"competitor_view:{site.id}", json.dumps(view))
    return {"gap_domains": len(gap), "top_assets": len(top_assets), "suggested_competitors": len(suggested)}
