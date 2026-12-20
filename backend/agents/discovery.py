"""Agent 1 - Backlink Discovery: imports, public discovery, deduplication and verification.

Coverage is never claimed to be complete: every result is attributed to its evidence source and
the limitations of each source are published alongside the data.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta, UTC

from ..http import BudgetExceeded
from ..providers import commoncrawl, github, sitemap
from ..providers.base import DiscoveredLink
from ..providers.html_page import classify_rel, parse_html, relevance_for_text, tokenize
from ..security.untrusted import clean_text
from ..settings import WebsiteConfig
from ..util import canonical_url, domain_of, now_iso, registrable_domain, stable_id, today

SOURCE_RANK = {
    "html": 5,
    "common_crawl": 4,
    "github": 4,
    "ahrefs_csv": 3,
    "semrush_csv": 3,
    "moz_csv": 3,
    "gsc_import": 2,
    "url_list": 2,
    "demo": 1,
}


# --------------------------------------------------------------------------- dedupe / upsert
def link_id(website_id: str, source_url: str, target_url: str) -> str:
    return stable_id(website_id, canonical_url(source_url), canonical_url(target_url))


def upsert_link(db, site: WebsiteConfig, link: DiscoveredLink) -> str:
    """Insert or merge one backlink. Returns 'new', 'updated' or 'skipped' (internal/foreign target)."""
    src, tgt = canonical_url(link.source_url), canonical_url(link.target_url)
    src_dom, tgt_dom = domain_of(src), domain_of(tgt)
    if not src_dom or registrable_domain(tgt_dom) != registrable_domain(site.domain):
        return "skipped"
    if registrable_domain(src_dom) == registrable_domain(site.domain) or site.is_owned(src):
        return "skipped"  # internal link or self-owned property
    lid = link_id(site.id, src, tgt)
    now = now_iso()
    first = link.first_seen or today()
    last = link.last_seen or first
    rel = classify_rel(link.rel_raw or "")
    target_known = 1 if link.extra.get("target_known", True) else 0
    existing = db.one("SELECT * FROM backlinks WHERE id=?", (lid,))
    if not existing:
        with db.tx() as c:
            c.execute(
                """INSERT INTO backlinks(id, website_id, source_url, source_domain, target_url, anchor, rel, rel_raw,
                   placement, context_snippet, first_seen, last_seen, last_verified, last_check_result, status,
                   evidence_source, provenance, visibility, target_known, is_demo)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    lid,
                    site.id,
                    src,
                    src_dom,
                    tgt,
                    clean_text(link.anchor, 200),
                    rel,
                    link.rel_raw,
                    link.placement,
                    clean_text(link.context, 280) if link.context else None,
                    first,
                    last,
                    now if link.verified_present else None,
                    "present" if link.verified_present else "not_checked",
                    "active" if link.verified_present else "unverified",
                    link.evidence_source,
                    link.provenance,
                    link.visibility,
                    target_known,
                    1 if db.is_demo else 0,
                ),
            )
        return "new"
    e = dict(existing)
    better = SOURCE_RANK.get(link.evidence_source, 0) > SOURCE_RANK.get(e["evidence_source"], 0)
    with db.tx() as c:
        c.execute(
            """UPDATE backlinks SET first_seen=MIN(first_seen, ?), last_seen=MAX(last_seen, ?),
               anchor=CASE WHEN anchor='' OR ? THEN ? ELSE anchor END,
               rel_raw=CASE WHEN ? THEN ? ELSE rel_raw END, rel=CASE WHEN ? THEN ? ELSE rel END,
               evidence_source=CASE WHEN ? THEN ? ELSE evidence_source END,
               visibility=CASE WHEN ?='public' THEN 'public' ELSE visibility END
               WHERE id=?""",
            (
                first,
                last,
                better and bool(link.anchor),
                clean_text(link.anchor, 200) or e["anchor"],
                better,
                link.rel_raw,
                better,
                rel,
                better,
                link.evidence_source,
                link.visibility,
                lid,
            ),
        )
    return "updated"


def import_links(db, site: WebsiteConfig, links: list[DiscoveredLink]) -> dict:
    counts = {"new": 0, "updated": 0, "skipped": 0}
    for l in links:
        counts[upsert_link(db, site, l)] += 1
    return counts


