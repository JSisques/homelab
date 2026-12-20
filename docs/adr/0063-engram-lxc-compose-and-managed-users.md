---
title: "ADR-0063: The engram LXC runs Engram Cloud, Postgres and Traefik in one Compose project, and its managed users are created once by hand"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0063: The engram LXC runs Engram Cloud, Postgres and Traefik in one Compose project, and its managed users are created once by hand

- **Status:** Accepted. Amended by [ADR-0096](0096-engram-owner-token-reaches-every-project.md): `ENGRAM_CLOUD_ALLOWED_PROJECTS` is `*`, and the owner's PC chooses which projects it syncs
- **Date:** 2026-12-01
- **Builds:** [ADR-0057](0057-engram-cloud-lxc-tls-and-backup.md), without the backup

## Decision

| Topic | Decision |
|-------|----------|
| LXC | `engram` in the `ai` domain: CT `205`, `192.168.0.205`, the address AdGuard Home already resolves `engram.homelab.jsisques.net` to ([ADR-0060](0060-adguard-home-replicas-configured-from-git.md)). 2 cores, 1024 MiB and 16 GB of disk |
| Services | One Compose project with `postgres` (`postgres:18.7-alpine`), `engram` (`ghcr.io/gentleman-programming/engram:v3.7.2`) and `traefik` (`traefik:v3.8.0`), each with a pinned tag that Renovate updates |
| Ports | Only Traefik publishes a port, `443`. Engram Cloud listens on `8080` and Postgres on `5432`, both only on the project's network |
| Traefik | Configured from two files in Git: one entry point on `443` with a certificate for `engram.homelab.jsisques.net` from Let's Encrypt and the DNS-01 challenge on Cloudflare ([ADR-0056](0056-internal-domain-and-tls.md)), and one route from that name to Engram Cloud. No dashboard, no API, no plain HTTP. Any other name gets `404` |
| Secrets | `ENGRAM_CLOUD_TOKEN`, `ENGRAM_JWT_SECRET`, `ENGRAM_CLOUD_TOKEN_PEPPER`, `ENGRAM_POSTGRES_PASSWORD` and `CLOUDFLARE_DNS_API_TOKEN`, declared only by the `engram` inventory ([ADR-0034](0034-per-lxc-secrets.md)). Each service's main process keeps only the keys it uses and unsets the rest. The container still holds all of them, as every Compose project does with `.secrets`, so `docker exec` and health checks see them |
| Cloudflare token key | `CLOUDFLARE_DNS_API_TOKEN`, not a name of Engram's: the next LXC that requests certificates, such as the shared Traefik of `network`, declares the same key |
| Owner's projects | `ENGRAM_CLOUD_ALLOWED_PROJECTS=homelab,skills,portfolio,agent-radar`, in `compose.yaml`. They are the projects the owner's `ENGRAM_CLOUD_TOKEN` may sync |
| Managed users | Created once, by hand, with the commands of [domains/ai.md](../operations/ai.md#managed-users): the managed admin with `engram cloud bootstrap admin --issue-token`, then `smith` through the admin API, with one grant per pilot repository ([ADR-0058](0058-smith-agent-daemon-and-work-container.md)) and its own token |
| Proxmox firewall | Not built here. It is built with the `smith` LXC ([#149](https://github.com/JSisques/homelab/issues/149)), the first LXC that needs one |
| Backup | Not built here: the daily encrypted dump of [ADR-0057](0057-engram-cloud-lxc-tls-and-backup.md) is [#148](https://github.com/JSisques/homelab/issues/148) |

## Context

- **Engram v3.7.2 publishes its server image** to `ghcr.io/gentleman-programming/engram`. `engram cloud serve` needs `ENGRAM_DATABASE_URL`, `ENGRAM_CLOUD_TOKEN`, `ENGRAM_JWT_SECRET` and `ENGRAM_CLOUD_ALLOWED_PROJECTS`, and listens on `127.0.0.1` unless `ENGRAM_CLOUD_HOST` says otherwise (Engram `DOCS.md`, *Cloud runtime envs*, checked on 2026-12-01).
- **`--grant-project` and `--issue-token` exist only on `engram cloud bootstrap admin`**, which creates the first managed admin and refuses to run once one exists. Any other managed user, `smith` included, is created through the admin API (`POST /admin/users`, `/admin/users/{id}/grants`, `/admin/users/{id}/tokens`) with a managed admin token. Checked on 2026-12-01 against v3.7.2: smith's token pulls a granted project with `200` and any other with `403`.
- **Engram shows each managed token once**, when it is issued, and keeps only its hash. A deploy that created users would have to carry the new tokens back into the `.env` of the control LXC, where every secret lives ([ADR-0006](0006-secrets-management.md)).
- **There is no Proxmox firewall yet.** The datacenter firewall is off, and the OpenTofu token cannot change it ([platform.md](../architecture/deployment.md#create-the-proxmox-api-token)). Turning it on also filters the host. Until a VPN exists, only the LAN reaches `192.168.0.205`, and the `smith` LXC will be on the LAN too ([ADR-0059](0059-release-3-builds-only-the-network-pieces-ai-needs.md)), so a rule allowing `443` from the LAN and smith would block nothing today.
- **`platform/services.yaml` writes every secret of the LXC to one file** that each service reads with `env_file` ([ADR-0097](0097-one-playbook-deploys-every-domain-compose-project.md)). Traefik talks to Cloudflare and Let's Encrypt, and has no use for the Engram tokens.
- **From Postgres 18, the image keeps its data in a folder named after the major version** under `/var/lib/postgresql`, so the volume is mounted there.

## Consequences

- Postgres and Engram Cloud cannot be reached from outside the LXC, whatever the firewall does.
- The `Engram config` CI check starts the project as it is deployed and fails when anything but Traefik publishes a port, Traefik routes another name, or smith or the owner reach a project they should not ([repository.md](../operations/repository.md)).
- Engram Cloud's database password is written into its URL, so it must be URL-safe: hex only.
- The managed users are not in Git. Adding a pilot repository to smith is a grant created with the admin API, at the same time as the repository allowlist of smith changes ([ADR-0031](0031-hermes-engram-memory-scope.md)).
- The owner keeps the managed admin token. `engram cloud bootstrap recover-token --revoke-existing` replaces it only while it has never been used, so once smith is created a lost admin token cannot be replaced, and managed users can no longer be changed.
- Until [#149](https://github.com/JSisques/homelab/issues/149), every LAN device can reach `443`. It still needs a token to read anything.
- Until [#148](https://github.com/JSisques/homelab/issues/148), losing the LXC's disk loses every memory synced to it.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Creating the managed users in the deploy | The tokens are shown once, so the deploy would have to write them back to the `.env`, a secret moving the other way from every other one |
| A per-LXC Proxmox firewall in this change | It needs the datacenter firewall, which also filters the host, and a wider token, for a rule that blocks nothing until a VPN exists. smith needs the firewall first ([ADR-0032](0032-hermes-network-egress.md)) |
| `ENGRAM_CLOUD_ALLOWED_PROJECTS=*` | Any project name the owner's token sends would be accepted |
| Postgres trusting every connection on the project's network | Traefik shares that network |
| Every service's process with every secret | A flaw in Traefik would hand over the Engram tokens |
