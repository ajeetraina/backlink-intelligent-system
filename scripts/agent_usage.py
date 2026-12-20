#!/usr/bin/env python3
"""Extract the final answer and token usage from a `docker agent run --exec --json` NDJSON transcript.

Format observed with Docker Agent v1.157.2:
  {"type": "agent_choice", "content": "<chunk>", "message_id": ...}       streamed answer text
  {"type": "token_usage", "usage": {..., "last_message": {"input_tokens", "cached_input_tokens",
                                                          "output_tokens", "Model", "Cost"}}}  one per model call
Per-call `last_message` values are summed. If the format changes, falls back to any object carrying
input/output token counts (max, as a lower bound) and reports nothing rather than guessing.
Writes the answer (labelled AI-generated) to a Markdown file; prints TOKENS_IN=/TOKENS_OUT= for the shell.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def parse(lines: list[str]) -> dict:
    events = []
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict):
            events.append(ev)
    tin = tout = 0
    calls = 0
    model = None
    for ev in events:
        if ev.get("type") == "token_usage":
            last = (ev.get("usage") or {}).get("last_message") or {}
            if last:
                calls += 1
                tin += int(last.get("input_tokens") or 0) + int(last.get("cached_input_tokens") or 0)
                tout += int(last.get("output_tokens") or 0)
                model = last.get("Model") or model
    if not calls:  # unknown format: conservative fallback
        for ev in events:
            u = ev.get("usage") if isinstance(ev.get("usage"), dict) else ev
            if isinstance(u.get("input_tokens"), int):
                tin, tout = max(tin, u["input_tokens"]), max(tout, int(u.get("output_tokens") or 0))
                calls = calls or 1
    chunks = [e for e in events if e.get("type") == "agent_choice" and isinstance(e.get("content"), str)]
    last_id = chunks[-1].get("message_id") if chunks else None
    answer = "".join(e["content"] for e in chunks if e.get("message_id") == last_id).strip()
    return {
        "answer": answer,
        "tokens_in": tin if calls else None,
        "tokens_out": tout if calls else None,
        "model": model,
        "calls": calls,
    }


def main(src: str, dest: str) -> None:
    res = parse(Path(src).read_text(errors="replace").splitlines())
    Path(dest).write_text(
        "> **[AI-generated]** summary produced by Docker Agent"
        + (f" ({res['model']})" if res["model"] else "")
        + ". It may misstate tool results: the deterministic report and dashboard are the source of truth.\n\n"
        + (res["answer"] or "(no answer captured)")
        + "\n"
    )
    if res["tokens_in"] is not None:
        print(f"TOKENS_IN={res['tokens_in']}")
        print(f"TOKENS_OUT={res['tokens_out']}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
