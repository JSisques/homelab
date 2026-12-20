---
title: "ADR-0044: The agent publishes its state in one textfile at the end of every run"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0044: The agent publishes its state in one textfile at the end of every run

- **Status:** Accepted. Amended by [ADR-0079](0079-deploy-progress-while-a-release-is-applied.md): a second textfile publishes the progress of a deploy while it runs, `deploy-progress.prom` in [ADR-0087](0087-deploy-progress-textfile.md)
- **Date:** 2026-11-29
- **Extends:** [ADR-0005](0005-deploy-observability.md), which lists the four metrics the agent publishes through Alloy without naming them or saying when they are written

## Decision

| Topic | Decision |
|-------|----------|
| Where | The file **`deploy.prom`** in the Alloy textfile directory, `/var/lib/alloy/textfile` by default, set by `--textfile-dir`. The agent writes `.deploy.prom.tmp` and renames it, so Alloy never reads half a file |
| When | At the end of **every** run, whatever its outcome, after its exit status is known. A run stopped by a signal or killed writes nothing |
| `deploy_deployed_version_info{version="v0.2.0"} 1` | The tag in `deployed-version`. Absent when nothing is deployed yet or the file cannot be read |
| `deploy_pending_version_info{version="v1.0.0"} 1` | The tag in `pending-version`. Absent when no release is held or the file cannot be read |
| `deploy_last_exit_code` | The exit status of the run: `0` or `1` |
| `deploy_last_success_timestamp_seconds` | The Unix time at which the last run that exited `0` ended, kept in the file **`last-success`** of the state directory. A failing run publishes the previous value. Absent until the first run that exits `0` |
| A file that cannot be written | The run reports it on stderr and exits `1`; Alloy keeps serving the previous `deploy.prom` |

## Context

Prometheus, not the agent, alerts on a failed deploy, on a stale agent and on version drift ([ADR-0005](0005-deploy-observability.md)). It needs the agent's state on the Alloy endpoint of the `control` LXC ([platform.md](../architecture/deployment.md#grafana-alloy)), which serves every `*.prom` file of its textfile directory.

## Reasoning

| Option | Verdict |
|--------|---------|
| One file rewritten whole at the end of the run | **Chosen.** Alloy always serves one consistent set, and every run, a failed one too, refreshes it |
| One file per metric | Two files can disagree for a scrape, for example a new exit code next to an old version |
| Versions as labels of an `_info` gauge set to `1` | **Chosen.** The usual Prometheus form for a value that is text. Prometheus compares the label with the latest release for the drift alert |
| "Last success" is any run that exits `0` | **Chosen.** A run with nothing to deploy also exits `0`, so a healthy agent refreshes it every 5 minutes ([ADR-0021](0021-agent-polling-and-health-check.md)) and a stale value means the agent stopped running or keeps failing |
| "Last success" is the last deploy | Would go stale for weeks between releases, so it could not tell a dead agent from a quiet one |
| Read the previous timestamp back from `deploy.prom` | The metrics file is output, not state; `last-success` sits next to the other records ([ADR-0039](0039-deployed-version-record.md)) |

## Consequences

- Only `root` can write the textfile directory, so the agent runs as `root`, as the unit of [#30](https://github.com/JSisques/homelab/issues/30) must set.
- A run stopped by `SIGTERM` or `SIGKILL` leaves the previous `deploy.prom`; its `deploy_last_success_timestamp_seconds` then ages, which the stale-agent alert catches.
- Losing `last-success`, for example when the `control` LXC is rebuilt, only removes the timestamp until the next run that exits `0`.
