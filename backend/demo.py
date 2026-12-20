"""Synthetic demonstration dataset.

Safety rules: demo data lives in its own database file (data/demo.sqlite3) that refuses to be opened
as live; every referring/investigated domain uses the reserved `.example` TLD (RFC 2606) and IPs from
documentation ranges (RFC 5737); snapshots are exported to data/public/demo with data_mode="demo"
and the dashboard shows a persistent DEMONSTRATION DATA banner. No real site is accused of anything.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta

from .agents import competitor, content_gap, outreach, quality, reporting
from .agents.authority import store_metrics
from .agents.runtime import RunState
from .forensics.engine import investigate
from .providers.base import DiscoveredLink
from .settings import load_websites
from .util import now_iso, stable_id

DEMO_SOURCE = "Demo dataset (synthetic)"
WORDS = {
    "health_information": ["wellness", "nutrition", "symptoms", "clinic", "family-health", "fitness", "care"],
    "medical_travel": ["medtravel", "hospital-guide", "treatment", "visa-help", "care-abroad", "surgery-info"],
    "travel_discovery": ["wander", "trip-notes", "itinerary", "city-guide", "backpack", "explore"],
    "developer_education": ["devops", "container", "k8s-notes", "cloud-lab", "code-review", "platform-eng"],
}
NETWORK = [f"quick-rank-{i}.example" for i in range(1, 8)]  # synthetic PBN-like cluster


def _d(days_ago: int) -> str:
    return (date.today() - timedelta(days=days_ago)).isoformat()


def seed(db, settings: dict, rng_seed: int = 42) -> dict:
    if not db.is_demo:
        raise RuntimeError("refusing to seed demo data into a live database")
    rng = random.Random(rng_seed)
    sites = load_websites()
    db.sync_websites(sites)
    with db.tx() as c:
        for t in (
            "backlinks",
            "domains",
            "competitor_links",
            "authority_snapshots",
            "mentions",
            "opportunities",
            "content_recommendations",
            "outreach_drafts",
            "investigations",
            "history",
            "agent_runs",
            "source_status",
            "page_outlinks",
            "backlink_checks",
        ):
            c.execute(f"DELETE FROM {t}")  # noqa: S608 - fixed table list

    from .agents.discovery import upsert_link

    totals = {"backlinks": 0}
    for s in sites:
        words = WORDS.get(s.category, ["blog", "news", "guide"])
        n_domains = rng.randint(25, 45)
        doms = [
            f"{rng.choice(words)}-{rng.choice(['hub', 'daily', 'journal', 'notes', 'review', 'lab'])}-{i}.example"
            for i in range(n_domains)
        ]
        for d in doms:
            in_net = d in NETWORK
            reg_age = rng.randint(200, 4000)
            first_arch = reg_age + (rng.randint(500, 2000) if in_net else rng.randint(-30, 60))
            with db.tx() as c:
                c.execute(
                    """INSERT OR REPLACE INTO domains(domain, registered, registrar, first_archived, last_archived,
                             archive_captures, archive_gaps, ips, nameservers, title, outbound_links, outbound_domains,
                             template_fingerprint, page_words, lang_topics, rdap_checked_at, wayback_checked_at,
                             dns_checked_at, html_checked_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        d,
                        _d(reg_age),
                        "Demo Registrar",
                        _d(max(first_arch, 1)),
                        _d(rng.randint(1, 30)),
                        rng.randint(5, 400),
                        json.dumps([{"from": _d(first_arch - 200), "to": _d(reg_age)}] if in_net else []),
                        # Cloudflare-range IPs: realistic, and excluded from shared-hosting clustering
                        json.dumps([f"104.21.{rng.randint(0, 255)}.{rng.randint(1, 250)}"]),
                        json.dumps(
                            ["ns1.demo-private-dns.example", "ns2.demo-private-dns.example"]
                            if in_net
                            else ["ns1.cloudflare.com"]
                        ),
                        f"{d.split('.')[0].replace('-', ' ').title()} (demo)",
                        rng.randint(160, 400) if in_net else rng.randint(5, 60),
                        rng.randint(5, 40),
                        "demo-template-fp" if in_net else stable_id(d, length=12),
                        rng.randint(150, 2500),
                        json.dumps(s.topics[:5] if not in_net else ["casino", "loans", "seo"]),
                        now_iso(),
                        now_iso(),
                        now_iso(),
                        now_iso(),
                    ),
                )
            for _ in range(rng.randint(1, 4)):
                slug = rng.choice(["guide", "resources", "best-tools", "review", "news", "links", "tutorial", "faq"])
                src = f"https://{d}/{slug}-{rng.randint(1, 999)}"
                anchor = rng.choice(s.brand_terms + [s.domain, "this guide", "here"] + s.keywords[:2])
                page = rng.choice(
                    [p for p in [f"https://{s.domain}/", f"https://{s.domain}/blog/", f"https://{s.domain}/guides/"]]
                )
                first = rng.randint(1, 180) if not in_net else rng.randint(1, 25)
                upsert_link(
                    db,
                    s,
                    DiscoveredLink(
                        source_url=src,
                        target_url=page,
                        anchor=anchor,
                        rel_raw=rng.choice(["", "", "", "nofollow", "ugc"]),
                        placement=rng.choice(["content", "content", "content", "sidebar", "footer"])
                        if not in_net
                        else "footer",
                        context=f"Demo context sentence mentioning {s.name} in an article about "
                        f"{rng.choice(s.topics or ['topics'])}.",
                        first_seen=_d(first),
                        last_seen=_d(rng.randint(0, 5)),
                        evidence_source="demo",
                        provenance="observed",
                        verified_present=True,
                    ),
                )
                totals["backlinks"] += 1
        # verification outcomes, relevance and page metrics
        rows = db.q("SELECT id, source_domain FROM backlinks WHERE website_id=?", (s.id,))
        with db.tx() as c:
            for r in rows:
                in_net = r["source_domain"] in NETWORK
                status = (
                    rng.choices(["active", "potentially_lost", "lost"], [0.9, 0.06, 0.04])[0] if not in_net else "active"
                )
                disc_days = rng.randint(0, 120)
                c.execute(
                    """UPDATE backlinks SET status=?, page_relevance=?, page_outbound_links=?, page_words=?,
                             last_check_result=?, discovered_at=?, lost_at=?, consecutive_misses=?
                             WHERE id=?""",
                    (
                        status,
                        rng.uniform(0, 8) if in_net else rng.uniform(25, 95),
                        rng.randint(160, 400) if in_net else rng.randint(5, 80),
                        rng.randint(200, 3000),
                        "present" if status == "active" else "absent",
                        _d(disc_days) + "T03:30:00Z",
                        _d(rng.randint(0, 6)) + "T03:30:00Z" if status == "lost" else None,
                        0 if status == "active" else (2 if status == "lost" else 1),
                        r["id"],
                    ),
                )
        # competitor links
        for comp in s.competitors:
            comp_doms = rng.sample(doms, min(8, len(doms))) + [f"{rng.choice(words)}-gap-{i}.example" for i in range(10)]
            links = [
                DiscoveredLink(
                    source_url=f"https://{d}/article-{rng.randint(1, 99)}",
                    target_url=f"https://{comp}/"
                    + rng.choice(
                        ["", "tools/calculator", "statistics-report", "guide/complete-guide", "research/annual-study"]
                    ),
                    anchor=comp,
                    evidence_source="demo",
                    last_seen=_d(rng.randint(1, 60)),
                )
                for d in comp_doms
            ]
            competitor.store_competitor_links(db, s, comp, links)
        # history (90 days)
        live_now = db.one("SELECT COUNT(*) n FROM backlinks WHERE website_id=? AND status!='lost'", (s.id,))["n"]
        rd_now = db.one(
            "SELECT COUNT(DISTINCT source_domain) n FROM backlinks WHERE website_id=? AND status!='lost'", (s.id,)
        )["n"]
        with db.tx() as c:
            for i in range(90, -1, -1):
                f = 1 - i / 140
                c.execute(
                    "INSERT OR REPLACE INTO history VALUES (?,?,?,?,?,?,?)",
                    (
                        s.id,
                        _d(i),
                        int(live_now * f),
                        int(rd_now * f),
                        rng.randint(0, 3),
                        rng.randint(0, 1),
                        round(38 + 20 * f + rng.uniform(-1, 1), 1),
                    ),
                )
        # synthetic opportunities
        cats = [
            "resource_page",
            "broken_link",
            "unlinked_mention",
            "guest_article",
            "education",
            "community",
            "podcast_interview",
            "research_citation",
            "directory",
            "open_source_docs",
            "digital_pr",
        ]
        for i, cat in enumerate(rng.sample(cats, 7)):
            d = f"{rng.choice(words)}-partner-{i}.example"
            rel = round(rng.uniform(35, 95), 1)
            opp = {
                "id": stable_id(s.id, d, cat),
                "website_id": s.id,
                "site_name": f"{d} (demo)",
                "source_url": f"https://{d}/resources",
                "contact_url": f"https://{d}/contact",
                "category": cat,
                "destination_url": f"https://{s.domain}/",
                "relevance": rel,
                "effort": rng.choice(["low", "medium", "high"]),
                "priority": "high" if rel > 70 else "medium",
                "evidence": [
                    {
                        "description": "Synthetic demo evidence: page is relevant and does not link to the site.",
                        "url": f"https://{d}/resources",
                    }
                ],
                "next_action": "Demo: review the page and decide whether a genuine contribution fits.",
                "status": "new",
                "discovered_at": now_iso(),
                "provenance": "observed",
                "validated": rel > 50,
                "validation_notes": ["Demo validation"],
                "is_demo": True,
            }
            with db.tx() as c:
                c.execute(
                    "INSERT OR REPLACE INTO opportunities VALUES (?,?,?,?,?,?)",
                    (opp["id"], s.id, json.dumps(opp), "new", now_iso(), now_iso()),
                )
    # authority metrics (synthetic): two sites + one fictional investigated domain
    metrics = []
    for s, base in zip(sites[:2], (34, 21)):
        for k in range(6):
            metrics.append(
                {"domain": s.domain, "metric": "moz_da", "value": base + k, "as_of": _d(150 - 30 * k), "source": DEMO_SOURCE}
            )
            metrics.append(
                {
                    "domain": s.domain,
                    "metric": "ahrefs_dr",
                    "value": base + 4 + k,
                    "as_of": _d(150 - 30 * k),
                    "source": DEMO_SOURCE,
                }
            )
    fict = "rapid-authority-demo.example"
    for k, (dr, rd) in enumerate([(12, 140), (14, 150), (15, 152), (41, 160), (47, 165)]):
        metrics += [
            {"domain": fict, "metric": "ahrefs_dr", "value": dr, "as_of": _d(150 - 30 * k), "source": DEMO_SOURCE},
            {
                "domain": fict,
                "metric": "referring_domains_ext",
                "value": rd,
                "as_of": _d(150 - 30 * k),
                "source": DEMO_SOURCE,
            },
        ]
    metrics.append({"domain": fict, "metric": "organic_traffic_ext", "value": 120, "as_of": _d(30), "source": DEMO_SOURCE})
    store_metrics(db, metrics)
    # The synthetic network: domain metadata + interlinks + links to the fictional subject only
    with db.tx() as c:
        for i, d in enumerate(NETWORK):
            c.execute(
                """INSERT OR REPLACE INTO domains(domain, registered, registrar, first_archived, last_archived,
                         archive_captures, archive_gaps, ips, nameservers, title, outbound_links, outbound_domains,
                         template_fingerprint, page_words, lang_topics, homepage_redirect) VALUES
                         (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    d,
                    _d(300 + i * 20),
                    "Demo Registrar",
                    _d(2500 + i * 100),
                    _d(3),
                    40,
                    json.dumps([{"from": _d(2000), "to": _d(320)}]),
                    json.dumps([f"203.0.113.{10 + i % 3}"]),
                    json.dumps(["ns1.demo-private-dns.example", "ns2.demo-private-dns.example"]),
                    "Quick Rank (demo)",
                    180 + i * 20,
                    120,
                    "demo-template-fp",
                    240,
                    json.dumps(["casino", "loans", "seo"]),
                    f"https://redirect-target-{i}.example/" if i < 2 else None,
                ),
            )
            for b in rng.sample(NETWORK, 3):
                if b != d:
                    c.execute(
                        "INSERT OR IGNORE INTO page_outlinks(source_url, target_domain, links, observed_at)"
                        " VALUES (?,?,?,?)",
                        (f"https://{d}/links", b, 1, now_iso()),
                    )
    # competitor-style links for the fictional subject from the synthetic network
    for i, d in enumerate(NETWORK * 2 + [f"misc-blog-{k}.example" for k in range(6)]):
        with db.tx() as c:
            c.execute(
                """INSERT OR IGNORE INTO competitor_links(id, website_id, competitor_domain, source_url, source_domain,
                         target_url, anchor, rel, evidence_source, observed_at, is_demo) VALUES (?,?,?,?,?,?,?,?,?,?,1)""",
                (
                    stable_id(fict, d, str(i)),
                    "",
                    fict,
                    f"https://{d}/p{i}",
                    d,
                    f"https://{fict}/",
                    "best loans",
                    "follow",
                    "demo",
                    _d(rng.randint(1, 40)),
                ),
            )

    # run the offline agents on the synthetic data
    st = RunState("demo")
    for s in sites:
        competitor.analyze(db, s, st)
    for s in sites:
        investigate(db, None, s.domain, website_id=s.id, enrich=False, settings=settings)
    investigate(db, None, fict, enrich=False, settings=settings)
    for s in sites:
        quality.score_site(db, s, st)
        content_gap.roadmap(db, s, st)
        outreach.generate(db, s, st)
    _agent_history(db, rng)
    for name in ("html", "common_crawl", "wayback", "rdap", "dns", "sitemap", "github", "ahrefs_csv", "moz_csv"):
        db.record_source(name, "ok", rng.randint(5, 200), "demo")
    for kind in ("daily", "weekly", "monthly"):
        reporting.write(db, settings, kind)
    return totals


def _agent_history(db, rng) -> None:
    from .agents import AGENTS

    with db.tx() as c:
        for agent in AGENTS:
            for k in range(10, -1, -1):
                model = (
                    "openai/gpt-5-mini"
                    if agent in ("outreach", "reporting_validation", "content_gap") and k % 2 == 0
                    else None
                )
                tin, tout = (rng.randint(2000, 9000), rng.randint(300, 1500)) if model else (None, None)
                cost = round((tin * 0.25 + tout * 2.0) / 1e6, 6) if model else None
                c.execute(
                    """INSERT INTO agent_runs(agent, pipeline, started_at, finished_at, status, duration_s,
                             data_sources, findings, errors, model, tokens_in, tokens_out, cost_usd)
                             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        agent,
                        "daily",
                        _d(k) + "T03:30:00Z",
                        _d(k) + "T03:34:00Z",
                        rng.choices(["success", "partial", "error"], [0.85, 0.12, 0.03])[0],
                        round(rng.uniform(2, 240), 1),
                        json.dumps(["demo"]),
                        rng.randint(0, 40),
                        json.dumps([] if rng.random() > 0.15 else ["demo: simulated timeout"]),
                        model,
                        tin,
                        tout,
                        cost,
                    ),
                )
