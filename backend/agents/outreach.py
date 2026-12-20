"""Agent 8 - Outreach: personalized drafts for *validated* opportunities only.

There is deliberately no email-sending code in this project. Drafts require explicit administrator
approval (`bis outreach approve`, audit-logged) and must then be sent manually by a real person
using their real identity. No bulk sending, no fake personas, no automated account creation.
"""

from __future__ import annotations

import json
import os

from ..security.untrusted import clean_text
from ..settings import WebsiteConfig
from ..util import now_iso, stable_id

TEMPLATES = {
    "broken_link": (
        "Broken link on {page_title}",
        "Hi {editor},\n\nI was reading “{page_title}” ({source_url}) and noticed that one of the "
        "links appears to be broken:\n\n  {dead_url}\n\nIn case it's useful, {site_name} has a page covering "
        "the same topic that you could consider as a replacement:\n\n  {destination_url}\n\nEither way, I "
        "hope the heads-up about the dead link helps.\n\nBest regards,\n{sender}\n{sender_role}, {site_name}",
    ),
    "unlinked_mention": (
        "Thank you for mentioning {site_name}",
        "Hi {editor},\n\nThank you for mentioning {site_name} in {source_url} — we really "
        "appreciate it.\n\nIf you think it would help your readers, would you consider linking the "
        "mention to {destination_url}? No worries at all if not.\n\nBest regards,\n{sender}\n"
        "{sender_role}, {site_name}",
    ),
    "resource_page": (
        "Resource suggestion for {page_title}",
        "Hi {editor},\n\nYour resource page “{page_title}” ({source_url}) is a great collection. "
        "If it meets your inclusion criteria, you might consider {destination_url} from {site_name}, which "
        "covers {topic}.\n\nThanks for maintaining the list!\n\n{sender}\n{sender_role}, {site_name}",
    ),
    "guest_article": (
        "Article idea for {site_label}",
        "Hi {editor},\n\nI've read your contributor guidelines ({contact_url}). I'd like to propose an "
        "original article for your readers on {topic}. A few possible angles:\n\n  1. [angle 1]\n  2. "
        "[angle 2]\n\nI write for {site_name} ({destination_url}). Happy to adapt to your editorial "
        "needs.\n\n{sender}\n{sender_role}, {site_name}",
    ),
    "research_citation": (
        "Data that may support your article",
        "Hi {editor},\n\nIn “{page_title}” you discuss {topic}. {site_name} published "
        "original data with full methodology at {destination_url} that may be a useful reference. "
        "Happy to answer questions about the methodology.\n\n{sender}\n{sender_role}, {site_name}",
    ),
    "open_source_docs": (
        "Docs contribution proposal",
        "Hi maintainers,\n\nFollowing your CONTRIBUTING guidelines, I'd like to propose adding "
        "{destination_url} (disclosure: I'm affiliated with {site_name}) to {page_title}, as it covers "
        "{topic}. Happy to open a PR if that's welcome.\n\nThanks for the project!\n{sender}",
    ),
}
TEMPLATES["education"] = TEMPLATES["resource_page"]
TEMPLATES["competitor_gap"] = TEMPLATES["resource_page"]
TEMPLATES["directory"] = TEMPLATES["resource_page"]
TEMPLATES["community"] = TEMPLATES["resource_page"]
TEMPLATES["digital_pr"] = TEMPLATES["research_citation"]
TEMPLATES["podcast_interview"] = (
    "Episode idea for {site_label}",
    "Hi {editor},\n\nI enjoy {site_label}. I'd like to suggest an episode topic on {topic}, "
    "drawing on our work at {site_name} ({destination_url}).\n\n{sender}\n{sender_role}, "
    "{site_name}",
)


def draft_for(site: WebsiteConfig, opp: dict) -> dict:
    subject_t, body_t = TEMPLATES.get(opp["category"], TEMPLATES["resource_page"])
    dead = next((e["url"] for e in opp["evidence"] if e["description"] == "Dead URL"), "[dead URL]")
    fields = {
        "editor": "[editor name - check the page]",
        "page_title": clean_text(opp.get("site_name"), 120),
        "site_label": clean_text(opp.get("site_name"), 80),
        "source_url": opp["source_url"],
        "contact_url": opp.get("contact_url") or "[contact page]",
        "destination_url": opp["destination_url"],
        "dead_url": dead,
        "site_name": site.name,
        "topic": ", ".join(site.keywords[:2]) or site.category.replace("_", " "),
        "sender": os.environ.get("OUTREACH_SENDER_NAME", "[your real name]"),
        "sender_role": os.environ.get("OUTREACH_SENDER_ROLE", "[your role]"),
    }
    return {"subject": subject_t.format(**fields), "body": body_t.format(**fields), "template": opp["category"]}


def generate(db, site: WebsiteConfig, state, max_drafts: int = 20) -> int:
    rows = db.q("SELECT id, data FROM opportunities WHERE website_id=? AND status IN ('new','in_review')", (site.id,))
    n = 0
    for r in rows:
        opp = json.loads(r["data"])
        if not opp.get("validated") or opp["priority"] == "low":
            continue
        did = stable_id("draft", r["id"])
        if db.one("SELECT 1 FROM outreach_drafts WHERE id=?", (did,)):
            continue
        d = draft_for(site, opp)
        with db.tx() as c:
            c.execute(
                """INSERT INTO outreach_drafts(id, opportunity_id, website_id, template, subject, body, status,
                         provenance, created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                (did, r["id"], site.id, d["template"], d["subject"], d["body"], "draft", "inferred", now_iso()),
            )
        n += 1
        if n >= max_drafts:
            break
    state.findings += n
    return n


def set_status(db, draft_id: str, status: str, actor: str) -> bool:
    if status not in ("approved", "rejected", "sent_manually", "draft"):
        raise ValueError("invalid status")
    row = db.one("SELECT status FROM outreach_drafts WHERE id=?", (draft_id,))
    if not row:
        return False
    if status == "sent_manually" and row["status"] != "approved":
        raise ValueError("a draft must be approved before it can be marked as sent")
    with db.tx() as c:
        c.execute(
            "UPDATE outreach_drafts SET status=?, reviewed_by=?, reviewed_at=? WHERE id=?",
            (status, actor, now_iso(), draft_id),
        )
    db.audit(actor, f"outreach.{status}", {"draft_id": draft_id})
    return True


def to_json(rows) -> list[dict]:
    return [
        {
            k: r[k]
            for k in (
                "id",
                "opportunity_id",
                "website_id",
                "template",
                "subject",
                "body",
                "status",
                "provenance",
                "created_at",
            )
        }
        for r in rows
    ]
