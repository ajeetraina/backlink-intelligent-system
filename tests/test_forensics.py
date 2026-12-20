import json

from backend.agents.authority import store_metrics
from backend.forensics.engine import investigate


def _seed(db, subject, domains, *, net=False):
    for i, d in enumerate(domains):
        db.conn.execute("""INSERT INTO competitor_links(id, website_id, competitor_domain, source_url, source_domain,
                           target_url, anchor, rel, evidence_source, observed_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (f"id{i}", "", subject, f"https://{d}/p", d, f"https://{subject}/", "brand", "follow",
                         "ahrefs_csv", "2026-11-01"))
        db.conn.execute("""INSERT INTO domains(domain, ips, nameservers, template_fingerprint, registered, first_archived,
                           archive_gaps, outbound_links) VALUES (?,?,?,?,?,?,?,?)""",
                        (d, json.dumps(["203.0.113.5" if net else f"93.184.{i}.1"]),
                         json.dumps(["ns1.private-dns.example"] if net else ["ns1.cloudflare.com"]),
                         "samefp" if net else f"fp{i}", "2025-06-01" if net else "2012-01-01",
                         "2010-01-01" if net else "2012-03-01",
                         json.dumps([{"from": "2016-01-01", "to": "2025-05-01"}]) if net else "[]",
                         300 if net else 20))
    db.conn.commit()


def test_clean_profile_no_indicators(db, settings):
    _seed(db, "clean.example", [f"site{i}.org" for i in range(8)])
    inv = investigate(db, None, "clean.example", enrich=False, settings=settings)
    assert inv["assessment"] == "no_significant_indicators"


def test_network_profile_multiple_families_with_full_evidence(db, settings):
    _seed(db, "subject.example", [f"pbn{i}.example" for i in range(7)], net=True)
    store_metrics(db, [{"domain": "subject.example", "metric": "ahrefs_dr", "value": v, "as_of": d,
                        "source": "Ahrefs CSV import (t.csv)"} for v, d in ((10, "2026-09-01"), (40, "2026-10-01"))])
    inv = investigate(db, None, "subject.example", enrich=False, settings=settings)
    assert inv["assessment"] == "multiple_corroborating_indicators"
    for f in inv["findings"]:
        assert f["evidence"] and f["alternative_explanations"] and f["limitations"]
        assert f["confidence"] in ("low", "medium", "high")
    kinds = {e["kind"] for e in inv["graph"]["edges"]}
    assert {"links_to", "hosted_on"} <= kinds
    links = [e for e in inv["graph"]["edges"] if e["kind"] == "links_to"]
    assert all(e["verified"] is False for e in links)  # imported (not directly observed) = inferred


def test_single_family_never_conclusive(db, settings):
    _seed(db, "one.example", [f"s{i}.org" for i in range(8)])
    db.conn.execute("UPDATE domains SET outbound_links=500")
    db.conn.commit()
    inv = investigate(db, None, "one.example", enrich=False, settings=settings)
    assert inv["assessment"] == "some_indicators_review_recommended"
    assert inv["overall_confidence"] == "low"


def test_insufficient_evidence(db, settings):
    inv = investigate(db, None, "unknown.example", enrich=False, settings=settings)
    assert inv["assessment"] == "insufficient_evidence"
    assert "import" in inv["summary"]


def test_cdn_ips_not_clustered(db, settings):
    _seed(db, "cdn.example", [f"c{i}.org" for i in range(6)])
    db.conn.execute("UPDATE domains SET ips=?", (json.dumps(["104.21.3.4"]),))
    db.conn.commit()
    inv = investigate(db, None, "cdn.example", enrich=False, settings=settings)
    assert not [f for f in inv["findings"] if f["signal"] == "shared_hosting_cluster"]
