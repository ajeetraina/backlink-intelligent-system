from __future__ import annotations

import httpx
import pytest

from backend.db import Database
from backend.http import PoliteClient
from backend.settings import WebsiteConfig

PUBLIC_IP = "93.184.216.34"


@pytest.fixture
def settings():
    return {
        "user_agent": "BIS-test",
        "crawl": {"respect_robots_txt": True, "per_host_min_interval_s": 0, "max_retries": 2, "backoff_base_s": 0,
                  "timeout_s": 5, "cache_ttl_hours": 24, "budget": {"max_requests_per_run": 200,
                                                                   "max_verifications_per_run": 50,
                                                                   "max_pages_per_domain": 10}},
        "verification": {"lost_after_consecutive_misses": 2, "reverify_after_days": 0},
        "freshness": {"stale_after_days": 10},
        "bis_weights": {"topical_relevance": 0.25, "editorial_quality": 0.25, "domain_diversity": 0.15,
                        "placement_attributes": 0.15, "domain_history": 0.10, "link_stability": 0.10},
        "forensics": {"min_independent_signal_families": 2, "sudden_growth_ratio": 1.0,
                      "outbound_links_excessive": 100, "max_domains_per_investigation": 60},
        "authority_alerts": {"min_point_change": 8, "rd_growth_ratio_threshold": 0.15},
    }


@pytest.fixture
def db():
    d = Database(":memory:")
    yield d
    d.close()


@pytest.fixture
def site():
    return WebsiteConfig.from_dict({
        "id": "collabnix", "domain": "collabnix.com", "name": "Collabnix", "category": "developer_education",
        "brand_terms": ["Collabnix", "collabnix.com"], "keywords": ["docker tutorial", "kubernetes"],
        "topics": ["docker", "kubernetes", "container", "devops", "cloud"],
        "competitors": ["kodekloud.com", "devopscube.com"],
    })


class Router:
    """Tiny in-memory web: url -> (status, body, headers)."""

    def __init__(self):
        self.routes: dict[str, tuple[int, bytes | str, dict]] = {}
        self.calls: list[str] = []

    def add(self, url, status=200, body="", headers=None):
        self.routes[url] = (status, body, headers or {"content-type": "text/html"})

    def __call__(self, request: httpx.Request):
        url = str(request.url)
        self.calls.append(url)
        if url in self.routes:
            status, body, headers = self.routes[url]
            if callable(body):
                return body(request)
            return httpx.Response(status, content=body.encode() if isinstance(body, str) else body, headers=headers)
        if url.endswith("/robots.txt"):
            return httpx.Response(404)
        return httpx.Response(404, text="not found")


@pytest.fixture
def router():
    return Router()


@pytest.fixture
def client(settings, db, router):
    c = PoliteClient(settings, db, transport=httpx.MockTransport(router), resolver=lambda h: [PUBLIC_IP],
                     sleep=lambda s: None)
    yield c
    c.close()