def add_mention(db, site: WebsiteConfig, source_url: str, snippet: str, linked: bool, source: str) -> bool:
    mid = stable_id(site.id, canonical_url(source_url))
    with db.tx() as c:
        cur = c.execute(
            """INSERT INTO mentions(id, website_id, source_url, source_domain, snippet, linked, observed_at,
               evidence_source) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET linked=excluded.linked,
               observed_at=excluded.observed_at, snippet=excluded.snippet""",
            (mid, site.id, source_url, domain_of(source_url), clean_text(snippet, 400), int(linked), now_iso(), source),
        )
    return cur.rowcount > 0


def _brand_snippet(text: str, brand_terms: list[str]) -> str | None:
    for term in brand_terms:
        m = re.search(re.escape(term), text, re.I)
        if m:
            return text[max(0, m.start() - 140) : m.end() + 140]
    return None


def record_outlinks(db, page) -> None:
    counts: dict[str, int] = {}
    for l in page.links:
        if l.domain:
            d = registrable_domain(l.domain)
            counts[d] = counts.get(d, 0) + 1
    own = registrable_domain(domain_of(page.url))
    with db.tx() as c:
        c.execute("DELETE FROM page_outlinks WHERE source_url=?", (page.url,))
        c.executemany(
            "INSERT INTO page_outlinks(source_url, target_domain, links, observed_at) VALUES (?,?,?,?)",
            [(page.url, d, n, now_iso()) for d, n in counts.items() if d != own],
        )


