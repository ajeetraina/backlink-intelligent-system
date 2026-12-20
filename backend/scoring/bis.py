"""Backlink Intelligence Score (BIS) - an INTERNAL, transparent profile score (0-100).

BIS is NOT Moz Domain Authority, NOT Ahrefs Domain Rating and NOT a Google ranking signal.
It summarizes what this platform has actually observed about a site's backlink profile, with
configurable weights (config/settings.yaml: bis_weights). Components without data are excluded
from the score and lower the separate confidence value. Methodology: docs/scoring.md
"""

from __future__ import annotations

import math
from datetime import date

LABEL = "Backlink Intelligence Score (internal, not Moz DA / Ahrefs DR / Google)"
DEFAULT_WEIGHTS = {
    "topical_relevance": 0.25,
    "editorial_quality": 0.25,
    "domain_diversity": 0.15,
    "placement_attributes": 0.15,
    "domain_history": 0.10,
    "link_stability": 0.10,
}


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def compute_bis(backlinks: list[dict], domains: dict[str, dict], weights: dict | None = None) -> dict:
    w = weights or DEFAULT_WEIGHTS
    live = [b for b in backlinks if b["status"] in ("active", "unverified", "potentially_lost")]
    comps: dict[str, dict] = {}

    def put(name, score, note):
        comps[name] = {
            "score": None if score is None else round(max(0.0, min(100.0, score)), 1),
            "weight": w[name],
            "observed": score is not None,
            "note": note,
        }

    if not live:
        for name in w:
            put(name, None, "No known backlinks yet.")
        return {"score": None, "confidence": 0, "components": comps, "label": LABEL}

    by_domain: dict[str, list[dict]] = {}
    for b in live:
        by_domain.setdefault(b["source_domain"], []).append(b)

    # Per referring domain, use the best observed relevance (avoids one domain with many links dominating).
    rd_rel = [
        max((x["page_relevance"] for x in links if x.get("page_relevance") is not None), default=None)
        for links in by_domain.values()
    ]
    rel = _avg(rd_rel)
    put(
        "topical_relevance",
        rel,
        f"Mean topical relevance across {sum(r is not None for r in rd_rel)} referring domains with fetched pages.",
    )

    scored = [b for b in live if b.get("quality_class") not in (None, "insufficient_evidence")]
    if scored:
        good = sum(1 for b in scored if b["quality_class"] in ("high", "moderate"))
        susp = sum(1 for b in scored if b["quality_class"] == "suspicious")
        editorial = 100 * good / len(scored) - 50 * susp / len(scored)
        put("editorial_quality", editorial, f"{good}/{len(scored)} scored links high/moderate quality, {susp} suspicious.")
    else:
        put("editorial_quality", None, "No links with sufficient evidence to score.")

    rd = len(by_domain)
    diversity = 100 * (0.6 * min(1.0, math.log10(1 + rd) / 3) + 0.4 * (rd / len(live)))
    put("domain_diversity", diversity, f"{rd} unique referring domains across {len(live)} links.")

    placed = [b for b in live if b.get("placement")]
    if placed:
        pts = [
            ({"content": 1.0, "sidebar": 0.4, "navigation": 0.35, "footer": 0.25, "comment": 0.2}.get(b["placement"], 0.5))
            * ({"follow": 1.0, "nofollow": 0.55, "ugc": 0.45, "sponsored": 0.35}.get(b["rel"], 0.5))
            for b in placed
        ]
        put("placement_attributes", 100 * sum(pts) / len(pts), f"Placement/attributes observed on {len(placed)} links.")
    else:
        put("placement_attributes", None, "No verified link placements yet.")

    hist = []
    for dom in by_domain:
        info = domains.get(dom) or {}
        reg = info.get("registered") or info.get("first_archived")
        if not reg:
            continue
        try:
            age = (date.today() - date.fromisoformat(reg[:10])).days / 365.25
        except ValueError:
            continue
        s = 100 if age >= 5 else 75 if age >= 2 else 45
        if info.get("archive_gaps"):
            s -= 35
        hist.append(s)
    put("domain_history", _avg(hist), f"History collected for {len(hist)}/{rd} referring domains.")

    checked = [b for b in backlinks if b.get("last_verified")]
    if checked:
        stable = sum(1 for b in checked if b["status"] == "active")
        put("link_stability", 100 * stable / len(checked), f"{stable}/{len(checked)} verified links still present.")
    else:
        put("link_stability", None, "No links verified yet.")

    observed = [c for c in comps.values() if c["observed"]]
    wsum = sum(c["weight"] for c in observed)
    score = sum(c["weight"] * c["score"] for c in observed) / wsum if wsum else None
    verified_share = len(checked) / len(backlinks) if backlinks else 0
    # Small samples cannot support a confident profile score: 1 referring domain -> x0.49, 10 -> x0.71, 100+ -> x1.0
    sample_factor = min(1.0, 0.4 + 0.6 * math.log10(1 + rd) / 2)
    confidence = round(100 * wsum * (0.5 + 0.5 * verified_share) * sample_factor)
    return {
        "score": round(score, 1) if score is not None else None,
        "confidence": confidence,
        "components": comps,
        "label": LABEL,
    }
