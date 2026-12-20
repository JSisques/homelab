---
title: "ADR-0087: The agent writes its progress to deploy-progress.prom at every step of a deploy"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0087: The agent writes its progress to deploy-progress.prom at every step of a deploy

- **Status:** Accepted. Amended by [ADR-0088](0088-deploy-progress-per-lxc.md)
- **Date:** 2026-12-04
- **Amends:** [ADR-0044](0044-deploy-metrics-file.md), whose single file is written only when a run ends. Implements the first row of [ADR-0079](0079-deploy-progress-while-a-release-is-applied.md) ([#225](https://github.com/JSisques/homelab/issues/225))

## Decision

| Topic | Decision |
|-------|----------|
| Where | The file **`deploy-progress.prom`**, next to `deploy.prom` in the Alloy textfile directory. It is written as `deploy.prom` is: through `.deploy-progress.prom.tmp`, renamed |
| When | At the start of every step of a deploy, and at the end of every run, whatever its outcome. A run that ends because systemd stopped it with `SIGTERM` writes it too. A run that ends while another deploy holds the lock leaves it alone: it is that deploy's |
| Steps | `checkout`, `agent` (the start of the agent of the release, [ADR-0055](0055-agent-applies-a-release-with-its-own-code.md)), `snapshot`, `tofu init`, `tofu plan`, `plan guard`, `tofu apply`, `collections`, `host.yaml check`, `host.yaml`, `base.yaml check`, `base.yaml`, `services.yaml check`, `services.yaml`, `health check`. Each `check` step is the playbook's `--check --diff` run |
| `deploy_in_progress` | `1` from the checkout to the end of the deploy, `0` otherwise |
| `deploy_in_progress_version_info{version="v0.4.0"} 1` | The release being applied. Absent when no deploy runs |
| `deploy_in_progress_start_timestamp_seconds` | When the deploy started: the start of its `checkout` step, in Unix seconds. Absent when no deploy runs |
| `deploy_in_progress_step_info{step="base.yaml"} 1` | The current step. Absent when no deploy runs |
| `deploy_in_progress_step_start_timestamp_seconds` | When the current step started, in Unix seconds. Absent when no deploy runs |
| `deploy_last_deploy_step_duration_seconds{step="base.yaml"}` | How long each step of the last deploy that succeeded took, in seconds. Absent before the first one |
| `deploy_last_deploy_duration_seconds` | How long that deploy took: the sum of its steps. Absent before the first one |
| State | While a deploy runs, the file **`deploy-steps`** in the state directory holds its version and the start of each step so far; the agent of the release reads it and carries on the run. Once the release is recorded as deployed, its step durations go to **`last-deploy-steps`**. A failed or stopped deploy leaves `last-deploy-steps` as it was |
| A file that cannot be written | The agent reports it on stderr, `cannot write the progress to <directory>: <reason>`, and goes on: the progress never changes a run's outcome or exit status |

## Context

`deploy.prom` keeps the values of the last finished run, which the deploy alerts read, so it cannot carry the progress ([ADR-0079](0079-deploy-progress-while-a-release-is-applied.md)). The `Deploy agent` dashboard needs the version, the start, the current step and an estimate of the end while a release is applied ([#227](https://github.com/JSisques/homelab/issues/227)).

## Reasoning

| Option | Verdict |
|--------|---------|
| A second file, rewritten whole at each step | **Chosen.** One consistent set per scrape, as [ADR-0044](0044-deploy-metrics-file.md) chose for `deploy.prom` |
| Steps as the label of an `_info` gauge | **Chosen.** A Grafana state timeline draws each step as one band |
| The steps of the run in a state file | **Chosen.** The agent of the release is a new process, which must know when the run and its steps started. Reading them back from the `.prom` file would make output into state, which [ADR-0044](0044-deploy-metrics-file.md) refuses |
| Durations only from a deploy that succeeded | **Chosen.** A deploy that fails stops partway through, and its steps would make the next estimate too short |
| The agent computes the estimated end | Rejected: the dashboard can compute it from the durations, and a change to the estimate then needs no release of the agent |

## Consequences

- The first release with this code is started by an agent without it, which writes no `checkout` or `agent` step: its run starts at `snapshot`, and its durations miss those two steps.
- A run killed with `SIGKILL` under systemd leaves `deploy_in_progress 1` until the next run, at most 5 minutes later, writes it as `0`. Run by hand, its lock stays, and so does the progress, until the lock is removed.
- A later release whose code lacks the progress, such as one that reverts it, leaves `deploy_in_progress 1` from its `agent` step on, since its agent never writes the file again: the file must then be removed by hand.
- A step that runs for a long time, such as `base.yaml`, shows no progress inside it; which LXC it has reached is [#226](https://github.com/JSisques/homelab/issues/226), decided in [ADR-0088](0088-deploy-progress-per-lxc.md).
