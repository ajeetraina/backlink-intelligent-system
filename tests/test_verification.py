from backend.agents import discovery
from backend.agents.runtime import RunState
from backend.providers.base import DiscoveredLink

PAGE_WITH = ('<html><title>Docker tips</title><body><article><p>Read the excellent '
             '<a href="https://collabnix.com/docker-compose">Docker Compose tutorial</a> on Collabnix about '
             'containers and kubernetes devops.</p></article></body></html>')
PAGE_WITHOUT = "<html><body><p>No links here about docker</p></body></html>"


def _add(db, site, src="https://blog.example.org/post", tgt="https://collabnix.com/docker-compose", **kw):
    db.sync_websites([site])
    discovery.upsert_link(db, site, DiscoveredLink(src, tgt, **kw))
    return db.one("SELECT * FROM backlinks")


def test_verify_present_fills_details(db, client, router, site, settings):
    _add(db, site)
    router.add("https://blog.example.org/post", body=PAGE_WITH)
    stats = discovery.verify(db, client, site, RunState("t"), settings)
    b = db.one("SELECT * FROM backlinks")
    assert stats["present"] == 1 and b["status"] == "active"
    assert b["anchor"] == "Docker Compose tutorial" and b["placement"] == "content" and b["page_relevance"] > 0


def test_lost_only_after_consecutive_successful_misses(db, client, router, site, settings):
    _add(db, site)
    router.add("https://blog.example.org/post", body=PAGE_WITHOUT)
    discovery.verify(db, client, site, RunState("t"), settings)
    assert db.one("SELECT status FROM backlinks")["status"] == "potentially_lost"
    client.db = None  # disable cache so the second check refetches
    discovery.verify(db, client, site, RunState("t"), settings)
    b = db.one("SELECT * FROM backlinks")
    assert b["status"] == "lost" and b["lost_at"]


def test_network_failure_never_marks_lost(db, client, router, site, settings):
    _add(db, site)
    import httpx
    router.add("https://blog.example.org/post", body=lambda req: httpx.Response(503))
    for _ in range(4):
        discovery.verify(db, client, site, RunState("t"), settings)
    b = db.one("SELECT * FROM backlinks")
    assert b["status"] == "unverified" and b["consecutive_misses"] == 0 and b["last_check_result"] == "fetch_error"


def test_robots_blocked_is_inconclusive(db, client, router, site, settings):
    _add(db, site)
    router.add("https://blog.example.org/robots.txt", body="User-agent: *\nDisallow: /", headers={})
    discovery.verify(db, client, site, RunState("t"), settings)
    b = db.one("SELECT * FROM backlinks")
    assert b["status"] == "unverified" and b["last_check_result"] == "blocked_robots"


def test_gsc_unknown_target_resolved(db, client, router, site, settings):
    _add(db, site, tgt="https://collabnix.com/", evidence_source="gsc_import", visibility="private",
         extra={"target_known": False})
    router.add("https://blog.example.org/post", body=PAGE_WITH)
    discovery.verify(db, client, site, RunState("t"), settings)
    b = db.one("SELECT * FROM backlinks")
    assert b["target_url"] == "https://collabnix.com/docker-compose" and b["target_known"] == 1
    assert b["visibility"] == "private"
    assert db.one("SELECT COUNT(*) n FROM backlinks")["n"] == 1
