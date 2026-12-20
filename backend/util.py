from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, UTC
from urllib.parse import urlsplit, urlunsplit

from .settings import normalize_domain


def utcnow() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def now_iso() -> str:
    return utcnow().isoformat().replace("+00:00", "Z")


def today() -> str:
    return utcnow().date().isoformat()


def days_ago(n: int) -> str:
    return (utcnow() - timedelta(days=n)).isoformat().replace("+00:00", "Z")


def parse_date(value: str | None) -> date | None:
    """Parse the date formats seen in GSC / Ahrefs / Moz / Semrush exports. Returns None if unknown."""
    if not value:
        return None
    v = str(value).strip()
    if not v:
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    candidates = [v, v.split(" ")[0], v.split("T")[0]]
    for fmt in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%b %d, %Y",
        "%d %b %Y",
        "%B %d, %Y",
        "%Y-%m-%d %H:%M:%S",
        "%d.%m.%Y",
    ):
        for c in candidates:
            try:
                return datetime.strptime(c, fmt).date()
            except ValueError:
                continue
    return None


def stable_id(*parts: str, length: int = 16) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:length]


def domain_of(url: str) -> str:
    try:
        return normalize_domain(urlsplit(url).hostname or "")
    except ValueError:
        return ""


def registrable_domain(host: str) -> str:
    """Best-effort eTLD+1 without a PSL dependency (handles common 2-level suffixes)."""
    host = normalize_domain(host)
    parts = host.split(".")
    two_level = {
        "co.uk",
        "org.uk",
        "ac.uk",
        "gov.uk",
        "co.in",
        "org.in",
        "ac.in",
        "gov.in",
        "net.in",
        "com.au",
        "org.au",
        "edu.au",
        "co.nz",
        "com.br",
        "co.jp",
        "com.sg",
        "edu.in",
        "nic.in",
    }
    if len(parts) >= 3 and ".".join(parts[-2:]) in two_level:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def canonical_url(url: str) -> str:
    """Normalize a URL for deduplication: lowercase scheme/host, drop fragment, default ports,
    common tracking params and trailing slash on non-root paths."""
    s = urlsplit(url.strip())
    scheme = (s.scheme or "https").lower()
    host = (s.hostname or "").lower()
    port = s.port
    netloc = host if not port or (scheme, port) in (("http", 80), ("https", 443)) else f"{host}:{port}"
    path = s.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    q = "&".join(
        p
        for p in s.query.split("&")
        if p and not p.lower().startswith(("utm_", "fbclid=", "gclid=", "ref=", "mc_cid=", "mc_eid="))
    )
    return urlunsplit((scheme, netloc, path, q, ""))


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)
