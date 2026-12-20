"""Domain metadata enrichment (RDAP, Wayback, DNS, homepage HTML) with incremental refresh."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, UTC

from ..http import BudgetExceeded
from ..providers import dns_provider, rdap, wayback
from ..providers.html_page import parse_html
from ..util import domain_of, now_iso, registrable_domain

REFRESH_DAYS = {"rdap": 30, "wayback": 30, "dns": 7, "html": 14}


def _fresh(ts: str | None, days: int) -> bool:
    if not ts:
        return False
    t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return datetime.now(UTC) - t < timedelta(days=days)


def domain_row(db, domain: str) -> dict:
    row = db.one("SELECT * FROM domains WHERE domain=?", (domain,))
    if not row:
        return {"domain": domain}
    d = dict(row)
    for k in ("archive_gaps", "archive_yearly", "ips", "nameservers", "lang_topics"):
        if d.get(k):
            d[k] = json.loads(d[k])
    return d


def _save(db, domain: str, fields: dict) -> None:
    for k in ("archive_gaps", "archive_yearly", "ips", "nameservers", "lang_topics"):
        if k in fields and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k])
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO domains(domain) VALUES (?)", (domain,))
        if fields:
            c.execute(
                f"UPDATE domains SET {', '.join(f'{k}=?' for k in fields)} WHERE domain=?",  # noqa: S608
                (*fields.values(), domain),
            )


def enrich_domain(
    client, db, domain: str, *, sources=("rdap", "wayback", "dns", "html"), force: bool = False, dns_resolver=None
) -> dict:
    """Collect public metadata for `domain`; returns {"errors": [...], "refreshed": [...]}."""
    current = domain_row(db, domain)
    out = {"errors": [], "refreshed": []}
    try:
        if "rdap" in sources and (force or not _fresh(current.get("rdap_checked_at"), REFRESH_DAYS["rdap"])):
            r = rdap.lookup(client, registrable_domain(domain))
            if r["ok"]:
                _save(
                    db,
                    domain,
                    {
                        "registered": r["registered"],
                        "registrar": r["registrar"],
                        "rdap_status": ",".join(r["status"])[:200],
                        "rdap_checked_at": now_iso(),
                    },
                )
                out["refreshed"].append("rdap")
            else:
                out["errors"].append(f"rdap: {r['error']}")
        if "wayback" in sources and (force or not _fresh(current.get("wayback_checked_at"), REFRESH_DAYS["wayback"])):
            w = wayback.domain_history(client, domain)
            if w["ok"]:
                _save(
                    db,
                    domain,
                    {
                        "first_archived": w["first"],
                        "last_archived": w["last"],
                        "archive_captures": w["captures"],
                        "archive_gaps": w["gaps"],
                        "archive_yearly": w["yearly"],
                        "wayback_checked_at": now_iso(),
                    },
                )
                out["refreshed"].append("wayback")
            else:
                out["errors"].append(f"wayback: {w['error']}")
        if "dns" in sources and (force or not _fresh(current.get("dns_checked_at"), REFRESH_DAYS["dns"])):
            if hasattr(client, "note_source"):
                client.note_source("dns")
            d = dns_provider.lookup(domain, dns_resolver)
            if d["ok"]:
                _save(db, domain, {"ips": d["a"] + d["aaaa"], "nameservers": d["ns"], "dns_checked_at": now_iso()})
                out["refreshed"].append("dns")
            else:
                out["errors"].append("dns: " + "; ".join(d["errors"]))
        if "html" in sources and (force or not _fresh(current.get("html_checked_at"), REFRESH_DAYS["html"])):
            r = client.get(f"https://{domain}/", source="html")
            fields = {"html_checked_at": now_iso()}
            if r.final_url and registrable_domain(domain_of(r.final_url)) != registrable_domain(domain):
                fields["homepage_redirect"] = r.final_url
            if r.ok and "html" in (r.content_type or "html"):
                p = parse_html(r.body, r.final_url)
                fields.update(
                    {
                        "title": p.title,
                        "description": p.description,
                        "outbound_links": p.outbound_links,
                        "outbound_domains": p.outbound_domains,
                        "template_fingerprint": p.template_fingerprint,
                        "page_words": p.words,
                        "language": p.lang,
                        "lang_topics": p.top_terms[:25],
                    }
                )
                if p.meta_refresh and registrable_domain(domain_of(p.meta_refresh)) != registrable_domain(domain):
                    fields["homepage_redirect"] = p.meta_refresh
                out["refreshed"].append("html")
            elif r.error:
                out["errors"].append(f"html: {r.error}")
            _save(db, domain, fields)
    except BudgetExceeded as exc:
        out["errors"].append(str(exc))
        out["budget_exceeded"] = True
    return out
