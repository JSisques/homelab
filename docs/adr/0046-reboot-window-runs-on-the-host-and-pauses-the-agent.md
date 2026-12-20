---
title: "ADR-0046: The reboot window runs on the host, pauses the agent, and publishes its metric through the control LXC"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0046: The reboot window runs on the host, pauses the agent, and publishes its metric through the control LXC

- **Status:** Accepted (metric decision superseded by [ADR-0048](0048-alloy-on-the-host-serves-host-reboot-required.md))
- **Date:** 2026-11-29
- **Extends:** [ADR-0016](0016-host-reboot-maintenance-window.md), which sets the window and its two conditions without saying how they are checked or where the metric is published, and [ADR-0042](0042-deploy-lock-and-apply-steps.md), which defines the deploy lock it reads

## Decision

| Topic | Decision |
|-------|----------|
| Where it runs | On the Proxmox host: the script `/usr/local/sbin/maintenance-reboot`, its two timers and their services, installed by `platform/host/host.yaml` |
| Reboot required | While **`/run/reboot-required`** exists. Proxmox's `proxmox-kernel-helper` writes it, with the package in `/run/reboot-required.pkgs`, after installing a kernel other than the running one. `/run` is emptied at every boot |
| Metric | `host_reboot_required`, `1` or `0`, in the file **`host.prom`** of the Alloy textfile directory of the **control LXC**, written with `pct exec` through a temporary file it renames. Every 15 minutes (`host-reboot-required.timer`), and at the start of every window |
| Window | `maintenance-reboot.timer`, `OnCalendar=Sat *-*-* 04:00:00`, host time (`Europe/Madrid`), not `Persistent`: a window missed while the host was off is not caught up |
| No deploy running | When CT `201` is running: stop `deploy-agent.timer` in it, then check that `/run/deploy-agent/deploy.lock` is absent **and** the `ActiveState` of `deploy-agent.service` is `inactive` or `failed`. A oneshot run is `activating` while it runs, so `systemctl is-active`, which accepts only `active`, would miss it. If both hold, reboot; the timer starts again at the next boot. Otherwise start the timer again and skip until the next Saturday. When CT `201` is stopped, no deploy can run, and the host reboots |
| Any check that fails | No reboot: the run reports it on stderr, starts the timer again if it stopped it, and exits `1` |

## Context

ADR-0016 reboots the host only when an update needs it and no deploy runs, and exposes "reboot required" as a metric. The deploy runs in the control LXC, the reboot on the host, and the host has no Alloy of its own.

## Reasoning

| Option | Verdict |
|--------|---------|
| The host runs the window, and reads the lock with `pct exec` | **Chosen.** Only the host can reboot itself, and `pct exec` already reaches the LXC without SSH ([ADR-0038](0038-ansible-reaches-lxc-through-the-host.md)) |
| The agent reboots the host after a deploy | Ties reboots to releases, and the agent would reboot the host it is running on ([ADR-0016](0016-host-reboot-maintenance-window.md)) |

| No deploy running | Verdict |
|-------------------|---------|
| Pause `deploy-agent.timer`, then read the lock and the service | **Chosen.** With the timer stopped, no run can start between the check and the reboot. The service counts too: the timer fires at 04:00 like the window, and a run that started but has not taken the lock yet could still deploy |
| Read the lock alone | A run starting in the second between the check and the reboot would be cut off mid-deploy |
| Wait for the deploy to end, then reboot | A deploy takes minutes, but its health check can take 10 more; a later reboot is still in the window by name only. Skipping keeps 04:00 the only reboot time |

| Metric | Verdict |
|--------|---------|
| A textfile in the control LXC | **Chosen.** Its Alloy is already scraped, and the agent's metrics are there ([ADR-0044](0044-deploy-metrics-file.md)) |
| Alloy on the host | A second Alloy to install and configure for one metric |
| `/run/reboot-required` | **Chosen.** The convention `update-notifier` and `unattended-upgrades` use, written by Proxmox itself |
| Compare the running kernel with the newest installed | Wrong when an older kernel is pinned on purpose with `proxmox-boot-tool kernel pin` |

## Consequences

- A deploy running at 04:00 on Saturday postpones the reboot by a week. Prometheus sees `host_reboot_required 1` meanwhile.
- `host_reboot_required` is served by the control LXC's endpoint, so it is labelled as the control LXC's metric, not the host's. While CT `201` is stopped it is not updated, and the timer's runs fail. Alloy on the host, planned for the `monitoring` release ([#68](https://github.com/JSisques/homelab/issues/68)), moves it there; a new ADR then supersedes this metric decision.
- Only kernel packages set the flag. An update of another package that needs a reboot, such as a new `systemd`, waits for the next kernel.
- A reboot that leaves the host down stops the heartbeats, and the external dead man's switch alerts ([ADR-0005](0005-deploy-observability.md)).
