"""Agent 3 - Domain Authority Intelligence: store imported third-party metrics with provenance,
record BIS history, detect unusual changes. Never fabricates DA/DR/AS/traffic values."""

from __future__ import annotations

from ..util import now_iso, stable_id, today

PROPRIETARY = ("moz_da", "ahrefs_dr", "semrush_as")


def store_metrics(db, metrics: list[dict]) -> int:
    n = 0
    with db.tx() as c:
        for m in metrics:
            sid = stable_id(m["domain"], m["metric"], m["as_of"], m["source"])
            n += c.execute(
                """INSERT INTO authority_snapshots(id, domain, metric, value, as_of, source, provenance, imported_at,
                   is_demo) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value""",
                (
                    sid,
                    m["domain"],
                    m["metric"],
                    float(m["value"]),
                    m["as_of"],
                    m["source"],
                    m.get("provenance", "imported"),
                    now_iso(),
                    1 if db.is_demo else 0,
                ),
            ).rowcount
    return n


def record_bis(db, domain: str, score: float | None) -> None:
    if score is None:
        return
    store_metrics(
        db,
        [
            {
                "domain": domain,
                "metric": "bis",
                "value": score,
                "as_of": today(),
                "source": "Backlink Intelligence Score (internal)",
                "provenance": "inferred",
            }
        ],
    )


def latest(db, domain: str, metric: str) -> dict | None:
    r = db.one("SELECT * FROM authority_snapshots WHERE domain=? AND metric=? ORDER BY as_of DESC LIMIT 1", (domain, metric))
    return dict(r) if r else None


def detect_alerts(db, settings: dict) -> list[dict]:
    cfg = settings.get("authority_alerts", {})
    min_change = float(cfg.get("min_point_change", 8))
    alerts = []
    domains = [r["domain"] for r in db.q("SELECT DISTINCT domain FROM authority_snapshots")]
    for d in domains:
        rd = [
            dict(r)
            for r in db.q(
                """SELECT * FROM authority_snapshots WHERE domain=? AND
                                       metric='referring_domains_ext' ORDER BY as_of""",
                (d,),
            )
        ]
        for metric in PROPRIETARY:
            snaps = [
                dict(r)
                for r in db.q("SELECT * FROM authority_snapshots WHERE domain=? AND metric=? ORDER BY as_of", (d, metric))
            ]
            for a, b in zip(snaps, snaps[1:]):
                delta = b["value"] - a["value"]
                if abs(delta) < min_change:
                    continue
                before = [r for r in rd if r["as_of"] <= a["as_of"]]
                after = [r for r in rd if r["as_of"] <= b["as_of"]]
                rd_change = (after[-1]["value"] - before[-1]["value"]) if before and after else None
                if rd_change is None:
                    expl = "No referring-domain counts were imported for this window, so the change cannot be compared."
                    conf = "low"
                elif (
                    before[-1]["value"]
                    and rd_change / before[-1]["value"] < cfg.get("rd_growth_ratio_threshold", 0.15)
                    and delta > 0
                ):
                    expl = (
                        f"Metric rose {delta:+.0f} while vendor-reported referring domains changed by {rd_change:+.0f}; "
                        "growth is not explained by link growth (vendor recalculation is a common cause)."
                    )
                    conf = "medium"
                else:
                    expl = f"Change accompanied by {rd_change:+.0f} referring domains."
                    conf = "low"
                alerts.append(
                    {
                        "domain": d,
                        "metric": metric,
                        "from_value": a["value"],
                        "to_value": b["value"],
                        "from_date": a["as_of"],
                        "to_date": b["as_of"],
                        "referring_domain_change": rd_change,
                        "explanation": expl,
                        "confidence": conf,
                    }
                )
    return alerts
