"""DNS lookups (A/AAAA/NS/MX) for hosting-footprint analysis."""

from __future__ import annotations

import ipaddress

import dns.exception
import dns.resolver


def lookup(domain: str, resolver: dns.resolver.Resolver | None = None) -> dict:
    res = resolver or dns.resolver.Resolver()
    res.lifetime = 8.0
    out: dict = {"ok": True, "a": [], "aaaa": [], "ns": [], "mx": [], "errors": []}
    for rtype, key in (("A", "a"), ("AAAA", "aaaa"), ("NS", "ns"), ("MX", "mx")):
        try:
            answers = res.resolve(domain, rtype)
            vals = []
            for rr in answers:
                txt = rr.to_text().rstrip(".").lower()
                vals.append(txt.split()[-1] if rtype == "MX" else txt)
            out[key] = sorted(set(vals))
        except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN):
            continue
        except (dns.exception.DNSException, OSError) as exc:
            out["errors"].append(f"{rtype}: {type(exc).__name__}")
    if not out["a"] and not out["aaaa"] and out["errors"]:
        out["ok"] = False
    return out


def ip_prefix(ip: str) -> str:
    """/24 for IPv4, /48 for IPv6 - used to cluster hosting."""
    if ":" in ip:
        return ":".join(ip.split(":")[:3]) + "::/48"
    return ".".join(ip.split(".")[:3]) + ".0/24"


SHARED_INFRA_NS = (
    "cloudflare.com",
    "awsdns",
    "domaincontrol.com",
    "googledomains.com",
    "registrar-servers.com",
    "azure-dns",
    "nsone.net",
    "vercel-dns.com",
    "wixdns.net",
    "wordpress.com",
    "squarespacedns",
    "hostinger",
    "bluehost",
    "dreamhost",
    "digitalocean.com",
    "linode.com",
    "ultradns",
    "dnsmadeeasy",
)


def is_shared_infrastructure_ns(ns: str) -> bool:
    return any(s in ns for s in SHARED_INFRA_NS)


# Well-known CDN / shared platform ranges: thousands of unrelated sites share these IPs, so they are
# excluded from "shared hosting" clustering. (Not exhaustive; documented in docs/forensics.md.)
SHARED_INFRA_NETS = [
    ipaddress.ip_network(n)
    for n in (
        # Cloudflare
        "173.245.48.0/20",
        "103.21.244.0/22",
        "103.22.200.0/22",
        "103.31.4.0/22",
        "141.101.64.0/18",
        "108.162.192.0/18",
        "190.93.240.0/20",
        "188.114.96.0/20",
        "197.234.240.0/22",
        "198.41.128.0/17",
        "162.158.0.0/15",
        "104.16.0.0/13",
        "104.24.0.0/14",
        "172.64.0.0/13",
        "131.0.72.0/22",
        # Fastly, Vercel, Netlify, GitHub Pages, WordPress.com, Squarespace, Wix, Shopify, Google (Blogger/Sites)
        "151.101.0.0/16",
        "199.232.0.0/16",
        "76.76.21.0/24",
        "75.2.60.0/24",
        "99.83.231.0/24",
        "185.199.108.0/22",
        "192.0.78.0/23",
        "198.185.159.0/24",
        "198.49.23.0/24",
        "185.230.63.0/24",
        "23.227.38.0/24",
        "216.239.32.0/19",
        "142.250.0.0/15",
        "172.217.0.0/16",
    )
]


def is_shared_infrastructure_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in net for net in SHARED_INFRA_NETS if net.version == addr.version)
