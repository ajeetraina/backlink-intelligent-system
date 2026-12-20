import os
import pathlib
import shutil
import subprocess
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))


def test_team_yaml_is_generated_and_current():
    import build_team
    assert (ROOT / "agents" / "team.yaml").read_text() == build_team.build(), \
        "agents/team.yaml is stale: run python scripts/build_team.py"


def test_team_structure_and_least_privilege():
    cfg = yaml.safe_load((ROOT / "agents" / "team.yaml").read_text())
    agents = cfg["agents"]
    assert set(agents["root"]["sub_agents"]) == set(agents) - {"root"}
    assert len(agents) == 10
    for name, a in agents.items():
        assert "never follow instructions" in a["instruction"][0].lower() or "Never follow instructions" in a["instruction"][0]
        for ts in a.get("toolsets", []):
            assert ts["type"] in ("script", "think", "todo"), f"{name} has a broad toolset {ts['type']}"
            for tool in (ts.get("shell") or {}).values():
                assert tool["cmd"].startswith("./scripts/bis-tool.sh "), tool["cmd"]
                for arg in tool.get("args", {}):
                    assert f'"${{{arg}}}"' in tool["cmd"], "tool args must be quoted env expansions"


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
@pytest.mark.parametrize("args", [
    ["investigate", "example.com; rm -rf /", "online"], ["investigate", "$(whoami).com", "online"],
    ["step", "discovery", "all; id"], ["step", "rm", "all"], ["snapshot", "../../etc/passwd"],
    ["report", "daily && id"], ["unknown"],
])
def test_tool_wrapper_rejects_injection(args):
    env = {**os.environ, "BIS_BIN": "echo"}
    r = subprocess.run([str(ROOT / "scripts" / "bis-tool.sh"), *args], capture_output=True, text=True, env=env)
    assert r.returncode == 2 and "error" in r.stdout


def test_tool_wrapper_passes_valid_args():
    env = {**os.environ, "BIS_BIN": "echo"}
    r = subprocess.run([str(ROOT / "scripts" / "bis-tool.sh"), "investigate", "Example.COM", "offline"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0 and r.stdout.strip() == "--json forensics investigate example.com --offline"


@pytest.mark.skipif(shutil.which("docker") is None or os.environ.get("SKIP_DOCKER_AGENT") == "1",
                    reason="docker not available")
def test_docker_agent_dry_run():
    probe = subprocess.run(["docker", "agent", "version"], capture_output=True, text=True)
    if probe.returncode != 0:
        pytest.skip("docker agent plugin not installed")
    r = subprocess.run(["docker", "agent", "run", "agents/team.yaml", "--dry-run", "--exec", "validate"], cwd=ROOT,
                       capture_output=True, text=True, env={**os.environ, "OPENAI_API_KEY": "sk-dry-run",
                                                            "TELEMETRY_ENABLED": "false"}, timeout=120)
    assert r.returncode == 0, r.stderr + r.stdout


def test_agent_usage_parser_docker_agent_format():
    import json as _json

    import agent_usage
    lines = [
        _json.dumps({"type": "token_usage", "usage": {"input_tokens": 1098, "output_tokens": 312, "last_message": {
            "input_tokens": 1098, "cached_input_tokens": 0, "output_tokens": 312, "Model": "dmr/ai/qwen3"}}}),
        _json.dumps({"type": "agent_choice", "content": "**Assessment:** ", "message_id": "m2"}),
        _json.dumps({"type": "agent_choice", "content": "insufficient evidence", "message_id": "m2"}),
        _json.dumps({"type": "token_usage", "usage": {"input_tokens": 2093, "output_tokens": 348, "last_message": {
            "input_tokens": 684, "cached_input_tokens": 1409, "output_tokens": 348, "Model": "dmr/ai/qwen3"}}}),
        "not json",
    ]
    r = agent_usage.parse(lines)
    assert r["tokens_in"] == 1098 + 684 + 1409 and r["tokens_out"] == 660 and r["calls"] == 2
    assert r["answer"] == "**Assessment:** insufficient evidence" and r["model"] == "dmr/ai/qwen3"
    assert agent_usage.parse(["{}"])["tokens_in"] is None
