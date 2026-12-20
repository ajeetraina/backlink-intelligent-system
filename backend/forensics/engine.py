"""Backlink Forensics engine: assemble evidence for a subject domain, run all detectors, apply the
multi-signal rule and produce an evidence-backed investigation (data contract: Investigation)."""

from __future__ import annotations

import json
from collections import defaultdict

from ..providers.dns_provider import ip_prefix
from ..settings import validate_domain
from ..util import domain_of, now_iso, registrable_domain, stable_id
from . import signals as S
from .collect import domain_row, enrich_domain

DETECTORS = [
    S.sudden_rd_growth,
    S.authority_without_rd_growth,
    S.high_authority_weak_visibility,
    S.shared_hosting,
    S.repeated_templates,
    S.expired_domains,
    S.redirects,
    S.excessive_outbound,
    S.irrelevant_niches,
    S.subdomain_patterns,
    S.interlinked_network,
]

BASE_LIMITATIONS = [
    "Backlink coverage is limited to imported exports and public sources; it is not a complete link index.",
    "Indicators are probabilistic. No finding by itself shows that a site is engaged in manipulation.",
    "Third-party metrics (DA/DR/AS) are vendor estimates and are only shown when legitimately imported.",
]


def _links_for(db, subject: str, website_id: str | None, include_private: bool) -> tuple[list[dict], str | None]:
    if website_id is None:
        row = db.one("SELECT id FROM websites WHERE domain=? AND active=1", (subject,))
        website_id = row["id"] if row else None
    if website_id:
        rows = db.q(
            """SELECT source_domain, source_url, anchor, first_seen, rel, page_relevance, page_outbound_links,
                       last_check_result, evidence_source, visibility FROM backlinks
                       WHERE website_id=? AND status != 'lost' AND (visibility='public' OR ?)""",
            (website_id, 1 if include_private else 0),
        )
    else:
        rows = db.q(
            """SELECT source_domain, source_url, anchor, observed_at AS first_seen, rel, NULL AS page_relevance,
                       NULL AS page_outbound_links, NULL AS last_check_result, evidence_source, 'public' AS visibility
                       FROM competitor_links WHERE competitor_domain=?""",
            (subject,),
        )
    links = []
    for r in rows:
        d = dict(r)
        d["verified"] = d.get("last_check_result") == "present" or d.get("evidence_source") in ("html", "common_crawl")
        links.append(d)
    return links, website_id


