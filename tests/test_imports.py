from backend.agents import discovery
from backend.providers import csv_imports as ci
from backend.util import parse_date

GSC_LATEST = "Linking page,Last crawled\nhttps://blog.example.org/docker-tips,2026-11-02\nhttps://news.example.net/k8s,2026-10-15\n"
GSC_TOP = "Site,Linking pages,Target pages\nexample.org,12,3\nexample.net,4,1\n"
AHREFS = ("Referring page URL,Referring page title,Domain rating,Target URL,Anchor,Nofollow,UGC,Sponsored,First seen,Last seen\n"
          "https://blog.example.org/a,A,40,https://collabnix.com/x,Collabnix,false,false,false,2025-01-02,2026-12-01\n"
          "https://ads.example.com/b,B,10,https://collabnix.com/,buy,true,false,true,2025-02-02,2026-12-01\n"
          "not-a-url,,,,,,,,,\n")
SEMRUSH = "Source url;Target url;Anchor;Nofollow;First seen;Last seen\nhttps://s.example.org/p;https://collabnix.com/;docs;FALSE;Jan 5, 2025;Dec 1, 2026\n"
MOZ_METRICS = "Domain,Domain Authority,Linking Root Domains,Date\ncollabnix.com,45,1200,2026-11-30\ncollabnix.com,47,1260,2026-12-15\n"


def test_gsc_latest_links_private_and_target_unknown():
    res = ci.import_gsc_links(GSC_LATEST, "collabnix.com")
    assert len(res.links) == 2
    assert all(l.visibility == "private" and l.evidence_source == "gsc_import" for l in res.links)
    assert res.links[0].extra["target_known"] is False


def test_gsc_top_linking_sites():
    res = ci.import_gsc_links(GSC_TOP, "collabnix.com")
    assert res.referring_domains[0] == {"domain": "example.org", "linking_pages": 12}


def test_ahrefs_backlinks_rel_and_skip():
    res = ci.import_vendor_backlinks(AHREFS, "ahrefs")
    assert len(res.links) == 2 and res.skipped == 1
    assert res.links[1].rel_raw == "sponsored nofollow"
    assert res.links[0].first_seen == "2025-01-02"


def test_semrush_semicolon_dialect_and_dates():
    res = ci.import_vendor_backlinks(SEMRUSH, "semrush")
    assert res.links[0].first_seen == "2025-01-05" and res.links[0].anchor == "docs"


def test_metric_import_only_vendor_metric():
    res = ci.import_vendor_metrics(MOZ_METRICS, "moz")
    metrics = {(m["metric"], m["as_of"]): m["value"] for m in res.metrics}
    assert metrics[("moz_da", "2026-12-15")] == 47
    assert ("referring_domains_ext", "2026-11-30") in metrics
    assert not any(m["metric"] in ("ahrefs_dr", "semrush_as") for m in res.metrics)
    res2 = ci.import_vendor_metrics(MOZ_METRICS, "ahrefs")  # a Moz file imported as Ahrefs gets no DR
    assert not any(m["metric"] == "ahrefs_dr" for m in res2.metrics)


def test_metric_requires_date():
    res = ci.import_vendor_metrics("Domain,Domain Rating\nx.com,50\n", "ahrefs")
    assert not res.metrics and res.skipped == 1
    res = ci.import_vendor_metrics("Domain Rating\n50\n", "ahrefs", domain="x.com", as_of="2026-12-01")
    assert res.metrics[0]["value"] == 50


def test_parse_dates():
    assert str(parse_date("2026-12-01T10:00:00Z")) == "2026-12-01"
    assert str(parse_date("Dec 1, 2026")) == "2026-12-01"
    assert parse_date("garbage") is None


def test_import_dedupes_canonical_urls(db, site):
    db.sync_websites([site])
    links = ci.import_vendor_backlinks(AHREFS, "ahrefs").links
    assert discovery.import_links(db, site, links)["new"] == 2
    links[0].source_url = "HTTPS://BLOG.EXAMPLE.ORG/a/?utm_source=x#frag"
    counts = discovery.import_links(db, site, links)
    assert counts["new"] == 0 and counts["updated"] == 2
    assert db.one("SELECT COUNT(*) n FROM backlinks")["n"] == 2


def test_internal_and_foreign_links_skipped(db, site):
    from backend.providers.base import DiscoveredLink
    db.sync_websites([site])
    assert discovery.upsert_link(db, site, DiscoveredLink("https://collabnix.com/a", "https://collabnix.com/b")) == "skipped"
    assert discovery.upsert_link(db, site, DiscoveredLink("https://x.org/a", "https://other.com/b")) == "skipped"


def test_github_readme_classification():
    from backend.providers.github import classify_mention
    readme = ("See [Collabnix guide](https://collabnix.com/docker) and https://dockerlabs.collabnix.com/x.\n"
              "Also [collabnix/dockerlabs](https://github.com/collabnix/dockerlabs).\n"
              "```\nLABEL maintainer=\"collabnix\"\n```")
    r = classify_mention(readme, "collabnix.com", ["Collabnix"])
    assert [l["anchor"] for l in r["links"]] == ["Collabnix guide", "https://dockerlabs.collabnix.com/x"]
    assert r["brand_mentioned"] is False  # only in link text / repo path / code block
    r2 = classify_mention("Thanks to the Collabnix community!", "collabnix.com", ["Collabnix"])
    assert r2["brand_mentioned"] and not r2["linked"]
    assert classify_mention("https://notcollabnix.com/x", "collabnix.com", [])["linked"] is False


def test_owned_urls_not_counted(db):
    from backend.providers.base import DiscoveredLink
    from backend.settings import WebsiteConfig
    s = WebsiteConfig.from_dict({"id": "c", "domain": "collabnix.com", "name": "C",
                                 "owned_urls": ["https://github.com/collabnix/"]})
    db.sync_websites([s])
    assert discovery.upsert_link(db, s, DiscoveredLink("https://github.com/collabnix/labs", "https://collabnix.com/")) == "skipped"
    assert discovery.upsert_link(db, s, DiscoveredLink("https://github.com/other/labs", "https://collabnix.com/")) == "new"


def test_platform_aware_publisher_key():
    from backend.agents.validation import site_key
    assert site_key("https://github.com/a/repo1") != site_key("https://github.com/b/repo2")
    assert site_key("https://x.blogspot.com/p") != site_key("https://y.blogspot.com/p")
    assert site_key("https://www.example.org/a") == site_key("https://example.org/b")
