#!/usr/bin/env bash
# Validating wrapper used by Docker Agent `script` tools (agents/team.yaml).
# Every argument coming from a language model is checked against a strict allow-list pattern before it
# reaches the `bis` CLI, so tool calls cannot inject shell syntax or reach arbitrary commands.
set -euo pipefail
BIS="${BIS_BIN:-bis}"
die() { echo "{\"error\": \"$1\"}"; exit 2; }
is_site() { [[ "$1" == "all" || "$1" =~ ^[a-z0-9][a-z0-9_-]{0,62}$ ]]; }
is_domain() { [[ "$1" =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$ ]]; }

action="${1:-}"; shift || true
case "$action" in
  step)
    step="${1:-}"; site="${2:-all}"; kind="${3:-daily}"
    [[ "$step" =~ ^(discovery|verify|competitors|quality|forensics|opportunities|validate|content|outreach|snapshot|report|export)$ ]] || die "invalid step"
    [[ "$kind" =~ ^(daily|weekly|monthly)$ ]] || die "invalid kind"
    is_site "$site" || die "invalid website id"
    if [[ "$site" == "all" ]]; then exec "$BIS" --json step "$step" --kind "$kind"; fi
    exec "$BIS" --json step "$step" --kind "$kind" --website "$site" ;;
  investigate)
    domain="$(echo "${1:-}" | tr 'A-Z' 'a-z')"; mode="${2:-online}"
    is_domain "$domain" || die "invalid domain"
    if [[ "$mode" == "offline" ]]; then exec "$BIS" --json forensics investigate "$domain" --offline; fi
    exec "$BIS" --json forensics investigate "$domain" ;;
  report)
    kind="${1:-daily}"; [[ "$kind" =~ ^(daily|weekly|monthly)$ ]] || die "invalid kind"
    exec "$BIS" --json report "$kind" ;;
  snapshot)
    name="${1:-}"; mode="live"; [[ "${BIS_DEMO:-0}" == "1" ]] && mode="demo"
    [[ "$name" =~ ^(meta|websites|history|authority|competitors|forensics|opportunities|content|outreach|reports|agents|referring_domains)$ ]] || die "invalid snapshot"
    exec head -c 200000 "${BIS_ROOT:-.}/data/public/$mode/$name.json" ;;
  outreach)
    status="${1:-draft}"; [[ "$status" =~ ^(draft|approved|rejected|sent_manually)$ ]] || die "invalid status"
    exec "$BIS" --json outreach list --status "$status" ;;
  status)
    exec "$BIS" --json status ;;
  *) die "unknown action" ;;
esac