def investigate(
    db,
    client,
    subject: str,
    *,
    website_id: str | None = None,
    enrich: bool = True,
    settings: dict | None = None,
    redirect_candidates: list[str] | None = None,
    dns_resolver=None,
    include_private: bool = False,
) -> dict:
    """Investigate `subject`. With include_private=False (default, used for public snapshots) links that
    came from private sources such as Search Console are excluded from the evidence."""
    subject = validate_domain(subject)
    settings = settings or {}
    fcfg = {**settings.get("forensics", {}), **settings.get("authority_alerts", {})}
    links, website_id = _links_for(db, subject, website_id, include_private)
    site_cfg = {}
    if website_id:
        row = db.one("SELECT config_json FROM websites WHERE id=?", (website_id,))
        site_cfg = json.loads(row["config_json"]) if row else {}

    rds = sorted({l["source_domain"] for l in links})
    errors: list[str] = []
    limit = int(fcfg.get("max_domains_per_investigation", 60))
    if enrich and client is not None:
        for dom in [subject] + rds[:limit]:
            res = enrich_domain(client, db, dom, dns_resolver=dns_resolver)
            errors += [f"{dom}: {e}" for e in res["errors"]]
            if res.get("budget_exceeded"):
                errors.append("crawl budget exhausted; some domains were not enriched")
                break
    domains = {d: domain_row(db, d) for d in rds}
    subject_info = domain_row(db, subject)

    authority = [dict(r) for r in db.q("SELECT * FROM authority_snapshots WHERE domain=? ORDER BY as_of", (subject,))]

    outlinks = [
        (domain_of(r["source_url"]), r["target_domain"]) for r in db.q("SELECT source_url, target_domain FROM page_outlinks")
    ]

    redirects_in = []
    for cand in redirect_candidates or []:
        try:
            cand = validate_domain(cand)
        except ValueError:
            continue
        chain = client.redirect_chain(f"https://{cand}/") if client else []
        if chain and registrable_domain(domain_of(chain[-1][0])) == registrable_domain(subject) and len(chain) > 1:
            redirects_in.append(
                {"from_url": chain[0][0], "to_url": chain[-1][0], "status": chain[0][1], "observed_at": now_iso()}
            )

    ctx = S.Context(
        subject=subject,
        links=links,
        domains=domains,
        authority=authority,
        outlinks=outlinks,
        brand_terms=site_cfg.get("brand_terms", [subject.split(".")[0]]),
        keywords=site_cfg.get("keywords", []),
        cfg=fcfg,
        redirects_in=redirects_in,
    )

    findings: list[S.Finding] = []
    for det in DETECTORS:
        findings += det(ctx)
    anchors, anchor_findings = S.anchor_distribution(ctx)
    findings += anchor_findings

    other_targets: dict[str, set[str]] = defaultdict(set)
    for r in db.q("SELECT source_domain, w.domain AS t FROM backlinks b JOIN websites w ON w.id=b.website_id"):
        other_targets[r["source_domain"]].add(r["t"])
    for r in db.q("SELECT source_domain, competitor_domain AS t FROM competitor_links"):
        other_targets[r["source_domain"]].add(r["t"])
    for k in other_targets:
        other_targets[k].discard(subject)
    findings += S.shared_across_unrelated(ctx, other_targets)

    families = {f.family for f in findings if f.confidence in ("medium", "high")}
    min_fam = int(fcfg.get("min_independent_signal_families", 2))
    if len(rds) < 5 and not authority:
        assessment, overall = "insufficient_evidence", "low"
    elif len(families) >= min_fam:
        assessment, overall = "multiple_corroborating_indicators", "medium" if len(families) < 4 else "high"
    elif findings:
        assessment, overall = "some_indicators_review_recommended", "low"
    else:
        assessment, overall = "no_significant_indicators", "medium" if len(rds) >= 20 else "low"

    flagged = set().union(*[f.flagged_domains for f in findings]) if findings else set()
    graph = _graph(subject, links, domains, flagged, ctx.outlinks, redirects_in, limit)

    summary = {
        "insufficient_evidence": f"Only {len(rds)} referring domain(s) known for {subject}; import a backlink export "
        f"(bis import backlinks --vendor ... --subject {subject}) for a meaningful analysis.",
        "no_significant_indicators": f"No manipulation indicators found across {len(rds)} known referring domains.",
        "some_indicators_review_recommended": f"{len(findings)} indicator(s) in {len({f.family for f in findings})} "
        f"signal family(ies). Single-family indicators are not conclusive; "
        f"manual review recommended.",
        "multiple_corroborating_indicators": f"Indicators from {len(families)} independent signal families "
        f"({', '.join(sorted(families))}). Review the evidence and alternative "
        f"explanations before drawing conclusions.",
    }[assessment]

    common = sorted(
        ([{"domain": d, "links_to": sorted(t | {subject})} for d, t in other_targets.items() if d in set(rds) and t]),
        key=lambda x: -len(x["links_to"]),
    )[:30]

    inv = {
        "id": stable_id("inv", subject, website_id or "", "private" if include_private else "public"),
        "subject_domain": subject,
        "website_id": website_id,
        "generated_at": now_iso(),
        "assessment": assessment,
        "overall_confidence": overall,
        "summary": summary,
        "findings": [f.to_dict(subject) for f in findings],
        "graph": graph,
        "timelines": {
            "authority": [
                {"date": a["as_of"], "metric": a["metric"], "value": a["value"]}
                for a in authority
                if a["metric"] in ("moz_da", "ahrefs_dr", "semrush_as", "bis")
            ],
            "referring_domains": S.rd_growth_timeline(ctx),
        },
        "anchor_distribution": anchors,
        "redirects": redirects_in
        + [
            {
                "from_url": f"https://{d}/",
                "to_url": info["homepage_redirect"],
                "status": 0,
                "observed_at": info.get("html_checked_at"),
            }
            for d, info in domains.items()
            if info.get("homepage_redirect")
        ],
        "domain_history": {
            "registered": subject_info.get("registered"),
            "registrar": subject_info.get("registrar"),
            "first_archived": subject_info.get("first_archived"),
            "archive_captures": subject_info.get("archive_captures"),
            "archive_gaps": subject_info.get("archive_gaps") or [],
            "notes": [f"Collection errors: {e}" for e in errors[:10]],
        },
        "common_referring_domains": common,
        "limitations": BASE_LIMITATIONS + sorted({lim for f in findings for lim in f.limitations}),
        "is_demo": bool(db.is_demo),
        "visibility": "private" if include_private else "public",
        "_flagged_domains": sorted(flagged),
    }
    with db.tx() as c:
        c.execute(
            """INSERT INTO investigations(id, subject_domain, website_id, data, generated_at) VALUES (?,?,?,?,?)
                     ON CONFLICT(id) DO UPDATE SET data=excluded.data, generated_at=excluded.generated_at""",
            (inv["id"], subject, website_id, json.dumps(inv), inv["generated_at"]),
        )
    return inv


