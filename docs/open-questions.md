# Open questions

Undecided topics, ordered by the release that needs them. When one is resolved, remove it from here and link the ADR that answers it.

**Needed by** refers to the rollout order in [ADR-0012](decisions/0012-rollout-order.md): release 1 is `control` + `platform`, release 2 is `monitoring`.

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
| How a domain deploys its services | The agent only runs `platform/host/host.yaml` and `platform/base.yaml` ([ADR-0042](decisions/0042-deploy-lock-and-apply-steps.md), `control/agent/src/deploy_agent/deploy.py`). A domain has no way to deploy its Docker Compose project, and `monitoring` is the first domain that needs it | Release 2 |
| Container state without the Docker socket | [ADR-0021](decisions/0021-agent-polling-and-health-check.md) and [ADR-0043](decisions/0043-health-check-of-changed-containers.md) leave a failed container to monitoring. Alloy does not see container state, and cAdvisor needs the Docker socket, which [ADR-0047](decisions/0047-monitoring-stack.md) rejected | Release 2 |
| Service data backups | Code, secrets, and state are covered, but not the data services generate from now on (n8n workflows, the engram database, Jellyfin metadata). What is backed up, where, and the role of PBS | First domain with persistent data |
| Internal domain and TLS | Which domain name services use on the LAN, and how Traefik gets certificates for it ([ADR-0022](decisions/0022-ip-addressing-plan.md)) | `network` |
| DNS during host reboots | Both AdGuard replicas live on the same host, so the LAN has no DNS while it reboots ([ADR-0016](decisions/0016-host-reboot-maintenance-window.md)) | `network` |
| Order of the remaining domains | After `control`, `platform`, and `monitoring` ([ADR-0012](decisions/0012-rollout-order.md)) | Release 3 |
