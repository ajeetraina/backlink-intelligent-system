"""URL validation and SSRF protection.

Every outbound request made by the engine goes through `validate_public_url`, and every redirect
hop is re-validated. Only http/https to public, routable IP addresses on standard ports is allowed.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Iterable
from urllib.parse import urlsplit

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443, 8080, 8443}
BLOCKED_HOST_SUFFIXES = (".local", ".localhost", ".internal", ".home.arpa", ".lan", ".intranet", ".corp")
MAX_URL_LENGTH = 2048

Resolver = Callable[[str], Iterable[str]]


class UnsafeURLError(ValueError):
    pass


def system_resolver(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return sorted({i[4][0] for i in infos})


def is_public_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip.split("%")[0])
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return not (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or not addr.is_global
    )


def validate_url_syntax(url: str) -> str:
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LENGTH:
        raise UnsafeURLError("URL missing or too long")
    if any(ord(ch) < 0x20 for ch in url) or " " in url.strip():
        raise UnsafeURLError("URL contains control characters or spaces")
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeURLError(f"scheme not allowed: {parts.scheme!r}")
    if parts.username or parts.password:
        raise UnsafeURLError("credentials in URL are not allowed")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise UnsafeURLError("URL has no host")
    try:
        port = parts.port
    except ValueError as exc:
        raise UnsafeURLError("invalid port") from exc
    if port not in ALLOWED_PORTS:
        raise UnsafeURLError(f"port not allowed: {port}")
    if host == "localhost" or host.endswith(BLOCKED_HOST_SUFFIXES):
        raise UnsafeURLError(f"host not allowed: {host}")
    if "." not in host and not _is_ip_literal(host):
        raise UnsafeURLError(f"single-label host not allowed: {host}")
    return url.strip()


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def validate_public_url(url: str, resolver: Resolver | None = None) -> str:
    """Raise UnsafeURLError unless `url` is http(s) to a host resolving only to public IPs."""
    url = validate_url_syntax(url)
    host = (urlsplit(url).hostname or "").strip("[]").lower()
    if _is_ip_literal(host):
        ips = [host]
    else:
        try:
            ips = list((resolver or system_resolver)(host))
        except OSError as exc:
            raise UnsafeURLError(f"cannot resolve host {host}: {exc}") from exc
    if not ips:
        raise UnsafeURLError(f"host {host} did not resolve")
    for ip in ips:
        if not is_public_ip(ip):
            raise UnsafeURLError(f"host {host} resolves to non-public address {ip}")
    return url
