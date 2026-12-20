#!/bin/sh
# Indexes the clone with CodeGraph, enrolls the project of this run, so
# Engram's autosync replicates it, runs the command, then waits for autosync
# to push what the run saved. The daemon names the project in ENGRAM_PROJECT,
# one of those granted to smith (docs/operations/ai.md#managed-users). Without
# it, the command runs alone and its memories are lost with the container.
set -eu

# Every run on a clone starts from a new CodeGraph index, and leaves none: an
# index written while pull request code ran is never read again (ADR-0069).
# A failed init stops the run instead of running without the index.
if [ -e .git ]; then
  rm -rf .codegraph
  gentle-ai codegraph init --cwd "$PWD" >/dev/null
  trap 'rm -rf "$PWD/.codegraph"' EXIT
fi

# OpenCode lists the claude-agent models only once Claude Code has answered
# its probe, some 30 seconds after OpenCode starts, and a run started before
# has no model. With the opencode provider disabled, it fails instead of
# falling back to a model of opencode.ai (ADR-0069). An `opencode run` waits.
# The limit counts real time, and each call has its own timeout, so a hung
# OpenCode server cannot hold the run past it.
measure=
if [ "${1:-}" = opencode ] && [ "${2:-}" = run ]; then
  measure=yes
  deadline=$(($(date +%s) + 120))
  until timeout 20 opencode models 2>/dev/null | grep -qx 'claude-agent/opus'; do
    if [ "$(date +%s)" -ge "$deadline" ]; then
      echo "smith-work-entrypoint: OpenCode lists no claude-agent model after 120 seconds: Claude Code did not start, or is not signed in" >&2
      exit 1
    fi
    sleep 5
  done
fi

# The tokens an `opencode run` used, as the last line of the output, which the
# daemon logs under the issue (ADR-0071): `opencode stats` over every session
# of this container, which is new for each run, subagents included. Printed
# when the run failed too, since a run stopped by the quota used it; without
# the stats, the line says `unavailable`, so one the model printed earlier
# never counts.
report_usage() {
  [ -n "$measure" ] || return 0
  usage=$(timeout 30 opencode stats --all --json 2>/dev/null | node -e '
    let text = "";
    process.stdin.on("data", (chunk) => (text += chunk)).on("end", () => {
      const s = JSON.parse(text);
      const { sessions, subagents, steps, tokens, cost } = s;
      console.log(JSON.stringify({ sessions, subagents, steps, tokens, cost }));
    });' 2>/dev/null) || usage=
  echo "smith-usage: ${usage:-unavailable}"
}

if [ -z "${ENGRAM_PROJECT:-}" ]; then
  # Nothing to clean up: the command replaces the shell and gets docker
  # stop's signal itself.
  if [ ! -e .git ]; then
    exec "$@"
  fi
  status=0
  "$@" || status=$?
  report_usage
  exit "$status"
fi

engram cloud config --server "$ENGRAM_CLOUD_SERVER" >/dev/null
engram cloud enroll "$ENGRAM_PROJECT" >/dev/null

status=0
"$@" || status=$?

# engram mcp ends with OpenCode, and autosync neither pushes when it stops nor
# when it starts: its first cycle comes with the 30-second poll. A short-lived
# engram serve runs that cycle, which pushes every pending memory through
# POST /sync/mutations/push, never `engram sync --cloud` (ADR-0067).
# Prints the phase of autosync and why, as GET /sync/status reports them:
# `running` until the first cycle, then `healthy` or `degraded`.
sync_status() {
  node -e '
    fetch("http://127.0.0.1:7437/sync/status")
      .then((r) => r.json())
      .then((s) => console.log(s.phase, s.reason_code), () => console.log("starting"));'
}
engram serve >/dev/null 2>&1 &
serve=$!
result=timeout
waited=0
while [ "$waited" -lt 120 ]; do
  # Split on purpose: the phase, then the reason.
  # shellcheck disable=SC2046
  set -- $(sync_status)
  # A refused project or token never succeeds; any other failure, such as
  # the network, is retried by autosync while the window lasts.
  result="$*"
  case "$1 ${2:-}" in
    healthy* | "degraded policy_forbidden" | "degraded auth_required") break ;;
  esac
  sleep 2
  waited=$((waited + 2))
done
kill "$serve" 2>/dev/null || true
wait "$serve" 2>/dev/null || true
if [ "$result" != healthy ]; then
  echo "smith-work-entrypoint: Engram autosync did not push the memories of $ENGRAM_PROJECT ($result): they are lost with the container" >&2
fi

report_usage
exit "$status"
