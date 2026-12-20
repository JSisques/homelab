---
title: "ADR-0048: The Proxmox host runs Alloy, which serves the host's metrics and `host_reboot_required`"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0048: The Proxmox host runs Alloy, which serves the host's metrics and `host_reboot_required`

- **Status:** Accepted
- **Date:** 2026-11-29
- **Supersedes:** the **Metric** decision of [ADR-0046](0046-reboot-window-runs-on-the-host-and-pauses-the-agent.md). The rest of ADR-0046 stands
- **Extends:** [ADR-0005](0005-deploy-observability.md), which puts Alloy on every machine without naming the host

## Decision

| Topic | Decision |
|-------|----------|
| Alloy on the host | The Proxmox host runs Grafana Alloy, installed by `platform/host/host.yaml` |
| Same settings as every LXC | One Ansible role, `platform/roles/alloy`, applied by the platform base role to every LXC and by `host.yaml` to the host: the Grafana repository, the `alloy` package, the same `config.alloy`, endpoint on port `12345` on every address, textfile directory `/var/lib/alloy/textfile`, support bundle and usage reporting turned off |
| Endpoint | `http://192.168.0.200:12345/api/v0/component/prometheus.exporter.unix.system/metrics`: the system metrics of the physical machine, its disks, total memory and CPU |
| Metric | `host_reboot_required`, `1` or `0`, in the file **`host.prom`** of the **host's** textfile directory, written by `maintenance-reboot` directly, through a temporary file it renames. Same schedule as ADR-0046: every 15 minutes, and at the start of every window |
| The old file | `host.yaml` removes `host.prom` from the textfile directory of the control LXC, CT `201`, when it runs and CT `201` is running |

## Context

ADR-0046 wrote `host_reboot_required` into the control LXC with `pct exec`, because the host had no Alloy. As a result, the metric was labelled as the control LXC's, stopped updating while CT `201` was stopped, and nothing exposed the metrics of the physical machine: the system metrics of each LXC describe only that container. The `monitoring` release needs the host's metrics, which ADR-0046 already pointed to ([#68](https://github.com/JSisques/homelab/issues/68)).

## Consequences

- `host_reboot_required` carries the host's address, and keeps updating while CT `201` is stopped. Only the deploy check of the reboot window still goes through `pct exec`.
- One Alloy more to keep up to date: `host.yaml`'s package updates upgrade it, like every other host package.
- Port `12345` of the host serves the Alloy debugging interface with no authentication, as on every LXC. It is reachable only from the LAN and the VPN ([ADR-0010](0010-vpn-only-access.md)), and no secret goes in the configuration.
- The first release with this change fails the agent's `--check --diff` run of `host.yaml`: check mode adds no repository, so the `alloy` package is not found. The check run only informs ([control.md](../features/deploy-agent/operations.md)), and the real run installs it.
- While CT `201` is stopped at that run, its old `host.prom` stays there, and Prometheus would read two `host_reboot_required` series. The next run of `host.yaml` removes it.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Apply the platform base role to the host | It also installs Docker, and is written for LXC: it checks the container's Debian and installs Python with `pct exec` |
| Copy the Alloy tasks into `host.yaml` | Two copies of the same settings would drift; one role keeps the host and every LXC equal |
| Keep the metric in the control LXC | Mislabelled, and stale while CT `201` is stopped (ADR-0046, Consequences) |
| `node_exporter` on the host | A second exporter to run and configure, next to the Alloy every LXC already uses (ADR-0005) |
