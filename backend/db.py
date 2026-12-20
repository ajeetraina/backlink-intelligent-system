"""SQLite persistence (local development and CI). Live and demo data use *separate database files*
so demonstration records can never be mixed into live intelligence."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from collections.abc import Iterator

from .settings import WebsiteConfig, resolve_path
from .util import now_iso

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS websites (
  id TEXT PRIMARY KEY,
  domain TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  config_json TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS backlinks (
  id TEXT PRIMARY KEY,
  website_id TEXT NOT NULL,
  source_url TEXT NOT NULL,
  source_domain TEXT NOT NULL,
  target_url TEXT NOT NULL,
  anchor TEXT NOT NULL DEFAULT '',
  rel TEXT NOT NULL DEFAULT 'follow',
  rel_raw TEXT NOT NULL DEFAULT '',
  placement TEXT,                     -- content | navigation | footer | sidebar | comment | unknown
  context_snippet TEXT,
  page_relevance REAL,                -- 0-100 topical relevance of the source page
  page_outbound_links INTEGER,
  page_words INTEGER,
  page_title TEXT,
  target_known INTEGER NOT NULL DEFAULT 1,
  first_seen TEXT NOT NULL,           -- earliest date any source saw the link
  last_seen TEXT NOT NULL,
  discovered_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),  -- when this platform learned of it
  lost_at TEXT,
  last_verified TEXT,
  last_check_result TEXT,             -- present | absent | fetch_error | blocked_robots | not_checked
  consecutive_misses INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'unverified',
  evidence_source TEXT NOT NULL,
  provenance TEXT NOT NULL DEFAULT 'observed',
  visibility TEXT NOT NULL DEFAULT 'public',   -- private for Search Console-derived data
  quality_score REAL,
  quality_class TEXT NOT NULL DEFAULT 'insufficient_evidence',
  quality_reasons TEXT NOT NULL DEFAULT '[]',
  is_demo INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_backlinks_site ON backlinks(website_id);
CREATE INDEX IF NOT EXISTS ix_backlinks_domain ON backlinks(source_domain);

CREATE TABLE IF NOT EXISTS backlink_checks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  backlink_id TEXT NOT NULL,
  checked_at TEXT NOT NULL,
  result TEXT NOT NULL,
  http_status INTEGER,
  detail TEXT
);

CREATE TABLE IF NOT EXISTS domains (
  domain TEXT PRIMARY KEY,
  registered TEXT,
  registrar TEXT,
  rdap_status TEXT,
  first_archived TEXT,
  last_archived TEXT,
  archive_captures INTEGER,
  archive_gaps TEXT,                 -- JSON list of {from,to}
  archive_yearly TEXT,               -- JSON {year: captures}
  ips TEXT,                          -- JSON list
  nameservers TEXT,                  -- JSON list
  title TEXT,
  description TEXT,
  outbound_links INTEGER,
  outbound_domains INTEGER,
  template_fingerprint TEXT,
  page_words INTEGER,
  homepage_redirect TEXT,
  language TEXT,
  lang_topics TEXT,                  -- JSON list of top terms
  rdap_checked_at TEXT,
  wayback_checked_at TEXT,
  dns_checked_at TEXT,
  html_checked_at TEXT
);

CREATE TABLE IF NOT EXISTS competitor_links (
  id TEXT PRIMARY KEY,
  website_id TEXT NOT NULL,
  competitor_domain TEXT NOT NULL,
  source_url TEXT NOT NULL,
  source_domain TEXT NOT NULL,
  target_url TEXT NOT NULL,
  anchor TEXT NOT NULL DEFAULT '',
  rel TEXT NOT NULL DEFAULT 'follow',
  evidence_source TEXT NOT NULL,
  observed_at TEXT NOT NULL,
  is_demo INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_complinks_site ON competitor_links(website_id, competitor_domain);

CREATE TABLE IF NOT EXISTS authority_snapshots (
  id TEXT PRIMARY KEY,
  domain TEXT NOT NULL,
  metric TEXT NOT NULL,              -- moz_da | ahrefs_dr | semrush_as | referring_domains_ext | organic_traffic_ext | bis
  value REAL NOT NULL,
  as_of TEXT NOT NULL,
  source TEXT NOT NULL,
  provenance TEXT NOT NULL DEFAULT 'imported',
  imported_at TEXT NOT NULL,
  is_demo INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_auth_domain ON authority_snapshots(domain, metric, as_of);

CREATE TABLE IF NOT EXISTS mentions (
  id TEXT PRIMARY KEY,
  website_id TEXT NOT NULL,
  source_url TEXT NOT NULL,
  source_domain TEXT NOT NULL,
  snippet TEXT,
  linked INTEGER NOT NULL DEFAULT 0,
  observed_at TEXT NOT NULL,
  evidence_source TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS opportunities (
  id TEXT PRIMARY KEY,
  website_id TEXT NOT NULL,
  data TEXT NOT NULL,                -- JSON per data contract
  status TEXT NOT NULL DEFAULT 'new',
  discovered_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS content_recommendations (
  id TEXT PRIMARY KEY,
  website_id TEXT NOT NULL,
  data TEXT NOT NULL,
  generated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outreach_drafts (
  id TEXT PRIMARY KEY,
  opportunity_id TEXT NOT NULL,
  website_id TEXT NOT NULL,
  template TEXT NOT NULL,
  subject TEXT NOT NULL,
  body TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft',  -- draft | approved | rejected | sent_manually
  provenance TEXT NOT NULL,
  created_at TEXT NOT NULL,
  reviewed_by TEXT,
  reviewed_at TEXT
);

CREATE TABLE IF NOT EXISTS investigations (
  id TEXT PRIMARY KEY,
  subject_domain TEXT NOT NULL,
  website_id TEXT,
  data TEXT NOT NULL,
  generated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS history (
  website_id TEXT NOT NULL,
  date TEXT NOT NULL,
  backlinks INTEGER NOT NULL,
  referring_domains INTEGER NOT NULL,
  new INTEGER NOT NULL,
  lost INTEGER NOT NULL,
  bis REAL,
  PRIMARY KEY (website_id, date)
);

CREATE TABLE IF NOT EXISTS agent_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  agent TEXT NOT NULL,
  pipeline TEXT,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL,
  duration_s REAL,
  data_sources TEXT NOT NULL DEFAULT '[]',
  findings INTEGER NOT NULL DEFAULT 0,
  errors TEXT NOT NULL DEFAULT '[]',
  model TEXT,
  tokens_in INTEGER,
  tokens_out INTEGER,
  cost_usd REAL
);

CREATE TABLE IF NOT EXISTS source_status (
  name TEXT PRIMARY KEY,
  last_run TEXT,
  status TEXT NOT NULL,
  records INTEGER NOT NULL DEFAULT 0,
  detail TEXT
);

CREATE TABLE IF NOT EXISTS http_cache (
  url TEXT PRIMARY KEY,
  fetched_at TEXT NOT NULL,
  status INTEGER NOT NULL,
  final_url TEXT,
  content_type TEXT,
  body BLOB
);

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  detail TEXT,
  ip TEXT
);

CREATE TABLE IF NOT EXISTS page_outlinks (
  source_url TEXT NOT NULL,
  target_domain TEXT NOT NULL,
  links INTEGER NOT NULL DEFAULT 1,
  observed_at TEXT NOT NULL,
  PRIMARY KEY (source_url, target_domain)
);

CREATE TABLE IF NOT EXISTS candidate_urls (
  url TEXT PRIMARY KEY,
  website_id TEXT NOT NULL,
  reason TEXT NOT NULL,
  added_at TEXT NOT NULL,
  last_checked TEXT
);

CREATE TABLE IF NOT EXISTS validation_issues (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  checked_at TEXT NOT NULL,
  entity TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  issue TEXT NOT NULL,
  detail TEXT
);
"""


