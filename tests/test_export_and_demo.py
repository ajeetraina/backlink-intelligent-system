import json

import pytest

from backend import settings as settings_mod
from backend.agents import discovery
from backend.db import Database
from backend.export import export
from backend.providers.base import DiscoveredLink


def test_demo_db_cannot_be_live(tmp_path):
    p = tmp_path / "live.sqlite3"
    Database(p).close()
    with pytest.raises(RuntimeError):
        Database(p, is_demo=True)


def test_demo_seed_refuses_live_db(db, settings):
    from backend.demo import seed
    with pytest.raises(RuntimeError):
        seed(db, settings)


def test_export_hides_private_and_marks_missing_metrics(tmp_path, db, site, settings, monkeypatch):
    monkeypatch.setattr("backend.export.ROOT", tmp_path)
    db.sync_websites([site])
    discovery.upsert_link(db, site, DiscoveredLink("https://pub.example.org/a", "https://collabnix.com/",
                                                   evidence_source="ahrefs_csv", provenance="imported"))
    discovery.upsert_link(db, site, DiscoveredLink("https://secret.example.org/b", "https://collabnix.com/",
                                                   evidence_source="gsc_import", provenance="imported",
                                                   visibility="private"))
    res = export(db, settings, tmp_path / "pub", tmp_path / "priv")
    pub = tmp_path / "pub" / "live"
    backlinks = json.loads((pub / "backlinks.json").read_text())
    assert [b["source_domain"] for b in backlinks] == ["pub.example.org"]
    assert "secret.example.org" not in "".join(p.read_text() for p in pub.glob("*.json"))
    w = json.loads((pub / "websites.json").read_text())[0]
    assert w["stats"]["backlinks"] == 2  # aggregate counts include private links
    assert w["authority"] == {"moz_da": None, "ahrefs_dr": None, "semrush_as": None}
    meta = json.loads((pub / "meta.json").read_text())
    assert meta["data_mode"] == "live" and "not a Google" in meta["disclaimer"]
    priv = json.loads((tmp_path / "priv" / "live" / "backlinks_all.json").read_text())
    assert len(priv) == 2
    assert res["backlinks_public"] == 1
    for f in pub.glob("*.json"):
        assert '"_' not in f.read_text(), f"private key leaked in {f.name}"


def test_full_demo_seed(tmp_path, monkeypatch, settings):
    monkeypatch.setattr("backend.export.ROOT", tmp_path)
    monkeypatch.setattr("backend.agents.reporting.ROOT", tmp_path)
    from backend.demo import seed
    db = Database(":memory:", is_demo=True)
    seed(db, settings)
    export(db, settings, tmp_path / "pub", tmp_path / "priv")
    pub = tmp_path / "pub" / "demo"
    meta = json.loads((pub / "meta.json").read_text())
    assert meta["data_mode"] == "demo" and "DEMONSTRATION" in meta["disclaimer"]
    for b in json.loads((pub / "backlinks.json").read_text()):
        assert b["is_demo"] and b["source_domain"].endswith(".example")
    inv = {i["subject_domain"]: i for i in json.loads((pub / "forensics.json").read_text())["investigations"]}
    assert inv["rapid-authority-demo.example"]["assessment"] == "multiple_corroborating_indicators"
    assert all(i["assessment"] != "multiple_corroborating_indicators"
               for d, i in inv.items() if not d.endswith(".example"))
    assert (tmp_path / "reports" / "demo" / "daily").exists()
    md = next((tmp_path / "reports" / "demo" / "daily").glob("*.md")).read_text()
    assert "DEMONSTRATION DATA" in md


def test_settings_weights_validated(tmp_path):
    (tmp_path / "settings.yaml").write_text("bis_weights: {topical_relevance: 0.5, editorial_quality: 0.6}\n")
    with pytest.raises(ValueError):
        settings_mod.load_settings(tmp_path)


def test_hydrate_roundtrip(tmp_path, monkeypatch, db, site, settings):
    from backend.persistence import hydrate
    monkeypatch.setattr("backend.export.ROOT", tmp_path)
    db.sync_websites([site])
    discovery.upsert_link(db, site, DiscoveredLink("https://pub.example.org/a", "https://collabnix.com/",
                                                   evidence_source="ahrefs_csv", provenance="imported"))
    db.conn.execute("INSERT INTO history VALUES ('collabnix','2026-12-01',1,1,1,0,50.0)")
    export(db, settings, tmp_path / "pub", tmp_path / "priv")
    fresh = Database(":memory:")
    fresh.sync_websites([site])
    res = hydrate(fresh, tmp_path / "pub" / "live")
    assert res["hydrated"] and res["backlinks"] == 1 and res["history"] == 1
    assert hydrate(fresh, tmp_path / "pub" / "live")["hydrated"] is False  # never overwrites
    with pytest.raises(RuntimeError):
        hydrate(Database(":memory:", is_demo=True), tmp_path / "pub" / "live")
