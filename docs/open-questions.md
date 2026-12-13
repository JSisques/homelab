# Open questions

Undecided topics, ordered by the release that needs them. When one is resolved, remove it from here and link the ADR that answers it.

**Needed by** refers to the rollout order in [ADR-0012](decisions/0012-rollout-order.md): release 1 is `control` + `platform`, release 2 is `monitoring`, release 3 is `ai` with the pieces of `network` it needs ([ADR-0059](decisions/0059-release-3-builds-only-the-network-pieces-ai-needs.md)), release 4 the rest of `network` ([ADR-0081](decisions/0081-release-4-builds-the-rest-of-network.md)), release 5 the backups and Hermes ([ADR-0090](decisions/0090-release-5-builds-backups-and-hermes.md)), and release 6 Home Assistant ([ROADMAP.md](../ROADMAP.md)).

## Pending confirmation of a recommendation

| Topic | Recommendation | Needed by | Where |
|-------|----------------|-----------|-------|
| Domains beyond monitoring, tools, and media | See the catalog | Each domain's release | [domains.md](domains.md) |
| One VPN or two | Two: admin VPN in `network`, friends VPN in `games` | `network` / `games` | [ADR-0010](decisions/0010-vpn-only-access.md) |

## Needed to build release 1

None left. The six questions found while planning release 1 were answered by [ADR-0024](decisions/0024-plan-guard-before-apply.md) to [ADR-0029](decisions/0029-renovate-app-and-commit-types.md).

## Not discussed yet

| Topic | What needs deciding | Needed by |
|-------|---------------------|-----------|
| Home Assistant | Which domain it belongs to, since the [catalog](domains.md) does not list it, and how it runs | Release 6 |
| Order of the remaining domains | Release 5 builds the backups and Hermes ([ADR-0090](decisions/0090-release-5-builds-backups-and-hermes.md)) and release 6 Home Assistant. Still open: the order of the other domains | Release 7 |

Service data backups were answered by [ADR-0091](decisions/0091-service-data-backups.md) and [ADR-0092](decisions/0092-proxmox-backup-server-vm.md), and the NAS backup by [ADR-0093](decisions/0093-nas-backup-with-snapshots-and-a-usb-copy.md).
