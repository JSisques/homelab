Objective: issue #286, daily backup of the data each service declares to Proxmox Backup Server and to S3, encrypted (ADR-0091).
Branch: feat/service-data-backups (worktree homelab-worktrees/service-data-backups). Delivery: ask-on-risk, one PR. Test runner: CI jobs (promtool, ansible-lint, shellcheck, OpenTofu test, a new Service backup job) reproduced locally with Docker.

## Specs

- S1 (scope): "A way for a service to declare the paths to back up, and a daily backup of them to Proxmox Backup Server (#285) and to S3".
- S2 (scope): "S3: a bucket of its own in `eu-south-2`, Standard, versioning, public access blocked, 30 days of retention, and an IAM user that can only list, read and write it, as Engram's (ADR-0064)".
- S3 (scope): "age for a public recipient in Git, one key pair per service; the identity in the `.env`, declared by no LXC, and in the password manager".
- S4 (scope): "The time of the last success per service and copy, written only when it succeeds; the alert when it is older than 26 hours or missing".
- S5 (scope): "Engram's backup stays as it is".
- S6 (scope): "The decisions are recorded in ADR-0091: do not write a new ADR; update it only if the implementation changes a decision".
- S7 (AC): "A test service with declared data is backed up to both copies on a deploy, and its metrics appear". Owner's choice (L2): a small test LXC whose only job is to declare a small data path.
- S8 (AC): "An LXC cannot decrypt its own backups in S3".
- S9 (AC): "`promtool` tests for the stale alert, a missing metric included".

Design (implementation choices inside ADR-0091, no decision changed):
- Declaration: an LXC lists `service_backup` in `lxc_roles` and sets `service_backup_paths` and `service_backup_recipient` in its inventory. Service = LXC.
- PBS: one user `service-backup@pbs`, password `PBS_SERVICE_BACKUP_PASSWORD`, `DatastoreBackup` on datastore `nas`, created by `storage/pbs/service-backup.yaml`, included last by `storage/pbs/pbs.yaml`. Client from the Proxmox `pbs-client` repository (not in Debian 13). Server certificate fingerprint pinned in Git; pbs.yaml fails when the server's differs. The deploy order stays (pbs.yaml last, L4): each copy is its own unit with `Restart=on-failure`, `RestartSec=15min`, so the first PBS copy succeeds once pbs.yaml created the user.
- Keys: the role reads them from the deploy environment (as the tailscale role) into `/etc/service-backup/credentials` 0600, asserting the LXC declares them, so the first backup starts in the same deploy.
- S3: bucket `jsisques-homelab-service-backup`, IAM user `homelab-service-backup`, keys `SERVICE_BACKUP_AWS_ACCESS_KEY_ID`/`_SECRET_ACCESS_KEY`, object `<lxc>/<UTC>.tar.age`. Made by hand, JSON in `storage/backup-bucket/`.
- Metric `service_backup_last_success_timestamp_seconds{copy="pbs"|"s3"}`, one file per copy; alert `ServiceBackupStale` with one `absent()` per declared LXC and copy.
- "On a deploy": the role starts the first backup when a copy has no metric yet.

## Tasks

- [x] T1 S2,S3,S8 inline: bucket JSON, `.env.example` keys, OpenTofu precondition refusing an LXC that declares `*_AGE_IDENTITY`. RED: new run failed (25 passed, 1 failed); GREEN: 42 passed.
- [x] T2 S1,S7 inline: `storage/pbs/service-backup.yaml` (user, password check through the ticket API, `user remove` + create on change, ACL, fingerprint). Deploy order change tried and reverted (L4).
- [x] T3 S1,S3,S4,S7,S8 inline: `service_backup` role, script, template units per copy, metrics; `Service backup` CI job (IAM scope, alert lines per LXC, `.github/scripts/service-backup-check.sh` with a real PBS in Debian 13 container + S3Mock). Check passes locally; it caught 3 real bugs (Jinja `'\1'`, missing pipefail, `user delete` is token delete). Mutation `|| true` on the upload: caught. Role applied in a systemd Debian 13 container: run 1 changed=12, run 2 changed=0, 0700/0600, timers 02:30, first backups in auto-restart, missing key refused.
- [x] T4 S7 inline: `backup-test` LXC (CT 214) in `storage/lxc.yaml` + `backup_test` role (canary). OpenTofu 42 passed, validate OK. PENDING owner: real `service_backup_recipient` (placeholder `age1REPLACE`) and `service_backup_pbs_fingerprint`; the role rejects both.
- [x] T5 S4,S9 inline: `ServiceBackupStale` + `monitoring/tests/service-backup.yaml` (stale one copy, daily, late, resolve, one copy missing, both missing). RED without rule; GREEN; all 13 test files pass, check rules OK. Alert-lines CI step RED on a copy without the s3 line.
- [x] T6 S5,S6 inline: storage.md (service backups, back up a service, test service, bucket, before the first deploy, restore, checks), monitoring.md, repository.md, control.md, domains.md, ADR-0089 (fourth gated check), post-release checks. ADR-0091 untouched: no decision changed. lychee offline: 0 errors. Engram backup untouched (S5).

