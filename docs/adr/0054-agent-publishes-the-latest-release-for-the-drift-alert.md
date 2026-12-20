---
title: "ADR-0054: The agent publishes the latest release it read, and Prometheus compares it with the deployed version"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0054: The agent publishes the latest release it read, and Prometheus compares it with the deployed version

- **Status:** Accepted
- **Date:** 2026-11-30
- **Extends:** [ADR-0005](0005-deploy-observability.md), which alerts on drift between the deployed version and the latest GitHub release without saying where Prometheus reads the latest release, and [ADR-0044](0044-deploy-metrics-file.md), whose metrics name the deployed and the held version but not the latest one

## Decision

| Topic | Decision |
|-------|----------|
| New metric | `deploy_latest_version_info{version="v0.3.0"} 1` in `deploy.prom`, written with the other metrics at the end of every run ([ADR-0044](0044-deploy-metrics-file.md)) |
| Where its value comes from | The file **`latest-version`** in the state directory, next to `deployed-version` ([ADR-0039](0039-deployed-version-record.md)), holding one release tag |
| When the record is written | Every run that reads the latest release from GitHub, right after reading it and before any other check, through a temporary file it renames. A run that fails later, such as a release not on `origin/main`, still records it |
| When it is removed | When GitHub answers that no release is published (`404`) |
| When it is left as it was | When the latest release cannot be read: GitHub unreachable, an HTTP error, a response without `tag_name`, or a tag that is not `vMAJOR.MINOR.PATCH`. The run fails as before, and the metric keeps the last value read |
| Absent | Before the first run that reads a release, when no release is published, or when `latest-version` cannot be read |
| Drift alert | `DeployDrift`: `deploy_latest_version_info` with no `deploy_deployed_version_info` of the same `instance` and `version`, compared with `unless on(instance, version)`, for **70 minutes**, the same bound as the other deploy alerts. A missed scrape does not restart the 70 minutes |
| Held release alert | `DeployVersionHeld` stays. `DeployDrift` also fires for a held release, but only `DeployVersionHeld` says what to do: raise `DEPLOY_MAX_MAJOR` |

## Context

ADR-0005 alerts on drift between the deployed version and the latest release, and [ADR-0009](0009-roll-forward.md), [ADR-0039](0039-deployed-version-record.md) and [ADR-0041](0041-failed-versions-record.md) rely on that alert: it keeps firing while a failed release is the latest one, or while the latest release is older than the deployed one. ADR-0044 says Prometheus compares the deployed version's label with the latest release, but nothing publishes the latest release. Every run reads it from GitHub and keeps it in memory only.

The deploy alerts of [#90](https://github.com/JSisques/homelab/issues/90) could therefore only see drift as a held release. A latest release that fails its deploy fires `DeployFailed` once, for the run that failed; every later run skips it and exits `0` (ADR-0041), and nothing fires while the server stays on the previous version.

## Reasoning

| Where Prometheus reads the latest release | Verdict |
|-------------------------------------------|---------|
| The agent publishes it as an `_info` gauge, and Prometheus compares labels | **Chosen.** The agent already reads it every run; it is the form ADR-0044 chose for versions, and the comparison stays in Prometheus, as ADR-0005 requires |
| The agent publishes a ready-made `deploy_drift` gauge, `0` or `1` | The watched would decide whether it drifted. A wrong comparison in the agent would hide the drift it is meant to show, and the alert could not name the latest release |
| Prometheus reads GitHub itself, through the blackbox exporter or a JSON exporter | A second reader of the GitHub API with its own rate limit, and a new component, for a value the agent already has |
| The agent publishes only the failed versions | Covers a failed latest release, but not an older latest release (ADR-0039) or a first deploy that never happens |

| When GitHub cannot be read | Verdict |
|----------------------------|---------|
| Keep the last value read, in `latest-version` | **Chosen.** The drift stays visible during an outage, and `DeployFailed` and `DeployAgentStale` already report the outage itself |
| Leave the metric out | Every outage would resolve `DeployDrift` and send a resolution to Telegram, then restart its 70 minutes when GitHub answers again |

## Consequences

- `DeployDrift` covers every case of ADR-0005: a failed latest release, a held release, a latest release older than the deployed one, and a release that was never deployed.
- A held release fires two alerts, `DeployVersionHeld` and `DeployDrift`, as two Telegram messages.
- `latest-version` can be one run old: the latest release read by the previous run that reached GitHub.
- Losing `latest-version`, for example when the `control` LXC is rebuilt, only removes the metric until the next run that reaches GitHub.
- The agent writes one more file in its state directory; a run that cannot write it fails, like one that cannot write `pending-version`.
