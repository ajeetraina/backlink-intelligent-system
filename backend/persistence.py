"""Versioned JSON snapshot persistence.

Production persistence uses the committed, sanitized snapshot in data/public/live (versioned by git) plus
the SQLite database cached between GitHub Actions runs. If the cache is missing (evicted after 7 days of
inactivity, or a new fork), `bis hydrate` rebuilds a database from the snapshot so history, metrics and
public backlinks are never lost. Private data (Search Console) is not in the snapshot by design and must
be re-imported in that case.
"""

from __future__ import annotations

import json
from pathlib import Path

from .settings import ROOT
from .util import now_iso


def hydrate(db, snapshot_dir: Path | None = None) -> dict:
    if db.is_demo:
        raise RuntimeError("hydrate is for live databases")
    snap = snapshot_dir or ROOT / "data" / "public" / "live"
    if not (snap / "meta.json").exists():
        return {"hydrated": False, "reason": f"no snapshot at {snap}"}
    if json.loads((snap / "meta.json").read_text()).get("data_mode") != "live":
        raise RuntimeError("refusing to hydrate a live database from a non-live snapshot")
    if db.one("SELECT COUNT(*) n FROM backlinks")["n"]:
        return {"hydrated": False, "reason": "database is not empty"}
    counts = {"backlinks": 0, "history": 0, "metrics": 0}

    def load(name, default):
        p = snap / f"{name}.json"
        return json.loads(p.read_text()) if p.exists() else default

    with db.tx() as c:
        for b in load("backlinks", []):
            c.execute(
                """INSERT OR IGNORE INTO backlinks(id, website_id, source_url, source_domain, target_url, anchor, rel,
                   rel_raw, first_seen, last_seen, discovered_at, last_verified, last_check_result, status, evidence_source,
                   provenance, visibility, quality_score, quality_class, quality_reasons)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'public',?,?,?)""",
                (
                    b["id"],
                    b["website_id"],
                    b["source_url"],
                    b["source_domain"],
                    b["target_url"],
                    b["anchor"],
                    b["rel"],
                    b["rel_raw"],
                    b["first_seen"],
                    b["last_seen"],
                    now_iso(),
                    b["last_verified"],
                    "present" if b["status"] == "active" else "not_checked",
                    b["status"],
                    b["evidence_source"],
                    b["provenance"],
                    b["quality_score"],
                    b["quality_class"],
                    json.dumps(b["quality_reasons"]),
                ),
            )
            counts["backlinks"] += 1
        for site_id, points in load("history", {}).items():
            for p in points:
                c.execute(
                    "INSERT OR IGNORE INTO history VALUES (?,?,?,?,?,?,?)",
                    (site_id, p["date"], p["backlinks"], p["referring_domains"], p["new"], p["lost"], p["bis"]),
                )
                counts["history"] += 1
        for s in load("authority", {}).get("snapshots", []):
            c.execute(
                """INSERT OR IGNORE INTO authority_snapshots(id, domain, metric, value, as_of, source, provenance,
                   imported_at) VALUES (?,?,?,?,?,?,?,?)""",
                (
                    f"h-{s['domain']}-{s['metric']}-{s['as_of']}",
                    s["domain"],
                    s["metric"],
                    s["value"],
                    s["as_of"],
                    s["source"],
                    s["provenance"],
                    now_iso(),
                ),
            )
            counts["metrics"] += 1
    db.set_meta("hydrated_from_snapshot", now_iso())
    return {"hydrated": True, **counts}
