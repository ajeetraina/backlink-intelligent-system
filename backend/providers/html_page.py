"""Parse publicly available HTML: outbound links (with rel attributes, placement and context),
page metadata, outbound-link counts and a structural template fingerprint."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from ..security.untrusted import clean_text
from ..util import domain_of, registrable_domain

STOPWORDS = set(
    """a about above after again against all am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have having he her
here hers herself him himself his how i if in into is it its itself just me more most my myself no nor not now of off
on once only or other our ours ourselves out over own same she should so some such than that the their theirs them
themselves then there these they this those through to too under until up very was we were what when where which
while who whom why will with you your yours yourself yourselves also may new one use using get like best top read
more home page click here privacy policy terms contact menu search login sign subscribe cookie cookies site copyright
reserved all rights com www http https""".split()
)

PLACEMENT_HINTS = {
    "navigation": ("nav", "menu", "navbar", "breadcrumb", "header"),
    "footer": ("footer", "site-info", "colophon", "bottom"),
    "sidebar": ("sidebar", "widget", "aside", "blogroll"),
    "comment": ("comment", "reply", "disqus", "ugc", "forum-post"),
}


@dataclass
class ParsedLink:
    href: str
    domain: str
    anchor: str
    rel_raw: str
    rel: str
    placement: str
    context: str


@dataclass
class ParsedPage:
    url: str
    title: str = ""
    description: str = ""
    lang: str = ""
    words: int = 0
    links: list[ParsedLink] = field(default_factory=list)
    outbound_links: int = 0
    outbound_domains: int = 0
    template_fingerprint: str = ""
    top_terms: list[str] = field(default_factory=list)
    text: str = ""
    meta_refresh: str | None = None

    def links_to(self, domain: str) -> list[ParsedLink]:
        target = registrable_domain(domain)
        return [l for l in self.links if l.domain and registrable_domain(l.domain) == target]


def classify_rel(rel_raw: str) -> str:
    tokens = set(rel_raw.lower().split())
    if "sponsored" in tokens:
        return "sponsored"
    if "ugc" in tokens:
        return "ugc"
    if "nofollow" in tokens:
        return "nofollow"
    return "follow"


def _placement(tag: Tag) -> str:
    for parent in tag.parents:
        if not isinstance(parent, Tag):
            continue
        name = parent.name or ""
        if name in ("nav", "header"):
            return "navigation"
        if name == "footer":
            return "footer"
        if name == "aside":
            return "sidebar"
        ident = " ".join([parent.get("id") or "", " ".join(parent.get("class") or [])]).lower()
        if ident.strip():
            for placement, hints in PLACEMENT_HINTS.items():
                if any(h in ident for h in hints):
                    return placement
        if name in ("article", "main"):
            return "content"
    return "content" if tag.find_parent("p") else "unknown"


def tokenize(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z\-]{2,24}", text.lower()) if w not in STOPWORDS]


def parse_html(html: str | bytes, url: str, max_links: int = 3000) -> ParsedPage:
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript", "template", "svg"]):
        t.decompose()
    page = ParsedPage(url=url)
    page.title = clean_text(soup.title.get_text() if soup.title else "", 300)
    md = soup.find("meta", attrs={"name": "description"})
    page.description = clean_text(md.get("content") if md else "", 500)
    html_tag = soup.find("html")
    page.lang = (html_tag.get("lang") or "")[:10] if html_tag else ""
    refresh = soup.find("meta", attrs={"http-equiv": re.compile("^refresh$", re.I)})
    if refresh and "url=" in (refresh.get("content") or "").lower():
        page.meta_refresh = urljoin(url, refresh["content"].split("=", 1)[1].strip(" '\""))

    text = soup.get_text(" ", strip=True)
    page.text = clean_text(text, 20000)
    tokens = tokenize(text)
    page.words = len(text.split())
    page.top_terms = [w for w, _ in Counter(tokens).most_common(40)]

    own = registrable_domain(domain_of(url))
    out_domains: set[str] = set()
    for a in soup.find_all("a", href=True)[:max_links]:
        href = urljoin(url, a["href"].strip())
        if not href.startswith(("http://", "https://")):
            continue
        d = domain_of(href)
        rel_raw = " ".join(a.get("rel") or []) if isinstance(a.get("rel"), list) else str(a.get("rel") or "")
        parent_text = a.find_parent(["p", "li", "td", "div"])
        ctx = clean_text(parent_text.get_text(" ", strip=True) if parent_text else "", 280)
        img = a.find("img")
        anchor_raw = a.get_text(" ", strip=True) or a.get("title") or (img.get("alt", "") if img else "")
        link = ParsedLink(
            href=href,
            domain=d,
            anchor=clean_text(anchor_raw, 200),
            rel_raw=rel_raw,
            rel=classify_rel(rel_raw),
            placement=_placement(a),
            context=ctx,
        )
        page.links.append(link)
        if d and registrable_domain(d) != own:
            page.outbound_links += 1
            out_domains.add(registrable_domain(d))
    page.outbound_domains = len(out_domains)
    page.template_fingerprint = template_fingerprint(soup)
    return page


def template_fingerprint(soup: BeautifulSoup) -> str:
    """Hash of the structural skeleton (tag names + class names of the first ~300 elements, ignoring text).
    Identical fingerprints across unrelated domains suggest a shared theme or template - a weak signal
    on its own (popular themes are common)."""
    parts = []
    for el in soup.find_all(True, limit=300):
        cls = ".".join(sorted(c for c in (el.get("class") or []) if not re.search(r"\d", c)))[:60]
        parts.append(f"{el.name}{'.' + cls if cls else ''}")
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


ENGLISH_MARKERS = {"the", "and", "of", "to", "in", "is", "for", "with", "this", "that", "you", "are", "on", "how"}


def is_probably_english(text: str) -> bool:
    """Lexical relevance only works for the language of the configured topics (English by default)."""
    words = re.findall(r"[a-zA-Z\u00c0-\u024f]+", text[:20000].lower())
    if len(words) < 30:
        return True  # too short to judge; treat as English
    return sum(1 for w in words if w in ENGLISH_MARKERS) / len(words) >= 0.03


def relevance_for_text(text: str, page_terms: list[str], topics: list[str], keywords: list[str]) -> float | None:
    """Topical relevance, or None (not observed) for non-English text where lexical matching is unreliable."""
    if not is_probably_english(text):
        return None
    return topical_relevance(page_terms, topics, keywords)


def topical_relevance(page_terms: list[str], topics: list[str], keywords: list[str]) -> float:
    """0-100 relevance from overlap between page terms and the site's topics/keywords."""
    if not page_terms:
        return 0.0
    vocab = set()
    for t in topics + keywords:
        vocab.update(tokenize(t))
    if not vocab:
        return 0.0
    terms = page_terms[:40]
    hits = sum(1 for i, t in enumerate(terms) if t in vocab or any(t.startswith(v[:5]) for v in vocab if len(v) >= 5))
    weighted = sum((1.0 - i / 60) for i, t in enumerate(terms) if t in vocab)
    score = min(100.0, hits * 9 + weighted * 4)
    return round(score, 1)


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()
