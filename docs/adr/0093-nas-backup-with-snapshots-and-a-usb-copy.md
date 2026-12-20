---
title: "ADR-0093: The NAS is protected by its own snapshots and a copy of its irreplaceable folders to a USB disk, and nothing leaves the house"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0093: The NAS is protected by its own snapshots and a copy of its irreplaceable folders to a USB disk, and nothing leaves the house

- **Status:** Accepted
- **Date:** 2026-12-13

## Decision

| What | Decision |
|------|----------|
| Snapshots | Snapshots of the QNAP for the whole NAS, not reachable over SMB. They must work before Hermes reaches the NAS |
| USB copy | A versioned copy, by QNAP's Hybrid Backup Sync, of a list of folders marked irreplaceable, to a USB disk attached to the NAS and not shared as a folder |
| The list | Starts with what the owner already knows is irreplaceable, such as the photos. It grows as the NAS is cleaned up, which Hermes helps with ([ADR-0095](0095-hermes-gateways-for-gmail-and-the-nas.md)) |
| The disk | The owner's current USB disk, of 1 or 2 TB. A larger one is bought when the alert fires |
| Outside the house | Nothing: an accepted risk |
| Alerts | The USB copy fails, or is older than 26 hours; the USB disk is more than 85% full |
| Restore drill | By hand, once deployed: one folder restored from a snapshot and one from the USB copy, as a [post-release check](../operations/post-release-checks.md) |

## Context

The NAS had no copy anywhere. The owner's PCs mount it over SMB, so a failed disk or ransomware on a PC would lose its files for good ([open questions](../open-questions.md)).

The two protections cover different risks:

| Risk | Snapshots | USB copy |
|------|-----------|----------|
| A file deleted by mistake, or by Hermes | Yes, in seconds | Yes, more slowly |
| Ransomware from a PC over SMB | Yes, while snapshots are not reachable over SMB | Yes, while the disk is not shared |
| The NAS or its disks fail | No: snapshots live on the same disks | Yes |
| Fire or theft | No | No |

The owner has about 4 TB of data by their own estimate, and a USB disk of 1 or 2 TB. The NAS volume the host mounts shows 3.6 TiB with 1.9 TiB used (Proxmox API, 2026-12-13). Copying it all outside the house would cost about 94 USD a month in S3 Standard, or about 7 in Deep Archive with slow, paid restores (AWS price list, 2026-12-10), and the owner declined (2026-12-13).

The NAS is a QNAP TS-451D2 with QTS 5.2.9 and two 4 TB disks, both healthy; the 3.6 TiB volume suggests they are mirrored (QNAP's API, 2026-12-13). A mirror survives one failed disk, but not a deletion, ransomware or a failed NAS.

QTS takes snapshots only of volumes in a storage pool. The NAS reported no storage pool, and its shares on volume 1 with no pool and not thin, which points to a static volume, which takes no snapshots, and moving to a pool means emptying the volume and rebuilding it. The owner confirms it in the storage panel before Hermes reaches the NAS; if the volume is static, snapshots wait for that rebuild, and so does Hermes's write access to the NAS.

## Consequences

- Hermes can only be allowed to change the NAS once snapshots work.
- Files outside the list are protected only by snapshots, which a failed NAS takes with it.
- A disaster that takes the house loses the NAS and every copy of it.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| A copy outside the house | The owner declined its cost for 4 TB |
| Snapshots only | They die with the NAS |
| A USB copy only | Undoing a mistake by Hermes would be slow |
| The whole NAS to the USB disk | It does not fit in 1 or 2 TB |
| Buy a large disk first | Not needed until the list of irreplaceable folders is known |
