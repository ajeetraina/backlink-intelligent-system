from __future__ import annotations

import json
import time
import traceback
from contextlib import contextmanager
from dataclasses import dataclass, field

from ..util import now_iso


@dataclass
class RunState:
    agent: str
    findings: int = 0
    errors: list[str] = field(default_factory=list)
    sources: set[str] = field(default_factory=set)
    status: str = "success"
    model: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None

    def error(self, msg: str) -> None:
        self.errors.append(str(msg)[:400])
        if self.status == "success":
            self.status = "partial"


@contextmanager
def track(db, agent: str, pipeline: str | None = None, client=None):
    """Record an agent execution in agent_runs (status, duration, sources, findings, errors)."""
    started = now_iso()
    t0 = time.monotonic()
    before = dict(client.source_counts) if client is not None else {}
    cur = db.conn.execute(
        "INSERT INTO agent_runs(agent, pipeline, started_at, status) VALUES (?,?,?,?)", (agent, pipeline, started, "running")
    )
    db.conn.commit()
    run_id = cur.lastrowid
    state = RunState(agent)
    try:
        yield state
    except Exception as exc:  # recorded, then re-raised for the caller to decide
        state.status = "error"
        state.errors.append(f"{type(exc).__name__}: {exc}")
        state.errors.append(traceback.format_exc(limit=3)[-600:])
        raise
    finally:
        if client is not None:
            state.sources |= {k for k, v in client.source_counts.items() if v > before.get(k, 0)}
        db.conn.execute(
            """UPDATE agent_runs SET finished_at=?, status=?, duration_s=?, data_sources=?, findings=?, errors=?,
               model=?, tokens_in=?, tokens_out=?, cost_usd=? WHERE id=?""",
            (
                now_iso(),
                state.status,
                round(time.monotonic() - t0, 2),
                json.dumps(sorted(state.sources)),
                state.findings,
                json.dumps(state.errors[:20]),
                state.model,
                state.tokens_in,
                state.tokens_out,
                state.cost_usd,
                run_id,
            ),
        )
        db.conn.commit()
