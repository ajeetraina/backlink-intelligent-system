"""Write dashboard snapshots (docs/data-contract.ts) for one data mode.

data/public/<mode>/   - sanitized, safe to commit and deploy publicly
data/private/<mode>/  - Search Console-derived links, outreach drafts, GSC performance (git-ignored;
                        only served behind the Cloudflare Pages auth middleware)
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, UTC
from pathlib import Path

from . import __version__
from .agents import AGENTS
from .agents.authority import detect_alerts, latest
from .forensics.collect import domain_row
from .providers.base import LIMITATIONS, SOURCE_LABELS
from .scoring.bis import compute_bis
from .settings import ROOT
from .util import now_iso

DISCLAIMER = (
    "Backlink data comes from imported exports and public sources and is not a complete index of the web. "
    "Moz DA, Ahrefs DR and Semrush AS are shown only when legitimately imported; otherwise 'Not available'. "
    "The Backlink Intelligence Score (BIS) is an internal metric, not a Google, Moz or Ahrefs score."
)
CLASSES = ("high", "moderate", "low", "suspicious", "insufficient_evidence")


def _ago(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat()


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str))
    tmp.replace(path)


def _metric(db, domain: str, metric: str):
    s = latest(db, domain, metric)
    if not s or s["provenance"] != "imported":
        return None
    return {"value": s["value"], "as_of": s["as_of"], "source": s["source"], "provenance": "imported"}


def website_payload(db, site, settings) -> dict:
    rows = [dict(r) for r in db.q("SELECT * FROM backlinks WHERE website_id=?", (site.id,))]
    live = [b for b in rows if b["status"] != "lost"]
    domains = {d: domain_row(db, d) for d in {b["source_domain"] for b in live}}
    bis = compute_bis(rows, domains, settings.get("bis_weights"))
    dist = {c: 0 for c in CLASSES}
    for b in live:
        dist[b["quality_class"]] = dist.get(b["quality_class"], 0) + 1
    last_disc = db.one("SELECT MAX(finished_at) m FROM agent_runs WHERE agent='backlink_discovery' AND status!='error'")
    last_ver = max((b["last_verified"] for b in rows if b["last_verified"]), default=None)
    stale_days = int(settings.get("freshness", {}).get("stale_after_days", 10))
    inv_flags = 0
    for r in db.q("SELECT data FROM investigations WHERE website_id=?", (site.id,)):
        inv = json.loads(r["data"])
        if inv.get("visibility", "public") == "public":
            inv_flags += sum(1 for f in inv["findings"] if f["confidence"] in ("medium", "high"))
    return {
        "id": site.id,
        "domain": site.domain,
        "name": site.name,
        "category": site.category,
        "description": site.description,
        "competitors": site.competitors,
        "keywords": site.keywords,
        "stats": {
            "backlinks": len(live),
            "referring_domains": len({b["source_domain"] for b in live}),
            "new_7d": sum(1 for b in rows if (b["discovered_at"] or "") >= _ago(7)),
            "lost_7d": sum(1 for b in rows if b["status"] == "lost" and (b["lost_at"] or "") >= _ago(7)),
            "potentially_lost": sum(1 for b in rows if b["status"] == "potentially_lost"),
            **{k: sum(1 for b in live if b["rel"] == k) for k in ("follow", "nofollow", "sponsored", "ugc")},
        },
        "bis": bis,
        "authority": {m: _metric(db, site.domain, m) for m in ("moz_da", "ahrefs_dr", "semrush_as")},
        "quality_distribution": dist,
        "suspicious_indicators": dist.get("suspicious", 0) + inv_flags,
        "freshness": {
            "last_discovery": last_disc["m"] if last_disc else None,
            "last_verification": last_ver,
            "stale": bool(last_ver and last_ver < _ago(stale_days)) or (bool(rows) and not last_ver),
        },
        "is_demo": bool(db.is_demo),
    }


def backlink_payload(b: dict) -> dict:
    return {
        "id": b["id"],
        "website_id": b["website_id"],
        "source_domain": b["source_domain"],
        "source_url": b["source_url"],
        "target_url": b["target_url"],
        "anchor": b["anchor"],
        "rel": b["rel"],
        "rel_raw": b["rel_raw"],
        "first_seen": b["first_seen"],
        "last_seen": b["last_seen"],
        "last_verified": b["last_verified"],
        "status": b["status"],
        "quality_score": b["quality_score"],
        "quality_class": b["quality_class"],
        "quality_reasons": json.loads(b["quality_reasons"] or "[]"),
        "evidence_source": b["evidence_source"],
        "provenance": b["provenance"],
        "is_demo": bool(b["is_demo"]),
    }


def _strip_private_keys(obj):
    if isinstance(obj, dict):
        return {k: _strip_private_keys(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [_strip_private_keys(x) for x in obj]
    return obj


def export(db, settings: dict, out_root: Path | None = None, private_root: Path | None = None) -> dict:
    mode = "demo" if db.is_demo else "live"
    pub = (out_root or ROOT / "data" / "public") / mode
    priv = (private_root or ROOT / "data" / "private") / mode
    sites = db.websites()

    websites = [website_payload(db, s, settings) for s in sites]
    _write(pub / "websites.json", websites)

    all_links = [dict(r) for r in db.q("SELECT * FROM backlinks ORDER BY first_seen DESC")]
    _write(pub / "backlinks.json", [backlink_payload(b) for b in all_links if b["visibility"] == "public"])
    _write(priv / "backlinks_all.json", [backlink_payload(b) | {"visibility": b["visibility"]} for b in all_links])

    rd: dict[tuple, dict] = {}
    for b in all_links:
        if b["visibility"] != "public" or b["status"] == "lost":
            continue
        key = (b["website_id"], b["source_domain"])
        e = rd.setdefault(
            key,
            {
                "website_id": b["website_id"],
                "domain": b["source_domain"],
                "backlinks": 0,
                "follow": 0,
                "first_seen": b["first_seen"],
                "last_seen": b["last_seen"],
                "_q": [],
                "_rel": [],
                "is_demo": bool(b["is_demo"]),
            },
        )
        e["backlinks"] += 1
        e["follow"] += b["rel"] == "follow"
        e["first_seen"] = min(e["first_seen"], b["first_seen"])
        e["last_seen"] = max(e["last_seen"], b["last_seen"])
        if b["quality_score"] is not None:
            e["_q"].append(b["quality_score"])
        if b["page_relevance"] is not None:
            e["_rel"].append(b["page_relevance"])
    rds = []
    for e in rd.values():
        info = domain_row(db, e["domain"])
        e["avg_quality"] = round(sum(e["_q"]) / len(e["_q"]), 1) if e["_q"] else None
        e["topical_relevance"] = max(e["_rel"]) if e["_rel"] else None
        e["registered"] = info.get("registered")
        e["first_archived"] = info.get("first_archived")
        rds.append(_strip_private_keys(e))
    _write(pub / "referring_domains.json", sorted(rds, key=lambda x: -x["backlinks"]))

    history: dict[str, list] = {}
    for r in db.q("SELECT * FROM history ORDER BY date"):
        history.setdefault(r["website_id"], []).append(
            {
                "date": r["date"],
                "backlinks": r["backlinks"],
                "referring_domains": r["referring_domains"],
                "new": r["new"],
                "lost": r["lost"],
                "bis": r["bis"],
            }
        )
    _write(pub / "history.json", history)

    site_by_domain = {s.domain: s.id for s in sites}
    snaps = [
        {
            "domain": r["domain"],
            "website_id": site_by_domain.get(r["domain"]),
            "metric": r["metric"],
            "value": r["value"],
            "as_of": r["as_of"],
            "source": r["source"],
            "provenance": r["provenance"],
            "is_demo": bool(r["is_demo"]),
        }
        for r in db.q(
            "SELECT * FROM authority_snapshots WHERE metric IN ('moz_da','ahrefs_dr','semrush_as','bis') ORDER BY as_of"
        )
    ]
    _write(pub / "authority.json", {"snapshots": snaps, "alerts": detect_alerts(db, settings)})

    comp = {}
    for s in sites:
        view = json.loads(db.get_meta(f"competitor_view:{s.id}") or "null") or {
            "competitors": [
                {"domain": c, "source": "configured", "known_referring_domains": 0, "overlap_with_site": 0}
                for c in s.competitors
            ],
            "gap": [],
            "top_assets": [],
            "matrix_domains": [s.domain] + s.competitors,
        }
        comp[s.id] = _strip_private_keys(view)
    _write(pub / "competitors.json", {"websites": comp})

    invs = [json.loads(r["data"]) for r in db.q("SELECT data FROM investigations ORDER BY generated_at DESC")]
    _write(
        pub / "forensics.json",
        {"investigations": [_strip_private_keys(i) for i in invs if i.get("visibility", "public") == "public"]},
    )
    _write(
        priv / "forensics_private.json",
        {"investigations": [_strip_private_keys(i) for i in invs if i.get("visibility") == "private"]},
    )

    opps = [json.loads(r["data"]) for r in db.q("SELECT data, status FROM opportunities")]
    for o, r in zip(opps, db.q("SELECT status FROM opportunities")):
        o["status"] = r["status"]
    order = {"high": 0, "medium": 1, "low": 2}
    opps.sort(key=lambda o: (not o.get("validated"), order[o["priority"]], -o["relevance"]))
    _write(pub / "opportunities.json", opps)

    content: dict[str, list] = {s.id: [] for s in sites}
    for r in db.q("SELECT website_id, data FROM content_recommendations"):
        content.setdefault(r["website_id"], []).append(json.loads(r["data"]))
    _write(pub / "content.json", content)

    drafts = db.q("SELECT * FROM outreach_drafts ORDER BY created_at DESC")
    counts = {k: sum(1 for d in drafts if d["status"] == k) for k in ("draft", "approved", "rejected", "sent_manually")}
    _write(
        pub / "outreach.json",
        {
            "drafts": counts["draft"],
            "approved": counts["approved"],
            "rejected": counts["rejected"],
            "sent_manually": counts["sent_manually"],
            "note": "Drafts are private. Nothing is ever sent automatically; every message "
            "requires administrator approval and is sent manually.",
        },
    )
    from .agents.outreach import to_json

    _write(priv / "outreach_drafts.json", to_json(drafts))

    _write(pub / "reports.json", report_index(mode))
    _write(pub / "agents.json", agent_runs_payload(db, settings))

    statuses = {r["name"]: dict(r) for r in db.q("SELECT * FROM source_status")}
    sources = []
    for name, label in SOURCE_LABELS.items():
        st = statuses.get(name)
        status = st["status"] if st else ("not_configured" if name == "commercial_api" else "never_run")
        sources.append(
            {
                "name": name,
                "label": label,
                "last_run": st["last_run"] if st else None,
                "status": status,
                "records": st["records"] if st else 0,
                "limitations": LIMITATIONS[name],
            }
        )
    meta = {
        "schema_version": 1,
        "data_mode": mode,
        "generated_at": now_iso(),
        "app_version": __version__,
        "disclaimer": DISCLAIMER + (" THIS IS DEMONSTRATION DATA - NOT REAL MEASUREMENTS." if mode == "demo" else ""),
        "coverage": {
            "note": "Counts are a lower bound: they include only links found in imported exports and the "
            "public sources listed below.",
            "sources_used": sorted({b["evidence_source"] for b in all_links}),
        },
        "sources": sources,
    }
    _write(pub / "meta.json", meta)
    return {
        "mode": mode,
        "public_dir": str(pub),
        "private_dir": str(priv),
        "websites": len(websites),
        "backlinks_public": sum(1 for b in all_links if b["visibility"] == "public"),
        "backlinks_total": len(all_links),
        "opportunities": len(opps),
        "investigations": len(invs),
    }


def agent_runs_payload(db, settings: dict) -> list[dict]:
    out = []
    costs = settings.get("llm", {}).get("cost_per_mtok", {})
    for key, label in AGENTS.items():
        runs = [dict(r) for r in db.q("SELECT * FROM agent_runs WHERE agent=? ORDER BY started_at DESC LIMIT 15", (key,))]
        last = runs[0] if runs else None
        cost = last["cost_usd"] if last else None
        if last and cost is None and last["model"] in costs and last["tokens_in"] is not None:
            c = costs[last["model"]]
            cost = round((last["tokens_in"] * c["input"] + (last["tokens_out"] or 0) * c["output"]) / 1e6, 6)
        out.append(
            {
                "agent": key,
                "label": label,
                "status": last["status"] if last else "idle",
                "last_run": last["started_at"] if last else None,
                "duration_s": last["duration_s"] if last else None,
                "data_sources": json.loads(last["data_sources"]) if last else [],
                "findings": last["findings"] if last else 0,
                "errors": json.loads(last["errors"]) if last else [],
                "model": last["model"] if last else None,
                "tokens": {"input": last["tokens_in"], "output": last["tokens_out"] or 0}
                if last and last["tokens_in"] is not None
                else None,
                "estimated_cost_usd": cost,
                "history": [
                    {
                        "started_at": r["started_at"],
                        "status": r["status"],
                        "duration_s": r["duration_s"],
                        "findings": r["findings"],
                    }
                    for r in runs
                ],
            }
        )
    return out


def report_index(mode: str) -> list[dict]:
    base = ROOT / "reports" / ("demo" if mode == "demo" else "")
    entries = []
    for kind in ("daily", "weekly", "monthly"):
        for j in sorted((base / kind).glob("*.json"), reverse=True)[:60]:
            try:
                data = json.loads(j.read_text())
            except ValueError:
                continue
            rel = j.relative_to(ROOT / "reports")
            entries.append(
                {
                    "id": f"{kind}-{j.stem}",
                    "kind": kind,
                    "period": data.get("period", j.stem),
                    "generated_at": data.get("generated_at"),
                    "markdown_path": str(rel.with_suffix(".md")),
                    "json_path": str(rel),
                    "headline": data.get("headline", ""),
                    "highlights": data.get("highlights", [])[:5],
                }
            )
    return sorted(entries, key=lambda e: e["generated_at"] or "", reverse=True)
