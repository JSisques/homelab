---
title: "ADR-0064: The Engram database is dumped daily, encrypted with age for a public recipient, to a bucket of its own made by hand"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0064: The Engram database is dumped daily, encrypted with age for a public recipient, to a bucket of its own made by hand

- **Status:** Accepted
- **Date:** 2026-12-01
- **Builds:** [ADR-0057](0057-engram-cloud-lxc-tls-and-backup.md), its backup
- **Amends:** [ADR-0057](0057-engram-cloud-lxc-tls-and-backup.md), on where the encryption key lives

## Decision

| Topic | Decision |
|-------|----------|
| Schedule | `engram-backup.timer` in the `engram` LXC, every day at `03:30`, and at the next boot if the LXC was off then. Installed by the `engram_backup` role, which the `engram` inventory lists in `lxc_roles` ([ADR-0061](0061-egress-proxy-squid-from-debian-packages.md)) |
| Dump | `pg_dump --format=custom` of the `engram` database, run in the `postgres` container with `docker compose exec`, so the dump always matches the server's version |
| Encryption | [age](https://age-encryption.org/), from the Debian 13 package, for one **public recipient**. The dump is piped straight into age: the plain dump never touches the disk |
| Keys | The recipient, which is public, is in Git, in the `engram` inventory. The identity that decrypts is `ENGRAM_BACKUP_AGE_IDENTITY` in the `.env`, declared by no LXC, and in the owner's password manager |
| Bucket | `jsisques-homelab-engram-backup`, in `eu-south-2`, with versioning and public access blocked. Created by hand, as the state bucket ([ADR-0018](0018-state-bucket-on-aws-s3.md)), with the policy and lifecycle in [`ai/backup-bucket/`](../../ai/backup-bucket/) |
| Retention | Every dump expires 30 days after it is written, an overwritten version 30 days after it is replaced, and an unfinished upload after 1 day |
| IAM user | `homelab-engram-backup`: `s3:ListBucket` on the bucket and `s3:GetObject` and `s3:PutObject` on its objects, nothing else. Its access key is `ENGRAM_BACKUP_AWS_ACCESS_KEY_ID` and `ENGRAM_BACKUP_AWS_SECRET_ACCESS_KEY`, declared only by `engram` ([ADR-0034](0034-per-lxc-secrets.md)) |
| Upload | `aws s3 cp` from the Debian 13 `awscli` package, to `engram/<UTC date and time>.dump.age` |
| Metric | `engram_backup_last_success_timestamp_seconds`, in the textfile directory of Alloy, written only once the upload succeeds |
| Alert | `EngramBackupStale`: the last success is older than 26 hours, or the metric is missing, for 5 minutes |

## Context

- **ADR-0057 put the encryption key in the `.env`** and its consequences note that losing both copies of the `.env` makes every dump unreadable. It did not choose the tool.
- **With a symmetric key, the LXC holds what decrypts every dump.** Whoever takes the `engram` LXC already reads its live database, but would also read the dumps of the last 30 days, including memories deleted since.
- **age encrypts to a public key.** The LXC needs only the recipient, which is not a secret, so it cannot read its own dumps. `age` 1.2.1 and `awscli` 2.23.6 are Debian 13 packages (checked on 2026-12-01).
- **The state bucket was made by hand** ([platform.md](../architecture/deployment.md#create-the-state-bucket)), and OpenTofu has no AWS provider. Adding one would give the deploy agent AWS credentials that can create IAM users, to make one bucket once.
- **The `engram` LXC has no Proxmox firewall** ([ADR-0063](0063-engram-lxc-compose-and-managed-users.md)), so it reaches S3 directly, not through the egress proxy, which is smith's.
- **Every service of the Compose project reads `.secrets`**, so the backup keys reach their containers too. Each service's main process already unsets the keys it does not use, and drops these two as well.
- **The timer runs only once a day**, so a first deploy has no metric for up to a day. The alert treats a missing metric as stale, as `DeployAgentStale` does, so the first backup is started by hand right after the first deploy ([ai.md](../operations/ai.md#backup)).

## Consequences

- Taking the `engram` LXC does not give the dumps already in the bucket: its access key can read them, but they stay encrypted.
- Restoring needs the identity, which is only in the `.env` and the password manager. If both are lost, every dump is unreadable, as ADR-0057 says.
- The access key cannot delete objects. A stolen key can overwrite a dump, but versioning keeps the replaced version for 30 days.
- Up to 24 hours of memories can be lost, plus the time until the alert is noticed.
- Changing the recipient needs a new key pair: the old identity is still needed for the dumps made before, until they expire.
- The `Engram config` CI check backs up the project it starts to a local S3 and restores it into an empty Postgres ([repository.md](../operations/repository.md)).

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| age with a passphrase, or `gpg --symmetric`, with the key in the LXC | The LXC would hold what decrypts every dump of the last 30 days |
| The bucket and IAM user in OpenTofu | It needs an AWS provider whose credentials can create IAM users, in the deploy agent, for something done once |
| The dumps in the state bucket | Rejected by ADR-0057: one set of credentials would reach both |
| `pg_dump` installed in the LXC | Its version would have to follow the server's; the `postgres` container already has the matching one |
| Streaming the encrypted dump straight to S3 | A dump that fails halfway would still leave an object in the bucket; the encrypted file is written to disk first and uploaded only once complete |
| `s3:DeleteObject` for the IAM user | Retention is the lifecycle's job; the LXC never needs to delete |
