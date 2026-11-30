# Open questions

Undecided topics, ordered by the release that needs them. When one is resolved, remove it from here and link the ADR that answers it.

**Needed by** refers to the rollout order in [ADR-0012](decisions/0012-rollout-order.md): release 1 is `control` + `platform`, release 2 is `monitoring`, release 3 is `ai` with the pieces of `network` it needs ([ADR-0059](decisions/0059-release-3-builds-only-the-network-pieces-ai-needs.md)).

## Pending confirmation of a recommendation

| Topic | Recommendation | Needed by | Where |
|-------|----------------|-----------|-------|
| Domains beyond monitoring, tools, and media | See the catalog | Each domain's release | [domains.md](domains.md) |
| One VPN or two | Two: admin VPN in `network`, friends VPN in `games` | `network` / `games` | [ADR-0010](decisions/0010-vpn-only-access.md) |
| Where Tailscale runs | Its own LXC in `network`, as a subnet router | `network` | [ADR-0037](decisions/0037-tailscale-second-access-path.md) |

## Needed to build release 1

None left. The six questions found while planning release 1 were answered by [ADR-0024](decisions/0024-plan-guard-before-apply.md) to [ADR-0029](decisions/0029-renovate-app-and-commit-types.md).

## Not discussed yet

| Topic | What needs deciding | Needed by |
|-------|---------------------|-----------|
| Service data backups | Code, secrets, state, and the Engram database ([ADR-0057](decisions/0057-engram-cloud-lxc-tls-and-backup.md)) are covered, but not the data other services generate from now on (n8n workflows, Jellyfin metadata). What is backed up, where, and the role of PBS | First domain with persistent data |
| NAS backup | The NAS has no copy anywhere else, and whether it keeps snapshots is unknown. A failed disk, or ransomware on a PC that mounts it, loses its files for good. What protects it (snapshots, an off-site copy), and how a restore is tested | Before the personal assistant ([ADR-0058](decisions/0058-smith-agent-daemon-and-work-container.md)) reads the NAS. Planned: it mounts the NAS read-only and only proposes what to clean up or move, and the owner applies it |
| DNS during host reboots | Both AdGuard replicas live on the same host, so the LAN has no DNS while it reboots ([ADR-0016](decisions/0016-host-reboot-maintenance-window.md)) | `network` |
| Order of the remaining domains | After release 3, which ships `ai` with AdGuard and the egress proxy of `network` ([ADR-0059](decisions/0059-release-3-builds-only-the-network-pieces-ai-needs.md)). Still open: when the rest of `network` (Traefik, homepage, WireGuard, Tailscale) and the other domains go in | Release 4 |
