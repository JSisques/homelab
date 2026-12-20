---
title: "ADR-0089: The slow CI checks run only when a pull request touches what they check"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0089: The slow CI checks run only when a pull request touches what they check

- **Status:** Accepted
- **Date:** 2026-12-04
- **Amends:** rule 2 of [ADR-0023](0023-ci-checks.md), "Required checks have no path filters"

## Decision

| Topic | Decision |
|-------|----------|
| Which checks | Only **`smith work container`**, **`Squid config`**, **`Engram config`** and **`Service backup`**, the ones that take minutes. Every other check still runs on every pull request. `Service backup`, which installs Proxmox Backup Server in a container, was added with the service backups of [ADR-0099](0099-service-data-backups.md) |
| How | A **`Changed paths`** job (`changes` in [`ci.yml`](../../.github/workflows/ci.yml)) runs [`changed-areas.sh`](../../.github/scripts/changed-areas.sh), which diffs the pull request's merge commit against its first parent, the base, and outputs one flag per check. The diff has `--no-renames`, so a file moved out of a folder counts for that folder, and `-z`, so no name is quoted. Each of the three checks has `needs: changes` and a job-level `if:` |
| Its test | The same job first runs [`changed-areas-test.sh`](../../.github/scripts/changed-areas-test.sh): pull requests built in scratch repositories, one per path of the map, moves, names with spaces, quotes and non-ASCII characters, a push, a commit that is not a merge and a failed diff. A failure fails `Changed paths`, so every slow check runs |
| What each check reads | `smith work container`: `ai/smith/work-container/`. `Engram config`: `ai/engram/`, `ai/backup-bucket/`, `platform/roles/engram_backup/`, `ai/smith/work-container/`. `Squid config`: `platform/`, `network/`, `ai/lxc.yaml`, `ai/smith/work-container/Dockerfile`. `Service backup`: `platform/roles/service_backup/`, `storage/`, `monitoring/monitoring/prometheus/rules/service-backup.yaml`, every `<domain>/lxc.yaml` |
| When everything runs | A push to `main`, a change under `.github/`, a checkout that is not a merge commit, and a `Changed paths` job that does not succeed |
| No workflow path filters | Still forbidden: a workflow skipped by `on.pull_request.paths` leaves its required checks pending |

## Context

On [#245](https://github.com/JSisques/homelab/pull/245), which changed only the monitoring of the deploy, `smith work container` took some 10 minutes, `Squid config` 5 and `Engram config` 4, while every other check finished in under 2.

## Reasoning

- **A job skipped by its `if:` reports success,** so a required check that does not need to run never blocks the merge. A workflow skipped by a path filter stays pending, which is why ADR-0023 forbade path filters ([GitHub: troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)).
- **The `if:` fails safe.** A job also reports success when it is skipped because a job it needs failed. Each `if:` is `!cancelled() && (needs.changes.result != 'success' || <flag>)`, so a failure of `Changed paths` runs the check instead of skipping it.
- **The paths are broad on purpose.** `Squid config` applies every role the inventory lists for `egress-proxy` and the egress tasks of the `base` role, so it runs for any change under `platform/`. A path the map misses lets a regression through unchecked; a path too many only costs minutes.
- **Only three checks.** Every other check takes under 2 minutes, so a path map for each would add risk for little time.

## Consequences

- A change to what one of these checks reads, outside its paths, must add the path here, in `changed-areas.sh` and as a case in `changed-areas-test.sh`, in the same pull request.
- The run on `main` after each merge runs all of them, and catches what a missed path let through, after the merge.
