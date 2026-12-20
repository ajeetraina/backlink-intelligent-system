"""Polite, safe HTTP client shared by all providers.

Features: SSRF validation of every hop, robots.txt compliance, per-host throttling, exponential
backoff with jitter, response-size cap, SQLite response cache (enables incremental runs) and a
per-run request budget. It never attempts to bypass CAPTCHAs, logins or access controls: 401/403
and challenge pages are recorded as "blocked" and left alone.
"""

from __future__ import annotations

import random
import threading
import time
import urllib.robotparser
from dataclasses import dataclass
from datetime import datetime, timedelta, UTC
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit

import httpx

from .security.urls import Resolver, UnsafeURLError, validate_public_url
from .util import now_iso


class BudgetExceeded(RuntimeError):
    pass


class RobotsDisallowed(RuntimeError):
    pass


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    content_type: str
    body: bytes
    from_cache: bool = False
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and 200 <= self.status < 300

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    @property
    def is_network_failure(self) -> bool:
        """True when the outcome says nothing about whether a link exists (timeouts, DNS, 5xx, 429)."""
        return self.error is not None or self.status in (0, 408, 425, 429) or self.status >= 500

    def json(self):
        import json

        return json.loads(self.body)


class PoliteClient:
    def __init__(
        self,
        settings: dict,
        db=None,
        *,
        transport: httpx.BaseTransport | None = None,
        resolver: Resolver | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        crawl = settings.get("crawl", {})
        self.user_agent = settings.get("user_agent", "BacklinkIntelligenceAgent/0.1")
        self.respect_robots = crawl.get("respect_robots_txt", True)
        self.min_interval = float(crawl.get("per_host_min_interval_s", 2.0))
        self.max_retries = int(crawl.get("max_retries", 4))
        self.backoff_base = float(crawl.get("backoff_base_s", 1.5))
        self.timeout = float(crawl.get("timeout_s", 20))
        self.max_bytes = int(crawl.get("max_response_bytes", 2_000_000))
        self.cache_ttl = timedelta(hours=float(crawl.get("cache_ttl_hours", 24)))
        self.budget = int(crawl.get("budget", {}).get("max_requests_per_run", 400))
        self.requests_made = 0
        self.db = db
        self.resolver = resolver
        self.sleep = sleep
        self._last_hit: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._lock = threading.Lock()
        self.source_counts: dict[str, int] = {}
        self.client = httpx.Client(
            transport=transport,
            timeout=self.timeout,
            follow_redirects=False,
            headers={"User-Agent": self.user_agent, "Accept-Language": "en"},
        )

    # ------------------------------------------------------------------ public
    def get(
        self,
        url: str,
        *,
        use_cache: bool = True,
        check_robots: bool = True,
        max_redirects: int = 5,
        accept: str = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5",
        source: str = "html",
        headers: dict[str, str] | None = None,
    ) -> FetchResult:
        self.source_counts[source] = self.source_counts.get(source, 0) + 1
        try:
            validate_public_url(url, self.resolver)
        except UnsafeURLError as exc:
            return FetchResult(url, url, 0, "", b"", error=f"unsafe_url: {exc}")

        cache_key = url + ("#" + "&".join(f"{k}={v}" for k, v in sorted(headers.items())) if headers else "")
        if use_cache:
            cached = self._cache_get(cache_key)
            if cached:
                return cached

        if check_robots and self.respect_robots and not self.allowed_by_robots(url):
            return FetchResult(url, url, 0, "", b"", error="blocked_by_robots_txt")

        current = url
        for _ in range(max_redirects + 1):
            resp = self._request_with_backoff(current, accept, headers=headers)
            if isinstance(resp, FetchResult):
                return resp
            if resp.is_redirect and resp.headers.get("location"):
                nxt = urljoin(current, resp.headers["location"])
                try:
                    validate_public_url(nxt, self.resolver)
                except UnsafeURLError as exc:
                    return FetchResult(url, nxt, resp.status_code, "", b"", error=f"unsafe_redirect: {exc}")
                current = nxt
                continue
            body = resp.content[: self.max_bytes]
            result = FetchResult(url, current, resp.status_code, resp.headers.get("content-type", ""), body)
            if resp.status_code in (401, 403) or _looks_like_challenge(body):
                result.error = "access_restricted"  # never bypass; record and move on
            if use_cache and not result.is_network_failure:
                self._cache_put(cache_key, result)
            return result
        return FetchResult(url, current, 0, "", b"", error="too_many_redirects")

    def redirect_chain(self, url: str, max_hops: int = 6) -> list[tuple[str, int]]:
        """Return [(url, status), ...] following redirects manually (HEAD-like GET, no body kept)."""
        chain: list[tuple[str, int]] = []
        current = url
        for _ in range(max_hops):
            try:
                validate_public_url(current, self.resolver)
            except UnsafeURLError:
                chain.append((current, 0))
                break
            if self.respect_robots and not self.allowed_by_robots(current):
                break
            resp = self._request_with_backoff(current, "*/*")
            if isinstance(resp, FetchResult):
                chain.append((current, resp.status))
                break
            chain.append((current, resp.status_code))
            if resp.is_redirect and resp.headers.get("location"):
                current = urljoin(current, resp.headers["location"])
                continue
            break
        return chain

    def allowed_by_robots(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            res = self._request_with_backoff(origin + "/robots.txt", "text/plain", retries=1)
            status = res.status if isinstance(res, FetchResult) else res.status_code
            rp = urllib.robotparser.RobotFileParser()
            if isinstance(res, FetchResult) or status >= 500:
                # RFC 9309 2.3.1.4: unreachable robots.txt -> assume complete disallow (conservative).
                rp.parse(["User-agent: *", "Disallow: /"])
                self._robots[origin] = rp
            elif status >= 400:
                self._robots[origin] = None  # RFC 9309 2.3.1.3: unavailable (4xx) -> crawling allowed
            else:
                rp.parse(res.text.splitlines())
                self._robots[origin] = rp
        rp = self._robots[origin]
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    @property
    def sources_accessed(self) -> set[str]:
        return set(self.source_counts)

    def note_source(self, source: str) -> None:
        """Record use of a non-HTTP source (e.g. DNS) for agent activity reporting."""
        self.source_counts[source] = self.source_counts.get(source, 0) + 1

    def close(self) -> None:
        self.client.close()

    # ----------------------------------------------------------------- internal
    def _throttle(self, host: str) -> None:
        with self._lock:
            last = self._last_hit.get(host)
            now = time.monotonic()
            if last is not None and now - last < self.min_interval:
                self.sleep(self.min_interval - (now - last))
            self._last_hit[host] = time.monotonic()

    def _request_with_backoff(
        self, url: str, accept: str, retries: int | None = None, headers: dict[str, str] | None = None
    ):
        retries = self.max_retries if retries is None else retries
        host = urlsplit(url).hostname or ""
        last_error = ""
        for attempt in range(retries + 1):
            if self.requests_made >= self.budget:
                raise BudgetExceeded(f"crawl budget of {self.budget} requests exhausted")
            self._throttle(host)
            self.requests_made += 1
            try:
                resp = self.client.get(url, headers={"Accept": accept, **(headers or {})})
            except httpx.HTTPError as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                self.sleep(self._backoff(attempt))
                continue
            if resp.status_code in (429, 502, 503, 504) and attempt < retries:
                retry_after = resp.headers.get("retry-after", "")
                delay = float(retry_after) if retry_after.isdigit() else self._backoff(attempt)
                self.sleep(min(delay, 120))
                continue
            return resp
        return FetchResult(url, url, 0, "", b"", error=f"network_error: {last_error or 'retries exhausted'}")

    def _backoff(self, attempt: int) -> float:
        return self.backoff_base * (2**attempt) + random.uniform(0, 0.5)

    def _cache_get(self, url: str) -> FetchResult | None:
        if not self.db:
            return None
        row = self.db.one("SELECT * FROM http_cache WHERE url=?", (url,))
        if not row:
            return None
        fetched = datetime.fromisoformat(row["fetched_at"].replace("Z", "+00:00"))
        if datetime.now(UTC) - fetched > self.cache_ttl:
            return None
        return FetchResult(
            url, row["final_url"] or url, row["status"], row["content_type"] or "", row["body"] or b"", from_cache=True
        )

    def _cache_put(self, key: str, r: FetchResult) -> None:
        if not self.db:
            return
        with self.db.tx() as c:
            c.execute(
                """INSERT INTO http_cache(url, fetched_at, status, final_url, content_type, body)
                   VALUES (?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET fetched_at=excluded.fetched_at,
                   status=excluded.status, final_url=excluded.final_url,
                   content_type=excluded.content_type, body=excluded.body""",
                (key, now_iso(), r.status, r.final_url, r.content_type, r.body),
            )


def _looks_like_challenge(body: bytes) -> bool:
    """Detect interstitial bot-challenge pages (we never try to solve them)."""
    head = body[:6000].lower()
    return any(
        m in head
        for m in (
            b"<title>just a moment",
            b"cf-challenge",
            b"challenge-platform",
            b"<title>attention required",
            b"<title>access denied",
        )
    )
