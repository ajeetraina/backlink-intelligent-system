"""RDAP domain registration lookups via the rdap.org bootstrap redirector (IANA RDAP bootstrap)."""

from __future__ import annotations

RDAP_BOOTSTRAP = "https://rdap.org/domain/"


def lookup(client, domain: str) -> dict:
    r = client.get(
        RDAP_BOOTSTRAP + domain, check_robots=False, accept="application/rdap+json, application/json", source="rdap"
    )
    if not r.ok:
        return {"ok": False, "error": r.error or f"HTTP {r.status}"}
    try:
        data = r.json()
    except ValueError:
        return {"ok": False, "error": "invalid RDAP JSON"}
    events = {e.get("eventAction"): e.get("eventDate") for e in data.get("events", []) if isinstance(e, dict)}
    registrar = None
    for ent in data.get("entities", []) or []:
        if "registrar" in (ent.get("roles") or []):
            vcard = ent.get("vcardArray", [None, []])[1] if ent.get("vcardArray") else []
            for item in vcard:
                if item and item[0] == "fn":
                    registrar = item[3]
            registrar = registrar or ent.get("handle")
    return {
        "ok": True,
        "registered": (events.get("registration") or "")[:10] or None,
        "expires": (events.get("expiration") or "")[:10] or None,
        "last_changed": (events.get("last changed") or "")[:10] or None,
        "registrar": registrar,
        "status": data.get("status", []),
        "nameservers": sorted({(ns.get("ldhName") or "").lower() for ns in data.get("nameservers", []) or []} - {""}),
        "evidence_url": r.final_url,
    }
