"""Deterministic pipelines (daily / weekly / monthly). These run without any language model, so the
whole MVP works at zero inference cost. The Docker Agent team (agents/team.yaml) orchestrates the same
steps through `bis` script tools and adds optional LLM narrative on top.

Daily pipeline (spec section 9):
 1 load website configs   2 collect backlink data   3 normalize/deduplicate   4 verify existing links
 5 detect new/lost        6 competitor analysis (when scheduled)   7 quality + forensics
 8 opportunities          9 validate findings   10 update snapshots   11 reports   12 dashboard export
 13 record execution status and errors (agent_runs, agents.json)
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, UTC

from .agents import authority, competitor, content_gap, discovery, opportunity, outreach, quality, reporting, validation
from .agents.runtime import track
from .export import export
from .forensics.collect import domain_row
from .forensics.engine import investigate
from .http import BudgetExceeded
from .scoring.bis import compute_bis
from .settings import load_opportunity_sources, load_websites
from .util import today

log = logging.getLogger("bis.pipeline")
STEPS = (
    "discovery",
    "verify",
    "competitors",
    "quality",
    "forensics",
    "opportunities",
    "validate",
    "content",
    "outreach",
    "snapshot",
    "report",
    "export",
)


def snapshot_history(db, settings: dict) -> None:
    for s in db.websites():
        rows = [dict(r) for r in db.q("SELECT * FROM backlinks WHERE website_id=?", (s.id,))]
        live = [b for b in rows if b["status"] != "lost"]
        domains = {d: domain_row(db, d) for d in {b["source_domain"] for b in live}}
        bis = compute_bis(rows, domains, settings.get("bis_weights"))
        t = today()
        with db.tx() as c:
            c.execute(
                """INSERT INTO history(website_id, date, backlinks, referring_domains, new, lost, bis)
                         VALUES (?,?,?,?,?,?,?) ON CONFLICT(website_id, date) DO UPDATE SET backlinks=excluded.backlinks,
                         referring_domains=excluded.referring_domains, new=excluded.new, lost=excluded.lost,
                         bis=excluded.bis""",
                (
                    s.id,
                    t,
                    len(live),
                    len({b["source_domain"] for b in live}),
                    sum(1 for b in rows if (b["discovered_at"] or "").startswith(t)),
                    sum(1 for b in rows if (b["lost_at"] or "").startswith(t)),
                    bis["score"],
                ),
            )
        authority.record_bis(db, s.domain, bis["score"])


def retention(db, settings: dict) -> dict:
    r = settings.get("retention", {})

    def ago(days):
        return (datetime.now(UTC) - timedelta(days=int(days))).isoformat()

    out = {}
    with db.tx() as c:
        out["http_cache"] = c.execute(
            "DELETE FROM http_cache WHERE fetched_at < ?", (ago(r.get("http_cache_days", 14)),)
        ).rowcount
        out["audit_log"] = c.execute("DELETE FROM audit_log WHERE ts < ?", (ago(r.get("audit_log_days", 365)),)).rowcount
        out["agent_runs"] = c.execute(
            "DELETE FROM agent_runs WHERE started_at < ?", (ago(r.get("agent_run_days", 180)),)
        ).rowcount
        out["lost_backlinks"] = c.execute(
            "DELETE FROM backlinks WHERE status='lost' AND lost_at < ?", (ago(r.get("lost_backlink_days", 365)),)
        ).rowcount
        out["backlink_checks"] = c.execute(
            "DELETE FROM backlink_checks WHERE checked_at < ?", (ago(r.get("agent_run_days", 180)),)
        ).rowcount
    return out


def run(
    db,
    client,
    settings: dict,
    kind: str = "daily",
    *,
    only: list[str] | None = None,
    website: str | None = None,
    with_competitors: bool | None = None,
    do_export: bool = True,
) -> dict:
    """Run a pipeline. `only` restricts to a subset of STEPS; `website` to one site id."""
    db.sync_websites(load_websites())
    sites = [s for s in db.websites() if website in (None, s.id)]
    if website and not sites:
        raise ValueError(f"unknown website id {website!r}")
    want = set(only or STEPS)
    weekly = kind in ("weekly", "monthly")
    if with_competitors is None:
        with_competitors = weekly or datetime.now(UTC).weekday() == 0
    summary: dict = {"kind": kind, "sites": [s.id for s in sites], "steps": {}}
    sources_cfg = load_opportunity_sources()

    def step(name, agent, fn):
        if name not in want:
            return
        with track(db, agent, kind, client) as st:
            try:
                summary["steps"][name] = fn(st)
            except BudgetExceeded as exc:
                st.error(str(exc))
                summary["steps"][name] = {"error": str(exc)}
            except Exception as exc:  # keep the pipeline going; error is recorded on the agent run
                log.exception("step %s failed", name)
                st.status = "error"
                st.errors.append(f"{type(exc).__name__}: {exc}")
                summary["steps"][name] = {"error": str(exc)}

    if kind == "daily" or "discovery" in (only or []):
        step(
            "discovery",
            "backlink_discovery",
            lambda st: {s.id: discovery.discover(db, client, s, st, settings) for s in sites},
        )
        step("verify", "backlink_discovery", lambda st: {s.id: discovery.verify(db, client, s, st, settings) for s in sites})
    if with_competitors:
        step("competitors", "competitor_intelligence", lambda st: {s.id: competitor.analyze(db, s, st) for s in sites})
    if kind == "daily" or weekly:
        step("forensics", "backlink_forensics", lambda st: _forensics(db, client, sites, settings, st))
        step("quality", "link_quality", lambda st: {s.id: quality.score_site(db, s, st) for s in sites})
        step(
            "opportunities",
            "backlink_opportunity",
            lambda st: {s.id: opportunity.discover(db, client, s, st, sources_cfg) for s in sites},
        )
        step("validate", "reporting_validation", lambda st: validation.validate(db, client, settings, st))
        step("outreach", "outreach", lambda st: {s.id: outreach.generate(db, s, st) for s in sites})
    if weekly or "content" in (only or []):
        step("content", "content_gap", lambda st: {s.id: len(content_gap.roadmap(db, s, st)) for s in sites})

    if "snapshot" in want:
        snapshot_history(db, settings)
        with track(db, "domain_authority", kind, client) as st:
            alerts = authority.detect_alerts(db, settings)
            st.findings = len(alerts)
            summary["steps"]["authority"] = {"alerts": len(alerts)}
    if "report" in want:
        with track(db, "reporting_validation", kind, client) as st:
            summary["steps"]["report"] = reporting.write(db, settings, kind)
            st.findings = 1
    if kind == "monthly":
        summary["retention"] = retention(db, settings)
    if do_export and "export" in want:
        summary["export"] = export(db, settings)
    summary["requests_made"] = getattr(client, "requests_made", 0)
    return summary


def _forensics(db, client, sites, settings, st) -> dict:
    out = {}
    for s in sites:
        inv = investigate(db, client, s.domain, website_id=s.id, settings=settings)
        out[s.id] = {"assessment": inv["assessment"], "findings": len(inv["findings"])}
        st.findings += len(inv["findings"])
    return out
