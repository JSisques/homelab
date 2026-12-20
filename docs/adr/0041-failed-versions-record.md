---
title: "ADR-0041: The agent records failed versions in a file, and skips them without failing"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0041: The agent records failed versions in a file, and skips them without failing

- **Status:** Accepted
- **Date:** 2026-11-29
- **Extends:** [ADR-0009](0009-roll-forward.md), which says the agent remembers failed versions without saying where, and [ADR-0039](0039-deployed-version-record.md), which places the agent's state in `/var/lib/deploy-agent`

## Decision

| Topic | Decision |
|-------|----------|
| Where failed versions live | The file **`/var/lib/deploy-agent/failed-versions`** in the `control` LXC, one release tag such as `v0.3.0` per line. Blank lines are ignored |
| Who writes it | The agent, when a deploy fails its health check ([#28](https://github.com/JSisques/homelab/issues/28)). It only appends; a version already listed is not added again |
| Absent file | No version failed yet |
| Latest release is a failed version | **No action.** The agent reports it on stderr and exits `0`, on every run, until a newer release exists |
| Clearing a failed version | Not done by the agent. To retry a version on purpose, the owner removes its line by hand |

## Context

Under roll forward ([ADR-0009](0009-roll-forward.md)), a version that fails its health check is never retried: the fix is a new release. Until that release exists, the latest release stays the failed one, so every run sees it again and must recognise it.

## Reasoning

| Option | Verdict |
|--------|---------|
| A file next to `deployed-version` | **Chosen.** Same place and format as the deployed version, no dependency |
| Only the last failed version | A failed `v0.3.0` would be retried if a failed `v0.3.1` replaced it and `v0.3.1` were then deleted on GitHub |
| A git tag or ref in the clone | Rejected for the same reasons as in [ADR-0039](0039-deployed-version-record.md) |

| Latest release is a failed version | Verdict |
|------------------------------------|---------|
| No action, report, exit `0` | **Chosen.** The failure was already alerted when it happened; the agent cannot fix it, and the drift alert of [ADR-0005](0005-deploy-observability.md) keeps firing |
| Exit `1` | The agent would fail every run until a fix is released, for something it cannot fix |

## Consequences

- A later release, such as `v0.3.1` after a failed `v0.3.0`, is applied normally.
- Losing the file, for example when the `control` LXC is rebuilt, makes the agent retry a failed latest release once; it fails its health check again and is recorded again.
- The file grows by one line per failed release, which stays small.
