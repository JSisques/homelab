---
title: "ADR-0045: Ansible installs the agent, which runs from its own clone on a 5-minute timer"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0045: Ansible installs the agent, which runs from its own clone on a 5-minute timer

- **Status:** Accepted
- **Date:** 2026-11-29
- **Extends:** [ADR-0020](0020-deploy-agent-in-python.md), which runs the agent on a systemd timer without saying how it is installed, and [ADR-0021](0021-agent-polling-and-health-check.md), which sets the 5-minute interval

## Decision

| Topic | Decision |
|-------|----------|
| Installer | The playbook **`control/agent.yaml`**, run with `platform/host/inventory.yaml` and `control/lxc.yaml` after `platform/base.yaml`. It reaches the `control` LXC through the host ([ADR-0038](0038-ansible-reaches-lxc-through-the-host.md)). The agent itself never runs it |
| Tools | `git`, `ansible-core`, `python3-paramiko` and `sshpass` from Debian, and `tofu` from the OpenTofu apt repository, whose two keys are checked against pinned SHA-256 checksums. None is pinned to a version: the base role's package updates upgrade them, like Docker and Alloy |
| Code | The agent runs from **its own clone**, `/opt/homelab`, through `PYTHONPATH=/opt/homelab/control/agent/src`. The clone is made once from `main` and never updated by the playbook; the agent checks out each release tag in it |
| `.env` | Copied from the machine that runs the playbook to **`/etc/deploy-agent/.env`**, mode `0600`, in a directory only `root` can enter ([ADR-0006](0006-secrets-management.md)) |
| Host key | The host's ed25519 key is read from the host itself, over the connection the playbook already trusts, and written to `/root/.ssh/known_hosts` in the LXC |
| Service | `deploy-agent.service`: `Type=oneshot`, `User=root` ([ADR-0044](0044-deploy-metrics-file.md)), `StateDirectory=deploy-agent`, `RuntimeDirectory=deploy-agent` without `RuntimeDirectoryPreserve=` ([ADR-0042](0042-deploy-lock-and-apply-steps.md)), `TimeoutStartSec=1h` |
| Timer | `deploy-agent.timer`: `OnCalendar=*:0/5`, enabled at boot |
| No overlap | systemd starts a oneshot unit only when it is not active. A timer that fires during a run is merged into it; the deploy lock is a second guard for a run started by hand |

## Context

ADR-0020 runs the agent on a systemd timer and ADR-0011 has the bootstrap install it, but neither says what an installed agent is: where its code, tools, `.env` and units live, and how it gets a new version of itself. The agent also reaches every LXC through the host with `proxmox_pct_remote`, which refuses a host whose key is unknown, so a fresh LXC cannot run its first snapshot.

## Reasoning

| Code | Verdict |
|------|---------|
| Run from the clone the agent deploys | **Chosen.** Each release the agent checks out updates the agent for the next run, so a change to the agent ships like any other change. A release always contains the agent |
| Install it with pip into a virtual environment | A new agent would need a reinstall, so someone would have to run the installer after every release that changes it |

| Host key | Verdict |
|----------|---------|
| Read it from the host over the trusted connection | **Chosen.** The key comes from the same host the playbook already authenticated |
| `ssh-keyscan` from the LXC | Trusts whatever answers on the LAN the first time |
| Turn off host key checking | Any machine answering on `192.168.0.200` would receive the root password |

| Timer | Verdict |
|-------|---------|
| `OnCalendar=*:0/5` | **Chosen.** Runs at fixed times that `systemctl list-timers` shows; a run that lasts longer only skips the times it overlaps |
| `OnUnitInactiveSec=5min` | Also never overlaps, but drifts by the length of each run |

## Consequences

- A change to the agent's code reaches the server with the release that contains it. A change to `control/agent.yaml` or to its units does not: the owner runs the playbook again, as [control.md](../features/deploy-agent/operations.md#install-the-agent) shows.
- The agent must stay at `control/agent/src` in every release. The agent never checks out a release older than the deployed one ([ADR-0039](0039-deployed-version-record.md)), so the clone never goes back to a commit without it.
- Changing the `.env` means editing `/etc/deploy-agent/.env` in the LXC, or editing the local copy and running the playbook again, which overwrites the LXC's copy.
- A reinstalled host has a new key. The agent's runs then fail to reach the LXC until the playbook is run again.
- `tofu` and `ansible-core` follow their repositories. The root module still requires OpenTofu `1.10.0` or later, and the `OpenTofu` CI check uses one fixed version.
