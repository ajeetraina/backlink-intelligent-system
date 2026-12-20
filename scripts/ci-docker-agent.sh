#!/usr/bin/env bash
# Run one Docker Agent sub-agent headlessly in CI, save its (AI-generated, labelled) output next to the
# deterministic report, and record model/token usage for the Agent Activity dashboard.
# Usage: scripts/ci-docker-agent.sh <agent> "<task>"
set -euo pipefail
AGENT="$1"; TASK="$2"
VERSION="${DOCKER_AGENT_VERSION:-v1.157.2}"
MODEL="${BIS_AGENT_MODEL:-openai/gpt-5-mini}"
if ! command -v docker-agent >/dev/null; then
  curl -fsSL -o /usr/local/bin/docker-agent \
    "https://github.com/docker/docker-agent/releases/download/${VERSION}/docker-agent-linux-amd64" 2>/dev/null \
  || { sudo curl -fsSL -o /usr/local/bin/docker-agent \
       "https://github.com/docker/docker-agent/releases/download/${VERSION}/docker-agent-linux-amd64"; }
  sudo chmod +x /usr/local/bin/docker-agent 2>/dev/null || chmod +x /usr/local/bin/docker-agent
fi
export TELEMETRY_ENABLED=false BIS_BIN="${BIS_BIN:-bis}"
OUT="reports/ai"; mkdir -p "$OUT"
STAMP="$(date -u +%F)"
START=$(date +%s)
set +e
# Tools are allow-listed `bis` wrappers only (scripts/bis-tool.sh), so autonomous approval cannot reach a shell.
docker-agent run agents/team.yaml --agent "$AGENT" --model "$MODEL" --exec --safety autonomous --json \
  "$TASK" > "/tmp/agent-$AGENT.ndjson" 2> "/tmp/agent-$AGENT.err"
STATUS=$?
set -e
python3 scripts/agent_usage.py "/tmp/agent-$AGENT.ndjson" "$OUT/$STAMP-$AGENT.md" > /tmp/usage.env || true
TOKENS_IN=""; TOKENS_OUT=""
# shellcheck disable=SC1091
source /tmp/usage.env 2>/dev/null || true
case "$AGENT" in
  reporting) RECORD_AS=reporting_validation ;;
  content) RECORD_AS=content_gap ;;
  discovery) RECORD_AS=backlink_discovery ;;
  forensics) RECORD_AS=backlink_forensics ;;
  opportunity) RECORD_AS=backlink_opportunity ;;
  competitor) RECORD_AS=competitor_intelligence ;;
  authority) RECORD_AS=domain_authority ;;
  quality) RECORD_AS=link_quality ;;
  *) RECORD_AS="$AGENT" ;;
esac
ARGS=(record-run --agent "$RECORD_AS" --model "$MODEL" --duration "$(( $(date +%s) - START ))")
if [ "$STATUS" -eq 0 ]; then ARGS+=(--status success); else ARGS+=(--status error --error "docker-agent exited $STATUS"); fi
[ -n "$TOKENS_IN" ] && ARGS+=(--tokens-in "$TOKENS_IN")
[ -n "$TOKENS_OUT" ] && ARGS+=(--tokens-out "$TOKENS_OUT")
bis "${ARGS[@]}"
bis export >/dev/null
exit 0   # an optional AI step never fails the deterministic pipeline
