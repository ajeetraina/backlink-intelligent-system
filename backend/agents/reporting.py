"""Agent 9b - Reporting: daily, weekly and monthly Markdown + JSON reports.

Public reports never include Search Console-derived URLs or outreach drafts (only aggregate counts).
Every statement is tagged as [Observed] (directly measured / imported) or [Inferred]
(derived by heuristics) or [AI-generated] when produced by a language model via Docker Agent.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, UTC
from pathlib import Path

from ..export import website_payload
from ..providers.base import LIMITATIONS
from ..settings import ROOT
from ..util import now_iso

WINDOWS = {"daily": 1, "weekly": 7, "monthly": 30}


def _since(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat()


def _period(kind: str, ref: date) -> str:
    if kind == "daily":
        return ref.isoformat()
    if kind == "weekly":
        y, w, _ = ref.isocalendar()
        return f"{y}-W{w:02d}"
    return ref.strftime("%Y-%m")


def build(db, settings: dict, kind: str, ref: date | None = None) -> dict:
    ref = ref or datetime.now(UTC).date()
    days = WINDOWS[kind]
    since = _since(days)
    sites = db.websites()
    sections, highlights, actions = [], [], []
    for s in sites:
        w = website_payload(db, s, settings)
        new = [
            dict(r)
            for r in db.q(
                """SELECT * FROM backlinks WHERE website_id=? AND discovered_at>=?
                                       ORDER BY discovered_at DESC""",
                (s.id, since),
            )
        ]
        lost = [
            dict(r)
            for r in db.q("SELECT * FROM backlinks WHERE website_id=? AND status='lost' AND lost_at>=?", (s.id, since))
        ]
        pot = db.one("SELECT COUNT(*) n FROM backlinks WHERE website_id=? AND status='potentially_lost'", (s.id,))["n"]
        new_rd = db.q(
            """SELECT source_domain, MIN(discovered_at) d FROM backlinks WHERE website_id=?
                         GROUP BY source_domain HAVING d>=?""",
            (s.id, since),
        )
        opps = [json.loads(r["data"]) for r in db.q("SELECT data FROM opportunities WHERE website_id=?", (s.id,))]
        top_opps = sorted(
            [o for o in opps if o.get("validated") and o["priority"] == "high"], key=lambda o: -o["relevance"]
        )[:5]
        susp = [
            dict(r)
            for r in db.q(
                """SELECT source_domain, source_url, quality_reasons FROM backlinks WHERE
                                        website_id=? AND quality_class='suspicious' AND visibility='public'""",
                (s.id,),
            )
        ]
        comp = json.loads(db.get_meta(f"competitor_view:{s.id}") or "{}")
        hist = [
            dict(r)
            for r in db.q(
                "SELECT * FROM history WHERE website_id=? AND date>=? ORDER BY date",
                (s.id, (ref - timedelta(days=days)).isoformat()),
            )
        ]
        auth = dict(w["authority"])
        organic = _organic(db, s.domain, ref, days) if kind == "monthly" else None
        sec = {
            "website": s.id,
            "domain": s.domain,
            "new_backlinks": len(new),
            "new_backlinks_public": [
                {
                    "source_url": b["source_url"],
                    "target_url": b["target_url"],
                    "anchor": b["anchor"],
                    "rel": b["rel"],
                    "evidence_source": b["evidence_source"],
                }
                for b in new
                if b["visibility"] == "public"
            ][:25],
            "lost_backlinks": len(lost),
            "lost_backlinks_public": [
                {"source_url": b["source_url"], "target_url": b["target_url"]} for b in lost if b["visibility"] == "public"
            ][:25],
            "potentially_lost": pot,
            "new_referring_domains": len(new_rd),
            "stats": w["stats"],
            "bis": {"score": w["bis"]["score"], "confidence": w["bis"]["confidence"]},
            "authority": auth,
            "top_opportunities": [
                {
                    "site": o["site_name"],
                    "url": o["source_url"],
                    "category": o["category"],
                    "relevance": o["relevance"],
                    "next_action": o["next_action"],
                }
                for o in top_opps
            ],
            "suspicious_links": [
                {"source_url": x["source_url"], "reasons": json.loads(x["quality_reasons"])[:2]} for x in susp
            ][:10],
            "competitor_gap_domains": len(comp.get("gap", [])),
            "suggested_competitors": [c["domain"] for c in comp.get("competitors", []) if c["source"] == "suggested"],
            "trend": _trend(hist),
            "organic": organic,
        }
        sections.append(sec)
        if new:
            highlights.append(f"{s.name}: {len(new)} newly discovered backlink(s) [Observed]")
        if lost:
            highlights.append(f"{s.name}: {len(lost)} backlink(s) confirmed lost after repeated checks [Observed]")
        if top_opps:
            highlights.append(f"{s.name}: {len(top_opps)} validated high-priority opportunit(ies) [Inferred]")
        if not w["stats"]["backlinks"]:
            actions.append(
                f"{s.name}: import a Search Console links export or vendor CSV to establish a baseline "
                f"(`bis import gsc FILE --website {s.id}`)."
            )
        if pot:
            actions.append(f"{s.name}: {pot} link(s) missing on last check - will be re-verified before being marked lost.")
        for o in top_opps[:3]:
            actions.append(f"{s.name}: {o['next_action']} ({o['source_url']}) [Inferred]")
        if susp:
            actions.append(
                f"{s.name}: review {len(susp)} potentially suspicious link(s); no automatic disavow is performed."
            )

    from .authority import detect_alerts

    alerts = [a for a in detect_alerts(db, settings) if a["to_date"] >= (ref - timedelta(days=max(days, 31))).isoformat()]
    runs = [
        dict(r)
        for r in db.q(
            "SELECT agent, status, duration_s, findings, errors FROM agent_runs WHERE started_at>=? ORDER BY started_at",
            (since,),
        )
    ]
    statuses = [dict(r) for r in db.q("SELECT * FROM source_status")]
    report = {
        "kind": kind,
        "period": _period(kind, ref),
        "generated_at": now_iso(),
        "data_mode": "demo" if db.is_demo else "live",
        "headline": (
            f"{sum(x['new_backlinks'] for x in sections)} new / {sum(x['lost_backlinks'] for x in sections)} "
            f"lost backlinks across {len(sections)} websites"
        ),
        "highlights": highlights,
        "websites": sections,
        "authority_alerts": alerts,
        "recommended_actions": actions,
        "coverage_limitations": [
            {
                "source": s["name"],
                "status": s["status"],
                "last_run": s["last_run"],
                "limitation": LIMITATIONS.get(s["name"], ""),
            }
            for s in statuses
        ],
        "agent_summary": runs,
    }
    return report


def _organic(db, domain: str, ref: date, days: int) -> dict:
    """Organic performance comparison from imported data only (vendor traffic estimates are public-safe;
    Search Console clicks/impressions are private and only appear in the private report)."""
    start = (ref - timedelta(days=days)).isoformat()
    prev = (ref - timedelta(days=2 * days)).isoformat()
    out = {}
    for metric, private in (("organic_traffic_ext", False), ("gsc_clicks", True), ("gsc_impressions", True)):
        cur = db.one(
            "SELECT SUM(value) v, COUNT(*) n FROM authority_snapshots WHERE domain=? AND metric=? AND as_of>?",
            (domain, metric, start),
        )
        old = db.one(
            """SELECT SUM(value) v, COUNT(*) n FROM authority_snapshots WHERE domain=? AND metric=? AND as_of>?
                        AND as_of<=?""",
            (domain, metric, prev, start),
        )
        if metric == "organic_traffic_ext":  # estimates are point-in-time, compare latest values
            cur = db.one(
                "SELECT value v, 1 n FROM authority_snapshots WHERE domain=? AND metric=? AND as_of>? "
                "ORDER BY as_of DESC LIMIT 1",
                (domain, metric, start),
            ) or {"v": None, "n": 0}
            old = db.one(
                "SELECT value v, 1 n FROM authority_snapshots WHERE domain=? AND metric=? AND as_of<=? "
                "ORDER BY as_of DESC LIMIT 1",
                (domain, metric, start),
            ) or {"v": None, "n": 0}
        if cur["n"]:
            out[metric] = {"current": cur["v"], "previous": old["v"] if old["n"] else None, "private": private}
    return out


def _trend(hist: list[dict]) -> dict:
    if len(hist) < 2:
        return {"available": False}
    a, b = hist[0], hist[-1]
    return {
        "available": True,
        "from": a["date"],
        "to": b["date"],
        "backlinks_change": b["backlinks"] - a["backlinks"],
        "referring_domains_change": b["referring_domains"] - a["referring_domains"],
        "bis_change": (b["bis"] - a["bis"]) if a["bis"] is not None and b["bis"] is not None else None,
    }


def to_markdown(r: dict, public: bool = True) -> str:
    demo = r["data_mode"] == "demo"
    L = [f"# {r['kind'].capitalize()} Backlink Intelligence Report — {r['period']}", ""]
    if demo:
        L += ["> **DEMONSTRATION DATA — not real measurements.**", ""]
    L += [
        f"_Generated {r['generated_at']}. Legend: **[Observed]** measured or imported data · **[Inferred]** "
        f"heuristic analysis · **[AI-generated]** language-model output._",
        "",
        f"**{r['headline']}**",
        "",
    ]
    if r["highlights"]:
        L += ["## Highlights", ""] + [f"- {h}" for h in r["highlights"]] + [""]
    for s in r["websites"]:
        st = s["stats"]
        L += [
            f"## {s['domain']}",
            "",
            f"- Known backlinks: **{st['backlinks']}** from **{st['referring_domains']}** referring domains "
            f"(follow {st['follow']}, nofollow {st['nofollow']}, sponsored {st['sponsored']}, ugc {st['ugc']}) "
            f"[Observed]",
            f"- New backlinks: {s['new_backlinks']} · new referring domains: {s['new_referring_domains']} · lost: "
            f"{s['lost_backlinks']} · pending re-check: {s['potentially_lost']} [Observed]",
            f"- Backlink Intelligence Score (internal): "
            f"{s['bis']['score'] if s['bis']['score'] is not None else 'n/a'} (confidence {s['bis']['confidence']}%) "
            f"[Inferred]",
        ]
        for m, label in (("moz_da", "Moz DA"), ("ahrefs_dr", "Ahrefs DR"), ("semrush_as", "Semrush AS")):
            v = s["authority"].get(m)
            shown = f"{v['value']:.0f} (as of {v['as_of']}, {v['source']}) [Observed]" if v else "Not available"
            L.append(f"- {label}: {shown}")
        if s["trend"]["available"]:
            t = s["trend"]
            L.append(
                f"- Trend {t['from']} → {t['to']}: backlinks {t['backlinks_change']:+d}, referring domains "
                f"{t['referring_domains_change']:+d}"
                + (f", BIS {t['bis_change']:+.1f}" if t["bis_change"] is not None else "")
                + " [Observed]"
            )
        org = s.get("organic")
        if org is not None:
            pub = {k: v for k, v in org.items() if not v["private"] or not public}
            if not pub:
                L.append(
                    "- Organic search performance: not available (import vendor traffic estimates or a Search "
                    "Console performance export"
                    + ("; Search Console figures appear only in the private report" if public else "")
                    + ")"
                )
            for k, v in pub.items():
                prev_txt = f" vs {v['previous']:.0f} previous period" if v["previous"] is not None else ""
                L.append(f"- Organic ({k}): {v['current']:.0f}{prev_txt} [Observed]")
        if s["new_backlinks_public"]:
            L += ["", "**New backlinks (public sources)**", ""]
            L += [
                f"- {b['source_url']} → {b['target_url']} · “{b['anchor'] or '—'}” · {b['rel']} · {b['evidence_source']}"
                for b in s["new_backlinks_public"][:15]
            ]
        if s["lost_backlinks_public"]:
            L += ["", "**Lost backlinks (confirmed by repeated checks)**", ""]
            L += [f"- {b['source_url']} → {b['target_url']}" for b in s["lost_backlinks_public"]]
        if s["top_opportunities"]:
            L += ["", "**Top validated opportunities** [Inferred — no link is guaranteed]", ""]
            L += [
                f"- [{o['category']}] {o['site']} — {o['url']} (relevance {o['relevance']:.0f}). {o['next_action']}"
                for o in s["top_opportunities"]
            ]
        if s["suspicious_links"]:
            L += ["", "**Potentially suspicious links** [Inferred — review manually, nothing is disavowed]", ""]
            L += [f"- {x['source_url']}: {'; '.join(x['reasons'])}" for x in s["suspicious_links"]]
        if s["competitor_gap_domains"] or s["suggested_competitors"]:
            L += [
                "",
                f"Competitor gap domains: {s['competitor_gap_domains']}"
                + (
                    f" · suggested competitors (co-citation): {', '.join(s['suggested_competitors'])}"
                    if s["suggested_competitors"]
                    else ""
                )
                + " [Inferred]",
            ]
        L.append("")
    if r["authority_alerts"]:
        L += ["## Authority metric changes", ""]
        L += [
            f"- {a['domain']} {a['metric']}: {a['from_value']:.0f} → {a['to_value']:.0f} ({a['from_date']} → "
            f"{a['to_date']}). {a['explanation']} (confidence {a['confidence']})"
            for a in r["authority_alerts"]
        ] + [""]
    L += ["## Recommended actions", ""] + ([f"1. {a}" for a in r["recommended_actions"]] or ["- None this period."]) + [""]
    L += ["## Data coverage & limitations", ""]
    L += [
        f"- **{c['source']}** ({c['status']}, last run {c['last_run'] or 'never'}): {c['limitation']}"
        for c in r["coverage_limitations"]
    ] or ["- No sources have run yet."]
    L += [
        "",
        "## Agent execution summary",
        "",
        "| Agent | Status | Duration (s) | Findings | Errors |",
        "|---|---|---|---|---|",
    ]
    L += [
        f"| {a['agent']} | {a['status']} | {a['duration_s'] or 0:.1f} | {a['findings']} | "
        f"{len(json.loads(a['errors'] or '[]'))} |"
        for a in r["agent_summary"]
    ]
    L += [
        "",
        "_Backlink coverage is a lower bound. BIS is an internal metric and is not Moz DA, Ahrefs DR or a "
        "Google ranking signal._",
        "",
    ]
    return "\n".join(L)


def write(db, settings: dict, kind: str, ref: date | None = None, out_dir: Path | None = None) -> dict:
    r = build(db, settings, kind, ref)
    base = out_dir or (ROOT / "reports" / ("demo" if db.is_demo else ""))
    path = base / kind / r["period"]
    path.parent.mkdir(parents=True, exist_ok=True)
    has_private = any(v["private"] for s in r["websites"] for v in (s.get("organic") or {}).values())
    if has_private:
        priv = ROOT / "data" / "private" / ("demo" if db.is_demo else "live") / "reports" / kind / r["period"]
        priv.parent.mkdir(parents=True, exist_ok=True)
        priv.with_suffix(".md").write_text(to_markdown(r, public=False))
        for s in r["websites"]:  # strip private metrics from the public JSON
            s["organic"] = {k: v for k, v in (s.get("organic") or {}).items() if not v["private"]}
    path.with_suffix(".json").write_text(json.dumps(r, indent=1, default=str))
    path.with_suffix(".md").write_text(to_markdown(r, public=True))
    return {
        "kind": kind,
        "period": r["period"],
        "markdown": str(path.with_suffix(".md")),
        "json": str(path.with_suffix(".json")),
        "headline": r["headline"],
    }