class Database:
    def __init__(self, path: str | Path, *, is_demo: bool = False):
        self.path = resolve_path(path) if str(path) != ":memory:" else Path(":memory:")
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        if str(self.path) != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self._set_meta_default("schema_version", str(SCHEMA_VERSION))
        self._set_meta_default("data_mode", "demo" if is_demo else "live")
        mode = self.get_meta("data_mode")
        if is_demo and mode != "demo":
            raise RuntimeError(f"{self.path} is a live database; refusing to write demo data into it")
        self.is_demo = mode == "demo"

    # -- meta -----------------------------------------------------------------
    def _set_meta_default(self, key: str, value: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES (?, ?)", (key, value))
        self.conn.commit()

    def get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def set_meta(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value)
        )
        self.conn.commit()

    # -- helpers ----------------------------------------------------------------
    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def q(self, sql: str, params: tuple | dict = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple | dict = ()) -> sqlite3.Row | None:
        return self.conn.execute(sql, params).fetchone()

    def close(self) -> None:
        self.conn.close()

    # -- websites ---------------------------------------------------------------
    def sync_websites(self, sites: list[WebsiteConfig]) -> None:
        """Mirror config/websites.yaml into the DB. Sites removed from config are deactivated
        (history is kept, subject to retention)."""
        ids = {s.id for s in sites}
        with self.tx() as c:
            for s in sites:
                c.execute(
                    """INSERT INTO websites(id, domain, name, category, config_json, active, updated_at)
                       VALUES (?,?,?,?,?,1,?)
                       ON CONFLICT(id) DO UPDATE SET domain=excluded.domain, name=excluded.name,
                         category=excluded.category, config_json=excluded.config_json, active=1,
                         updated_at=excluded.updated_at""",
                    (s.id, s.domain, s.name, s.category, json.dumps(s.to_dict()), now_iso()),
                )
            for row in c.execute("SELECT id FROM websites WHERE active=1").fetchall():
                if row["id"] not in ids:
                    c.execute("UPDATE websites SET active=0, updated_at=? WHERE id=?", (now_iso(), row["id"]))

    def websites(self) -> list[WebsiteConfig]:
        return [
            WebsiteConfig.from_dict(json.loads(r["config_json"]))
            for r in self.q("SELECT config_json FROM websites WHERE active=1 ORDER BY id")
        ]

    # -- source status / audit ---------------------------------------------------
    def record_source(self, name: str, status: str, records: int = 0, detail: str = "") -> None:
        with self.tx() as c:
            c.execute(
                """INSERT INTO source_status(name, last_run, status, records, detail) VALUES (?,?,?,?,?)
                   ON CONFLICT(name) DO UPDATE SET last_run=excluded.last_run, status=excluded.status,
                   records=source_status.records + excluded.records, detail=excluded.detail""",
                (name, now_iso(), status, records, detail[:500]),
            )

    def audit(self, actor: str, action: str, detail: Any = None, ip: str | None = None) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO audit_log(ts, actor, action, detail, ip) VALUES (?,?,?,?,?)",
                (now_iso(), actor, action, json.dumps(detail, default=str) if detail is not None else None, ip),
            )


def open_db(settings: dict, *, demo: bool = False) -> Database:
    if demo:
        path = settings.get("demo_database_path", "data/demo.sqlite3")
    else:
        path = settings.get("database_path", "data/bis.sqlite3")
    return Database(path, is_demo=demo)
