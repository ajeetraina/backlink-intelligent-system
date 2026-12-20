"""Forensic signal detectors.

Each detector inspects *already collected* evidence and returns zero or more `Finding`s. Every
finding carries its evidence, a confidence level, alternative (benign) explanations and data
limitations. Detectors belong to a `family`; the engine requires corroboration across independent
families before reporting multiple indicators - one signal alone never labels a site.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date

from ..providers.dns_provider import ip_prefix, is_shared_infrastructure_ip, is_shared_infrastructure_ns
from ..scoring.link_quality import anchor_category
from ..util import registrable_domain, stable_id


@dataclass
class Finding:
    signal: str
    family: str
    title: str
    description: str
    confidence: str  # low | medium | high
    severity: str  # info | low | medium | high
    evidence: list[dict]
    alternative_explanations: list[str]
    limitations: list[str]
    provenance: str = "inferred"
    flagged_domains: set[str] = field(default_factory=set)

    def to_dict(self, subject: str) -> dict:
        return {
            "id": stable_id(subject, self.signal, self.title),
            "signal": self.signal,
            "title": self.title,
            "description": self.description,
            "confidence": self.confidence,
            "severity": self.severity,
            "provenance": self.provenance,
            "evidence": self.evidence[:25],
            "alternative_explanations": self.alternative_explanations,
            "limitations": self.limitations,
            "_flagged": sorted(self.flagged_domains),
        }


@dataclass
class Context:
    subject: str
    links: list[
        dict
    ]  # {source_domain, source_url, anchor, first_seen, rel, verified(bool), page_relevance, page_outbound_links}
    domains: dict[str, dict]  # referring domain -> domains row
    authority: list[dict]  # authority_snapshots rows for subject
    outlinks: list[tuple[str, str]]  # (source_domain, target_domain) observed on referring pages
    brand_terms: list[str]
    keywords: list[str]
    cfg: dict
    redirects_in: list[dict] = field(default_factory=list)  # domains observed redirecting to subject

    @property
    def rds(self) -> list[str]:
        return sorted({l["source_domain"] for l in self.links})


def _d(iso: str | None) -> date | None:
    try:
        return date.fromisoformat(iso[:10]) if iso else None
    except ValueError:
        return None


def rd_growth_timeline(ctx: Context) -> list[dict]:
    first: dict[str, date] = {}
    for l in ctx.links:
        d = _d(l.get("first_seen"))
        if d and (l["source_domain"] not in first or d < first[l["source_domain"]]):
            first[l["source_domain"]] = d
    months = Counter(d.strftime("%Y-%m") for d in first.values())
    total, out = 0, []
    for m in sorted(months):
        total += months[m]
        out.append({"date": m + "-01", "value": total})
    return out


def sudden_rd_growth(ctx: Context) -> list[Finding]:
    tl = rd_growth_timeline(ctx)
    if len(tl) < 3:
        return []
    ratio = ctx.cfg.get("sudden_growth_ratio", 1.0)
    res = []
    for prev, cur in zip(tl, tl[1:]):
        added = cur["value"] - prev["value"]
        if prev["value"] >= 5 and added >= 10 and added / prev["value"] >= ratio:
            res.append(
                Finding(
                    "sudden_referring_domain_growth",
                    "growth",
                    f"Referring domains grew {added / prev['value']:.0%} in {cur['date'][:7]}",
                    f"Known referring domains rose from {prev['value']} to {cur['value']} within one month.",
                    "medium" if added >= 25 else "low",
                    "medium",
                    [
                        {
                            "description": f"{prev['date'][:7]}: {prev['value']} known referring domains; "
                            f"{cur['date'][:7]}: {cur['value']}",
                            "url": None,
                            "observed_at": cur["date"],
                        }
                    ],
                    [
                        "Viral content, press coverage or a product launch",
                        "A large import of previously unknown links "
                        "(first-seen reflects when a dataset saw the link, not when it was created)",
                        "A dataset expanding its crawl",
                    ],
                    ["First-seen dates come from vendor exports or this platform's own discovery and may lag reality."],
                )
            )
    return res[-2:]


def authority_without_rd_growth(ctx: Context) -> list[Finding]:
    by_metric = defaultdict(list)
    for s in ctx.authority:
        by_metric[s["metric"]].append(s)
    min_change = ctx.cfg.get("min_point_change", 8)
    rd_series = sorted(by_metric.get("referring_domains_ext", []), key=lambda s: s["as_of"])
    res = []
    for metric in ("moz_da", "ahrefs_dr", "semrush_as"):
        snaps = sorted(by_metric.get(metric, []), key=lambda s: s["as_of"])
        for a, b in zip(snaps, snaps[1:]):
            delta = b["value"] - a["value"]
            if delta < min_change:
                continue
            rd_before = [r for r in rd_series if r["as_of"] <= a["as_of"]]
            rd_after = [r for r in rd_series if r["as_of"] <= b["as_of"]]
            rd_note, conf = "No referring-domain counts imported for this window.", "low"
            if rd_before and rd_after and rd_before[-1]["value"] > 0:
                growth = (rd_after[-1]["value"] - rd_before[-1]["value"]) / rd_before[-1]["value"]
                rd_note = f"Vendor-reported referring domains changed {growth:+.0%} over the same window."
                if growth >= ctx.cfg.get("rd_growth_ratio_threshold", 0.15):
                    continue  # authority growth is explained by link growth
                conf = "medium"
            res.append(
                Finding(
                    "authority_change_without_link_growth",
                    "authority",
                    f"{metric.replace('_', ' ').upper()} rose {delta:+.0f} points ({a['as_of']} → {b['as_of']})",
                    f"Third-party metric increased from {a['value']:.0f} to {b['value']:.0f}. {rd_note}",
                    conf,
                    "medium",
                    [
                        {
                            "description": f"{metric}={a['value']:.0f} on {a['as_of']} ({a['source']})",
                            "url": None,
                            "observed_at": a["as_of"],
                        },
                        {
                            "description": f"{metric}={b['value']:.0f} on {b['as_of']} ({b['source']})",
                            "url": None,
                            "observed_at": b["as_of"],
                        },
                    ],
                    [
                        "Vendor algorithm or index update (these affect many sites at once)",
                        "A few very strong new links can move the metric without many new domains",
                        "Redirected domain consolidation",
                    ],
                    ["Metrics are third-party estimates; only imported snapshots are compared."],
                    provenance="imported",
                )
            )
    return res


def high_authority_weak_visibility(ctx: Context) -> list[Finding]:
    latest = {}
    for s in sorted(ctx.authority, key=lambda s: s["as_of"]):
        latest[s["metric"]] = s
    traffic = latest.get("organic_traffic_ext")
    auth = [latest[m] for m in ("ahrefs_dr", "moz_da", "semrush_as") if m in latest]
    if not traffic or not auth:
        return []
    top = max(auth, key=lambda s: s["value"])
    if top["value"] >= 40 and traffic["value"] < 300:
        return [
            Finding(
                "high_authority_weak_visibility",
                "authority",
                f"{top['metric'].upper()} {top['value']:.0f} with low estimated organic traffic ({traffic['value']:.0f})",
                "A high third-party authority score combined with weak observable search visibility can indicate "
                "authority inflated by links that search engines discount.",
                "low",
                "medium",
                [
                    {
                        "description": f"{top['metric']}={top['value']:.0f} ({top['source']}, {top['as_of']})",
                        "url": None,
                        "observed_at": top["as_of"],
                    },
                    {
                        "description": f"organic traffic estimate={traffic['value']:.0f} ({traffic['source']}, "
                        f"{traffic['as_of']})",
                        "url": None,
                        "observed_at": traffic["as_of"],
                    },
                ],
                [
                    "New site whose rankings have not caught up",
                    "Traffic from non-search channels or regions the vendor does not model",
                    "Brand/navigational niche with low search demand",
                ],
                ["Traffic values are vendor estimates, not measured traffic."],
                provenance="imported",
            )
        ]
    return []


def shared_hosting(ctx: Context) -> list[Finding]:
    by_prefix: dict[str, set[str]] = defaultdict(set)
    by_ns: dict[str, set[str]] = defaultdict(set)
    for dom in ctx.rds:
        info = ctx.domains.get(dom) or {}
        for ip in info.get("ips") or []:
            if not is_shared_infrastructure_ip(ip):  # CDNs/platforms: shared by unrelated sites
                by_prefix[ip_prefix(ip)].add(dom)
        ns_key = ",".join(sorted(info.get("nameservers") or []))
        if ns_key and not any(is_shared_infrastructure_ns(n) for n in info.get("nameservers") or []):
            by_ns[ns_key].add(dom)
    res = []
    for prefix, doms in by_prefix.items():
        roots = {registrable_domain(d) for d in doms}
        if len(roots) >= 3:
            res.append(
                Finding(
                    "shared_hosting_cluster",
                    "network",
                    f"{len(roots)} referring domains hosted in {prefix}",
                    "Several distinct referring domains resolve to the same IP range, a common private blog network "
                    "footprint.",
                    "medium" if len(roots) >= 5 else "low",
                    "low",
                    [{"description": f"{d} resolves into {prefix}", "url": None, "observed_at": None} for d in sorted(doms)],
                    [
                        "Shared hosting provider or CDN serving many unrelated customers",
                        "Same legitimate publisher operating several sites",
                    ],
                    ["IP data reflects current DNS only; CDNs make shared IPs common."],
                    provenance="observed",
                    flagged_domains=set(doms),
                )
            )
    for ns, doms in by_ns.items():
        roots = {registrable_domain(d) for d in doms}
        if len(roots) >= 3:
            res.append(
                Finding(
                    "shared_private_nameservers",
                    "network",
                    f"{len(roots)} referring domains share nameservers {ns}",
                    "Distinct referring domains use the same non-mainstream nameserver set.",
                    "medium",
                    "medium",
                    [{"description": f"{d} uses {ns}", "url": None, "observed_at": None} for d in sorted(doms)],
                    ["Same agency or reseller manages DNS for many unrelated clients"],
                    ["Nameserver data is current only."],
                    provenance="observed",
                    flagged_domains=set(doms),
                )
            )
    return res


def repeated_templates(ctx: Context) -> list[Finding]:
    by_fp: dict[str, set[str]] = defaultdict(set)
    for dom in ctx.rds:
        fp = (ctx.domains.get(dom) or {}).get("template_fingerprint")
        if fp:
            by_fp[fp].add(dom)
    res = []
    for fp, doms in by_fp.items():
        roots = {registrable_domain(d) for d in doms}
        if len(roots) >= 3:
            res.append(
                Finding(
                    "repeated_site_template",
                    "network",
                    f"{len(roots)} referring domains share an identical page skeleton",
                    f"Homepages share structural fingerprint {fp}.",
                    "low" if len(roots) < 6 else "medium",
                    "low",
                    [
                        {
                            "description": f"https://{d}/ template fingerprint {fp}",
                            "url": f"https://{d}/",
                            "observed_at": None,
                        }
                        for d in sorted(doms)
                    ],
                    ["Popular off-the-shelf theme (very common)", "Same CMS hosting platform default layout"],
                    ["Fingerprints ignore text and only use the first 300 elements."],
                    provenance="observed",
                    flagged_domains=set(doms),
                )
            )
    return res


def expired_domains(ctx: Context) -> list[Finding]:
    """One aggregated finding listing referring domains whose history suggests re-registration."""
    hits: dict[str, list[str]] = {}
    for dom in ctx.rds:
        info = ctx.domains.get(dom) or {}
        gaps = info.get("archive_gaps") or []
        reg, first = _d(info.get("registered")), _d(info.get("first_archived"))
        reasons = []
        if gaps:
            reasons.append(f"{len(gaps)} Wayback gap(s) over 12 months (e.g. {gaps[0]['from']} → {gaps[0]['to']})")
        if reg and first and (reg - first).days > 365:
            reasons.append(f"current registration ({reg}) is >1 year after first archive ({first})")
        if reasons:
            hits[dom] = reasons
    if not hits:
        return []
    strong = sum(1 for r in hits.values() if len(r) == 2)
    return [
        Finding(
            "possible_repurposed_expired_domains",
            "history",
            f"{len(hits)} referring domain(s) show history consistent with re-registration",
            "Long archive gaps and/or a registration date well after the first archived capture can indicate expired "
            "domains that were re-registered, sometimes to reuse their accumulated links.",
            "medium" if strong >= 2 or len(hits) >= 4 else "low",
            "medium",
            [
                {"description": f"{d}: " + "; ".join(r), "url": f"https://web.archive.org/web/*/{d}", "observed_at": None}
                for d, r in sorted(hits.items())
            ],
            [
                "Site was offline or simply not archived for a period",
                "Registry resets creation date on transfer",
                "Legitimate new owner continuing a similar site",
            ],
            ["Archive coverage is incomplete for low-traffic sites."],
            provenance="observed",
            flagged_domains=set(hits),
        )
    ]


def redirects(ctx: Context) -> list[Finding]:
    res = []
    redir = [(d, (ctx.domains.get(d) or {}).get("homepage_redirect")) for d in ctx.rds]
    redir = [(d, r) for d, r in redir if r]
    if len(redir) >= 2:
        res.append(
            Finding(
                "referring_domains_redirect",
                "redirects",
                f"{len(redir)} referring domains redirect elsewhere",
                "Referring domains whose homepages redirect to other domains may be aged domains used to pass authority.",
                "low",
                "low",
                [{"description": f"https://{d}/ → {r}", "url": f"https://{d}/", "observed_at": None} for d, r in redir],
                ["Rebrands and mergers", "Parked domains"],
                ["Only homepage redirects are checked."],
                provenance="observed",
                flagged_domains={d for d, _ in redir},
            )
        )
    if len(ctx.redirects_in) >= 3:
        res.append(
            Finding(
                "redirect_authority_consolidation",
                "redirects",
                f"{len(ctx.redirects_in)} other domains redirect to {ctx.subject}",
                "Multiple domains 301-redirecting into the subject can inflate third-party authority metrics.",
                "medium" if len(ctx.redirects_in) >= 6 else "low",
                "medium",
                [
                    {
                        "description": f"{r['from_url']} → {r['to_url']} (HTTP {r['status']})",
                        "url": r["from_url"],
                        "observed_at": r.get("observed_at"),
                    }
                    for r in ctx.redirects_in
                ],
                ["Legitimate rebrand or acquisition consolidation", "Typo/defensive domain registrations"],
                ["Only domains supplied or discovered are checked; this list is not exhaustive."],
                provenance="observed",
            )
        )
    return res


def excessive_outbound(ctx: Context) -> list[Finding]:
    limit = ctx.cfg.get("outbound_links_excessive", 100)
    heavy = {}
    for l in ctx.links:
        if (l.get("page_outbound_links") or 0) > limit:
            heavy[l["source_domain"]] = max(heavy.get(l["source_domain"], 0), l["page_outbound_links"])
    for dom in ctx.rds:
        out = (ctx.domains.get(dom) or {}).get("outbound_links") or 0
        if out > limit:
            heavy[dom] = max(heavy.get(dom, 0), out)
    if len(heavy) < 3:
        return []
    return [
        Finding(
            "excessive_outbound_links",
            "link_farm",
            f"{len(heavy)} referring pages carry >{limit} external links",
            "Pages with very many outbound links pass little editorial value and are typical of link farms.",
            "medium" if len(heavy) >= 6 else "low",
            "low",
            [
                {"description": f"{d}: {n} external links", "url": f"https://{d}/", "observed_at": None}
                for d, n in sorted(heavy.items(), key=lambda x: -x[1])
            ],
            ["Curated resource lists, directories and link roundups are legitimately link-heavy"],
            ["Counts come from single fetched pages."],
            provenance="observed",
            flagged_domains=set(heavy),
        )
    ]


def anchor_distribution(ctx: Context) -> tuple[list[dict], list[Finding]]:
    cats = Counter(
        anchor_category(l.get("anchor") or "", ctx.brand_terms, ctx.keywords, ctx.subject)
        for l in ctx.links
        if l.get("anchor") is not None
    )
    dist = [
        {"category": c, "count": cats.get(c, 0)}
        for c in ("branded", "exact_match", "partial_match", "generic", "url", "empty")
    ]
    total = sum(cats.values())
    findings = []
    if total >= 20:
        exact = cats.get("exact_match", 0) / total
        branded = (cats.get("branded", 0) + cats.get("url", 0)) / total
        if exact >= 0.3 or branded < 0.1:
            findings.append(
                Finding(
                    "unnatural_anchor_distribution",
                    "anchors",
                    f"Exact-match anchors {exact:.0%}, branded/URL anchors {branded:.0%}",
                    "Natural profiles are usually dominated by branded, URL and generic anchors.",
                    "medium" if exact >= 0.4 else "low",
                    "medium",
                    [{"description": f"{d['category']}: {d['count']}", "url": None, "observed_at": None} for d in dist],
                    ["A site whose brand name is itself a keyword", "Small sample of links"],
                    [f"Based on {total} links with known anchors; keyword list from site configuration."],
                    provenance="observed",
                )
            )
    return dist, findings


def irrelevant_niches(ctx: Context) -> list[Finding]:
    rel = {}
    for l in ctx.links:
        if l.get("page_relevance") is not None:
            rel[l["source_domain"]] = max(rel.get(l["source_domain"], 0), l["page_relevance"])
    if len(rel) < 8:
        return []
    low = {d for d, r in rel.items() if r < 10}
    if len(low) / len(rel) < 0.5:
        return []
    return [
        Finding(
            "irrelevant_niche_links",
            "relevance",
            f"{len(low)}/{len(rel)} referring pages are topically unrelated",
            "A majority of observed linking pages share no vocabulary with the site's topics.",
            "low",
            "low",
            [{"description": f"{d}: relevance {rel[d]:.0f}/100", "url": None, "observed_at": None} for d in sorted(low)],
            ["General news, aggregators and directories link broadly", "Topic configuration too narrow"],
            ["Relevance is a lexical heuristic on page text."],
            provenance="inferred",
            flagged_domains=low,
        )
    ]


def subdomain_patterns(ctx: Context) -> list[Finding]:
    roots: dict[str, set[str]] = defaultdict(set)
    for d in ctx.rds:
        roots[registrable_domain(d)].add(d)
    res = []
    for root, hosts in roots.items():
        if len(hosts) >= 5:
            res.append(
                Finding(
                    "suspicious_subdomain_pattern",
                    "subdomains",
                    f"{len(hosts)} subdomains of {root} link to the subject",
                    "Many subdomains of one root domain each counted as separate referring 'domains' can inflate metrics.",
                    "low",
                    "low",
                    [{"description": h, "url": f"https://{h}/", "observed_at": None} for h in sorted(hosts)],
                    ["Blog platforms (e.g. *.blogspot.com, *.substack.com) host independent authors on subdomains"],
                    ["Platform subdomains are usually independent publishers."],
                    provenance="observed",
                    flagged_domains=set(hosts),
                )
            )
    return res


def interlinked_network(ctx: Context) -> list[Finding]:
    rds = set(ctx.rds)
    edges = {(a, b) for a, b in ctx.outlinks if a in rds and b in rds and registrable_domain(a) != registrable_domain(b)}
    if len(edges) < 3:
        return []
    nodes = {x for e in edges for x in e}
    return [
        Finding(
            "interlinked_referring_domains",
            "tiered",
            f"{len(nodes)} referring domains link to each other ({len(edges)} links)",
            "Referring domains that also link among themselves can indicate a network or tiered link-building "
            "structure (tier-2 sites boosting tier-1 sites that link to the subject).",
            "medium" if len(edges) >= 6 else "low",
            "medium",
            [{"description": f"{a} → {b}", "url": f"https://{a}/", "observed_at": None} for a, b in sorted(edges)],
            ["Sites in the same niche naturally cite each other", "Same owner running a legitimate site portfolio"],
            ["Only pages fetched by the platform are included."],
            provenance="observed",
            flagged_domains=nodes,
        )
    ]


def shared_across_unrelated(ctx: Context, other_targets: dict[str, set[str]]) -> list[Finding]:
    """Referring domains that also link to many other, unrelated targets in the dataset."""
    rds = set(ctx.rds)
    hubs = {d: t for d, t in other_targets.items() if d in rds and len(t) >= 4}
    if len(hubs) < 3:
        return []
    return [
        Finding(
            "shared_backlink_network",
            "network",
            f"{len(hubs)} referring domains also link to {max(len(t) for t in hubs.values())}+ "
            "other monitored/competitor targets",
            "The same set of domains linking to many unrelated targets is a repeated-linking-pattern footprint.",
            "low",
            "low",
            [
                {
                    "description": f"{d} also links to: {', '.join(sorted(t)[:8])}",
                    "url": f"https://{d}/",
                    "observed_at": None,
                }
                for d, t in hubs.items()
            ],
            ["Large publishers, resource lists and news sites link to many sites"],
            ["Limited to targets present in this platform's dataset."],
            provenance="inferred",
            flagged_domains=set(hubs),
        )
    ]
