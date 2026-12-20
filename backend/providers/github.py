"""GitHub REST API: find public repositories whose README mentions a monitored site, and
classify each as a linked or unlinked mention. Uses GITHUB_TOKEN when present (higher limits)."""

from __future__ import annotations

import base64
import os
import re
from urllib.parse import quote

API = "https://api.github.com"


def _headers() -> dict[str, str]:
    h = {"X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def search_readme_mentions(client, query: str, limit: int = 20) -> dict:
    q = quote(f'"{query}" in:readme')
    r = client.get(
        f"{API}/search/repositories?q={q}&sort=stars&per_page={min(limit, 50)}",
        check_robots=False,
        accept="application/vnd.github+json",
        headers=_headers(),
        source="github",
    )
    if not r.ok:
        return {"ok": False, "error": r.error or f"HTTP {r.status}", "repos": []}
    items = r.json().get("items", [])
    return {
        "ok": True,
        "repos": [
            {
                "full_name": i["full_name"],
                "html_url": i["html_url"],
                "description": i.get("description") or "",
                "stars": i.get("stargazers_count", 0),
                "pushed_at": i.get("pushed_at"),
                "archived": i.get("archived", False),
                "topics": i.get("topics", []),
            }
            for i in items[:limit]
        ],
    }


def readme_text(client, full_name: str) -> str | None:
    r = client.get(
        f"{API}/repos/{full_name}/readme",
        check_robots=False,
        accept="application/vnd.github+json",
        headers=_headers(),
        source="github",
    )
    if not r.ok:
        return None
    try:
        data = r.json()
        return base64.b64decode(data.get("content", "")).decode("utf-8", "replace")
    except (ValueError, KeyError):
        return None


CODE_RE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
MD_LINK_RE = re.compile(r"\[([^\]]{0,300})\]\((https?://[^)\s]+)\)")
URL_RE = re.compile(r"https?://[^\s)\]\"'>]+")


def classify_mention(readme: str, domain: str, brand_terms: list[str]) -> dict:
    """Classify a README: links to `domain` (with anchors) and brand mentions *in prose only*
    (code blocks, URLs and link markup are stripped first so `collabnix/dockerlabs` repo links or
    `maintainer="collabnix"` in a Dockerfile snippet are not counted as brand mentions)."""
    host_re = re.compile(rf"^https?://(?:[a-z0-9-]+\.)*{re.escape(domain)}(?:[/:?#]|$)", re.I)
    links: list[dict] = []
    for anchor, url in MD_LINK_RE.findall(readme):
        if host_re.match(url):
            links.append({"url": url, "anchor": anchor.strip()})
    seen = {l["url"] for l in links}
    for url in URL_RE.findall(readme):
        url = url.rstrip(".,;")
        if host_re.match(url) and url not in seen:
            links.append({"url": url, "anchor": url})
            seen.add(url)
    prose = MD_LINK_RE.sub(" ", CODE_RE.sub(" ", readme))
    prose = URL_RE.sub(" ", prose)
    prose = re.sub(r"\b[\w.-]+/[\w.-]+\b", " ", prose)  # owner/repo references
    brand_hits = [t for t in brand_terms if re.search(rf"\b{re.escape(t)}\b", prose, re.I)]
    external = {u for u in URL_RE.findall(readme) if "github.com" not in u}
    return {
        "linked": bool(links),
        "links": links[:30],
        "brand_mentioned": bool(brand_hits),
        "prose": prose,
        "external_links": len(external),
        "words": len(prose.split()),
    }
