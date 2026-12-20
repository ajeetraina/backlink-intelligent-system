"""Public XML sitemaps (urlset + sitemapindex), discovered via robots.txt or /sitemap.xml."""

from __future__ import annotations

import gzip
import re
from xml.etree import ElementTree as ET

LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>", re.I)


def _parse(body: bytes) -> tuple[list[str], list[str]]:
    if body[:2] == b"\x1f\x8b":
        try:
            body = gzip.decompress(body)[:20_000_000]
        except OSError:
            return [], []
    urls, maps = [], []
    try:
        root = ET.fromstring(body)  # noqa: S314 - no external entities are resolved by ElementTree
        tag = root.tag.split("}")[-1]
        for loc in root.iter():
            if loc.tag.split("}")[-1] == "loc" and loc.text:
                (maps if tag == "sitemapindex" else urls).append(loc.text.strip())
    except ET.ParseError:
        urls = LOC_RE.findall(body.decode("utf-8", "replace"))
    return urls, maps


def site_urls(client, domain: str, limit: int = 2000, max_sitemaps: int = 8) -> dict:
    candidates = []
    robots = client.get(f"https://{domain}/robots.txt", check_robots=False, accept="text/plain", source="sitemap")
    if robots.ok:
        candidates += [
            line.split(":", 1)[1].strip() for line in robots.text.splitlines() if line.lower().startswith("sitemap:")
        ]
    candidates = candidates or [f"https://{domain}/sitemap.xml", f"https://{domain}/sitemap_index.xml"]
    seen, urls, errors = set(), [], []
    queue = list(dict.fromkeys(candidates))
    while queue and len(seen) < max_sitemaps and len(urls) < limit:
        sm = queue.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        r = client.get(sm, accept="application/xml,text/xml,*/*", source="sitemap")
        if not r.ok:
            errors.append(f"{sm}: {r.error or r.status}")
            continue
        page_urls, child_maps = _parse(r.body)
        urls.extend(page_urls[: limit - len(urls)])
        queue.extend(m for m in child_maps if m not in seen)
    return {"ok": bool(urls), "urls": urls, "sitemaps": sorted(seen), "errors": errors}
