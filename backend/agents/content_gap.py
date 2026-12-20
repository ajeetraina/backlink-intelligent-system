"""Agent 7 - Content Gap: prioritized roadmap of link-earning assets per website.

Recommendations are either derived from observed evidence (competitor assets that attract links,
dead resources found during opportunity discovery) or from a documented vertical playbook. Playbook
items are marked provenance="inferred" and carry no fabricated data. Health sites (ymyl: true) get
mandatory medical-accuracy safeguards on every item.
"""

from __future__ import annotations

import json
import re

from ..settings import WebsiteConfig
from ..util import now_iso, stable_id
from .competitor import ASSET_PATTERNS

HEALTH_SAFEGUARDS = [
    "Cite primary, authoritative sources (peer-reviewed literature, WHO, NIH/MedlinePlus, ICMR, national guidelines).",
    "Have content reviewed by a real, named, appropriately qualified clinician; never invent reviewers or credentials.",
    "Show 'last medically reviewed' dates and a public editorial & corrections policy.",
    "Never fabricate studies, statistics, quotes, endorsements or patient testimonials.",
    "Include a clear medical disclaimer; the content does not replace professional advice.",
]
MEDICAL_TRAVEL_SAFEGUARDS = [
    "Verify hospital accreditations (e.g. JCI, NABH) against the accrediting bodies' official registries.",
    "Present costs as dated ranges with sources and methodology; never as guarantees.",
    "Disclose any commercial relationships with facilities or facilitators.",
]

PLAYBOOK = {
    "health_information": [
        (
            "Symptom-to-specialist navigator",
            "comparison_tool",
            "Interactive tool mapping common symptoms to the type of "
            "specialist to consult, linking authoritative references.",
            "high",
            "medium",
        ),
        (
            "Annual consumer health questions report",
            "statistical_report",
            "Aggregate, anonymized analysis of the "
            "questions your own readers ask (first-party data journalists and educators cite).",
            "high",
            "high",
        ),
        (
            "Medically reviewed condition explainers hub",
            "guide",
            "Comprehensive, reviewed explainers that resource pages and educators can reference.",
            "medium",
            "high",
        ),
        (
            "Health calculators (BMI, BMR, hydration)",
            "calculator",
            "Calculators earn links from fitness/education pages when methodology and sources are transparent.",
            "medium",
            "medium",
        ),
    ],
    "medical_travel": [
        (
            "Procedure cost comparison dataset (India vs other countries)",
            "dataset",
            "Dated, sourced cost ranges with methodology; journalists and forums cite comparative data.",
            "high",
            "high",
        ),
        (
            "Medical visa & travel checklist",
            "guide",
            "Step-by-step, sourced guide referencing official government visa pages.",
            "high",
            "medium",
        ),
        (
            "Accredited hospital directory with verification links",
            "educational_resource",
            "Directory that links each accreditation claim to the official registry entry.",
            "medium",
            "high",
        ),
        (
            "Treatment cost estimator",
            "calculator",
            "Transparent estimator with sourced inputs and clear limits.",
            "medium",
            "high",
        ),
    ],
    "travel_discovery": [
        (
            "Opening-hours & best-time-to-visit dataset",
            "dataset",
            "Structured, regularly verified data on attractions that travel bloggers and tools cite.",
            "high",
            "high",
        ),
        ("Interactive itinerary planner", "comparison_tool", "Planner that resource pages link to.", "medium", "high"),
        (
            "Destination statistics report",
            "statistical_report",
            "Original analysis of seasonal travel patterns from public tourism statistics (cite every source).",
            "medium",
            "medium",
        ),
        ("Printable travel checklists", "infographic", "Shareable, embeddable checklists with attribution.", "low", "low"),
    ],
    "developer_education": [
        (
            "Open-source CLI / sample repos for tutorials",
            "open_source_utility",
            "Well-documented GitHub repos earn links from READMEs, awesome-lists and docs.",
            "high",
            "medium",
        ),
        (
            "Annual container & AI-agent ecosystem survey",
            "original_research",
            "Community survey with open data (publish methodology and raw anonymized results).",
            "high",
            "high",
        ),
        (
            "Docker/Kubernetes cheat sheets",
            "infographic",
            "Embeddable cheat sheets are widely referenced by learning-resource pages.",
            "medium",
            "low",
        ),
        (
            "Compose/K8s manifest validator playground",
            "comparison_tool",
            "Interactive tools get cited by docs, forums and university courses.",
            "medium",
            "high",
        ),
    ],
}


