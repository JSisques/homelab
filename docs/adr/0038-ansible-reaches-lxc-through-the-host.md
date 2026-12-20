---
title: "ADR-0038: Ansible reaches every LXC through the Proxmox host, with `pct exec`"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0038: Ansible reaches every LXC through the Proxmox host, with `pct exec`

- **Status:** Accepted
- **Date:** 2026-11-29
- **Extends:** [ADR-0004](0004-pull-based-deployment.md), which mentions SSH keys to the LXC containers without deciding how they get there

## Decision

Ansible configures an LXC by logging in to the **Proxmox host** as `root`, the same login [`platform/host/inventory.yaml`](../../platform/host/inventory.yaml) uses, and running each task inside the container with **`pct exec`**. The connection is the `community.proxmox.proxmox_pct_remote` plugin, pinned in [`platform/requirements.yaml`](../../platform/requirements.yaml).

- No LXC runs an SSH server for Ansible, and no LXC holds a key or password for it.
- The connection settings are set once, in the playbook, from the `vmid` already in `<domain>/lxc.yaml` ([ADR-0025](0025-lxc-definitions-in-domain-inventories.md)).

## Context

The LXC base module creates every container empty, with no SSH key and no password, so nothing could connect to it. [ADR-0004](0004-pull-based-deployment.md) mentions SSH keys to the other LXC containers, but no decision said how a key gets into a container.

Whoever runs the deploy already logs in to the host as `root` to apply [`platform/host/host.yaml`](../../platform/host/host.yaml), and `root` on the host can already enter every container with `pct enter`.

## Consequences

- No new credential: the host password, in the `.env` ([ADR-0006](0006-secrets-management.md)), is the only one, and it never leaves the LAN, as ADR-0004 requires of the keys it mentions.
- Nothing to rotate per container, and nothing written into a container when it is created.
- An Ansible run needs the `community.proxmox` collection and `paramiko` on the machine that runs it.
- Configuring a container needs the host password. Anyone who can configure an LXC can also configure the host, which was already true.
- The host must be reachable to configure any container, which it always is, since it runs them.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| One SSH key pair, its public key added to every LXC by OpenTofu | A second credential, an SSH server in every container, and `bpg/proxmox` applies the key only at creation, so rotating it means re-keying or recreating every container |
| The Proxmox dynamic inventory | Needs a Proxmox API token for Ansible, and lists what exists rather than what the code says ([ADR-0025](0025-lxc-definitions-in-domain-inventories.md)) |
