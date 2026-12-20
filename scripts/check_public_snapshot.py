#!/usr/bin/env python3
"""Fail if anything private could leak into public snapshots or reports (run in CI before committing)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
problems: list[str] = []
SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|pbkdf2_sha256\$\d+\$)")

for path in list((ROOT / "data" / "public").rglob("*.json")) + list((ROOT / "reports").rglob("*.*")):
    text = path.read_text(errors="replace")
    if SECRET_RE.search(text):
        problems.append(f"{path}: looks like a secret")
    if path.suffix == ".json" and "data/public" in str(path):
        if '"_' in text:
            problems.append(f"{path}: internal underscore keys present")
        if path.name == "backlinks.json":
            for b in json.loads(text):
                if b.get("evidence_source") == "gsc_import":
                    problems.append(f"{path}: Search Console-sourced link {b['id']} must not be public")
        if path.name == "outreach.json" and "body" in text:
            problems.append(f"{path}: outreach draft bodies must stay private")
if (ROOT / "data" / "private").exists():
    tracked = __import__("subprocess").run(["git", "ls-files", "data/private"], capture_output=True, text=True, cwd=ROOT)
    if tracked.stdout.strip():
        problems.append("data/private is tracked by git")
if problems:
    print("\n".join(problems))
    sys.exit(1)
print("public snapshot check passed")
