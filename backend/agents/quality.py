"""Agent 5 - Link Quality & Spam Detection: score every backlink with explanations.
Never removes links or submits disavow files."""

from __future__ import annotations

import json

from ..forensics.collect import domain_row
from ..scoring.link_quality import score_backlink
from ..settings import WebsiteConfig


def _network_flags(db) -> dict[str, set[str]]:
    """Domain -> forensic signal names, from the latest investigations."""
    flags: dict[str, set[str]] = {}
    analysed: set[str] = set()
    for r in db.q("SELECT data FROM investigations"):
        inv = json.loads(r["data"])
        for n in inv.get("graph", {}).get("nodes", []):
            if n["kind"] == "referring_domain":
                analysed.add(n["id"])
        for f in inv.get("findings", []):
            if f["confidence"] == "low":
                continue  # low-confidence indicators do not affect link scores
            for d in f.get("_flagged", []):
                flags.setdefault(d, set()).add(f["signal"])
    return {d: flags.get(d, set()) for d in analysed}


def score_site(db, site: WebsiteConfig, state) -> dict:
    flags = _network_flags(db)
    traffic = {
        r["domain"]: r["value"]
        for r in db.q("SELECT domain, value FROM authority_snapshots WHERE metric='organic_traffic_ext' ORDER BY as_of")
    }
    dist: dict[str, int] = {}
    rows = db.q("SELECT * FROM backlinks WHERE website_id=?", (site.id,))
    with db.tx() as c:
        for row in rows:
            b = dict(row)
            res = score_backlink(
                b,
                domain_row(db, b["source_domain"]),
                site.to_dict(),
                network_flags=flags.get(b["source_domain"]),
                source_traffic=traffic.get(b["source_domain"]),
            )
            c.execute(
                "UPDATE backlinks SET quality_score=?, quality_class=?, quality_reasons=? WHERE id=?",
                (res.score, res.klass, json.dumps(res.reasons), b["id"]),
            )
            dist[res.klass] = dist.get(res.klass, 0) + 1
    state.findings += dist.get("suspicious", 0)
    return {"scored": len(rows), "distribution": dist}
