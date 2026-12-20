---
title: "Open questions"
owner: TBD
sources:
  - TBD
verified: 7ce0f88
status: current
---
# Open questions

Undecided topics, ordered by the release that needs them. When one is resolved, remove it from here and link the ADR that answers it.

**Needed by** refers to the rollout order in [ADR-0012](adr/0012-rollout-order.md): release 1 is `control` + `platform`, release 2 is `monitoring`, release 3 is `ai` with the pieces of `network` it needs ([ADR-0059](adr/0059-release-3-builds-only-the-network-pieces-ai-needs.md)), release 4 the rest of `network` ([ADR-0081](adr/0081-release-4-builds-the-rest-of-network.md)), release 5 the backups and Hermes ([ADR-0098](adr/0098-release-5-builds-backups-and-hermes.md)), and release 6 Home Assistant ([ROADMAP.md](../ROADMAP.md)).

## Pending confirmation of a recommendation

| Topic | Recommendation | Needed by | Where |
|-------|----------------|-----------|-------|
| Domains beyond monitoring, tools, and media | See the catalog | Each domain's release | [domains.md](architecture/c4-containers.md) |
| One VPN or two | Two: admin VPN in `network`, friends VPN in `games` | `network` / `games` | [ADR-0010](adr/0010-vpn-only-access.md) |

## Needed to build release 1

None left. The six questions found while planning release 1 were answered by [ADR-0024](adr/0024-plan-guard-before-apply.md) to [ADR-0029](adr/0029-renovate-app-and-commit-types.md).

## Not discussed yet

| Topic | What needs deciding | Needed by |
|-------|---------------------|-----------|
| Home Assistant | Which domain it belongs to, since the [catalog](architecture/c4-containers.md) does not list it, and how it runs | Release 6 |
| Order of the remaining domains | Release 5 builds the backups and Hermes ([ADR-0098](adr/0098-release-5-builds-backups-and-hermes.md)) and release 6 Home Assistant. Still open: the order of the other domains | Release 7 |

Service data backups were answered by [ADR-0099](adr/0099-service-data-backups.md) and [ADR-0092](adr/0092-proxmox-backup-server-vm.md), and the NAS backup by [ADR-0093](adr/0093-nas-backup-with-snapshots-and-a-usb-copy.md).

## Documentation not written yet

The architecture-docs layout has documents this repository has no grounded material for. Each needs its values from the owner, not from a guess.

| Document | What needs deciding | Owner |
|----------|---------------------|-------|
| `architecture/nfr.md` | Availability and recovery targets, and retention beyond what the ADRs already fix | TBD |
| `operations/config.md` | Whether to keep one catalog of the settings in the example environment file and the `<domain>/lxc.yaml` inventories, or leave them documented where each is used | TBD |
| `operations/errors.md` | Whether an error catalog is useful for a homelab whose failures surface as alerts | TBD |
| `operations/runbooks/` | Which alerts need a runbook, beyond the acceptance checks in each operations document | TBD |
