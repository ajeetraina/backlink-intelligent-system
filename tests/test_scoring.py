from backend.scoring.bis import LABEL, compute_bis
from backend.scoring.link_quality import anchor_category, score_backlink

SITE = {"domain": "collabnix.com", "brand_terms": ["Collabnix"], "keywords": ["docker tutorial"]}


def link(**kw):
    base = {"anchor": "Collabnix", "rel": "follow", "placement": "content", "context_snippet": "x" * 120,
            "page_relevance": 80, "page_outbound_links": 12, "page_words": 1200, "last_check_result": "present",
            "evidence_source": "html"}
    return base | kw


def test_high_quality_editorial_link():
    r = score_backlink(link(), {"registered": "2015-01-01"}, SITE, network_flags=set())
    assert r.klass == "high" and r.score >= 70 and r.reasons


def test_insufficient_evidence_when_unobserved():
    r = score_backlink({"anchor": None, "rel": "follow", "evidence_source": "gsc_import"}, None, SITE)
    assert r.klass == "insufficient_evidence" and r.coverage < 0.4


def test_single_or_weak_flags_not_suspicious():
    r = score_backlink(link(placement="footer", anchor="docker tutorial"), {"registered": "2015-01-01"}, SITE,
                       network_flags=set())
    assert r.klass != "suspicious" and set(r.red_flags) == {"sitewide_placement", "anchor_manipulation"}


def test_multiple_families_including_strong_is_suspicious():
    r = score_backlink(link(page_outbound_links=400, page_relevance=2),
                       {"registered": "2024-01-01", "archive_gaps": [{"from": "2015", "to": "2023"}]}, SITE,
                       network_flags={"shared_hosting_cluster"})
    assert r.klass == "suspicious" and "network" in r.red_flags


def test_anchor_categories():
    assert anchor_category("Collabnix blog", ["Collabnix"], [], "collabnix.com") == "branded"
    assert anchor_category("https://collabnix.com", [], [], "collabnix.com") == "url"
    assert anchor_category("docker tutorial", [], ["docker tutorial"], "collabnix.com") == "exact_match"
    assert anchor_category("click here", [], [], "x.com") == "generic"


def test_bis_no_data_is_null_with_zero_confidence():
    r = compute_bis([], {})
    assert r["score"] is None and r["confidence"] == 0 and r["label"] == LABEL
    assert "not Moz DA" in LABEL


def test_bis_missing_components_lower_confidence():
    links = [{"source_domain": f"d{i}.org", "status": "unverified", "rel": "follow", "quality_class": "insufficient_evidence",
              "page_relevance": None, "placement": None, "last_verified": None} for i in range(5)]
    r = compute_bis(links, {})
    assert r["score"] is not None  # domain diversity is always observable
    assert r["confidence"] < 30
    assert not r["components"]["topical_relevance"]["observed"]


def test_bis_weights_respected():
    links = [{"source_domain": "a.org", "status": "active", "rel": "follow", "quality_class": "high",
              "page_relevance": 100, "placement": "content", "last_verified": "2026-12-01"}]
    w = {"topical_relevance": 1.0, "editorial_quality": 0.0, "domain_diversity": 0.0, "placement_attributes": 0.0,
         "domain_history": 0.0, "link_stability": 0.0}
    assert compute_bis(links, {}, w)["score"] == 100.0


def test_non_english_relevance_not_observed():
    from backend.providers.html_page import relevance_for_text
    pt = "Guia completo para desenvolvedores com links para cursos de programação e ferramentas " * 5
    assert relevance_for_text(pt, ["guia", "desenvolvedores"], ["docker"], []) is None
    en = "This is a guide to the docker tools and how you use them with kubernetes in the cloud " * 5
    assert relevance_for_text(en, ["docker", "kubernetes"], ["docker", "kubernetes"], []) > 0


def test_link_heavy_curated_page_not_suspicious():
    r = score_backlink(link(page_outbound_links=2500, page_relevance=2), {"registered": "2008-01-01"}, SITE,
                       network_flags=set())
    assert r.klass != "suspicious"


def test_bis_confidence_reflects_sample_size():
    def links(n_domains):
        return [{"source_domain": f"d{i}.org", "status": "active", "rel": "follow", "quality_class": "high",
                 "page_relevance": 80, "placement": "content", "last_verified": "2026-12-01"} for i in range(n_domains)]
    doms = {f"d{i}.org": {"registered": "2010-01-01"} for i in range(200)}
    small, large = compute_bis(links(1), doms)["confidence"], compute_bis(links(150), doms)["confidence"]
    assert small < 55 and large == 100
