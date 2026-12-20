from __future__ import annotations

from dataclasses import dataclass, field

SOURCE_LABELS = {
    "gsc_import": "Google Search Console export (manual import)",
    "common_crawl": "Common Crawl Index + WARC records",
    "wayback": "Internet Archive Wayback Machine CDX API",
    "rdap": "RDAP (domain registration data)",
    "dns": "DNS records (A/AAAA/NS/MX)",
    "html": "Public website HTML (robots.txt respected)",
    "sitemap": "Public XML sitemaps",
    "rss": "RSS / Atom feeds",
    "github": "GitHub REST API",
    "ahrefs_csv": "Ahrefs CSV export (manual import)",
    "moz_csv": "Moz CSV export (manual import)",
    "semrush_csv": "Semrush CSV export (manual import)",
    "url_list": "Candidate URL list (manual import)",
    "commercial_api": "Authorized commercial API (optional)",
}

LIMITATIONS = {
    "gsc_import": "Search Console shows a *sample* of links (max ~1,000 rows per export) and the 'latest links' "
    "export omits target URL and anchor; this engine fills those in by verifying each page. "
    "Data is private and never published in public snapshots.",
    "common_crawl": "Common Crawl samples a fraction of the web per crawl and has no reverse-link index; the engine "
    "can only check pages it already knows about (candidate URLs, referring domains, competitor "
    "pages). Absence from Common Crawl is not evidence that a link does not exist.",
    "wayback": "Capture frequency depends on popularity and archive requests; gaps may reflect archive coverage "
    "rather than real domain downtime.",
    "rdap": "Many registries redact registrant data; creation date reflects the current registration and may be "
    "reset or preserved across ownership changes depending on the registry.",
    "dns": "Shared hosting/CDNs (Cloudflare, Vercel, etc.) place thousands of unrelated sites on the same IPs, so "
    "shared IPs or nameservers are weak signals on their own.",
    "html": "Only publicly accessible pages are fetched; pages blocked by robots.txt, logins, CAPTCHAs or bot "
    "challenges are skipped, never bypassed. JavaScript-injected links are not seen.",
    "sitemap": "Sitemaps may be missing, partial or stale.",
    "rss": "Feeds only list recent items.",
    "github": "Unauthenticated search is limited to 10 requests/min; code search requires a token. Only public "
    "repositories are visible.",
    "ahrefs_csv": "Reflects the vendor's crawl at export time; values are imported as-is with their export date. "
    "No Ahrefs API access is assumed.",
    "moz_csv": "Reflects Moz's index at export time; imported as-is with export date.",
    "semrush_csv": "Reflects Semrush's index at export time; imported as-is with export date.",
    "url_list": "Only as complete as the list supplied (e.g. from Google Alerts, manual research).",
    "commercial_api": "Not configured by default; requires your own authorized subscription and credentials.",
}


@dataclass
class DiscoveredLink:
    source_url: str
    target_url: str
    anchor: str = ""
    rel_raw: str = ""
    placement: str | None = None
    context: str | None = None
    first_seen: str | None = None
    last_seen: str | None = None
    evidence_source: str = "html"
    provenance: str = "observed"
    visibility: str = "public"
    verified_present: bool = False
    extra: dict = field(default_factory=dict)