# ------------------------------------------------------------------------------ discovery
def discover(db, client, site: WebsiteConfig, state, settings: dict) -> dict:
    stats = {"new": 0, "updated": 0, "mentions": 0, "candidates_checked": 0, "site_pages": 0}
    budget = settings.get("crawl", {}).get("budget", {})

    # 1. Site inventory from its own sitemap (used for destination suggestions and content gaps)
    try:
        sm = sitemap.site_urls(client, site.domain, limit=2000)
        if sm["urls"]:
            db.set_meta(f"site_pages:{site.id}", json.dumps(sm["urls"][:2000]))
            stats["site_pages"] = len(sm["urls"])
            db.record_source("sitemap", "ok", len(sm["urls"]))
        else:
            db.record_source("sitemap", "partial", 0, "; ".join(sm["errors"])[:300])
    except BudgetExceeded as exc:
        state.error(str(exc))
        return stats

    # 2. GitHub README mentions (linked -> backlink evidence, unlinked -> mention)
    for query in site.github_queries or []:
        try:
            res = github.search_readme_mentions(client, query, limit=15)
            if not res["ok"]:
                state.error(f"github: {res['error']}")
                db.record_source("github", "error", 0, res["error"])
                continue
            n = 0
            for repo in res["repos"]:
                if site.is_owned(repo["html_url"] + "/"):
                    stats["owned_skipped"] = stats.get("owned_skipped", 0) + 1
                    continue
                readme = github.readme_text(client, repo["full_name"])
                if not readme:
                    continue
                cls = github.classify_mention(readme, site.domain, site.brand_terms)
                terms = tokenize(" ".join([repo["description"], " ".join(repo["topics"]), cls["prose"][:20000]]))
                relevance = relevance_for_text(
                    cls["prose"], [w for w, _ in Counter(terms).most_common(40)], site.topics, site.keywords
                )
                for link in cls["links"]:
                    r = upsert_link(
                        db,
                        site,
                        DiscoveredLink(
                            source_url=repo["html_url"],
                            target_url=link["url"],
                            anchor=link["anchor"],
                            placement="content",
                            context=f"README of {repo['full_name']}: {repo['description']}",
                            evidence_source="github",
                            provenance="observed",
                            verified_present=True,
                        ),
                    )
                    if r in ("new", "updated"):
                        stats[r] += 1
                        n += 1
                        with db.tx() as c:  # observed README evidence for quality scoring
                            c.execute(
                                """UPDATE backlinks SET page_relevance=?, page_outbound_links=?, page_words=?,
                                         page_title=?, last_check_result='present', status='active', last_verified=?
                                         WHERE id=?""",
                                (
                                    relevance,
                                    cls["external_links"],
                                    cls["words"],
                                    repo["full_name"],
                                    now_iso(),
                                    link_id(site.id, repo["html_url"], link["url"]),
                                ),
                            )
                if not cls["linked"] and cls["brand_mentioned"]:
                    snippet = _brand_snippet(cls["prose"], site.brand_terms) or ""
                    stats["mentions"] += add_mention(db, site, repo["html_url"], snippet, False, "github")
            db.record_source("github", "ok", n)
        except BudgetExceeded as exc:
            state.error(str(exc))
            return stats

    # 3. Candidate URLs (manual lists, e.g. Google Alerts exports) - fetch and look for links/mentions
    max_pages = int(budget.get("max_pages_per_domain", 25))
    cands = db.q(
        """SELECT url FROM candidate_urls WHERE website_id=? AND
                    (last_checked IS NULL OR last_checked < ?) ORDER BY added_at LIMIT ?""",
        (site.id, (datetime.now(UTC) - timedelta(days=14)).isoformat(), max_pages * 2),
    )
    for row in cands:
        try:
            r = client.get(row["url"], source="html")
        except BudgetExceeded as exc:
            state.error(str(exc))
            break
        with db.tx() as c:
            c.execute("UPDATE candidate_urls SET last_checked=? WHERE url=?", (now_iso(), row["url"]))
        stats["candidates_checked"] += 1
        if not r.ok:
            continue
        page = parse_html(r.body, r.final_url)
        record_outlinks(db, page)
        found = page.links_to(site.domain)
        for l in found:
            res = upsert_link(
                db,
                site,
                DiscoveredLink(
                    source_url=r.final_url,
                    target_url=l.href,
                    anchor=l.anchor,
                    rel_raw=l.rel_raw,
                    placement=l.placement,
                    context=l.context,
                    evidence_source="html",
                    provenance="observed",
                    verified_present=True,
                ),
            )
            if res in ("new", "updated"):
                stats[res] += 1
        if not found:
            snippet = _brand_snippet(page.text, site.brand_terms)
            if snippet:
                stats["mentions"] += add_mention(db, site, r.final_url, snippet, False, "html")
        else:
            add_mention(db, site, r.final_url, found[0].context, True, "html")
    db.record_source("url_list", "ok" if cands else "never_run", stats["candidates_checked"])

    # 4. Common Crawl: check captured pages on already-known referring domains for additional links
    try:
        indexes = commoncrawl.latest_indexes(client, 1)
        if not indexes:
            db.record_source("common_crawl", "error", 0, "index list unavailable")
        else:
            rds = [
                r["source_domain"]
                for r in db.q(
                    """SELECT source_domain, COUNT(*) n FROM backlinks WHERE website_id=? AND visibility='public'
                   GROUP BY source_domain ORDER BY n DESC LIMIT 5""",
                    (site.id,),
                )
            ]
            found_cc = 0
            for dom in rds:
                pages = commoncrawl.domain_pages(client, dom, indexes[0], limit=8)
                for url in pages[:4]:
                    page, cap = commoncrawl.links_from_capture(client, url, indexes[0])
                    if not page:
                        continue
                    ts = cap.get("timestamp", "")
                    seen = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}" if len(ts) >= 8 else None
                    for l in page.links_to(site.domain):
                        res = upsert_link(
                            db,
                            site,
                            DiscoveredLink(
                                source_url=url,
                                target_url=l.href,
                                anchor=l.anchor,
                                rel_raw=l.rel_raw,
                                placement=l.placement,
                                context=l.context,
                                first_seen=seen,
                                last_seen=seen,
                                evidence_source="common_crawl",
                                provenance="observed",
                            ),
                        )
                        if res in ("new", "updated"):
                            stats[res] += 1
                            found_cc += 1
            db.record_source("common_crawl", "ok", found_cc, indexes[0].get("id", ""))
    except BudgetExceeded as exc:
        state.error(str(exc))

    state.findings += stats["new"] + stats["mentions"]
    return stats


