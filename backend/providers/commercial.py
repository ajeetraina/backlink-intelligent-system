"""Optional authorized commercial API integrations (Ahrefs, Moz, Semrush, Majestic, DataForSEO...).

None is enabled by default and none is required. To add one, subclass `CommercialProvider`, read
credentials from environment variables only, and register it in `REGISTRY`. Results must be stored
with provenance="imported" and the vendor name in `source`, exactly like CSV imports.
"""

from __future__ import annotations

import os


class CommercialProvider:
    name = "commercial_api"
    env_vars: tuple[str, ...] = ()

    def configured(self) -> bool:
        return bool(self.env_vars) and all(os.environ.get(v) for v in self.env_vars)

    def backlinks(self, domain: str) -> list:  # pragma: no cover - interface
        raise NotImplementedError

    def metrics(self, domain: str) -> list[dict]:  # pragma: no cover - interface
        raise NotImplementedError


REGISTRY: dict[str, type[CommercialProvider]] = {}


def configured_providers() -> list[CommercialProvider]:
    return [cls() for cls in REGISTRY.values() if cls().configured()]
