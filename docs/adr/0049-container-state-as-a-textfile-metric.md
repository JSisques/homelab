---
title: "ADR-0049: A timer in every LXC publishes container state as a textfile metric"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0049: A timer in every LXC publishes container state as a textfile metric

- **Status:** Accepted
- **Date:** 2026-11-30
- **Extends:** [ADR-0047](0047-monitoring-stack.md), which keeps the Docker socket away from Alloy without saying where container state comes from, and [ADR-0021](0021-agent-polling-and-health-check.md), which leaves a container that fails after a deploy to monitoring

## Decision

| Topic | Decision |
|-------|----------|
| Where it runs | A systemd timer and service in every LXC, installed by the platform base role. The service runs as `root`, reads `docker ps -a`, and writes **`containers.prom`** to the Alloy textfile directory ([platform.md](../architecture/deployment.md#grafana-alloy)) through a temporary file it renames |
| How often | Every **minute** |
| Metrics | Per container, labelled with its name: whether it is running (`1` or `0`), its restart count, and whether its health check passes (`1` or `0`, only for an image that defines one) |
| Alloy | Serves the file like any other textfile. It still has no access to the Docker socket |

## Context

ADR-0021 and ADR-0043 leave a container that fails after a deploy to monitoring. Alloy does not see container state, and cAdvisor needs the Docker socket, which ADR-0047 rejected because access to it is the same as root in the LXC.

## Consequences

- The same pattern as `deploy.prom` ([ADR-0044](0044-deploy-metrics-file.md)) and `host.prom` ([ADR-0046](0046-reboot-window-runs-on-the-host-and-pauses-the-agent.md)): a root process writes a textfile, Alloy serves it.
- A container stopped or restarting is seen within a minute plus the scrape interval.
- No CPU or memory per container. The LXC's own metrics cover them, since services are grouped by domain ([ADR-0002](0002-lxc-grouping-rule.md)).
- A container that was never created is not in the file. A deploy that fails to create it already fails at `docker compose up` or at the health check ([ADR-0043](0043-health-check-of-changed-containers.md)).
- One small script to maintain in `platform`.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| A read-only Docker socket proxy read by Alloy or cAdvisor | One more container in every LXC, and a new surface to secure, for per-container CPU and memory that are not needed |
| Alerts from Docker events in Loki | dockerd does not log those events reliably in the journal, and a container that never starts produces nothing |
