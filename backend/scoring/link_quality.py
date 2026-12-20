"""Link Quality and Spam Detection - transparent, explainable 0-100 score per backlink.

Every factor reports whether it was actually observed. Unobserved factors are excluded from the
weighted mean (not assumed good or bad) and reduce the evidence coverage. Low coverage yields
"insufficient_evidence" regardless of score. "Potentially suspicious" requires red flags from at
least two independent families - a single signal never suffices. Nothing here removes or disavows
links; classifications are advisory.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

GENERIC_ANCHORS = {
    "click here",
    "here",
    "this",
    "link",
    "website",
    "read more",
    "more",
    "source",
    "this article",
    "visit",
    "learn more",
    "view",
    "go",
    "this site",
    "homepage",
}

WEIGHTS = {
    "topical_relevance": 0.20,
    "editorial_context": 0.15,
    "source_accessibility": 0.05,
    "content_originality": 0.10,
    "outbound_link_pattern": 0.10,
    "anchor_relevance": 0.10,
    "link_placement": 0.10,
    "domain_history": 0.08,
    "link_attributes": 0.04,
    "traffic_indicators": 0.03,
    "network_footprint": 0.05,
}
MIN_COVERAGE = 0.40
# Families that indicate a link network or manipulated domain. "Potentially suspicious" requires two
# independent families including at least one of these; weak flags alone (placement, anchor, high
# outbound-link volume - curated resource lists legitimately carry thousands of links) only lower the score.
STRONG_FAMILIES = {"network", "expired_domain"}


@dataclass
class Factor:
    name: str
    score: float | None  # 0..1, None = not observed
    reason: str
    red_flag_family: str | None = None


@dataclass
class QualityResult:
    score: float | None
    coverage: float
    klass: str
    reasons: list[str] = field(default_factory=list)
    red_flags: list[str] = field(default_factory=list)


def anchor_category(anchor: str, brand_terms: list[str], keywords: list[str], domain: str) -> str:
    a = (anchor or "").strip().lower()
    if not a:
        return "empty"
    if re.match(r"^(https?://|www\.)", a) or domain.lower() in a:
        return "url"
    if any(b.lower() in a for b in brand_terms):
        return "branded"
    if a in GENERIC_ANCHORS:
        return "generic"
    if any(a == k.lower() for k in keywords):
        return "exact_match"
    if any(w in a for k in keywords for w in k.lower().split() if len(w) > 3):
        return "partial_match"
    return "generic"


def _age_years(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        return (date.today() - date.fromisoformat(iso[:10])).days / 365.25
    except ValueError:
        return None


def score_backlink(
    link: dict,
    domain_info: dict | None,
    site: dict,
    *,
    network_flags: set[str] | None = None,
    source_traffic: float | None = None,
) -> QualityResult:
    """`link` is a backlinks row (dict), `domain_info` a domains row (dict) for the source domain,
    `site` the website config dict. `network_flags` = forensic flags for this source domain."""
    d = domain_info or {}
    factors: list[Factor] = []

    rel = link.get("page_relevance")
    if rel is None:
        factors.append(
            Factor("topical_relevance", None, "Topical relevance not observed (page not fetched, or non-English text).")
        )
    else:
        factors.append(
            Factor(
                "topical_relevance",
                rel / 100,
                f"Source page topical relevance {rel:.0f}/100 vs site topics.",
                "irrelevance" if rel < 10 else None,
            )
        )

    placement = link.get("placement")
    ctx = link.get("context_snippet") or ""
    if placement is None:
        factors.append(Factor("editorial_context", None, "Link context not observed."))
    else:
        editorial = 1.0 if placement == "content" and len(ctx) > 80 else 0.6 if placement == "content" else 0.2
        factors.append(
            Factor("editorial_context", editorial, f"Placement '{placement}', surrounding text {len(ctx)} chars.")
        )

    check = link.get("last_check_result")
    if check in (None, "not_checked"):
        factors.append(Factor("source_accessibility", None, "Source page not yet checked."))
    elif check == "present":
        factors.append(Factor("source_accessibility", 1.0, "Source page publicly accessible; link confirmed present."))
    elif check in ("blocked_robots", "access_restricted"):
        factors.append(Factor("source_accessibility", 0.3, f"Source page not crawlable ({check}); not bypassed."))
    else:
        factors.append(Factor("source_accessibility", 0.5, f"Last check result: {check}."))

    words = link.get("page_words")
    if words is None:
        factors.append(Factor("content_originality", None, "Page content length not observed."))
    else:
        s = 1.0 if words >= 800 else 0.7 if words >= 300 else 0.3
        thin = " - thin content" if words < 300 else ""
        factors.append(Factor("content_originality", s, f"Source page has ~{words} words{thin}."))

    out = link.get("page_outbound_links")
    if out is None:
        factors.append(Factor("outbound_link_pattern", None, "Outbound link count not observed."))
    else:
        s = 1.0 if out <= 30 else 0.6 if out <= 100 else 0.15
        flag = "link_farm" if out > 150 else None
        factors.append(Factor("outbound_link_pattern", s, f"Source page has {out} external outbound links.", flag))

    cat = anchor_category(
        link.get("anchor", ""), site.get("brand_terms", []), site.get("keywords", []), site.get("domain", "")
    )
    if link.get("anchor") is None or (
        link.get("evidence_source") == "gsc_import" and not link.get("anchor") and check in (None, "not_checked")
    ):
        factors.append(Factor("anchor_relevance", None, "Anchor text unknown (not in export, not yet verified)."))
    else:
        s = {"branded": 1.0, "url": 0.9, "partial_match": 0.85, "generic": 0.6, "exact_match": 0.5, "empty": 0.4}[cat]
        factors.append(
            Factor(
                "anchor_relevance", s, f"Anchor category: {cat}.", "anchor_manipulation" if cat == "exact_match" else None
            )
        )

    if placement is None:
        factors.append(Factor("link_placement", None, "Placement not observed."))
    else:
        s = {"content": 1.0, "sidebar": 0.4, "navigation": 0.35, "footer": 0.25, "comment": 0.2}.get(placement, 0.5)
        flag = "sitewide_placement" if placement in ("footer", "sidebar") else None
        factors.append(Factor("link_placement", s, f"Link placed in {placement}.", flag))

    age = _age_years(d.get("registered")) or _age_years(d.get("first_archived"))
    gaps = d.get("archive_gaps") or []
    if age is None:
        factors.append(Factor("domain_history", None, "No RDAP/Wayback history collected for source domain."))
    else:
        s = 1.0 if age >= 5 else 0.75 if age >= 2 else 0.45
        reason = f"Source domain history ~{age:.1f} years"
        flag = None
        if gaps:
            s = max(0.2, s - 0.35)
            reason += f"; {len(gaps)} archive gap(s) >12 months (possible ownership change)"
            flag = "expired_domain"
        factors.append(Factor("domain_history", s, reason + ".", flag))

    rel_attr = link.get("rel", "follow")
    s = {"follow": 1.0, "ugc": 0.4, "nofollow": 0.5, "sponsored": 0.3}.get(rel_attr, 0.5)
    factors.append(Factor("link_attributes", s, f"Link attribute: {rel_attr}."))

    if source_traffic is None:
        factors.append(Factor("traffic_indicators", None, "No traffic indicator available for source domain."))
    else:
        s = 1.0 if source_traffic >= 1000 else 0.6 if source_traffic >= 100 else 0.25
        factors.append(Factor("traffic_indicators", s, f"Imported organic traffic estimate {source_traffic:.0f}."))

    if network_flags is None:
        factors.append(Factor("network_footprint", None, "Network footprint analysis not run for this domain."))
    elif network_flags:
        factors.append(
            Factor("network_footprint", 0.1, "Forensic indicators: " + ", ".join(sorted(network_flags)) + ".", "network")
        )
    else:
        factors.append(Factor("network_footprint", 1.0, "No shared-network indicators observed."))

    observed = [f for f in factors if f.score is not None]
    coverage = sum(WEIGHTS[f.name] for f in observed)
    score = (sum(WEIGHTS[f.name] * f.score for f in observed) / coverage * 100) if coverage else None
    red_families = sorted({f.red_flag_family for f in factors if f.red_flag_family})
    reasons = [f.reason for f in factors if f.score is not None]
    missing = [f.name.replace("_", " ") for f in factors if f.score is None]
    if missing:
        reasons.append("Not observed: " + ", ".join(missing) + ".")

    if coverage < MIN_COVERAGE or score is None:
        klass = "insufficient_evidence"
    elif len(red_families) >= 2 and STRONG_FAMILIES & set(red_families):
        klass = "suspicious"
        reasons.insert(0, f"Multiple independent red-flag families: {', '.join(red_families)}.")
    elif score >= 70:
        klass = "high"
    elif score >= 45:
        klass = "moderate"
    else:
        klass = "low"
    return QualityResult(round(score, 1) if score is not None else None, round(coverage, 2), klass, reasons, red_families)