Route evidence: the units depend on each other (PBS user and bucket → role → test LXC → alert → docs); no Writer trigger reason, all inline.

## Log

- L1 (2026-12-16, owner, verbatim): "Tenemos que hacer esta issue en un worktree propio https://github.com/JSisques/homelab/issues/286"
- L2 (2026-12-16, owner): test service = "Small test LXC (Recommended)".
- L4: Moving pbs.yaml before base.yaml would make any PBS failure (NAS down, new fingerprint) block every LXC deploy; reverted in favour of per-copy units that retry every 15 minutes.
- L5: checks run: tofu test 42/42, control/ reverted to main, so untouched, promtool 13 files, ansible-lint 0 failures, shellcheck, actionlint, changed-areas-test 0 failures, lychee 0 errors, service-backup-check.sh passes.
- L6: Independent verifier: S1-S6, S8, S9 pass; S7 open on the two placeholders. Its probes added as tests (second LXC stale + missing copy, other job ignored; unwritable textfile dir fails the copy). Identity of backup-test only in the laptop's .env (advisory: nothing on CT 201 reads it).
- L7 (2026-12-16, owner, verbatim): "Haz esto 1. The age public key of backup-test ... 2. The PBS certificate fingerprint ...". Key pair generated: recipient age1clz4c6c762sjcff00rcr7l79hq6jgmyyxdlsm6ncrgfyznnp5czqh8ynvz in storage/lxc.yaml, identity written to the laptop's .env without printing it and checked against the recipient. Fingerprint PENDING: 192.168.0.211 answers neither 22 nor 8007, so PBS is not installed or the VM is off.
- L8 (2026-12-16, owner, verbatim): "Puedes conectarte mediante el .env continua". With the .env passwords: `qm status 211` on the host says VM 211 does not exist (#315/#316 merged but not released), so no fingerprint yet; nothing changed remotely.
- L9: Native review (lenses risk, resilience, reliability), consent granted. Blocker R4 (empty fingerprint fails the deploy) corroborated; one correction (3746b3b): empty fingerprint runs only the S3 copy, disables the PBS timer, and pbs.yaml prints the fingerprint instead of failing; CI covers it. Validator passed; acknowledged, authority burned (lineage review-e247e361808115c9). Advisory follow-ups, not blocking: shared PBS user/key/S3 key across LXCs (per-LXC user/namespace and S3 prefix before hermes), password in argv on the PBS VM, CI never applies the role, password-change case does not assert the ACL or the old password, alert-line check is a grep.
- L10 (2026-12-16, owner, verbatim): "Crea tu el 2 mientras hago yo el 1" / "Logueado". Created by hand with the owner's AWS CLI: bucket jsisques-homelab-service-backup (eu-south-2, public access block 4/4, versioning Enabled, lifecycle expire-backups + remove-expired-delete-markers), IAM user homelab-service-backup with policy service-backup and one access key. The key lists its bucket and is denied on the Engram bucket and IAM. PBS_SERVICE_BACKUP_PASSWORD (openssl-equivalent 32 random bytes, hex) and the access key written to the laptop's .env without printing; those three plus PBS_ENCRYPTION_KEY, which was missing there, added to /etc/deploy-agent/.env in CT 201 (mode 600, backups .env.bak-20261216135722 and -135738).
- L3: #285 merged as #316. `proxmox-backup-client` is not in Debian 13 (apt-cache in debian:trixie); `http://download.proxmox.com/debian/pbs-client` has `trixie main` with `proxmox-backup-client-static` 4.0.x.
