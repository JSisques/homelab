---
title: C4 containers
owner: TBD
sources:
  - */lxc.yaml
verified: 1cd2945
status: current
---

# C4 containers


A **domain** is a folder in this repository and a functional area of the homelab. A domain can contain several LXC containers when the grouping rule requires it.

> **Status: proposed.** `monitoring`, `tools`, and `downloads` (here `media`) were chosen by the owner, and `platform` was confirmed ([ADR-0017](../adr/0017-platform-includes-the-host.md)). The remaining domains are recommendations pending confirmation ([open questions](../open-questions.md)).

## Layers

| Layer | Tool | Responsibility |
|-------|------|----------------|
| Hypervisor | Proxmox | Runs the LXC containers and VMs, installed unattended ([ADR-0015](../adr/0015-automated-proxmox-host.md)) |
| Provisioning | OpenTofu | Creates LXC containers and VMs ([ADR-0007](../adr/0007-encrypted-remote-state.md)) |
| Configuration | Ansible | Configures the host, installs the platform, and deploys each domain |
| Runtime | Docker Compose | Runs the services, with CPU and memory limits per container |

Kubernetes is intentionally absent ([ADR-0001](../adr/0001-single-deployment-path.md)).

## Catalog

`|` separates LXC containers inside the same domain.

| Domain | LXC containers | Why it is split |
|--------|----------------|-----------------|
| `platform` | Proxmox host (`answer.toml`, host configuration, Grafana Alloy), LXC base, and inside every LXC: common base, Docker, Grafana Alloy | — |
| `control` | deploy agent | — |
| `monitoring` | prometheus, alertmanager, grafana, loki, blackbox-exporter ([ADR-0047](../adr/0047-monitoring-stack.md)) | — |
| `network` | adguard-home-1 \| adguard-home-2 + adguard-home-sync \| traefik + homepage \| wireguard \| tailscale \| egress-proxy + approval bot | DNS replicas (redundancy); WireGuard accepts internet connections; Tailscale is the fallback when WireGuard fails, so they must not fail together ([ADR-0037](../adr/0037-tailscale-second-access-path.md)); the egress proxy is the boundary for an untrusted client ([ADR-0032](../adr/0032-hermes-network-egress.md)) |
| `media` | jellyfin \| downloads (qbittorrent, prowlarr, sonarr, radarr, pyload, metube) | qBittorrent accepts peer connections from the internet |
| `tools` | it-tools, stirling-pdf | — |
| `automation` | n8n | — |
| `ai` | engram \| smith \| hermes \| hermes-gateway \| cookidoo-mcp | smith processes text from public repositories and must not reach the Engram database directly ([ADR-0031](../adr/0031-hermes-engram-memory-scope.md), [ADR-0058](../adr/0058-smith-agent-daemon-and-work-container.md)). Engram shares its LXC with no other service, so a flaw in `cookidoo-mcp` cannot reach the memory of every project ([ADR-0057](../adr/0057-engram-cloud-lxc-tls-and-backup.md)). hermes holds the owner's private data, so it shares neither an LXC nor Engram with smith; hermes-gateway holds the Gmail token and write access to the NAS, out of hermes's reach ([ADR-0094](../adr/0094-hermes-personal-assistant.md), [ADR-0095](../adr/0095-hermes-gateways-for-gmail-and-the-nas.md)) |
| `storage` | rustfs \| pbs \| backup-test | PBS must be a VM. backup-test only proves the service backups, from an LXC to both copies ([ADR-0099](../adr/0099-service-data-backups.md)) |
| `games` | minecraft + friends VPN \| soulfire | Minecraft is reached by people outside the household |

### What goes in `platform`

**The ground every domain stands on**: the Proxmox host, what creates an empty LXC, and what is installed inside every LXC. What is built so far is in [domains/platform.md](deployment.md); for `control`, in [domains/control.md](../features/deploy-agent/operations.md); for `monitoring`, in [domains/monitoring.md](../operations/observability.md); for `network`, in [domains/network.md](../operations/network.md); for `ai`, in [domains/ai.md](../operations/ai.md); for `storage`, in [domains/storage.md](../operations/backups.md). Anything that runs in one place and is reached over the network belongs to a domain, even if every other service uses it. Traefik and Prometheus are used by everything, and they live in `network` and `monitoring`.

## Per-domain documents

Each domain gets `docs/operations/<domain>.md` in the same release that adds it.
