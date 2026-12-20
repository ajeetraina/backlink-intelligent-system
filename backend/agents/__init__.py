"""Deterministic implementations of the nine agents. Each is callable from the CLI (`bis ...`),
from the pipeline, and as a Docker Agent `script` tool (agents/team.yaml)."""

AGENTS = {
    "backlink_discovery": "Backlink Discovery Agent",
    "competitor_intelligence": "Competitor Intelligence Agent",
    "domain_authority": "Domain Authority Intelligence Agent",
    "backlink_forensics": "Backlink Forensics Agent",
    "link_quality": "Link Quality & Spam Detection Agent",
    "backlink_opportunity": "Backlink Opportunity Agent",
    "content_gap": "Content Gap Agent",
    "outreach": "Outreach Agent",
    "reporting_validation": "Reporting & Validation Agent",
}
