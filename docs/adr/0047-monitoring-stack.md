---
title: "ADR-0047: The monitoring stack runs in one LXC, with Grafana Alloy as the only collector"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0047: The monitoring stack runs in one LXC, with Grafana Alloy as the only collector

- **Status:** Accepted
- **Date:** 2026-11-29
- **Extends:** [ADR-0005](0005-deploy-observability.md), which sets what is alerted and through which channel without naming the components or the dead man's switch provider

## Decision

| Topic | Decision |
|-------|----------|
| Components | Prometheus, Alertmanager, Grafana, Loki and the blackbox exporter |
| Collector | **Grafana Alloy**, already in every LXC ([platform.md](../architecture/deployment.md#grafana-alloy)), is the only collector. There is no separate otel-collector: Alloy is a distribution of the OpenTelemetry Collector and receives OTLP when an application needs it |
| Traces | **No Tempo for now.** It is added with the first self-developed application that needs metrics, logs or traces of its own. Alloy then receives its OTLP and forwards traces to Tempo |
| Availability checks | The **blackbox exporter**, with its checks in Git next to each domain's alert rules ([ADR-0003](0003-repository-layout-by-domain.md)). Its failures alert through Alertmanager like everything else. No uptime-kuma |
| Logs | Docker in every LXC writes container logs to the systemd journal (log driver `journald`). Alloy reads only the journal, as a member of the `systemd-journal` group, and ships it to Loki. Alloy has no access to the Docker socket |
| Alert channel | Telegram, as in ADR-0005. Alertmanager sends to it directly |
| Dead man's switch | **Healthchecks.io**, free plan. Prometheus has an always-firing `Watchdog` alert, and Alertmanager sends it to the Healthchecks.io ping URL through a webhook receiver at a fixed repeat interval. When the pings stop, Healthchecks.io alerts on Telegram, without going through the homelab. The ping URL is a secret of the `monitoring` LXC ([ADR-0034](0034-per-lxc-secrets.md)) |
| LXC | One LXC, `monitoring`: CT `202`, `192.168.0.202` ([ADR-0022](0022-ip-addressing-plan.md)), 2 cores, 4 GB of memory, 32 GB of disk. Every service runs in Docker Compose with its own CPU and memory limits ([ADR-0002](0002-lxc-grouping-rule.md)) |
| Retention | 30 days, for Prometheus metrics and for Loki logs, on the disk of the `monitoring` LXC |
| Backups | None for metrics and logs: losing them is accepted, since they are history, not state. Dashboards, alert rules and checks are in Git and are rebuilt by a deploy |
| Portainer | **Dropped.** Container state is seen in Grafana and Loki |

## Context

The `monitoring` release comes right after `control` and `platform` ([ADR-0012](0012-rollout-order.md)). The catalog listed seven components ([domains.md](../architecture/c4-containers.md)) with no decision behind them, and the dead man's switch provider and Portainer were open.

## Consequences

- One agent in every LXC for metrics, logs and, later, traces.
- `platform` changes: Docker's `daemon.json` sets the `journald` log driver, and Alloy joins `systemd-journal` and gains a pipeline to Loki. `docker logs` keeps working with the `journald` driver.
- Nothing stores traces until a self-developed application arrives.
- The blackbox checks and the alert rules are reviewed in pull requests like any other code. There is no status page; availability is a Grafana dashboard.
- Alertmanager runs in the same LXC as Prometheus. If that LXC fails, the `Watchdog` pings stop and Healthchecks.io alerts.
- The free Healthchecks.io plan has no WhatsApp or SMS. Telegram is the only channel.
- 32 GB and 30 days are an estimate for a few LXC. Disk usage is watched by the same Prometheus, and the size is raised in `monitoring/lxc.yaml` if it is not enough.
- Containers can only be changed through Git ([ADR-0001](0001-single-deployment-path.md)).

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| A separate otel-collector | Two components doing the same job |
| Tempo in this release | A service with no data to store |
| uptime-kuma | Its checks are created by clicking and live in its database, not in Git, and it has its own notifications next to Alertmanager |
| Alloy reads the Docker socket (`loki.source.docker`) | Access to the Docker socket is the same as root in the LXC |
| Only the journal, no container logs | The logs of every containerised service would stay inside its LXC |
| Alerts on WhatsApp | Alertmanager has no WhatsApp receiver, so a bridge would be needed. The official Meta API needs a Business account and approved templates for messages outside a 24-hour window, CallMeBot is unofficial, and WhatsApp on Healthchecks.io needs the Business plan ($20 a month) |
| Better Stack or Cronitor for the dead man's switch | Smaller free plans, and they cannot be self-hosted if the plan changes. Healthchecks.io is open source |
| 90 days of retention | Not needed today. The owner chose 30 days |
| Alertmanager in its own LXC | One more LXC and IP for a failure the dead man's switch already covers |
| Keep Portainer | Changes clicked into containers drift from Git |
