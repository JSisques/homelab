---
title: "ADR-0039: The agent records the deployed version in a file, and ignores an older latest release"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0039: The agent records the deployed version in a file, and ignores an older latest release

- **Status:** Accepted
- **Date:** 2026-11-29
- **Extends:** [ADR-0004](0004-pull-based-deployment.md), which compares the latest release with the deployed version without saying where that version is kept

## Decision

| Topic | Decision |
|-------|----------|
| Where the deployed version lives | The file **`/var/lib/deploy-agent/deployed-version`** in the `control` LXC, holding one release tag such as `v0.1.0`. The directory is set by `--state-dir` |
| Who writes it | The agent, after it applies a release ([#27](https://github.com/JSisques/homelab/issues/27)). Nothing else writes it |
| Absent file | Nothing was deployed yet: any release counts as newer |
| Latest release older than the deployed version | **No action.** The agent reports it on stderr and exits `0` |

## Context

To decide whether a release is new, the agent needs the version it deployed last. GitHub cannot tell it: the latest release is what should be deployed, not what was.

The latest release can only be older than the deployed version if a newer release was deleted or turned back into a draft on GitHub. Under roll forward ([ADR-0009](0009-roll-forward.md)), a broken release is fixed with a new release, never by going back.

## Reasoning

| Option | Verdict |
|--------|---------|
| A file in the agent's state directory | **Chosen.** `/var/lib/<name>` is where a systemd service keeps its state, and the agent runs from a systemd timer ([ADR-0020](0020-deploy-agent-in-python.md)). It needs no dependency |
| A git tag or ref in the clone | A `git fetch --force --tags` can overwrite it, and it mixes the agent's state with the repository |
| Read it back from the deployed services | Each domain would need a way to report its version, and the agent would trust what it is checking |

| Older latest release | Verdict |
|----------------------|---------|
| No action, report, exit `0` | **Chosen.** Deploying it would be a local rollback, which ADR-0009 rejects. It is reported because it means someone changed the releases on GitHub |
| Deploy it | A rollback the owner never asked for, possibly onto data a newer version already migrated |
| Exit `1` | The agent would fail every run until a newer release exists, for something it cannot fix |

## Consequences

- Losing the file, for example when the `control` LXC is rebuilt, makes the agent apply the latest release again. With idempotent OpenTofu and Ansible runs, that changes nothing that is already in place.
- The drift alert of [ADR-0005](0005-deploy-observability.md) still fires while the deployed version differs from the latest release, so an older latest release does not go unnoticed.
