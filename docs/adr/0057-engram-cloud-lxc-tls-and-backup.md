---
title: "ADR-0057: Engram Cloud runs alone in its LXC behind a Traefik of its own, and its database is dumped daily to S3"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0057: Engram Cloud runs alone in its LXC behind a Traefik of its own, and its database is dumped daily to S3

- **Status:** Accepted. Amended by [ADR-0064](0064-engram-backup-with-age-to-its-own-bucket.md): the dumps are encrypted with age for a public recipient, so the LXC holds no key that decrypts them
- **Date:** 2026-11-30
- **Amends:** [ADR-0031](0031-hermes-engram-memory-scope.md), on where Engram Cloud runs and how it serves TLS

## Decision

- **The `engram` LXC holds only Engram Cloud and its Postgres.** `cookidoo-mcp` leaves the `ai` catalog row and comes later in an LXC of its own.
- **Engram Cloud serves plain HTTP only.** A Traefik dedicated to Engram, in the same LXC, terminates TLS on port `443` with a Let's Encrypt certificate from the DNS-01 challenge ([ADR-0056](0056-internal-domain-and-tls.md)). It is not the shared Traefik of the `network` domain. Engram Cloud's own port is not published outside the LXC.
- **Backup:** a daily `pg_dump` of the Engram database, encrypted inside the LXC before it leaves, and uploaded to an S3 bucket separate from the state bucket ([ADR-0018](0018-state-bucket-on-aws-s3.md)). The encryption key is a key in the `.env` ([ADR-0006](0006-secrets-management.md), [ADR-0034](0034-per-lxc-secrets.md)).
- **The owner's local Engram is not a backup.**

Everything else in ADR-0031 stands: managed users and grants, Hermes in its own LXC, and Hermes reaching Engram directly, never through the shared Traefik.

## Context

ADR-0031 put Engram Cloud in the `engram` LXC, shared with `cookidoo-mcp` as the catalog grouped them, and required Engram Cloud to serve its own TLS certificate, because clients with a bearer token require HTTPS.

**`cookidoo-mcp`** has nothing in common with Engram. Sharing the LXC exposes the memory of every project to a flaw in it, a cost ADR-0031 already listed.

**Engram Cloud cannot serve TLS.** `engram cloud serve` takes only `ENGRAM_PORT` (default `8080`) and `ENGRAM_CLOUD_HOST` (default `127.0.0.1`), and has no certificate settings (Engram `DOCS.md`, *Cloud runtime envs*, checked on 2026-11-30). Something in front of it has to terminate TLS. ADR-0031 kept Hermes away from the shared Traefik because it fronts every service and the firewall cannot restrict by requested host. A Traefik that fronts only Engram does not have that problem: reaching it gives Hermes nothing beyond Engram.

**The database had no backup.** Service data backups are an open question ([open questions](../open-questions.md)), and the Engram database is the first data in `ai` that cannot be rebuilt. The owner's local Engram does not replace it: who wrote each memory is recorded only on the server ([ADR-0031](0031-hermes-engram-memory-scope.md)), so a server restored from a local copy would lose the attribution of every memory.

## Consequences

- A flaw in another service no longer shares a container with the memory of every project.
- `cookidoo-mcp` needs an LXC of its own when it is built.
- The `engram` LXC runs its own Traefik and requests its own certificate, so its inventory declares the Cloudflare API token ([ADR-0056](0056-internal-domain-and-tls.md), [ADR-0034](0034-per-lxc-secrets.md)). Nobody can sync with Engram Cloud before ADR-0056 is in place.
- Up to 24 hours of memories can be lost.
- The dumps leave the LXC already encrypted, so the bucket never holds readable memories. The LXC needs credentials that can write to that bucket, declared in its inventory.
- The encryption key cannot be regenerated like a token. If both copies of the `.env` are lost, every dump becomes unreadable.
- The bucket is separate from the state bucket, so the credentials of one cannot read or delete the other.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Keep `cookidoo-mcp` in the `engram` LXC | A flaw in it reaches the memory of every project, and the two services share nothing |
| Engram Cloud behind the shared Traefik of `network` | The reason of ADR-0031 still holds: it fronts every service, and the firewall cannot restrict by requested host |
| Engram Cloud serving its own certificate | It has no TLS settings |
| The owner's local Engram as the backup | It has no record of who wrote each memory |
| Dumps in the state bucket | One set of credentials would reach both the infrastructure state and every memory |
| Dumps uploaded unencrypted | Whoever reads the bucket reads every memory |
