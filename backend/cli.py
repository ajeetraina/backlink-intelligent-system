"""`bis` - Backlink Intelligence command line.

Every command prints JSON with --json (used by Docker Agent script tools and GitHub Actions).
Use --demo to operate on the separate demonstration database instead of live data.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from .db import open_db
from .http import PoliteClient
from .settings import WebsiteConfig, load_settings, load_websites, save_websites, validate_domain


def _out(args, data, human: str | None = None) -> None:
    if getattr(args, "json", False) or human is None:
        print(json.dumps(data, indent=2, default=str))
    else:
        print(human)


def _ctx(args):
    settings = load_settings()
    db = open_db(settings, demo=args.demo)
    db.sync_websites(load_websites())
    return settings, db


def _site(db, site_id: str) -> WebsiteConfig:
    for s in db.websites():
        if s.id == site_id:
            return s
    raise SystemExit(f"unknown website id: {site_id} (see `bis website list`)")


# ------------------------------------------------------------------------------- commands
def cmd_init(args):
    settings, db = _ctx(args)
    _out(
        args,
        {"database": str(db.path), "mode": "demo" if db.is_demo else "live", "websites": [s.id for s in db.websites()]},
        f"Initialized {db.path} with {len(db.websites())} websites",
    )


def cmd_website(args):
    sites = load_websites()
    if args.action == "list":
        _out(args, [s.to_dict() for s in sites], "\n".join(f"{s.id:18} {s.domain:28} {s.category}" for s in sites))
        return
    if args.action == "add":
        domain = validate_domain(args.domain)
        sid = args.id or domain.split(".")[0].replace("-", "")
        if any(s.id == sid or s.domain == domain for s in sites):
            raise SystemExit(f"website {sid}/{domain} already exists")
        site = WebsiteConfig.from_dict(
            {
                "id": sid,
                "domain": domain,
                "name": args.name or domain,
                "category": args.category,
                "competitors": args.competitor or [],
                "keywords": args.keyword or [],
                "topics": args.topic or [],
                "brand_terms": [args.name or domain, domain],
                "ymyl": args.ymyl,
            }
        )
        save_websites(sites + [site])
        settings = load_settings()
        db = open_db(settings)
        db.audit(os.environ.get("USER", "cli"), "website.add", site.to_dict())
        _out(args, site.to_dict(), f"Added {sid} ({domain}). Edit config/websites.yaml to refine topics/keywords.")
    elif args.action == "remove":
        keep = [s for s in sites if s.id != args.id]
        if len(keep) == len(sites):
            raise SystemExit(f"unknown website id {args.id}")
        save_websites(keep)
        db = open_db(load_settings())
        db.audit(os.environ.get("USER", "cli"), "website.remove", {"id": args.id})
        _out(
            args, {"removed": args.id}, f"Removed {args.id} from config (historical data is retained per retention policy)."
        )


def cmd_import(args):
    from .agents import authority, competitor, discovery
    from .providers import csv_imports as ci

    settings, db = _ctx(args)
    path = Path(args.file)
    if not path.is_file():
        raise SystemExit(f"file not found: {path}")
    actor = os.environ.get("USER", "cli")
    result: dict = {"file": path.name, "kind": args.kind}
    if args.kind == "gsc":
        site = _site(db, args.website)
        res = ci.import_gsc_links(path, site.domain)
        result.update(discovery.import_links(db, site, res.links))
        result["top_linking_sites"] = len(res.referring_domains)
        db.record_source("gsc_import", "ok", len(res.links))
    elif args.kind == "gsc-performance":
        site = _site(db, args.website)
        res = ci.import_gsc_performance(path, site.domain)
        result["metrics_stored"] = authority.store_metrics(db, res.metrics)
        db.record_source("gsc_import", "ok", len(res.metrics))
    elif args.kind == "backlinks":
        site = _site(db, args.website) if args.website else None
        res = ci.import_vendor_backlinks(path, args.vendor)
        if args.competitor or args.subject:
            target = validate_domain(args.competitor or args.subject)
            holder = site or WebsiteConfig(id="", domain=target, name=target)
            result["competitor_links_stored"] = competitor.store_competitor_links(db, holder, target, res.links)
        else:
            if not site:
                raise SystemExit("--website is required for your own backlinks (or use --competitor/--subject)")
            result.update(discovery.import_links(db, site, res.links))
        db.record_source(ci.VENDOR_SOURCE[args.vendor], "ok", len(res.links))
    elif args.kind == "metrics":
        res = ci.import_vendor_metrics(path, args.vendor, domain=args.domain, as_of=args.as_of)
        result["metrics_stored"] = authority.store_metrics(db, res.metrics)
        db.record_source(ci.VENDOR_SOURCE[args.vendor], "ok", len(res.metrics))
    elif args.kind == "urls":
        site = _site(db, args.website)
        urls = [line.strip() for line in path.read_text().splitlines() if line.strip() and not line.startswith("#")]
        result["candidates_added"] = discovery.add_candidates(db, site, urls, args.reason or "manual list")
        res = ci.ImportResult(rows=len(urls))
    else:
        raise SystemExit("unknown import kind")
    result.update({"rows": res.rows, "skipped": res.skipped, "warnings": res.warnings[:20]})
    db.audit(actor, f"import.{args.kind}", {k: v for k, v in result.items() if k != "warnings"})
    _out(args, result)


def _client(settings, db):
    return PoliteClient(settings, db)


def cmd_run(args):
    from .pipeline import run

    settings, db = _ctx(args)
    if args.budget:
        settings.setdefault("crawl", {}).setdefault("budget", {})["max_requests_per_run"] = args.budget
    client = _client(settings, db)
    try:
        summary = run(
            db,
            client,
            settings,
            args.kind,
            only=args.only,
            website=args.website,
            with_competitors=True if args.with_competitors else None,
        )
    finally:
        client.close()
    _out(args, summary)


def cmd_step(args):
    """Run a single agent step (used by Docker Agent script tools)."""
    from .pipeline import run

    settings, db = _ctx(args)
    client = (
        _client(settings, db)
        if args.step not in ("quality", "content", "outreach", "report", "export", "snapshot")
        else None
    )
    try:
        only = [args.step] + (["export"] if not args.no_export and args.step != "export" else [])
        summary = run(
            db, client, settings, args.kind, only=only, website=args.website, with_competitors=args.step == "competitors"
        )
    finally:
        if client:
            client.close()
    _out(args, summary)


def cmd_forensics(args):
    from .forensics.engine import investigate

    settings, db = _ctx(args)
    client = None if args.offline else _client(settings, db)
    try:
        inv = investigate(
            db,
            client,
            args.domain,
            website_id=args.website,
            enrich=not args.offline,
            settings=settings,
            redirect_candidates=args.redirect_candidate,
            include_private=args.include_private,
        )
    finally:
        if client:
            client.close()
    if not args.no_export:
        from .export import export

        export(db, settings)
    db.audit(os.environ.get("USER", "cli"), "forensics.investigate", {"domain": args.domain})
    inv.pop("_flagged_domains", None)
    if args.json:
        _out(args, inv)
    else:
        print(f"{inv['subject_domain']}: {inv['assessment']} (confidence {inv['overall_confidence']})\n{inv['summary']}")
        for f in inv["findings"]:
            print(f"  - [{f['confidence']}] {f['title']}")


def cmd_outreach(args):
    from .agents import outreach

    settings, db = _ctx(args)
    if args.action == "list":
        rows = db.q(
            "SELECT * FROM outreach_drafts WHERE (? IS NULL OR status=?) ORDER BY created_at DESC",
            (args.status, args.status),
        )
        data = outreach.to_json(rows)
        _out(
            args,
            data,
            "\n".join(f"{d['id']}  [{d['status']:13}] {d['website_id']:16} {d['subject']}" for d in data) or "No drafts.",
        )
    elif args.action == "show":
        r = db.one("SELECT * FROM outreach_drafts WHERE id=?", (args.id,))
        if not r:
            raise SystemExit("not found")
        _out(args, outreach.to_json([r])[0], f"Subject: {r['subject']}\n\n{r['body']}")
    else:
        status = {"approve": "approved", "reject": "rejected", "mark-sent": "sent_manually"}[args.action]
        actor = args.actor or os.environ.get("USER", "admin")
        ok = outreach.set_status(db, args.id, status, actor)
        _out(args, {"id": args.id, "status": status, "ok": ok}, f"{args.id}: {status}" if ok else "not found")
        if ok and status == "approved":
            print(
                "Approved. This tool never sends email: send it yourself from your own mailbox, then run "
                f"`bis outreach mark-sent {args.id}`.",
                file=sys.stderr,
            )


def cmd_opportunity(args):
    settings, db = _ctx(args)
    if args.action == "list":
        rows = db.q(
            "SELECT id, website_id, status, data FROM opportunities WHERE (? IS NULL OR website_id=?)",
            (args.website, args.website),
        )
        data = [json.loads(r["data"]) | {"status": r["status"]} for r in rows]
        _out(args, data, "\n".join(f"{o['id']} [{o['priority']:6}] {o['category']:18} {o['source_url']}" for o in data))
    else:
        status = args.status
        if status not in ("new", "in_review", "contacted", "won", "dismissed"):
            raise SystemExit("invalid status")
        with db.tx() as c:
            n = c.execute(
                "UPDATE opportunities SET status=?, updated_at=datetime('now') WHERE id=?", (status, args.id)
            ).rowcount
        db.audit(os.environ.get("USER", "cli"), "opportunity.status", {"id": args.id, "status": status})
        _out(args, {"id": args.id, "status": status, "updated": n})


def cmd_report(args):
    from .agents import reporting

    settings, db = _ctx(args)
    _out(args, reporting.write(db, settings, args.kind))


def cmd_export(args):
    from .export import export

    settings, db = _ctx(args)
    _out(args, export(db, settings))


def cmd_demo(args):
    from .demo import seed
    from .export import export

    settings = load_settings()
    db = open_db(settings, demo=True)
    totals = seed(db, settings)
    _out(args, {"seeded": totals, "export": export(db, settings)})


def cmd_retention(args):
    from .pipeline import retention

    settings, db = _ctx(args)
    _out(args, retention(db, settings))


def cmd_status(args):
    settings, db = _ctx(args)
    from .export import agent_runs_payload

    data = {
        "mode": "demo" if db.is_demo else "live",
        "websites": [
            {"id": s.id, "backlinks": db.one("SELECT COUNT(*) n FROM backlinks WHERE website_id=?", (s.id,))["n"]}
            for s in db.websites()
        ],
        "sources": [dict(r) for r in db.q("SELECT * FROM source_status")],
        "agents": [
            {k: a[k] for k in ("agent", "status", "last_run", "findings", "errors")}
            for a in agent_runs_payload(db, settings)
        ],
    }
    _out(args, data)


def cmd_record_run(args):
    """Record an LLM-backed Docker Agent run (tokens/cost) in agent activity."""
    settings, db = _ctx(args)
    from .util import now_iso

    cost = None
    rates = settings.get("llm", {}).get("cost_per_mtok", {}).get(args.model or "")
    if rates and args.tokens_in is not None:
        cost = round((args.tokens_in * rates["input"] + (args.tokens_out or 0) * rates["output"]) / 1e6, 6)
    with db.tx() as c:
        c.execute(
            """INSERT INTO agent_runs(agent, pipeline, started_at, finished_at, status, duration_s, data_sources,
                     findings, errors, model, tokens_in, tokens_out, cost_usd) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                args.agent,
                "docker-agent",
                now_iso(),
                now_iso(),
                args.status,
                args.duration,
                json.dumps(["docker-agent"]),
                args.findings,
                json.dumps([args.error] if args.error else []),
                args.model,
                args.tokens_in,
                args.tokens_out,
                cost,
            ),
        )
    _out(args, {"recorded": args.agent, "estimated_cost_usd": cost})