def _graph(subject, links, domains, flagged, outlinks, redirects_in, limit):
    nodes = {subject: {"id": subject, "label": subject, "kind": "subject", "flagged": False}}
    edges = []
    verified_by_domain: dict[str, bool] = {}
    for l in links:
        verified_by_domain[l["source_domain"]] = verified_by_domain.get(l["source_domain"], False) or l["verified"]
    rds = sorted(verified_by_domain, key=lambda d: (d not in flagged, d))[:limit]
    prefix_members: dict[str, list[str]] = defaultdict(list)
    ns_members: dict[str, list[str]] = defaultdict(list)
    for d in rds:
        nodes[d] = {"id": d, "label": d, "kind": "referring_domain", "flagged": d in flagged}
        edges.append({"source": d, "target": subject, "kind": "links_to", "verified": verified_by_domain[d]})
        info = domains.get(d) or {}
        for ip in (info.get("ips") or [])[:2]:
            prefix_members[ip_prefix(ip)].append(d)
        for ns in (info.get("nameservers") or [])[:1]:
            ns_members[registrable_domain(ns)].append(d)
    for prefix, members in prefix_members.items():
        if len(set(members)) >= 2:
            nodes["ip:" + prefix] = {"id": "ip:" + prefix, "label": prefix, "kind": "ip", "flagged": len(set(members)) >= 3}
            edges += [{"source": m, "target": "ip:" + prefix, "kind": "hosted_on", "verified": True} for m in set(members)]
    for ns, members in ns_members.items():
        if len(set(members)) >= 2:
            nodes["ns:" + ns] = {"id": "ns:" + ns, "label": ns, "kind": "nameserver", "flagged": False}
            edges += [{"source": m, "target": "ns:" + ns, "kind": "uses_ns", "verified": True} for m in set(members)]
    rdset = set(rds)
    for a, b in set(outlinks):
        if a in rdset and b in rdset and a != b:
            edges.append({"source": a, "target": b, "kind": "links_to", "verified": True})
    for r in redirects_in:
        src = domain_of(r["from_url"])
        nodes.setdefault(src, {"id": src, "label": src, "kind": "referring_domain", "flagged": True})
        edges.append({"source": src, "target": subject, "kind": "redirects_to", "verified": True})
    return {"nodes": list(nodes.values()), "edges": edges}
