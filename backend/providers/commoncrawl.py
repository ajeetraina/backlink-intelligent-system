"""Common Crawl Index (CDX) + WARC range reads.

Common Crawl has no reverse "who links to me" index, so this provider *checks known pages*:
given candidate source URLs (or a referring domain), it looks up captures in recent crawls,
range-fetches the archived HTML and extracts outbound links. This gives independent, timestamped
evidence of links (first-seen corroboration) without crawling the live site.
https://index.commoncrawl.org/  https://commoncrawl.org/get-started
"""

from __future__ import annotations

import gzip
import json
from urllib.parse import quote

COLLINFO = "https://index.commoncrawl.org/collinfo.json"
DATA = "https://data.commoncrawl.org/"


def latest_indexes(client, n: int = 2) -> list[dict]:
    r = client.get(COLLINFO, check_robots=False, accept="application/json", source="common_crawl")
    if not r.ok:
        return []
    try:
        return r.json()[:n]
    except ValueError:
        return []


def _query(client, api: str, params: str) -> list[dict]:
    r = client.get(f"{api}?{params}&output=json", check_robots=False, accept="application/json", source="common_crawl")
    if r.status == 404 or not r.ok:  # 404 = no captures
        return []
    out = []
    for line in r.text.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def lookup_url(client, url: str, index: dict, limit: int = 3) -> list[dict]:
    return _query(client, index["cdx-api"], f"url={quote(url, safe='')}&limit={limit}")


def domain_pages(client, domain: str, index: dict, limit: int = 50) -> list[str]:
    """HTML pages captured for a domain in one crawl (candidate source pages)."""
    rows = _query(
        client,
        index["cdx-api"],
        f"url={quote('*.' + domain, safe='*')}&limit={limit}&filter=status:200&filter=mime:text/html",
    )
    return list(dict.fromkeys(r["url"] for r in rows if r.get("url")))


def fetch_capture(client, capture: dict) -> bytes | None:
    try:
        offset, length = int(capture["offset"]), int(capture["length"])
    except (KeyError, ValueError):
        return None
    r = client.get(
        DATA + capture["filename"],
        check_robots=False,
        accept="*/*",
        source="common_crawl",
        headers={"Range": f"bytes={offset}-{offset + length - 1}"},
    )
    if r.status not in (200, 206) or r.error:
        return None
    try:
        record = gzip.decompress(r.body)
    except OSError:
        return None
    # WARC headers \r\n\r\n HTTP headers \r\n\r\n body
    parts = record.split(b"\r\n\r\n", 2)
    return parts[2] if len(parts) == 3 else None


def links_from_capture(client, url: str, index: dict):
    """Return (ParsedPage, capture) for the newest capture of `url` in `index`, or (None, None)."""
    from .html_page import parse_html

    captures = [c for c in lookup_url(client, url, index) if str(c.get("status")) == "200"]
    if not captures:
        return None, None
    cap = sorted(captures, key=lambda c: c.get("timestamp", ""))[-1]
    body = fetch_capture(client, cap)
    if not body:
        return None, cap
    return parse_html(body, url), cap