def cmd_hydrate(args):
    from .persistence import hydrate

    settings, db = _ctx(args)
    _out(args, hydrate(db))


def cmd_serve(args):
    import uvicorn

    os.environ["BIS_DEMO"] = "1" if args.demo else "0"
    uvicorn.run("backend.api:app", host=args.host, port=args.port, log_level="info")


def cmd_hash_password(args):
    from .api import hash_password
    import getpass

    pw = args.password or getpass.getpass("Admin password: ")
    print(hash_password(pw))


# ---------------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--demo", action="store_true", default=argparse.SUPPRESS, help="use the separate demonstration database"
    )
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="machine-readable JSON output")
    common.add_argument("-v", "--verbose", action="store_true", default=argparse.SUPPRESS)
    p = argparse.ArgumentParser(prog="bis", description="Backlink Intelligence Agent", parents=[common])
    sub = p.add_subparsers(dest="cmd", required=True)
    _add = sub.add_parser

    def add_parser(name, **kw):  # every subcommand also accepts --demo/--json/-v after its name
        return _add(name, parents=[common], **kw)

    sub.add_parser = add_parser

    sub.add_parser("init", help="create the database and sync config/websites.yaml").set_defaults(func=cmd_init)

    w = sub.add_parser("website", help="manage monitored websites (config/websites.yaml)")
    w.add_argument("action", choices=["list", "add", "remove"])
    w.add_argument("domain", nargs="?")
    w.add_argument("--id")
    w.add_argument("--name")
    w.add_argument("--category", default="general")
    w.add_argument("--competitor", action="append")
    w.add_argument("--keyword", action="append")
    w.add_argument("--topic", action="append")
    w.add_argument("--ymyl", action="store_true", help="health/finance site: enable content safeguards")
    w.set_defaults(func=cmd_website)

    i = sub.add_parser("import", help="import exports (GSC, Ahrefs, Moz, Semrush, URL lists)")
    i.add_argument("kind", choices=["gsc", "gsc-performance", "backlinks", "metrics", "urls"])
    i.add_argument("file")
    i.add_argument("--website")
    i.add_argument("--vendor", choices=["ahrefs", "moz", "semrush"])
    i.add_argument("--competitor", help="the export is a competitor's backlink profile")
    i.add_argument("--subject", help="the export is for an investigated (non-monitored) domain")
    i.add_argument("--domain", help="domain for metric files without a domain column")
    i.add_argument("--as-of", help="date for metric files without a date column (YYYY-MM-DD)")
    i.add_argument("--reason")
    i.set_defaults(func=cmd_import)

    r = sub.add_parser("run", help="run a pipeline")
    r.add_argument("kind", choices=["daily", "weekly", "monthly"])
    r.add_argument("--website")
    r.add_argument(
        "--only",
        nargs="+",
        choices=[
            "discovery",
            "verify",
            "competitors",
            "quality",
            "forensics",
            "opportunities",
            "validate",
            "content",
            "outreach",
            "snapshot",
            "report",
            "export",
        ],
    )
    r.add_argument("--with-competitors", action="store_true")
    r.add_argument("--budget", type=int, help="override max requests for this run")
    r.set_defaults(func=cmd_run)

    s = sub.add_parser("step", help="run one agent step (Docker Agent tool entrypoint)")
    s.add_argument(
        "step",
        choices=[
            "discovery",
            "verify",
            "competitors",
            "quality",
            "forensics",
            "opportunities",
            "validate",
            "content",
            "outreach",
            "snapshot",
            "report",
            "export",
        ],
    )
    s.add_argument("--kind", default="daily", choices=["daily", "weekly", "monthly"])
    s.add_argument("--website")
    s.add_argument("--no-export", action="store_true")
    s.set_defaults(func=cmd_step)

    f = sub.add_parser("forensics", help="backlink forensics")
    fsub = f.add_subparsers(dest="action", required=True)
    fi = fsub.add_parser("investigate")
    fi.add_argument("domain")
    fi.add_argument("--website")
    fi.add_argument("--offline", action="store_true", help="use only already-collected evidence")
    fi.add_argument("--redirect-candidate", action="append", help="domain to test for redirects into the subject")
    fi.add_argument(
        "--include-private",
        action="store_true",
        help="include Search Console-derived links (result is exported privately only)",
    )
    fi.add_argument("--no-export", action="store_true")
    fi.set_defaults(func=cmd_forensics)

    o = sub.add_parser("outreach", help="review outreach drafts (never sends email)")
    o.add_argument("action", choices=["list", "show", "approve", "reject", "mark-sent"])
    o.add_argument("id", nargs="?")
    o.add_argument("--status")
    o.add_argument("--actor")
    o.set_defaults(func=cmd_outreach)

    op = sub.add_parser("opportunity", help="list opportunities or set their status")
    op.add_argument("action", choices=["list", "set-status"])
    op.add_argument("id", nargs="?")
    op.add_argument("--status")
    op.add_argument("--website")
    op.set_defaults(func=cmd_opportunity)

    rp = sub.add_parser("report", help="generate a report")
    rp.add_argument("kind", choices=["daily", "weekly", "monthly"])
    rp.set_defaults(func=cmd_report)

    sub.add_parser("export", help="write dashboard snapshots").set_defaults(func=cmd_export)
    d = sub.add_parser("demo", help="demonstration dataset")
    d.add_argument("action", choices=["seed"])
    d.set_defaults(func=cmd_demo)
    sub.add_parser("retention", help="apply data retention policy").set_defaults(func=cmd_retention)
    sub.add_parser("hydrate", help="rebuild an empty live DB from the committed snapshot").set_defaults(func=cmd_hydrate)
    sub.add_parser("status", help="show data and agent status").set_defaults(func=cmd_status)

    rr = sub.add_parser("record-run", help="record a Docker Agent (LLM) run for agent activity")
    rr.add_argument("--agent", required=True)
    rr.add_argument("--model")
    rr.add_argument("--status", default="success")
    rr.add_argument("--tokens-in", type=int)
    rr.add_argument("--tokens-out", type=int)
    rr.add_argument("--duration", type=float)
    rr.add_argument("--findings", type=int, default=0)
    rr.add_argument("--error")
    rr.set_defaults(func=cmd_record_run)

    sv = sub.add_parser("serve", help="run the admin API (FastAPI)")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8787)
    sv.set_defaults(func=cmd_serve)

    hp = sub.add_parser("hash-password", help="hash an admin password for ADMIN_PASSWORD_HASH")
    hp.add_argument("--password")
    hp.set_defaults(func=cmd_hash_password)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    for flag in ("demo", "json", "verbose"):
        setattr(args, flag, getattr(args, flag, False))
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(name)s: %(message)s"
    )
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
