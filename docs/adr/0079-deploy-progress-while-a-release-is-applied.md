---
title: "ADR-0079: The deploy agent publishes its progress while it applies a release"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0079: The deploy agent publishes its progress while it applies a release

- **Status:** Accepted. Amends [ADR-0044](0044-deploy-metrics-file.md)
- **Date:** 2026-12-03

## Decision

The agent writes a second textfile, its progress, as well as the end-of-run file of ADR-0044. It is rewritten atomically at every step of a deploy, and set to idle when the run ends, fails or is stopped. The agent of the release ([ADR-0055](0055-agent-applies-a-release-with-its-own-code.md)) keeps writing it after it takes over.

| What | Issue |
|------|-------|
| A deploy in progress and its version, the start of the run, the current step and its start. The steps are the agent's own: check out, start of the agent of the release, `tofu init`, `tofu plan`, plan guard, `tofu apply`, collections, each playbook's `--check --diff` and real run, and the health check. At the end of a deploy, the duration of each step and of the run | [#225](https://github.com/JSisques/homelab/issues/225) |
| For the running playbook, which LXC are done, the one in progress and the total | [#226](https://github.com/JSisques/homelab/issues/226) |
| A `Deploy in progress` row in the `Deploy agent` dashboard: `Idle` or `Deploying <version>`, start, elapsed time, current step, estimated end and percentage from the last deploy's step durations, and a timeline of the steps | [#227](https://github.com/JSisques/homelab/issues/227) |
| A live log panel of the deploy from Loki: the agent's lines, Ansible's `PLAY`, `TASK` and `PLAY RECAP`, and an errors panel; it needs no change to the agent | [#228](https://github.com/JSisques/homelab/issues/228) |
| An alert when a deploy runs past about 50 minutes, below systemd's `TimeoutStartSec=1h` | [#229](https://github.com/JSisques/homelab/issues/229) |

How #226 learns which LXC are done, an Ansible callback or the playbook's output, is decided in its PR.

## Context

The agent writes its metrics only when a run ends (ADR-0044), so while a release is applied the dashboard shows the previous run, and `Last success` turns orange during a healthy deploy. The 0.3 releases took about 38 minutes each, about 30 of them in `platform/base.yaml`, and systemd stops a run at 1 hour. The owner could not tell, without `ssh`, whether a deploy was running, which step it was on, or when it would end (2026-12-03).

## Consequences

- A deploy can be followed from Grafana, and its end estimated.
- The estimate is only as good as the last deploy: a release that changes many LXC takes longer than the one before.
- The agent writes a file per step; on a failed write it logs and goes on, as the end-of-run file does, so the progress never stops a deploy.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Only the live log panel | Says what runs, not how far along or until when |
| Pushing the progress to Prometheus' Pushgateway | One more service, when Alloy already reads the agent's textfiles |
| Making the end-of-run file also carry the progress | Its values must stay those of the last finished run, which the deploy alerts read |
