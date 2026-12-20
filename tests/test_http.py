import httpx

from backend.http import BudgetExceeded, PoliteClient
from tests.conftest import PUBLIC_IP


def test_robots_txt_respected(client, router):
    router.add("https://site.example.com/robots.txt", body="User-agent: *\nDisallow: /private", headers={})
    router.add("https://site.example.com/private/page", body="<a href='https://collabnix.com'>x</a>")
    r = client.get("https://site.example.com/private/page")
    assert r.error == "blocked_by_robots_txt"
    assert "https://site.example.com/private/page" not in router.calls


def test_redirect_to_private_ip_blocked(settings, db):
    def handler(req):
        if req.url.host == "public.example.com" and req.url.path == "/":
            return httpx.Response(302, headers={"location": "http://internal.example.com/admin"})
        return httpx.Response(404)
    resolver = lambda h: ["10.1.2.3"] if h == "internal.example.com" else [PUBLIC_IP]  # noqa: E731
    c = PoliteClient(settings, db, transport=httpx.MockTransport(handler), resolver=resolver, sleep=lambda s: None)
    r = c.get("https://public.example.com/", check_robots=False)
    assert r.error and r.error.startswith("unsafe_redirect")


def test_backoff_retries_then_succeeds(settings, db):
    state = {"n": 0}

    def handler(req):
        state["n"] += 1
        return httpx.Response(503) if state["n"] < 3 else httpx.Response(200, text="ok")
    sleeps = []
    c = PoliteClient(settings, db, transport=httpx.MockTransport(handler), resolver=lambda h: [PUBLIC_IP],
                     sleep=sleeps.append)
    r = c.get("https://x.example.com/", check_robots=False, use_cache=False)
    assert r.ok and state["n"] == 3 and len(sleeps) >= 2


def test_persistent_5xx_is_network_failure(settings, db):
    c = PoliteClient(settings, db, transport=httpx.MockTransport(lambda r: httpx.Response(503)),
                     resolver=lambda h: [PUBLIC_IP], sleep=lambda s: None)
    r = c.get("https://x.example.com/", check_robots=False, use_cache=False)
    assert r.is_network_failure


def test_budget_enforced(settings, db, router):
    settings["crawl"]["budget"]["max_requests_per_run"] = 2
    c = PoliteClient(settings, db, transport=httpx.MockTransport(router), resolver=lambda h: [PUBLIC_IP],
                     sleep=lambda s: None)
    router.add("https://a.example.com/1", body="x")
    router.add("https://a.example.com/2", body="x")
    c.get("https://a.example.com/1", check_robots=False)
    c.get("https://a.example.com/2", check_robots=False)
    try:
        c.get("https://a.example.com/3", check_robots=False)
        raise AssertionError("expected BudgetExceeded")
    except BudgetExceeded:
        pass


def test_cache_avoids_refetch(client, router):
    router.add("https://c.example.com/page", body="hello")
    client.get("https://c.example.com/page", check_robots=False)
    n = len(router.calls)
    r = client.get("https://c.example.com/page", check_robots=False)
    assert r.from_cache and len(router.calls) == n


def test_challenge_page_not_bypassed(client, router):
    router.add("https://cf.example.com/", status=403, body="<title>Just a moment...</title>")
    r = client.get("https://cf.example.com/", check_robots=False)
    assert r.error == "access_restricted"
