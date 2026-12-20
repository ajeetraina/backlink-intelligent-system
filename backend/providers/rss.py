"""RSS 2.0 / Atom feed parsing (recent items: title, link, date)."""

from __future__ import annotations

from xml.etree import ElementTree as ET

from ..security.untrusted import clean_text


def parse_feed(body: bytes) -> list[dict]:
    try:
        root = ET.fromstring(body)  # noqa: S314
    except ET.ParseError:
        return []
    items = []
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        rec = {"title": "", "link": "", "date": "", "summary": ""}
        for child in el:
            ctag = child.tag.split("}")[-1]
            if ctag == "title":
                rec["title"] = clean_text(child.text, 300)
            elif ctag == "link":
                rec["link"] = (child.get("href") or child.text or "").strip()
            elif ctag in ("pubDate", "published", "updated") and not rec["date"]:
                rec["date"] = (child.text or "").strip()
            elif ctag in ("description", "summary", "content"):
                rec["summary"] = clean_text(child.text, 1000)
        if rec["link"]:
            items.append(rec)
    return items


def fetch_feed(client, url: str) -> dict:
    r = client.get(url, accept="application/rss+xml,application/atom+xml,application/xml,text/xml", source="rss")
    if not r.ok:
        return {"ok": False, "error": r.error or f"HTTP {r.status}", "items": []}
    return {"ok": True, "items": parse_feed(r.body)}
