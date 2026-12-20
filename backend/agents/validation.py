"""Agent 9a - Validation: checks findings from all other agents before they reach reports.

- Verifies opportunity evidence URLs are reachable (budget-limited, cached).
- Rejects unsupported claims (findings/opportunities without evidence).
- Flags duplicate opportunities (same site, same registrable source domain, same category).
- Flags stale data and verifies metric provenance.
- Strips forensic findings that lack evidence, alternatives or limitations.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta, UTC

from ..http import BudgetExceeded
from ..util import domain_of, now_iso, registrable_domain

PLATFORM_HOSTS = {
    "github.com": 2,
    "gitlab.com": 2,
    "medium.com": 1,
    "dev.to": 1,
    "substack.com": 0,
    "blogspot.com": 0,
    "wordpress.com": 0,
    "reddit.com": 2,
    "youtube.com": 1,
    "notion.site": 0,
}


def site_key(url: str) -> str:
    """Identity of the *publisher* behind a URL. On multi-tenant platforms the publisher is a path prefix
    (github.com/owner/repo, medium.com/@author) or a subdomain, not the registrable domain."""
    from urllib.parse import urlsplit

    host = domain_of(url)
    root = registrable_domain(host)
    depth = PLATFORM_HOSTS.get(root)
    if depth is None:
        return root
    if depth == 0:
        return host
    parts = [p for p in urlsplit(url).path.split("/") if p][:depth]
    return "/".join([root, *parts]).lower()


ALLOWED_METRIC_SOURCES = ("CSV import", "Backlink Intelligence Score (internal)", "commercial API", "Demo dataset")


def _issue(c, entity, eid, issue, detail=""):
    c.execute(
        "INSERT INTO validation_issues(checked_at, entity, entity_id, issue, detail) VALUES (?,?,?,?,?)",
        (now_iso(), entity, eid, issue, str(detail)[:500]),
    )


def validate(db, client, settings: dict, state, max_url_checks: int = 40) -> dict:
    stats = {
        "opportunities_validated": 0,
        "opportunities_rejected": 0,
        "duplicates": 0,
        "findings_removed": 0,
        "metric_issues": 0,
        "stale_websites": 0,
        "url_checks": 0,
    }
    with db.tx() as c:
        c.execute(
            "DELETE FROM validation_issues WHERE checked_at < ?", ((datetime.now(UTC) - timedelta(days=30)).isoformat(),)
        )

    # ---- opportunities
    opps = {
        r["id"]: json.loads(r["data"])
        for r in db.q("SELECT id, data FROM opportunities WHERE status NOT IN ('dismissed','won')")
    }
    groups: dict[tuple, list[str]] = defaultdict(list)
    for oid, o in opps.items():
        groups[(o["website_id"], site_key(o["source_url"]), o["category"])].append(oid)
    duplicates = set()
    for ids in groups.values():
        if len(ids) > 1:
            ids.sort(key=lambda i: -opps[i]["relevance"])
            duplicates.update(ids[1:])
    for oid, o in opps.items():
        notes: list[str] = []
        if not o.get("evidence"):
            valid, notes = False, ["Rejected: no supporting evidence (unsupported claim)."]
        elif oid in duplicates:
            valid, notes = False, ["Duplicate of a higher-relevance opportunity for the same domain and category."]
            stats["duplicates"] += 1
        elif o.get("validated"):
            valid, notes = True, o.get("validation_notes", [])
        elif client is not None and stats["url_checks"] < max_url_checks:
            try:
                res = client.get(o["source_url"], source="html")
                stats["url_checks"] += 1
                if res.status in (404, 410):
                    valid, notes = False, [f"Rejected: source URL returned HTTP {res.status}."]
                elif res.is_network_failure or res.error:
                    valid, notes = False, [f"Pending: source URL could not be re-checked ({res.error or res.status})."]
                else:
                    valid, notes = True, [f"Source URL verified reachable on {now_iso()[:10]}."]
            except BudgetExceeded as exc:
                state.error(str(exc))
                client = None
                valid, notes = False, ["Pending: not re-checked this run (crawl budget)."]
        else:
            valid, notes = False, ["Pending: not re-checked this run (crawl budget)."]
        o["validated"], o["validation_notes"] = valid, notes
        stats["opportunities_validated" if valid else "opportunities_rejected"] += 1
        with db.tx() as c:
            c.execute("UPDATE opportunities SET data=? WHERE id=?", (json.dumps(o), oid))
            if not valid:
                _issue(c, "opportunity", oid, "not_validated", "; ".join(notes))

    # ---- forensic findings
    for r in db.q("SELECT id, data FROM investigations"):
        inv = json.loads(r["data"])
        kept = []
        for f in inv["findings"]:
            if f.get("evidence") and f.get("alternative_explanations") and f.get("limitations"):
                kept.append(f)
            else:
                stats["findings_removed"] += 1
                with db.tx() as c:
                    _issue(c, "finding", f["id"], "unsupported_claim", f["title"])
        if len(kept) != len(inv["findings"]):
            inv["findings"] = kept
            with db.tx() as c:
                c.execute("UPDATE investigations SET data=? WHERE id=?", (json.dumps(inv), r["id"]))

    # ---- metric provenance
    for r in db.q("SELECT * FROM authority_snapshots"):
        bad = None
        if r["metric"] in ("moz_da", "ahrefs_dr", "semrush_as"):
            if r["provenance"] != "imported" or not any(s in r["source"] for s in ALLOWED_METRIC_SOURCES):
                bad = "proprietary metric without import provenance"
            elif not 0 <= r["value"] <= 100:
                bad = "value out of range"
        if bad:
            stats["metric_issues"] += 1
            with db.tx() as c:
                _issue(c, "metric", r["id"], "provenance", bad)
                c.execute("DELETE FROM authority_snapshots WHERE id=?", (r["id"],))

    # ---- stale data
    stale_days = int(settings.get("freshness", {}).get("stale_after_days", 10))
    cutoff = (datetime.now(UTC) - timedelta(days=stale_days)).isoformat()
    for w in db.q("SELECT id FROM websites WHERE active=1"):
        last = db.one("SELECT MAX(last_verified) m FROM backlinks WHERE website_id=?", (w["id"],))["m"]
        if last and last < cutoff:
            stats["stale_websites"] += 1
            with db.tx() as c:
                _issue(c, "website", w["id"], "stale", f"last verification {last}")
    state.findings += stats["opportunities_rejected"] + stats["findings_removed"] + stats["metric_issues"]
    return stats
