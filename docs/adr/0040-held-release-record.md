---
title: "ADR-0040: The agent records a held release in a file, and holds it without failing"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0040: The agent records a held release in a file, and holds it without failing

- **Status:** Accepted
- **Date:** 2026-11-29
- **Extends:** [ADR-0008](0008-release-versioning.md), which holds a release above `DEPLOY_MAX_MAJOR` without saying where it is recorded or how the run ends

## Decision

| Topic | Decision |
|-------|----------|
| When a release is held | It is newer than the deployed version, its commit is on `origin/main` ([ADR-0027](0027-release-please-token.md)), and its major version is above `DEPLOY_MAX_MAJOR` |
| Where it is recorded | The file **`pending-version`** in the state directory, next to `deployed-version` ([ADR-0039](0039-deployed-version-record.md)), holding one release tag such as `v1.0.0` |
| When the record is removed | On any run where the latest release is read and is not held: it is applied, already deployed, or older |
| How the run ends | The agent reports the held release on stderr and exits `0` |

## Context

ADR-0008 makes the agent stop at a higher major and alert. [ADR-0005](0005-deploy-observability.md) exports any pending version as a metric, so the agent needs to keep it somewhere until that metric exists, and between runs.

## Consequences

- Raising `DEPLOY_MAX_MAJOR` is enough: the next run applies the release and removes the record.
- A release that is not on `origin/main` is never recorded, so the record only names releases the owner can approve.
- A failed run (GitHub unreachable, a failing `git` command) leaves the record as it was.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Exit `1` while a release is held | The agent would fail every run until the owner acts, for something that is working as designed; the failure would hide real ones |
| Keep the pending version only in the run's output | Nothing would remember it between runs for the metric of ADR-0005 |
| Record it before the `origin/main` check | A release on a loose branch would be shown as waiting for approval |
