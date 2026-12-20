---
title: "ADR-0098: Release 5 builds the backups of service data and of the NAS, then Hermes"
owner: TBD
sources:
  - TBD
verified: 7ce0f88
status: current
---
# ADR-0098: Release 5 builds the backups of service data and of the NAS, then Hermes

- **Status:** Accepted. Amends [ADR-0012](0012-rollout-order.md)
- **Date:** 2026-12-13
- **Renumbered:** from ADR-0090, which another ADR also used.

## Decision

Release 5 builds Hermes, the personal assistant that [ADR-0058](0058-smith-agent-daemon-and-work-container.md) reserved the name for, and everything Hermes needs before it holds private data: backups of service data, and a backup of the NAS. The pieces are built in this order:

| Order | Piece | Decided by | Issues |
|-------|-------|------------|--------|
| 1 | The backup policy for service data | [ADR-0099](0099-service-data-backups.md) | [#286](https://github.com/JSisques/homelab/issues/286), [#294](https://github.com/JSisques/homelab/issues/294) |
| 2 | The NAS backup | [ADR-0093](0093-nas-backup-with-snapshots-and-a-usb-copy.md) | [#287](https://github.com/JSisques/homelab/issues/287) |
| 3 | Proxmox Backup Server, and the copy of service data in S3 | [ADR-0092](0092-proxmox-backup-server-vm.md) | [#284](https://github.com/JSisques/homelab/issues/284), [#285](https://github.com/JSisques/homelab/issues/285) |
| 4 | Hermes | [ADR-0094](0094-hermes-personal-assistant.md) | [#288](https://github.com/JSisques/homelab/issues/288) to [#290](https://github.com/JSisques/homelab/issues/290) |
| 5 | The gateways that act on Gmail and the NAS for Hermes | [ADR-0095](0095-hermes-gateways-for-gmail-and-the-nas.md) | [#291](https://github.com/JSisques/homelab/issues/291) to [#293](https://github.com/JSisques/homelab/issues/293) |

The backups of service data ([#286](https://github.com/JSisques/homelab/issues/286)) need Proxmox Backup Server ([#284](https://github.com/JSisques/homelab/issues/284), [#285](https://github.com/JSisques/homelab/issues/285)) first, so in practice it is built before them.

Hermes comes last, so it holds no data before its backup exists. The NAS backup comes before Hermes reaches the NAS, as the [open questions](../open-questions.md) required.

Release 6 builds Home Assistant, and Hermes becomes its assistant then ([ROADMAP.md](../../ROADMAP.md)). Home Assistant is not in the [domain catalog](../architecture/c4-containers.md) yet.

## Context

After release 4, the order of the remaining domains was open. The owner chose Hermes (2026-12-13), to sort Gmail and clean up the NAS.

Hermes is the first service whose data cannot be rebuilt from Git: what it learns about the owner, its skills and its history. Service data backups were undecided, and were needed by "the first domain with persistent data". The NAS had no copy anywhere, and the open questions required its backup before the assistant reads it. Both therefore enter this release, and the owner chose the complete backup, with Proxmox Backup Server, over a backup of Hermes alone (2026-12-13).

## Consequences

- Release 5 is larger than release 4: one VM, two LXC containers, a backup policy, and the NAS backup.
- Proxmox Backup Server is the first VM of the homelab ([ADR-0092](0092-proxmox-backup-server-vm.md)).
- Home Assistant, which keeps much state too, inherits the backup policy in release 6.
- The order of the domains after release 6 stays open.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| `storage` alone first | The owner preferred Hermes. Its backups are built in this same release instead |
| A backup of Hermes alone, the policy later | Home Assistant arrives next and would need a second, different backup |
| Hermes without the NAS, the NAS in a later release | The owner wants Hermes to clean up the NAS in this release |
| Hermes's Home Assistant integration in release 5 | Home Assistant does not exist until release 6 |
