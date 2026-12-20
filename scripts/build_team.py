#!/usr/bin/env python3
"""Generate agents/team.yaml (Docker Agent config) from agents/prompts/*.md and the tool table below.

Run after editing prompts:  python scripts/build_team.py
CI checks that the committed team.yaml is up to date (tests/test_agents_config.py).
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = ROOT / "agents" / "prompts"
TOOL = "./scripts/bis-tool.sh"

SITE = {
    "type": "string",
    "description": "Website id from config/websites.yaml, or 'all'",
    "pattern": "^(all|[a-z0-9][a-z0-9_-]{0,62})$",
}
KIND = {"type": "string", "enum": ["daily", "weekly", "monthly"]}


def tool(cmd, description, args=None, required=None):
    t = {"cmd": cmd, "description": description, "working_dir": "."}
    if args:
        t["args"] = args
    if required:
        t["required"] = required
    return t


def step_tool(step, description):
    return tool(f'{TOOL} step {step} "${{website}}"', description, {"website": SITE}, ["website"])


SNAPSHOT = tool(
    f'{TOOL} snapshot "${{name}}"',
    "Read a published dashboard snapshot (JSON) for context.",
    {
        "name": {
            "type": "string",
            "enum": [
                "meta",
                "websites",
                "history",
                "authority",
                "competitors",
                "forensics",
                "opportunities",
                "content",
                "outreach",
                "reports",
                "agents",
                "referring_domains",
            ],
        }
    },
    ["name"],
)
STATUS = tool(f"{TOOL} status", "Show data sources, backlink counts and latest agent runs.")

AGENTS = {
    "discovery": (
        "Backlink Discovery Agent: imports, public discovery, deduplication and verification",
        {
            "run_discovery": step_tool("discovery", "Discover backlinks and brand mentions from public sources."),
            "verify_backlinks": step_tool("verify", "Re-verify known backlinks; detect new and potentially lost links."),
            "data_status": STATUS,
        },
    ),
    "competitor": (
        "Competitor Intelligence Agent: competitor profiles, backlink gaps and linked assets",
        {
            "analyze_competitors": step_tool("competitors", "Compute competitor backlink gaps and top linked assets."),
            "read_snapshot": SNAPSHOT,
        },
    ),
    "authority": (
        "Domain Authority Intelligence Agent: imported DA/DR/AS history and change detection",
        {"read_snapshot": SNAPSHOT, "data_status": STATUS},
    ),
    "forensics": (
        "Backlink Forensics Agent: evidence-backed investigation of suspicious authority growth",
        {
            "investigate_domain": tool(
                f'{TOOL} investigate "${{domain}}" "${{mode}}"',
                "Investigate a domain's backlink profile (RDAP, Wayback, DNS, HTML, imports).",
                {
                    "domain": {
                        "type": "string",
                        "description": "Registrable domain, e.g. example.com",
                        "pattern": "^([a-z0-9-]{1,63}\\.)+[a-z]{2,63}$",
                    },
                    "mode": {
                        "type": "string",
                        "enum": ["online", "offline"],
                        "description": "offline = use only already-collected evidence",
                    },
                },
                ["domain", "mode"],
            ),
            "read_snapshot": SNAPSHOT,
        },
    ),
    "quality": (
        "Link Quality & Spam Detection Agent: explainable 0-100 link scores",
        {
            "score_links": step_tool("quality", "Score backlink quality with explanations (never disavows)."),
            "read_snapshot": SNAPSHOT,
        },
    ),
    "opportunity": (
        "Backlink Opportunity Agent: verified, legitimate link opportunities",
        {
            "discover_opportunities": step_tool("opportunities", "Find evidence-backed backlink opportunities."),
            "validate_findings": step_tool("validate", "Validate opportunities and findings (evidence, duplicates)."),
            "read_snapshot": SNAPSHOT,
        },
    ),
    "content": (
        "Content Gap Agent: link-earning content roadmap",
        {
            "build_content_roadmap": step_tool("content", "Generate the prioritized content roadmap."),
            "read_snapshot": SNAPSHOT,
        },
    ),
    "outreach": (
        "Outreach Agent: draft-only outreach requiring administrator approval",
        {
            "generate_drafts": step_tool("outreach", "Create outreach drafts for validated opportunities (never sends)."),
            "list_drafts": tool(
                f'{TOOL} outreach "${{status}}"',
                "List outreach drafts by status.",
                {"status": {"type": "string", "enum": ["draft", "approved", "rejected", "sent_manually"]}},
                ["status"],
            ),
        },
    ),
    "reporting": (
        "Reporting & Validation Agent: validation and daily/weekly/monthly reports",
        {
            "validate_findings": step_tool("validate", "Validate all findings before reporting."),
            "generate_report": tool(
                f'{TOOL} report "${{kind}}"', "Generate a Markdown + JSON report.", {"kind": KIND}, ["kind"]
            ),
            "read_snapshot": SNAPSHOT,
            "data_status": STATUS,
        },
    ),
}


class Literal(str):
    pass


yaml.add_representer(Literal, lambda d, s: d.represent_scalar("tag:yaml.org,2002:str", s, style="|"))


def build() -> str:
    rules = Literal((PROMPTS / "_rules.md").read_text())
    cfg = {
        "version": "16",
        "metadata": {
            "author": "Backlink Intelligence Agent contributors",
            "license": "Apache-2.0",
            "description": "Multi-agent backlink intelligence team. Measurement is done by the deterministic "
            "`bis` engine; agents orchestrate, validate and explain.",
            "version": "0.1.0",
        },
        "models": {
            "cloud": {"provider": "openai", "model": "gpt-5-mini", "max_tokens": 8000},
            "local": {"provider": "dmr", "model": "ai/qwen3", "max_tokens": 8192},
        },
        "agents": {
            "root": {
                "model": "cloud",
                "description": "Coordinator of the backlink intelligence team",
                "instruction": [rules, Literal((PROMPTS / "coordinator.md").read_text())],
                "sub_agents": list(AGENTS),
                "add_date": True,
                "max_iterations": 40,
                "toolsets": [{"type": "think"}, {"type": "todo"}],
            }
        },
    }
    for name, (desc, tools) in AGENTS.items():
        cfg["agents"][name] = {
            "model": "cloud",
            "description": desc,
            "instruction": [rules, Literal((PROMPTS / f"{name}.md").read_text())],
            "add_date": True,
            "max_iterations": 20,
            "toolsets": [{"type": "script", "shell": tools}, {"type": "think"}],
        }
    header = (
        "# GENERATED by scripts/build_team.py from agents/prompts/*.md - do not edit by hand.\n"
        "# Docker Agent config (https://docs.docker.com/ai/docker-agent/). Run, e.g.:\n"
        '#   docker agent run agents/team.yaml --exec "Run today\'s backlink intelligence for collabnix"\n'
        "#   docker agent run agents/team.yaml --model dmr/ai/qwen3 ...   # local model, zero inference cost\n"
    )
    return header + yaml.dump(cfg, sort_keys=False, allow_unicode=True, width=120)


if __name__ == "__main__":
    (ROOT / "agents" / "team.yaml").write_text(build())
    print("wrote agents/team.yaml")
