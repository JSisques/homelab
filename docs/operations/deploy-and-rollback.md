---
title: Deploy and rollback
owner: TBD
sources:
  - control/**
  - platform/host/**
  - scripts/bootstrap.sh
verified: 36a6566
status: current
---

# Deploy and rollback

## Life of a change

```mermaid
flowchart TD
  A["PR squash-merged to main"] --> B["release-please opens a release PR"]
  B --> C["Merge the release PR<br/>tag vX.Y.Z"]
  C --> D["Agent polls GitHub every 5 minutes<br/>and sees the new tag"]
  D --> E{"Major greater than<br/>DEPLOY_MAX_MAJOR?"}
  E -- "yes" --> F["Stop and alert"]
  F --> G["Owner performs the manual steps<br/>from the release notes<br/>and raises DEPLOY_MAX_MAJOR"]
  G --> D
  E -- "no" --> H{"Version marked<br/>as failed?"}
  H -- "yes" --> I["Skip it"]
  H -- "no" --> J["OpenTofu + Ansible<br/>behind the plan guard and the deploy lock"]
  J --> K{"Changed containers healthy<br/>within 10 minutes?"}
  K -- "yes" --> L["Publish the deployed<br/>version as a metric"]
  K -- "no" --> M["Mark the version as failed<br/>do not retry, alert"]
  M --> N["Owner: git revert or fix"]
  N --> A
```

| Step | Decision |
|------|----------|
| Deployment model | Pull ([ADR-0004](../adr/0004-pull-based-deployment.md)), by a Python agent on a systemd timer ([ADR-0020](../adr/0020-deploy-agent-in-python.md)) |
| Versioning and the major gate | [ADR-0008](../adr/0008-release-versioning.md), [ADR-0013](../adr/0013-first-version-and-pre-1-0-behaviour.md) |
| Applying a release | Plan guard ([ADR-0024](../adr/0024-plan-guard-before-apply.md)), deploy lock and steps ([ADR-0042](../adr/0042-deploy-lock-and-apply-steps.md)) |
| Undoing a change | Roll forward ([ADR-0009](../adr/0009-roll-forward.md)) |
| Proposing updates | Renovate ([ADR-0014](../adr/0014-dependency-updates-with-renovate.md)) |

## Rebuilding from nothing

What describes the infrastructure never lives inside it.

| Asset | Lives in | Recovery |
|-------|----------|----------|
| Code and configuration | GitHub | `git clone` |
| Secrets (`.env`) | Control LXC, NAS copy, encrypted offsite copy. Each LXC receives only the keys it declares | [ADR-0006](../adr/0006-secrets-management.md), [ADR-0034](../adr/0034-per-lxc-secrets.md) |
| OpenTofu state | AWS S3, versioned and encrypted client-side | [ADR-0007](../adr/0007-encrypted-remote-state.md), [ADR-0018](../adr/0018-state-bucket-on-aws-s3.md) |

```mermaid
flowchart TD
  ENV[".env restored<br/>from the locked note"]
  STATE["OpenTofu state<br/>in AWS S3"]
  A["Empty server"] --> B["Boot the Proxmox ISO<br/>with the embedded answer.toml"]
  B --> C["Unattended installation"]
  C --> D["Ansible configures the host<br/>repositories, NAS, bridge, iGPU"]
  D --> E["bootstrap.sh<br/>OpenTofu creates only the control LXC"]
  E --> F["Install the deploy agent"]
  F --> G["The agent applies the latest release"]
  ENV -.-> B
  ENV -.-> D
  ENV -.-> E
  STATE -.-> E
```

Details: [ADR-0011](../adr/0011-greenfield-bootstrap.md), [ADR-0015](../adr/0015-automated-proxmox-host.md). The installation is done with the commands in [Install the host](local-setup.md#install-the-host).

## Host maintenance

Host updates reboot only in a fixed window, Saturday at 04:00, when needed and with no deploy running ([ADR-0016](../adr/0016-host-reboot-maintenance-window.md)). Host network changes are breaking changes and are applied by hand with console access.

## Host reboot window

The host installs updates without rebooting, and reboots only on **Saturday at 04:00**, only if an update requires it, and never while a deploy runs ([ADR-0016](../adr/0016-host-reboot-maintenance-window.md), [ADR-0046](../adr/0046-reboot-window-runs-on-the-host-and-pauses-the-agent.md), [ADR-0048](../adr/0048-alloy-on-the-host-serves-host-reboot-required.md)). [Configure the host](local-setup.md#configure-the-host) installs it, and the deploy agent keeps it up to date with every release that changes it.

| File on the host | From | Contents |
|------------------|------|----------|
| `/usr/local/sbin/maintenance-reboot` | [`maintenance-reboot.sh`](../../platform/host/files/maintenance-reboot.sh) | `maintenance-reboot metric` publishes the metric; `maintenance-reboot reboot` publishes it, then runs the window |
| `maintenance-reboot.timer`, `.service` | [`platform/host/files/`](../../platform/host/files) | `OnCalendar=Sat *-*-* 04:00:00`, host time, `Europe/Madrid`. A window missed while the host was off is not caught up |
| `host-reboot-required.timer`, `.service` | [`platform/host/files/`](../../platform/host/files) | `OnCalendar=*:0/15`: the metric every 15 minutes |

| Rule | Value |
|------|-------|
| Reboot required | While `/run/reboot-required` exists. Proxmox writes it after installing a kernel other than the running one, and names the package in `/run/reboot-required.pkgs`. `/run` is emptied at every boot. Other packages never set it |
| Metric | `host_reboot_required`, `1` or `0`, in `host.prom` in the [textfile directory](../architecture/deployment.md#grafana-alloy) of the host's own Alloy, served on `192.168.0.200:12345`. It does not depend on CT `201`, and keeps updating while it is stopped |
| Deploy running | The [deploy lock](../features/deploy-agent/operations.md#deploy-lock) exists, or the `ActiveState` of `deploy-agent.service` is anything but `inactive` or `failed`, in CT `201`. A oneshot run is `activating`, not `active`, while it runs, which is why `systemctl is-active` is not used. `deploy-agent.timer` is stopped before the check, so no deploy can start before the reboot; the timer fires at 04:00 too, so a run started at that instant counts as running |

```mermaid
flowchart TD
  A["Saturday 04:00"] --> B{"/run/reboot-required?"}
  B -- "no" --> N["No reboot"]
  B -- "yes" --> C{"CT 201 running?"}
  C -- "no" --> R["Reboot"]
  C -- "yes" --> D["Stop deploy-agent.timer"]
  D --> E{"Deploy lock, or<br/>deploy-agent.service running?"}
  E -- "no" --> R
  E -- "yes" --> F["Start the timer again<br/>no reboot until next Saturday"]
```

| Situation | Journal of `maintenance-reboot.service` | Exit status |
|-----------|----------------------------------------|-------------|
| No reboot required | `maintenance-reboot: no reboot required` | `0` |
| A deploy runs | `maintenance-reboot: reboot required but skipped: a deploy is running (locked); next window next Saturday`, or `(running)` before the run takes the lock | `0` |
| Required, no deploy | `maintenance-reboot: rebooting: proxmox-kernel-7.0.15-1-pve`, then the host reboots. `deploy-agent.timer` starts again with CT `201` | `0` |
| CT `201` cannot be read, or the timer cannot be stopped, or the lock cannot be checked | `maintenance-reboot: reboot required but not done: <reason>`. No reboot, and the timer is started again | `1` |
| `host.prom` cannot be written, for example when the textfile directory is missing | The shell's own error, such as `cannot create /var/lib/alloy/textfile/.host.prom.tmp: Directory nonexistent`, then `maintenance-reboot: cannot write /var/lib/alloy/textfile/host.prom`. In the window, the reboot decision goes on | `1` for `metric` |

### Check the acceptance criteria

On the host, as `root`. The timers, and the metric:

```bash
systemctl list-timers maintenance-reboot.timer host-reboot-required.timer   # NEXT: Sat ... 04:00:00, and the next quarter hour
systemctl start host-reboot-required.service
curl -fs http://192.168.0.200:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep '^host_reboot_required'   # 0, or 1 after a kernel update
pct exec 201 -- ls /var/lib/alloy/textfile   # deploy.prom only: no host.prom in the control LXC
```

No reboot when none is required. Run the window now, only if `/run/reboot-required` is absent; it prints `no reboot required`:

```bash
test -e /run/reboot-required && echo "a reboot is required: not running the window" || {
  systemctl start maintenance-reboot.service; journalctl -u maintenance-reboot.service -n 1 -o cat; }
```

No reboot while the deploy lock is held, without rebooting even if the logic is wrong: run the script with a flag and a lock of its own, and a `systemctl` that only prints. It prints `skipped: a deploy is running (locked)`, never `fake reboot`:

```bash
dir=$(mktemp -d); touch "$dir/reboot-required"
printf '#!/bin/sh\necho "fake $*"\n' > "$dir/systemctl"; chmod +x "$dir/systemctl"
pct exec 201 -- sh -c 'echo test > /tmp/deploy.lock'
PATH="$dir:$PATH" REBOOT_REQUIRED_FILE="$dir/reboot-required" DEPLOY_LOCK=/tmp/deploy.lock /usr/local/sbin/maintenance-reboot reboot
pct exec 201 -- rm /tmp/deploy.lock; rm -r "$dir"
pct exec 201 -- systemctl is-active deploy-agent.timer   # active: started again
systemctl start host-reboot-required.service             # the metric back to the real flag
```

The tests run the script with `pct` and `systemctl` replaced by fakes, in [`control/agent/tests/test_maintenance_reboot.py`](../../control/agent/tests/test_maintenance_reboot.py), as part of the `Python` CI check.