# ---------------------------------------------------------------------------- verification
def verify(db, client, site: WebsiteConfig, state, settings: dict, limit: int | None = None) -> dict:
    vcfg = settings.get("verification", {})
    threshold = int(vcfg.get("lost_after_consecutive_misses", 2))
    reverify = int(vcfg.get("reverify_after_days", 7))
    limit = limit or int(settings.get("crawl", {}).get("budget", {}).get("max_verifications_per_run", 200))
    cutoff = (datetime.now(UTC) - timedelta(days=reverify)).isoformat()
    rows = db.q(
        """SELECT * FROM backlinks WHERE website_id=? AND status != 'lost' AND
           (last_verified IS NULL OR last_verified < ? OR status='potentially_lost')
           ORDER BY last_verified IS NOT NULL, last_verified LIMIT ?""",
        (site.id, cutoff, limit),
    )
    stats = {"checked": 0, "present": 0, "absent": 0, "inconclusive": 0, "lost": 0}
    for row in rows:
        b = dict(row)
        try:
            r = client.get(b["source_url"], source="html")
        except BudgetExceeded as exc:
            state.error(str(exc))
            break
        stats["checked"] += 1
        now = now_iso()
        if r.error in ("blocked_by_robots_txt", "access_restricted") or (r.error or "").startswith("unsafe"):
            result = "blocked_robots" if r.error == "blocked_by_robots_txt" else "access_restricted"
            _check(db, b, result, r.status, r.error, set_fields={"last_check_result": result})
            stats["inconclusive"] += 1
            continue
        if r.status in (404, 410):
            _miss(db, b, threshold, r.status, f"source page returned HTTP {r.status}", stats)
            continue
        if r.is_network_failure or not r.ok:
            # Temporary failures never count toward "lost".
            _check(
                db,
                b,
                "fetch_error",
                r.status,
                r.error or f"HTTP {r.status}",
                set_fields={"last_check_result": "fetch_error"},
            )
            stats["inconclusive"] += 1
            continue
        page = parse_html(r.body, r.final_url)
        record_outlinks(db, page)
        found = page.links_to(site.domain)
        if not found:
            _miss(db, b, threshold, r.status, "page fetched; no link to site found", stats)
            continue
        tgt = canonical_url(b["target_url"])
        match = next((l for l in found if canonical_url(l.href) == tgt), None)
        if match is None and not b["target_known"]:
            match = found[0]
        if match is None:
            _miss(db, b, threshold, r.status, "page links to site but not to this target URL", stats)
            continue
        relevance = relevance_for_text(page.text, page.top_terms, site.topics, site.keywords)
        fields = {
            "anchor": match.anchor,
            "rel": match.rel,
            "rel_raw": match.rel_raw,
            "placement": match.placement,
            "context_snippet": match.context,
            "page_relevance": relevance,
            "page_outbound_links": page.outbound_links,
            "page_words": page.words,
            "page_title": page.title,
            "last_seen": now[:10],
            "last_verified": now,
            "last_check_result": "present",
            "consecutive_misses": 0,
            "status": "active",
        }
        if not b["target_known"]:
            new_id = link_id(site.id, b["source_url"], match.href)
            if db.one("SELECT 1 FROM backlinks WHERE id=?", (new_id,)) and new_id != b["id"]:
                with db.tx() as c:  # merge placeholder into the concrete record
                    c.execute("UPDATE backlinks SET first_seen=MIN(first_seen, ?) WHERE id=?", (b["first_seen"], new_id))
                    c.execute("DELETE FROM backlinks WHERE id=?", (b["id"],))
                b["id"] = new_id
            else:
                fields.update({"id": new_id, "target_url": canonical_url(match.href), "target_known": 1})
        _check(db, b, "present", r.status, None, set_fields=fields)
        stats["present"] += 1
    state.findings += stats["lost"]
    db.record_source("html", "ok" if stats["checked"] else "never_run", stats["checked"])
    return stats


def _check(db, b: dict, result: str, status: int, detail: str | None, set_fields: dict) -> None:
    with db.tx() as c:
        c.execute(
            "INSERT INTO backlink_checks(backlink_id, checked_at, result, http_status, detail) VALUES (?,?,?,?,?)",
            (set_fields.get("id", b["id"]), now_iso(), result, status, detail),
        )
        if set_fields:
            cols = ", ".join(f"{k}=?" for k in set_fields)
            c.execute(f"UPDATE backlinks SET {cols} WHERE id=?", (*set_fields.values(), b["id"]))  # noqa: S608


def _miss(db, b: dict, threshold: int, status: int, detail: str, stats: dict) -> None:
    misses = int(b["consecutive_misses"]) + 1
    new_status = "lost" if misses >= threshold else "potentially_lost"
    stats["absent"] += 1
    if new_status == "lost":
        stats["lost"] += 1
    fields = {"consecutive_misses": misses, "status": new_status, "last_verified": now_iso(), "last_check_result": "absent"}
    if new_status == "lost":
        fields["lost_at"] = now_iso()
    _check(db, b, "absent", status, detail, set_fields=fields)


def add_candidates(db, site: WebsiteConfig, urls: list[str], reason: str) -> int:
    from ..security.urls import UnsafeURLError, validate_url_syntax

    n = 0
    with db.tx() as c:
        for u in urls:
            try:
                u = validate_url_syntax(u)
            except UnsafeURLError:
                continue
            n += c.execute(
                "INSERT OR IGNORE INTO candidate_urls(url, website_id, reason, added_at) VALUES (?,?,?,?)",
                (u, site.id, reason, now_iso()),
            ).rowcount
    return n
