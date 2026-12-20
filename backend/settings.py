"""Configuration loading. YAML files in config/ are the source of truth for sites and tuning;
secrets come only from environment variables."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(os.environ.get("BIS_ROOT", Path(__file__).resolve().parent.parent))
CONFIG_DIR = Path(os.environ.get("BIS_CONFIG_DIR", ROOT / "config"))

DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?!-)([a-z0-9-]{1,63}(?<!-)\.)+[a-z]{2,63}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")


def normalize_domain(value: str) -> str:
    v = value.strip().lower()
    v = re.sub(r"^[a-z]+://", "", v).split("/")[0].split(":")[0]
    if v.startswith("www."):
        v = v[4:]
    return v


def validate_domain(value: str) -> str:
    d = normalize_domain(value)
    if not DOMAIN_RE.match(d):
        raise ValueError(f"invalid domain: {value!r}")
    return d


@dataclass
class WebsiteConfig:
    id: str
    domain: str
    name: str
    category: str = "general"
    description: str = ""
    ymyl: bool = False
    brand_terms: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    competitors: list[str] = field(default_factory=list)
    key_pages: list[str] = field(default_factory=list)
    github_queries: list[str] = field(default_factory=list)
    owned_urls: list[str] = field(default_factory=list)  # self-owned properties: never counted as backlinks

    def is_owned(self, url: str) -> bool:
        u = url.lower()
        return any(u.startswith(p.lower()) for p in self.owned_urls)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> WebsiteConfig:
        sid = str(d["id"]).strip().lower()
        if not SLUG_RE.match(sid):
            raise ValueError(f"invalid website id: {sid!r}")
        domain = validate_domain(d["domain"])
        comps = [validate_domain(c) for c in d.get("competitors", []) or []]
        return cls(
            id=sid,
            domain=domain,
            name=str(d.get("name") or domain),
            category=str(d.get("category") or "general"),
            description=str(d.get("description") or ""),
            ymyl=bool(d.get("ymyl", False)),
            brand_terms=[str(x) for x in d.get("brand_terms", []) or [domain]],
            keywords=[str(x) for x in d.get("keywords", []) or []],
            topics=[str(x).lower() for x in d.get("topics", []) or []],
            competitors=[c for c in comps if c != domain],
            key_pages=[str(x) for x in d.get("key_pages", []) or [f"https://{domain}/"]],
            github_queries=[str(x) for x in d.get("github_queries", []) or []],
            owned_urls=[str(x) for x in d.get("owned_urls", []) or []],
        )

    def to_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__ if not k.startswith("_")}


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open() as fh:
        return yaml.safe_load(fh) or {}


def load_websites(config_dir: Path | None = None) -> list[WebsiteConfig]:
    data = _load_yaml((config_dir or CONFIG_DIR) / "websites.yaml")
    sites = [WebsiteConfig.from_dict(w) for w in data.get("websites", [])]
    ids = [s.id for s in sites]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate website ids in websites.yaml")
    return sites


def save_websites(sites: list[WebsiteConfig], config_dir: Path | None = None) -> None:
    path = (config_dir or CONFIG_DIR) / "websites.yaml"
    header = (
        "# Monitored websites. Edit this file (or use `bis website add/remove`, or the admin API)\n"
        "# to add, remove or configure sites - no source-code change is needed.\n"
    )
    body = yaml.safe_dump({"websites": [s.to_dict() for s in sites]}, sort_keys=False, allow_unicode=True)
    path.write_text(header + body)


def load_settings(config_dir: Path | None = None) -> dict[str, Any]:
    s = _load_yaml((config_dir or CONFIG_DIR) / "settings.yaml")
    weights = s.get("bis_weights", {})
    if weights and abs(sum(weights.values()) - 1.0) > 1e-6:
        raise ValueError(f"bis_weights must sum to 1.0 (got {sum(weights.values()):.3f})")
    db_env = os.environ.get("BIS_DB_PATH")
    if db_env:
        s["database_path"] = db_env
    return s


def load_opportunity_sources(config_dir: Path | None = None) -> dict[str, Any]:
    return _load_yaml((config_dir or CONFIG_DIR) / "opportunity_sources.yaml")


def resolve_path(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p
