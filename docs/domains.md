# Domains

A **domain** is a folder in this repository and a functional area of the homelab. A domain can contain several LXC containers when the grouping rule requires it.

> **Status: proposed.** `monitoring`, `tools`, and `downloads` (here `media`) were chosen by the owner, and `platform` was confirmed ([ADR-0017](decisions/0017-platform-includes-the-host.md)). The remaining domains are recommendations pending confirmation ([open questions](open-questions.md)).

## Grouping rule

From [ADR-0002](decisions/0002-lxc-grouping-rule.md):

- **Group** services in the same LXC when they share a functional domain.
- **Never group** replicas that exist for redundancy, or services that accept connections from the internet.
- **Always** set CPU and memory limits per container when grouping.

## Catalog

`|` separates LXC containers inside the same domain.

| Domain | LXC containers | Why it is split |
|--------|----------------|-----------------|
| `platform` | Proxmox host (`answer.toml`, host configuration, Grafana Alloy), LXC base, and inside every LXC: common base, Docker, Grafana Alloy | — |
| `control` | deploy agent | — |
| `monitoring` | prometheus, alertmanager, grafana, loki, blackbox-exporter ([ADR-0047](decisions/0047-monitoring-stack.md)) | — |
| `network` | adguard-home-1 \| adguard-home-2 + adguard-home-sync \| traefik + homepage \| wireguard \| tailscale \| egress-proxy + approval bot | DNS replicas (redundancy); WireGuard accepts internet connections; Tailscale is the fallback when WireGuard fails, so they must not fail together ([ADR-0037](decisions/0037-tailscale-second-access-path.md)); the egress proxy is the boundary for an untrusted client ([ADR-0032](decisions/0032-hermes-network-egress.md)) |
| `media` | jellyfin \| downloads (qbittorrent, prowlarr, sonarr, radarr, pyload, metube) | qBittorrent accepts peer connections from the internet |
| `tools` | it-tools, stirling-pdf | — |
| `automation` | n8n | — |
| `ai` | engram \| smith \| hermes \| hermes-gateway \| cookidoo-mcp | smith processes text from public repositories and must not reach the Engram database directly ([ADR-0031](decisions/0031-hermes-engram-memory-scope.md), [ADR-0058](decisions/0058-smith-agent-daemon-and-work-container.md)). Engram shares its LXC with no other service, so a flaw in `cookidoo-mcp` cannot reach the memory of every project ([ADR-0057](decisions/0057-engram-cloud-lxc-tls-and-backup.md)). hermes holds the owner's private data, so it shares neither an LXC nor Engram with smith; hermes-gateway holds the Gmail token and write access to the NAS, out of hermes's reach ([ADR-0094](decisions/0094-hermes-personal-assistant.md), [ADR-0095](decisions/0095-hermes-gateways-for-gmail-and-the-nas.md)) |
| `storage` | rustfs \| pbs \| backup-test | PBS must be a VM. backup-test only proves the service backups, from an LXC to both copies ([ADR-0099](decisions/0099-service-data-backups.md)) |
| `games` | minecraft + friends VPN \| soulfire | Minecraft is reached by people outside the household |

### What goes in `platform`

**The ground every domain stands on**: the Proxmox host, what creates an empty LXC, and what is installed inside every LXC. What is built so far is in [domains/platform.md](domains/platform.md); for `control`, in [domains/control.md](domains/control.md); for `monitoring`, in [domains/monitoring.md](domains/monitoring.md); for `network`, in [domains/network.md](domains/network.md); for `ai`, in [domains/ai.md](domains/ai.md); for `storage`, in [domains/storage.md](domains/storage.md). Anything that runs in one place and is reached over the network belongs to a domain, even if every other service uses it. Traefik and Prometheus are used by everything, and they live in `network` and `monitoring`.

## Removed from the old repository

| Item | Reason |
|------|--------|
| Kubernetes, k3s, Argo CD, Rancher, Kafka, Raspberry Pi workers | Second orchestrator with no benefit ([ADR-0001](decisions/0001-single-deployment-path.md)) |
| obsidian | Not needed |
| portfolio | Hosted elsewhere |
| cloudflared | Nothing needs public HTTP today (YAGNI). Returns when a self-developed app is published ([ADR-0010](decisions/0010-vpn-only-access.md)) |
| Promtail | End of life since 2026-03-02 (Grafana). Replaced by Grafana Alloy in `platform` |
| Portainer | Clicking changes into containers creates drift from Git ([ADR-0047](decisions/0047-monitoring-stack.md)) |
| uptime-kuma | Its checks live in its database, not in Git. Replaced by the blackbox exporter ([ADR-0047](decisions/0047-monitoring-stack.md)) |
| otel-collector | Grafana Alloy already is an OpenTelemetry Collector ([ADR-0047](decisions/0047-monitoring-stack.md)) |
| Tempo | Nothing emits traces yet. Returns with the first self-developed application that needs them ([ADR-0047](decisions/0047-monitoring-stack.md)) |

## Per-domain documents

Each domain gets `docs/domains/<domain>.md` in the same release that adds it.
