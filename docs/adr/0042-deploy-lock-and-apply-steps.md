---
title: "ADR-0042: The agent applies a release behind a lock file, with fixed steps and playbooks"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0042: The agent applies a release behind a lock file, with fixed steps and playbooks

- **Status:** Accepted
- **Date:** 2026-11-29
- **Extends:** [ADR-0016](0016-host-reboot-maintenance-window.md), which needs to know whether a deploy is running, and [ADR-0024](0024-plan-guard-before-apply.md), which orders the plan guard without naming the commands or playbooks

## Decision

| Topic | Decision |
|-------|----------|
| Deploy lock | The file **`/run/deploy-agent/deploy.lock`** in the `control` LXC, holding the tag being deployed. The agent creates it exclusively before the checkout and removes it when the deploy ends, whether it succeeded or failed. Set by `--lock-file` |
| Lock directory under systemd | The unit that runs the agent ([#30](https://github.com/JSisques/homelab/issues/30)) sets `RuntimeDirectory=deploy-agent` and leaves `RuntimeDirectoryPreserve=` at its default, `no`. systemd then removes `/run/deploy-agent`, and the lock with it, whenever the unit stops, even after `SIGKILL` |
| Lock already present | The agent does not deploy, reports it on stderr, exits `1`, and leaves the file in place |
| Steps, in the clone | `git checkout --detach refs/tags/<tag>`, `tofu init -input=false -lockfile=readonly`, `tofu plan -input=false -out=<state dir>/release.tfplan`, `tofu show -json` of that plan, `tofu apply -input=false` of that plan, `ansible-galaxy collection install -r platform/requirements.yaml`, then each playbook. The saved plan is removed once applied or refused |
| Destroy or replace | Any resource change whose actions include `delete`. The plan is not applied, and the tag is appended to `failed-versions` ([ADR-0041](0041-failed-versions-record.md)) |
| Playbooks | `platform/host/host.yaml` with `platform/host/inventory.yaml`, then `platform/base.yaml` with every `<domain>/lxc.yaml`. Each runs first with `--check --diff`, whose failure is reported and does not block ([ADR-0024](0024-plan-guard-before-apply.md)) |
| Not run | `platform/host/network.yaml`: it cuts the network of the host and of the agent itself, so the owner applies it by hand ([platform.md](../operations/local-setup.md#proxmox-host-network-bridge)) |
| Any other failing step | The deploy stops at that step, is reported on stderr with its exit status, and exits `1`. The version is **not** marked as failed: the next run tries it again |
| Deployed version | Written to `deployed-version` ([ADR-0039](0039-deployed-version-record.md)) after the last playbook succeeds, while the lock is still held |

## Context

The host reboot window must not reboot during a deploy ([ADR-0016](0016-host-reboot-maintenance-window.md)), so a deploy has to be visible from outside the agent. ADR-0024 orders the plan guard but leaves open the commands, the playbooks the agent runs, and what happens when a step other than the plan guard fails.

## Reasoning

| Lock | Verdict |
|------|---------|
| A file in `/run` | **Chosen.** Anything can test it with `test -e`. `/run` is emptied at every boot, so a deploy cut off by a power loss or a host reboot leaves no lock behind |
| A file in the state directory | The same check, but a power loss mid-deploy leaves a lock that blocks every later deploy until it is removed by hand |
| An `flock` on a file | Released by the kernel even after `kill -9`, but the file exists while nobody holds it, so `test -e` no longer answers the question; every reader needs `flock` |

| Failing step other than the plan guard | Verdict |
|----------------------------------------|---------|
| Report, exit `1`, try again next run | **Chosen.** Most of these failures are transient: the state bucket, the Proxmox API, the network. OpenTofu and Ansible are idempotent, so a retry repeats only what is missing. Every failed run reaches the owner through the deploy metrics ([ADR-0005](0005-deploy-observability.md)) |
| Mark the version as failed | A network blip would need a new release to recover |

## Consequences

- A deploy stopped with `SIGTERM`, as `systemctl stop` or a systemd timeout does, removes the lock as it exits.
- Under systemd, a deploy killed with `SIGKILL`, by `kill -9` or the out-of-memory killer, leaves no lock either: the unit stops, and systemd removes its runtime directory ([`systemd.exec`](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html), `RuntimeDirectory=`). A `RuntimeDirectoryPreserve=yes` or `restart` would keep the lock and break this.
- Only a run started by hand, outside systemd, and killed with `SIGKILL` without a reboot leaves the lock in place. Every later run reports it and exits `1` until the owner checks that nothing runs and removes the file: `rm /run/deploy-agent/deploy.lock`.
- A release whose apply fails deterministically is tried on every run until a fix is released, and each run fails visibly.
- An intended destroy or replace is applied by the owner by hand, as ADR-0024 already says; the agent then sees a plan without destruction.
