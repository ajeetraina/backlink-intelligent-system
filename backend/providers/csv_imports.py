"""Manual CSV imports: Google Search Console link exports and Ahrefs / Moz / Semrush exports.

Imports are the legitimate way to bring proprietary or account-bound data into the platform without
requiring paid API access. Column detection is header-alias based, so minor vendor format changes
do not break imports. Values are never invented: rows lacking a required field are skipped and
counted in the import summary.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..settings import normalize_domain
from ..util import parse_date
from .base import DiscoveredLink

MAX_IMPORT_BYTES = 50 * 1024 * 1024


def _norm(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", h.strip().lower().lstrip("﻿")).strip("_")


BACKLINK_ALIASES = {
    "source_url": [
        "referring_page_url",
        "source_url",
        "source_page",
        "linking_page",
        "url_from",
        "referring_page",
        "source",
        "url",
        "from_url",
        "page_url",
    ],
    "target_url": ["target_url", "link_url", "url_to", "target_page", "target", "destination_url", "to_url"],
    "anchor": ["anchor", "anchor_text", "link_anchor"],
    "nofollow": ["nofollow", "no_follow", "is_nofollow"],
    "rel": ["rel", "link_type", "type", "attributes", "link_attributes"],
    "sponsored": ["sponsored"],
    "ugc": ["ugc"],
    "first_seen": ["first_seen", "first_found", "first_seen_date", "date_first_seen", "first_crawled"],
    "last_seen": ["last_seen", "last_check", "last_crawled", "last_visited", "last_seen_date", "date_last_seen"],
    "lost": ["lost", "lost_date", "date_lost", "lost_status"],
}

METRIC_ALIASES = {
    "domain": ["domain", "target", "root_domain", "site", "url", "website"],
    "date": ["date", "as_of", "export_date", "snapshot_date", "month"],
    "moz_da": ["domain_authority", "da", "moz_da"],
    "ahrefs_dr": ["domain_rating", "dr", "ahrefs_dr"],
    "semrush_as": ["authority_score", "as", "semrush_as", "authority"],
    "referring_domains_ext": ["referring_domains", "ref_domains", "linking_root_domains", "rd"],
    "organic_traffic_ext": ["organic_traffic", "traffic", "organic_search_traffic", "est_organic_traffic"],
}

VENDOR_SOURCE = {"ahrefs": "ahrefs_csv", "moz": "moz_csv", "semrush": "semrush_csv"}
VENDOR_METRIC = {"ahrefs": "ahrefs_dr", "moz": "moz_da", "semrush": "semrush_as"}


@dataclass
class ImportResult:
    links: list[DiscoveredLink] = field(default_factory=list)
    metrics: list[dict] = field(default_factory=list)
    referring_domains: list[dict] = field(default_factory=list)
    rows: int = 0
    skipped: int = 0
    warnings: list[str] = field(default_factory=list)


def _read_csv(path_or_text: str | Path) -> list[dict[str, str]]:
    if isinstance(path_or_text, Path) or (
        isinstance(path_or_text, str) and "\n" not in path_or_text and Path(path_or_text).exists()
    ):
        p = Path(path_or_text)
        if p.stat().st_size > MAX_IMPORT_BYTES:
            raise ValueError("import file too large (max 50 MB)")
        raw = p.read_bytes()
    else:
        raw = str(path_or_text).encode()
    for enc in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    return [{_norm(k or ""): (v or "").strip() for k, v in row.items() if k} for row in reader]


def _pick(row: dict[str, str], aliases: list[str]) -> str:
    for a in aliases:
        if a in row and row[a] != "":
            return row[a]
    return ""


def _truthy(v: str) -> bool:
    return v.strip().lower() in ("true", "1", "yes", "y", "nofollow")


def _iso(v: str) -> str | None:
    d = parse_date(v)
    return d.isoformat() if d else None


def _rel_from_row(row: dict[str, str]) -> str:
    rel = _pick(row, BACKLINK_ALIASES["rel"]).lower()
    tokens = []
    if _truthy(_pick(row, BACKLINK_ALIASES["sponsored"])) or "sponsored" in rel:
        tokens.append("sponsored")
    if _truthy(_pick(row, BACKLINK_ALIASES["ugc"])) or "ugc" in rel:
        tokens.append("ugc")
    if _truthy(_pick(row, BACKLINK_ALIASES["nofollow"])) or "nofollow" in rel:
        tokens.append("nofollow")
    return " ".join(tokens)


def import_gsc_links(path: str | Path, site_domain: str) -> ImportResult:
    """Google Search Console > Links > External links exports.

    Supports 'Latest links' / 'More sample links' (Linking page, Last crawled) and
    'Top linking sites' (Site, Linking pages, Target pages). GSC exports do not include the anchor
    and, for sample-link exports, not the target page; those are filled in by verification.
    """
    res = ImportResult()
    rows = _read_csv(path)
    for row in rows:
        res.rows += 1
        linking = _pick(row, ["linking_page", "linking_pages_url", "url", "source_url"])
        if linking.startswith(("http://", "https://")):
            target = _pick(row, ["target_page", "target_url"]) or f"https://{site_domain}/"
            res.links.append(
                DiscoveredLink(
                    source_url=linking,
                    target_url=target,
                    last_seen=_iso(_pick(row, ["last_crawled", "last_seen"])),
                    evidence_source="gsc_import",
                    provenance="imported",
                    visibility="private",
                    extra={"target_known": bool(_pick(row, ["target_page", "target_url"]))},
                )
            )
            continue
        site = _pick(row, ["site", "linking_site", "domain"])
        if site:
            pages = _pick(row, ["linking_pages", "links"])
            res.referring_domains.append(
                {"domain": normalize_domain(site), "linking_pages": int(re.sub(r"\D", "", pages) or 0)}
            )
            continue
        res.skipped += 1
    if not res.links and not res.referring_domains:
        res.warnings.append("No recognizable GSC columns (expected 'Linking page' or 'Site').")
    return res


def import_vendor_backlinks(path: str | Path, vendor: str) -> ImportResult:
    """Ahrefs / Moz / Semrush backlink exports (one row per linking page)."""
    if vendor not in VENDOR_SOURCE:
        raise ValueError(f"unknown vendor {vendor!r}")
    res = ImportResult()
    for row in _read_csv(path):
        res.rows += 1
        src = _pick(row, BACKLINK_ALIASES["source_url"])
        tgt = _pick(row, BACKLINK_ALIASES["target_url"])
        if not (src.startswith(("http://", "https://")) and tgt.startswith(("http://", "https://"))):
            res.skipped += 1
            continue
        lost = _pick(row, BACKLINK_ALIASES["lost"])
        res.links.append(
            DiscoveredLink(
                source_url=src,
                target_url=tgt,
                anchor=_pick(row, BACKLINK_ALIASES["anchor"]),
                rel_raw=_rel_from_row(row),
                first_seen=_iso(_pick(row, BACKLINK_ALIASES["first_seen"])),
                last_seen=_iso(_pick(row, BACKLINK_ALIASES["last_seen"])),
                evidence_source=VENDOR_SOURCE[vendor],
                provenance="imported",
                visibility="public",
                extra={"vendor_reported_lost": bool(lost and lost.lower() not in ("false", "0", "no"))},
            )
        )
    if res.rows and not res.links:
        res.warnings.append("No rows with both source and target URLs were found; check the export type.")
    return res


def import_vendor_metrics(
    path: str | Path, vendor: str, *, domain: str | None = None, as_of: str | None = None
) -> ImportResult:
    """Authority metric exports. Each row needs a domain (column or --domain) and a date (column or --as-of).
    Only metrics actually present in the file are imported."""
    if vendor not in VENDOR_SOURCE:
        raise ValueError(f"unknown vendor {vendor!r}")
    res = ImportResult()
    fname = Path(path).name if not isinstance(path, str) or "\n" not in path else "inline"
    for row in _read_csv(path):
        res.rows += 1
        d = normalize_domain(_pick(row, METRIC_ALIASES["domain"]) or (domain or ""))
        date = _iso(_pick(row, METRIC_ALIASES["date"])) or (as_of and _iso(as_of))
        if not d or not date:
            res.skipped += 1
            res.warnings.append(f"row {res.rows}: missing domain or date - skipped (use --domain/--as-of)")
            continue
        found = False
        for metric, aliases in METRIC_ALIASES.items():
            if metric in ("domain", "date"):
                continue
            raw = _pick(row, aliases)
            if not raw:
                continue
            try:
                value = float(raw.replace(",", ""))
            except ValueError:
                continue
            if metric in ("moz_da", "ahrefs_dr", "semrush_as"):
                if metric != VENDOR_METRIC[vendor]:
                    continue  # e.g. never store an "AS" column from a Moz file as Semrush AS
                if not 0 <= value <= 100:
                    res.warnings.append(f"row {res.rows}: {metric}={value} out of range - skipped")
                    continue
            res.metrics.append(
                {
                    "domain": d,
                    "metric": metric,
                    "value": value,
                    "as_of": date,
                    "source": f"{vendor.capitalize()} CSV import ({fname})",
                }
            )
            found = True
        if not found:
            res.skipped += 1
    return res


def import_gsc_performance(path: str | Path, site_domain: str) -> ImportResult:
    """Search Console > Performance > Export > 'Dates' table (Date, Clicks, Impressions, CTR, Position).
    Stored as private metrics gsc_clicks / gsc_impressions (never published)."""
    res = ImportResult()
    for row in _read_csv(path):
        res.rows += 1
        d = _iso(_pick(row, ["date"]))
        if not d:
            res.skipped += 1
            continue
        for metric, col in (("gsc_clicks", "clicks"), ("gsc_impressions", "impressions")):
            raw = row.get(col, "").replace(",", "")
            if raw.replace(".", "", 1).isdigit():
                res.metrics.append(
                    {
                        "domain": site_domain,
                        "metric": metric,
                        "value": float(raw),
                        "as_of": d,
                        "source": "Search Console performance export (private)",
                    }
                )
    return res
