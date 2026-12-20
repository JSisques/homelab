---
title: "ADR-0031: Hermes shares Engram memory only for the projects it works on"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0031: Hermes shares Engram memory only for the projects it works on

- **Status:** Accepted. Amended by [ADR-0057](0057-engram-cloud-lxc-tls-and-backup.md): where Engram Cloud runs and how it serves TLS. Amended by [ADR-0058](0058-smith-agent-daemon-and-work-container.md): the agent and its `topic_key` prefix are renamed `smith`
- **Date:** 2026-11-28

## Decision

Hermes and its OpenCode use Engram, synced with a separate Engram Cloud server that the owner also syncs with, so the owner's work and Hermes's work share one memory.

**Scope:** Hermes reads and writes memory only for the projects of the repositories it is allowed to work on ([ADR-0030](0030-hermes-issue-to-pull-request-agent.md)).

| Rule | How it is enforced |
|------|--------------------|
| Hermes has its own identity | A managed Engram Cloud user for Hermes, with its own managed token. The server needs `ENGRAM_CLOUD_TOKEN_PEPPER` |
| Hermes only reaches allowed projects | One project grant per allowed repository (`--grant-project`). Managed users are deny-by-default: any other project returns `403` |
| Removing access is immediate | Revoking a grant or the token applies on the next request |

**Where Hermes runs:** in its own LXC in the `ai` domain, never in the Engram LXC. Hermes reaches Engram only over the network, with its managed token.

**Where Engram Cloud runs:** in the `engram` LXC of the `ai` domain, shared with `cookidoo-mcp` as the catalog groups them ([domains.md](../architecture/c4-containers.md)). It runs with its Postgres database. Clients with a bearer token require HTTPS, so **Engram Cloud serves its own TLS certificate**, and Hermes connects to it directly, not through Traefik ([ADR-0032](0032-hermes-network-egress.md)).

**Telling Hermes's memories apart**, in two layers:

1. **Server attribution, for audit.** Hermes syncs through `POST /sync/mutations/push`, which records the authenticated user on every synced chunk. The client cannot change it.
2. **`hermes/` prefix in `topic_key`, for daily use.** Every memory Hermes saves uses a `topic_key` starting with `hermes/`, so the owner can filter its memories and delete them in bulk.

## Context

Shared memory works both ways. Without limits, Hermes would read memories of every project the owner has, and what it writes would reach the owner's own sessions. An instruction injected through a public issue and saved as a memory would move from a public repository into the owner's agent.

Verified in the Engram documentation and source (`gentleman-programming/engram`, 2026-11-28):

- `DOCS.md`, *Managed users, tokens, and CLI bootstrap*: managed tokens only reach granted projects.
- `DOCS.md`, *Mutation materialization attribution*: `POST /sync/mutations/push` records the authenticated user, and the `created_by` sent by the client is ignored. `POST /sync/push` keeps the `created_by` the client sends, so it can be forged.
- `internal/store/store.go`, observation import: the local observations table has no author column. After a pull, Hermes's memories look the same as the owner's in `mem_search`.

## Consequences

- Hermes cannot read memories of projects outside its allowlist, even if instructed to.
- A compromised Hermes cannot reach the Engram database directly, because it does not share an LXC with Engram. This goes beyond the grouping rule ([ADR-0002](0002-lxc-grouping-rule.md)): Hermes accepts no connections, but it processes text from public repositories.
- The repository allowlist and the Engram grants must change together.
- Attribution lives only on the server. Day-to-day filtering relies on the `hermes/` prefix, which is a convention: an injected instruction can tell Hermes to save without it. The server attribution remains the reliable record.
- Hermes must not sync through `POST /sync/push`, where attribution can be forged.
- Residual risk: an injected memory inside an allowed project still reaches the owner's sessions on that project.
- A flaw in `cookidoo-mcp` shares a container with the memory of every project.
- Engram Cloud needs a certificate of its own, managed apart from Traefik's. Where it comes from depends on the internal domain and TLS of the `network` domain ([open questions](../open-questions.md)), so nobody can sync with it before that is decided.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Access to all of the owner's memory | Exposes unrelated projects and spreads injected memories everywhere |
| The shared `ENGRAM_CLOUD_TOKEN` | Its `ENGRAM_CLOUD_ALLOWED_PROJECTS` allowlist applies to every client of the server, so it cannot limit Hermes alone |
| No way to tell memories apart | An injected memory could not be found or removed |
| Only the `hermes/` prefix | It is a convention, not a guarantee |
| Engram Cloud behind Traefik for Hermes | Traefik fronts every service, and the firewall cannot restrict by requested host. Excluding Hermes from every other router fails open when a new service forgets it |
| Engram Cloud in an LXC of its own | Allowed by the grouping rule ([ADR-0002](0002-lxc-grouping-rule.md)), since neither service accepts connections from the internet. The owner kept the catalog grouping |
| Hermes in the Engram LXC | A compromised Hermes would read the database directly and bypass the grants |
| A new `development` domain for Hermes | A domain with a single service. Hermes is an AI agent that depends on Engram, which is already in `ai` |
