---
title: "ADR-0099: Service data is backed up daily to Proxmox Backup Server on the NAS, and copied to S3"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0099: Service data is backed up daily to Proxmox Backup Server on the NAS, and copied to S3

- **Status:** Accepted
- **Date:** 2026-12-13
- **Renumbered:** from ADR-0091, which another ADR also used.

## Decision

| What | Decision |
|------|----------|
| What is backed up | Only the data a service generates and Git cannot rebuild, such as Hermes's memory. Not the LXC: a deploy rebuilds it from Git |
| Which services | Each service that declares data to back up. In release 5, Hermes and its gateways |
| Copies | Two: one in [Proxmox Backup Server](0092-proxmox-backup-server-vm.md), whose datastore is on the NAS, and one in S3, outside the house |
| Frequency | Daily, to both |
| Retention in Proxmox Backup Server | The last 7 daily, 4 weekly and 6 monthly backups |
| Retention in S3 | 30 days, as Engram's ([ADR-0064](0064-engram-backup-with-age-to-its-own-bucket.md)) |
| S3 | `eu-south-2`, class Standard, a bucket of its own made by hand with versioning and public access blocked, and an IAM user that can only list, read and write it, as Engram's |
| Encryption in S3 | age, for a public recipient in Git, one key pair per service. The identity that decrypts is in the `.env`, declared by no LXC, and in the owner's password manager. An LXC can encrypt its backups but not decrypt them |
| Encryption in Proxmox Backup Server | Its client-side encryption. The key is in the `.env` and in the owner's password manager |
| Integrity | A weekly verify job in Proxmox Backup Server |
| Restore test | Monthly and automatic: the latest backup of each service, from Proxmox Backup Server and from S3, is restored to a temporary directory, decrypted, and checked for the files expected |
| Restore drill | By hand, once a release that adds a service with data is deployed: the service is restored from scratch by its runbook, as a [post-release check](../operations/post-release-checks.md) |
| Metrics | The time of the last success, per service and copy, written only when it succeeds, as Engram's ([ADR-0064](0064-engram-backup-with-age-to-its-own-bucket.md)) |

| Alert | Fires when |
|-------|------------|
| Backup stale | A service's last backup to Proxmox Backup Server, or to S3, is older than 26 hours, or its metric is missing |
| Restore test failed | The last monthly restore test failed, or is older than 32 days |
| Verify failed | The weekly verify job finds a corrupt chunk |
| Datastore almost full | The datastore on the NAS is more than 85% full |
| Proxmox Backup Server down | Its blackbox probe fails |

Engram keeps its own daily backup to S3 ([ADR-0064](0064-engram-backup-with-age-to-its-own-bucket.md)), unchanged.

## Context

Code, secrets, state and the Engram database had a backup, but not the data other services generate. Hermes is the first of them: if its LXC is lost, a deploy brings it back empty.

The owner first proposed 3 days of retention. A corruption or ransomware noticed after the third day would leave no good copy, so the retention keeps 6 months, at little space for a few GB of service data (2026-12-13).

The S3 copy of service data costs cents a month: S3 Standard in `eu-south-2` is 0.023 USD per GB-month (AWS price list, published 2026-12-10). The owner accepted it, and rejected copying the 4 TB of the NAS outside the house ([ADR-0093](0093-nas-backup-with-snapshots-and-a-usb-copy.md)).

The NAS is mounted by the owner's PCs over SMB. The backups of Hermes will hold the owner's email, so they are encrypted on the NAS too.

## Consequences

- Losing an LXC loses no data: a deploy rebuilds it, and its data is restored.
- A disaster that takes the house still leaves the S3 copy of service data.
- **Losing the keys loses the backups.** They are kept in the password manager as well as the `.env`.
- Each new service with data adds its paths, a key pair, and its alerts.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Back up the whole LXC with `vzdump` | Larger copies of what Git already rebuilds |
| 3 days of retention | A problem noticed after the third day leaves no good copy |
| No copy outside the house | A fire, theft or ransomware on the NAS takes every copy of service data |
| S3 replaces Engram's backup | Engram's works, and it is already outside the house |
| Unencrypted backups on the NAS | Whatever reads the NAS would read the owner's email |
