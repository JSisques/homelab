---
title: "ADR-0092: Proxmox Backup Server runs in a VM of `storage`, installed unattended, with its datastore on the NAS"
owner: TBD
sources:
  - TBD
verified: 7ce0f88
status: current
---
# ADR-0092: Proxmox Backup Server runs in a VM of `storage`, installed unattended, with its datastore on the NAS

- **Status:** Accepted
- **Date:** 2026-12-13

## Decision

| What | Decision |
|------|----------|
| Domain | `storage`, which lists `pbs` in the [catalog](../architecture/c4-containers.md). `rustfs` is not built |
| Machine | A VM, as the catalog requires: VMID `211`, `192.168.0.211`, the VMID being the last octet of the address |
| Resources | 2 cores, 4 GiB of memory without ballooning, a 32 GB system disk on `local-lvm` |
| Created by | OpenTofu, from a new file `storage/vm.yaml`, with the checks of `lxc.yaml`: unique names, addresses and VMIDs across both files, and the VMID equal to the last octet |
| Installed by | The Proxmox Backup Server ISO prepared with an `answer.toml`, as the host ([ADR-0015](0015-automated-proxmox-host.md)), then configured by Ansible |
| Datastore | On the NAS, in a share used only by Proxmox Backup Server and mounted by none of the owner's PCs: the new share `pbs`, exported over NFS to `192.168.0.211` only, with no SMB access |
| Metrics | Grafana Alloy in the VM, as everywhere else, and a textfile script for what only Proxmox Backup Server knows, such as the result of the verify job |
| Alerts | Those of [ADR-0099](0099-service-data-backups.md) |

Whether the datastore is reached over NFS or over SMB was left to when the VM was built (issue #285): NFS was chosen on 2026-12-16. The share `homelab`, which the host mounts over SMB as the storage `nas` ([platform](../architecture/deployment.md)), was not reused. How the share is set up is in [storage](../operations/backups.md#the-nas-share).

## Context

The host has one disk. A datastore on that disk would be lost with the data it protects, so it lives on the NAS, another device.

Proxmox Backup Server recommends at least 4 GiB of memory, plus 1 GiB per TiB of backup storage ([installation](https://pbs.proxmox.com/docs/installation.html)). The datastore holds a few GB, so 4 GiB is enough. Ballooning down to 2 GiB was first considered, and dropped for that reason.

A datastore on a network share works, but is slower than local disks: Proxmox Backup Server stores backups as many small chunks. With a few GB of service data that cost is small.

Proxmox Backup Server sends its metrics only to InfluxDB ([administration](https://pbs.proxmox.com/docs/sysadmin.html)), which the homelab does not run.

The host has 15.5 GiB of memory and uses about 3 GiB (Proxmox API, 2026-12-13). Container limits are ceilings, but a VM takes its memory.

## Consequences

- The first VM of the homelab: OpenTofu, the plan guard, Ansible and the docs gain a path for VMs.
- A share of the NAS that the PCs do not mount keeps ransomware on a PC away from the backups.
- The backups depend on the NAS being up. A NAS that is down shows as stale backups.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Proxmox Backup Server in an LXC | The catalog requires a VM |
| The datastore on the host's disk | Lost together with the data it protects |
| The datastore in a share the PCs mount | Ransomware on a PC would reach the backups |
| The datastore in the SMB share `homelab` | Shared with the host's storage `nas`; a share for Proxmox Backup Server only is what this decision asks for |
| A new share over SMB | An NFS export limited to the VM's address keeps every PC out by itself, with no account to manage. Over CIFS, the chunks owned by the user `backup` need uid and gid mount options |
| Ballooning down to 2 GiB | Below the 4 GiB Proxmox Backup Server recommends |
| Its InfluxDB metrics | The homelab runs Prometheus, not InfluxDB |
