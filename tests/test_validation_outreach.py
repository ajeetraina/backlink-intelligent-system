import json
import pathlib

import pytest

from backend.agents import outreach, validation
from backend.agents.authority import store_metrics
from backend.agents.opportunity import save
from backend.agents.runtime import RunState

OPP = {"site_name": "Res", "source_url": "https://res.example.org/list", "contact_url": None, "category": "resource_page",
       "destination_url": "https://collabnix.com/", "relevance": 80.0, "effort": "low", "priority": "high",
       "evidence": [{"description": "relevant page", "url": "https://res.example.org/list"}], "next_action": "x"}


def test_validation_rejects_unsupported_and_duplicates(db, client, router, site, settings):
    db.sync_websites([site])
    router.add("https://res.example.org/list", body="<p>ok</p>")
    save(db, site, OPP)
    save(db, site, OPP | {"source_url": "https://res.example.org/other", "relevance": 50.0})  # duplicate domain+category
    save(db, site, OPP | {"source_url": "https://noevid.example.org/", "evidence": []})
    stats = validation.validate(db, client, settings, RunState("v"))
    opps = {json.loads(r["data"])["source_url"]: json.loads(r["data"]) for r in db.q("SELECT data FROM opportunities")}
    assert opps["https://res.example.org/list"]["validated"] is True
    assert opps["https://res.example.org/other"]["validated"] is False
    assert opps["https://noevid.example.org/"]["validated"] is False
    assert stats["duplicates"] == 1


def test_validation_removes_fabricated_metrics(db, settings):
    store_metrics(db, [{"domain": "x.com", "metric": "ahrefs_dr", "value": 50, "as_of": "2026-12-01",
                        "source": "made up", "provenance": "ai_generated"}])
    validation.validate(db, None, settings, RunState("v"))
    assert db.one("SELECT COUNT(*) n FROM authority_snapshots")["n"] == 0


def test_outreach_only_for_validated_and_requires_approval(db, site):
    db.sync_websites([site])
    save(db, site, OPP)
    assert outreach.generate(db, site, RunState("o")) == 0  # not validated yet
    row = db.one("SELECT id, data FROM opportunities")
    data = json.loads(row["data"]) | {"validated": True}
    db.conn.execute("UPDATE opportunities SET data=? WHERE id=?", (json.dumps(data), row["id"]))
    assert outreach.generate(db, site, RunState("o")) == 1
    draft = db.one("SELECT * FROM outreach_drafts")
    assert draft["status"] == "draft" and "Collabnix" in draft["body"]
    with pytest.raises(ValueError):
        outreach.set_status(db, draft["id"], "sent_manually", "admin")
    assert outreach.set_status(db, draft["id"], "approved", "admin")
    assert db.one("SELECT action FROM audit_log ORDER BY id DESC")["action"] == "outreach.approved"


def test_no_email_sending_code_exists():
    root = pathlib.Path(__file__).resolve().parent.parent / "backend"
    src = "\n".join(p.read_text() for p in root.rglob("*.py"))
    for forbidden in ("smtplib", "sendmail", "send_message(", "sendgrid", "mailgun"):
        assert forbidden not in src