def _has_asset(pages: list[str], asset: str) -> bool:
    pat = dict(ASSET_PATTERNS).get(asset)
    return bool(pat) and any(re.search(pat, p.lower()) for p in pages)


def _map_type(asset: str) -> str:
    return {
        "calculator": "calculator",
        "tool": "comparison_tool",
        "statistics": "statistical_report",
        "dataset": "dataset",
        "guide": "guide",
        "comparison": "comparison_tool",
        "glossary": "educational_resource",
        "open_source": "open_source_utility",
    }.get(asset, "guide")


def roadmap(db, site: WebsiteConfig, state) -> list[dict]:
    pages = json.loads(db.get_meta(f"site_pages:{site.id}") or "[]")
    view = json.loads(db.get_meta(f"competitor_view:{site.id}") or "{}")
    safeguards = []
    if site.ymyl:
        safeguards = HEALTH_SAFEGUARDS + (MEDICAL_TRAVEL_SAFEGUARDS if site.category == "medical_travel" else [])
    recs = []

    # 1. Evidence-based: competitor asset types that attract links and the site lacks
    by_type: dict[str, list[dict]] = {}
    for a in view.get("top_assets", []):
        if a["asset_type"] in ("homepage", "article"):
            continue
        by_type.setdefault(a["asset_type"], []).append(a)
    for asset, items in by_type.items():
        if _has_asset(pages, asset):
            continue
        rds = sum(i["referring_domains"] for i in items)
        recs.append(
            {
                "title": f"Create a {asset.replace('_', ' ')} that serves {site.name}'s audience",
                "asset_type": _map_type(asset),
                "rationale": f"Competitor {asset} pages attract links from {rds} known referring domains; no comparable "
                f"page found in {site.domain}'s sitemap.",
                "evidence": [
                    {"description": f"{i['competitor']}: {i['referring_domains']} referring domains", "url": i["url"]}
                    for i in items[:5]
                ],
                "priority": "high" if rds >= 10 else "medium",
                "effort": "medium",
                "provenance": "observed",
            }
        )

    # 2. Evidence-based: dead resources others still link to
    dead = [json.loads(r["data"]) for r in db.q("SELECT data FROM opportunities WHERE website_id=?", (site.id,))]
    dead = [o for o in dead if o["category"] == "broken_link"]
    if dead:
        recs.append(
            {
                "title": "Replacement resources for dead pages that relevant sites still link to",
                "asset_type": "educational_resource",
                "rationale": f"{len(dead)} relevant pages link to resources that now return 404/410.",
                "evidence": [e for o in dead[:5] for e in o["evidence"][1:2]],
                "priority": "high",
                "effort": "medium",
                "provenance": "observed",
            }
        )

    # 3. Vertical playbook (inferred, clearly labelled)
    for title, asset, why, prio, effort in PLAYBOOK.get(site.category, []):
        if _has_asset(pages, {"calculator": "calculator", "dataset": "dataset"}.get(asset, "")):
            continue
        recs.append(
            {
                "title": title,
                "asset_type": asset,
                "rationale": why + " (Playbook suggestion: asset types that commonly earn editorial links in this "
                "vertical; validate demand before building.)",
                "evidence": [],
                "priority": prio,
                "effort": effort,
                "provenance": "inferred",
            }
        )

    order = {"high": 0, "medium": 1, "low": 2}
    recs.sort(key=lambda r: (order[r["priority"]], r["provenance"] != "observed"))
    with db.tx() as c:
        c.execute("DELETE FROM content_recommendations WHERE website_id=?", (site.id,))
        for r in recs:
            r["id"] = stable_id(site.id, r["title"])
            r["safeguards"] = safeguards
            c.execute(
                "INSERT INTO content_recommendations(id, website_id, data, generated_at) VALUES (?,?,?,?)",
                (r["id"], site.id, json.dumps(r), now_iso()),
            )
    state.findings += len(recs)
    return recs
