"""Internet Archive Wayback Machine CDX API - domain history (first/last capture, yearly
capture counts, long gaps). https://github.com/internetarchive/wayback/tree/master/wayback-cdx-server"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from urllib.parse import quote

CDX = "https://web.archive.org/cdx/search/cdx"


def _ts(ts: str) -> datetime:
    return datetime.strptime(ts[:8], "%Y%m%d")


def domain_history(client, domain: str, gap_months: int = 12) -> dict:
    """Monthly-collapsed captures of the domain's homepage."""
    url = f"{CDX}?url={quote(domain)}&output=json&fl=timestamp,statuscode,digest&collapse=timestamp:6&limit=1500"
    r = client.get(url, check_robots=False, accept="application/json", source="wayback")
    if not r.ok:
        return {"ok": False, "error": r.error or f"HTTP {r.status}"}
    try:
        rows = r.json()
    except ValueError:
        return {"ok": False, "error": "invalid JSON from CDX"}
    rows = rows[1:] if rows and rows[0] and rows[0][0] == "timestamp" else rows
    if not rows:
        return {"ok": True, "captures": 0, "first": None, "last": None, "gaps": [], "yearly": {}, "digest_changes": 0}
    stamps = [_ts(r[0]) for r in rows]
    yearly = Counter(str(s.year) for s in stamps)
    gaps = []
    for a, b in zip(stamps, stamps[1:]):
        if (b - a).days > gap_months * 30:
            gaps.append({"from": a.date().isoformat(), "to": b.date().isoformat()})
    digests = [r[2] for r in rows if len(r) > 2]
    changes = sum(1 for a, b in zip(digests, digests[1:]) if a != b)
    return {
        "ok": True,
        "captures": len(rows),
        "first": stamps[0].date().isoformat(),
        "last": stamps[-1].date().isoformat(),
        "gaps": gaps,
        "yearly": dict(sorted(yearly.items())),
        "digest_changes": changes,
        "status_codes": dict(Counter(r[1] for r in rows)),
        "evidence_url": f"https://web.archive.org/web/*/{domain}",
    }


def snapshot_url(domain: str, timestamp: str) -> str:
    return f"https://web.archive.org/web/{timestamp}/{domain}"
