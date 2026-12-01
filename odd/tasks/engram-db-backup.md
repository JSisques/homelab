Objective: issue #148, daily encrypted Engram Postgres backup to S3.
Branch: feat/engram-db-backup (worktree homelab-worktrees/engram-db-backup). Delivery: ask-on-risk, one PR. Test runner: CI jobs (promtool, Engram config, ansible-lint, shellcheck, OpenTofu test) reproduced locally with Docker.

## Specs

- S1 (scope): "A systemd timer in the `engram` LXC: `pg_dump`, encryption inside the LXC (tool chosen in this issue), upload to a dedicated S3 bucket". Tool chosen by the user: age with a public recipient; the LXC holds only the recipient, the identity lives in the .env (declared by no LXC) and the owner's password manager.
- S2 (scope): "An IAM user that can only write and read that bucket, and a retention lifecycle on it". Assumption: bucket and IAM user created by hand like the state bucket, policy and lifecycle as JSON in Git; 30-day retention.
- S3 (scope): "The time of the last successful backup as a textfile metric, and an alert when it is older than 26 hours".
- S4 (scope): "The restore procedure in `docs/domains/ai.md`".
- S5 (AC): "A dump appears in the bucket and cannot be read without the key".
- S6 (AC): "Restoring it into an empty Postgres gives the same observations, with their attribution".
- S7 (AC): "`promtool` tests: the alert fires when the last backup is older than 26 hours, and not before".
- S8 (AC): "The IAM policy denies every other bucket".
- S9 (DoD): "Documentation updated in the same PR, as the documentation policy requires" and "Any new check is added in the same PR as the first code it checks (ADR-0023)".

## Tasks

- [x] T1 S1,S2,S9 inline: ADR-0064, inventory (role, recipient, AWS keys), .env.example, compose unset lists, bucket policy + lifecycle JSON. Commit b0fd7c9. PENDING: real `engram_backup_recipient` (placeholder `age1REPLACE`, role assert rejects it).
- [x] T2 S1,S3 inline: `engram_backup` role. Commit b0fd7c9. Applied in Debian 13 systemd container: placeholder rejected, run 1 changed=5, run 2 changed=0, timer enabled/active next 03:30, no-secrets run fails with reason in journal.
- [x] T3 S3,S7 inline: `EngramBackupStale` + promtool tests. Commit f415dc2. GREEN pass; RED with 25h threshold fails.
- [x] T4 S5,S6,S8 inline: CI steps in `Engram config` (S3Mock 5.2.3, age object, other identity fails, restore data diff, smith pull before/after equal, IAM scope). Commit b0fd7c9. Whole job passes locally in dind; RED: IAM wildcard/DeleteObject detected, plaintext upload detected.
- [x] T5 S4,S9 inline: docs (ai.md backup/create bucket/first backup/restore/checks, monitoring.md, repository.md, post-release-checks, ADR index). Commit b0fd7c9/f415dc2. lychee offline OK.

Route evidence: units depend on each other (role ↔ CI ↔ docs); no Writer trigger reason, all inline.

## Log

- L1 (2026-12-01, user): "En un worktree nuevo tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/148"
- L2 (2026-12-01, user): encryption choice "age, clave pública (Recommended)".
- L3: dependencies #147 (engram LXC) and #145 closed. Worktree from origin/main fc87fee.
- L4: checks run locally: shellcheck, actionlint, ansible-lint 26.11.1, tofu validate + test (17 passed), lychee, promtool. Gotchas: Engram client refuses a bearer token over http (CI gives Traefik a self-signed cert trusted via SSL_CERT_FILE); pg_dump 18 adds random \restrict keys (use --restrict-key). Risk: item 2 (new AWS credentials, secrets, encryption keys) and item 5 (CI). RDD assess: high, review_due. Next: independent verifier, then native review.
- L5: verifier (gentle-ai-verify): S1-S9 pass, no blockers. Applied: repository.md certificate contradiction fixed; its probes added as regression tests (failed pg_dump leaves no object/metric; failed upload keeps metric and bucket). RED (no pipefail) detected, GREEN whole job passes. Commit ed280e3. Native review: unavailable (immutable_review_transport_unsupported, OpenCode 2.4.1); not disabled, reported. Pending: ~~real age recipient~~ set in f39795f (L6, 2026-12-01, user gave age1n5ulm8a9...rcmw, identity in password manager); push/PR (owner); AWS setup and real AccessDenied check after merge.
- L7 (2026-12-01): PR #175 opened. User: "Crea la PR y crea el bucket y el usuario y todo eso y mete en el env lo que tengo que completar". Bucket jsisques-homelab-engram-backup created (public access blocked, versioning, lifecycle), IAM user homelab-engram-backup with inline policy, access key written to the local .env; user pasted ENGRAM_BACKUP_AGE_IDENTITY (matches recipient). Checked with the backup key: put/get OK, DeleteObject and tofu-state ListBucket AccessDenied; probe object versions removed. Pending: the control LXC .env (CT 201), deploy, first backup.
- L8 (2026-12-01): user: "Si copialo usa las credenciales del .env". The 3 keys merged into /etc/deploy-agent/.env of CT 201 (mode 600, backup .env.bak-engram-backup), lengths 20/40/74 match the local .env. Pending: merge PR #175, deploy, first backup by hand, post-release checks; delete the .env.bak-engram-backup copies.
