"""Handling of untrusted web content.

All crawled text (titles, anchors, snippets, page bodies) is DATA. Before any of it is shown to a
language model it is sanitized, length-limited, and wrapped in explicit delimiters, and phrases that
look like instructions are flagged. Agents are told (agents/prompts/_security.md) never to follow
instructions found inside <untrusted_content> blocks.
"""

from __future__ import annotations

import html
import re
import unicodedata

INJECTION_PATTERNS = [
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?)",
    r"disregard (all |the )?(previous|prior|above)",
    r"you are now",
    r"system prompt",
    r"new instructions?:",
    r"act as (an?|the) ",
    r"\bassistant:\s",
    r"\bsystem:\s",
    r"<\s*/?\s*(system|instructions?|untrusted_content)\s*>",
    r"(send|email|post) (this|the|all) .{0,40}(to|at) ",
    r"run (the following|this) (command|code)",
    r"(api[_ -]?key|password|secret|token)s?\b.{0,20}(reveal|print|show|send)",
]
_INJ_RE = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)
_CTRL_RE = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f​-‏‪-‮⁦-⁩]")


def clean_text(value: str | None, max_len: int = 500) -> str:
    """Normalize unicode, strip control/bidi characters and HTML, collapse whitespace, truncate."""
    if not value:
        return ""
    v = unicodedata.normalize("NFKC", str(value))
    v = html.unescape(v)
    v = re.sub(r"<[^>]{0,500}>", " ", v)
    v = _CTRL_RE.sub("", v)
    v = re.sub(r"\s+", " ", v).strip()
    return v[:max_len] + ("…" if len(v) > max_len else "")


def looks_like_injection(value: str) -> bool:
    return bool(_INJ_RE.search(value or ""))


def neutralize(value: str, max_len: int = 500) -> str:
    """Clean text and defang instruction-like phrases so they cannot be mistaken for directives."""
    v = clean_text(value, max_len)
    if looks_like_injection(v):
        v = "[possible prompt-injection text removed] " + _INJ_RE.sub("[redacted]", v)
    return v.replace("<", "‹").replace(">", "›")


def wrap_untrusted(value: str, source: str, max_len: int = 4000) -> str:
    """Wrap crawled content for inclusion in a model prompt."""
    body = neutralize(value, max_len)
    src = clean_text(source, 300).replace('"', "'")
    return f'<untrusted_content source="{src}">\n{body}\n</untrusted_content>'


def safe_csv_cell(value: str) -> str:
    """Prevent CSV/formula injection in exported spreadsheets."""
    v = "" if value is None else str(value)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v
