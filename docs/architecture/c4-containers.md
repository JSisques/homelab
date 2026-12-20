---
title: C4 containers
owner: TBD
sources:
  - */lxc.yaml
  - */vm.yaml
verified: e4d4ef2
status: current
---

# C4 containers


A **domain** is a folder in this repository and a functional area of the homelab. A domain can contain several LXC containers when the grouping rule requires it.

> **Status: proposed.** `monitoring`, `tools`, and `downloads` (here `media`) were chosen by the owner, and `platform` was confirmed ([ADR-0017](../adr/0017-platform-includes-the-host.md)). The remaining domains are recommendations pending confirmation ([open questions](../open-questions.md)).

## Containers

Every LXC and VM declared in a `<domain>/lxc.yaml` or `<domain>/vm.yaml`, on the Proxmox host. The `media`, `tools`, `automation` and `games` containers of the [Catalog](#catalog) are not built yet and are not drawn. smith, hermes and hermes-gateway reach the internet only through the egress proxy ([ADR-0032](../adr/0032-hermes-network-egress.md), ADR-0065), and the egress proxy only reaches the allowlisted hosts of `network/lxc.yaml`.

```mermaid
flowchart TB
    gh["GitHub<br/>(external)"]
    s3["AWS S3<br/>(external)"]
    tg["Telegram<br/>(external)"]

    subgraph pve["Proxmox host (192.168.0.200)"]
        subgraph control["control"]
            ctl["control (CT 201)<br/>deploy agent"]
        end
        subgraph monitoring["monitoring"]
            mon["monitoring (CT 202)<br/>Prometheus, Alertmanager, Grafana, Loki, blackbox"]
        end
        subgraph network["network"]
            adh1["adguard-home-1 (CT 203)"]
            adh2["adguard-home-2 (CT 204)"]
            squid["egress-proxy (CT 206)<br/>Squid + approval bot"]
            tsn["tailscale (CT 208)"]
            wg["wireguard (CT 209)"]
            trf["traefik (CT 210)<br/>Traefik + homepage"]
        end
        subgraph ai["ai"]
            eng["engram (CT 205)<br/>Engram Cloud, Postgres, own Traefik"]
            smith["smith (CT 207)<br/>smith daemon"]
            hermes["hermes (CT 212)<br/>Hermes Agent, Hindsight"]
            hgw["hermes-gateway (CT 213)<br/>MCP server"]
        end
        subgraph storage["storage"]
            pbs["pbs (VM 211)<br/>Proxmox Backup Server"]
            bt["backup-test (CT 214)"]
        end
    end

    ctl -->|"polls releases, applies them"| gh
    smith -->|"polls issues, pushes branches, opens PRs"| gh
    mon -->|"scrapes Alloy (:12345) on the host and every LXC"| pve
    trf -->|"routes by name, TLS terminated"| mon
    trf --> adh1
    trf --> adh2
    smith -->|":3128, allowlisted"| squid
    hermes -->|":3128, browser :3130"| squid
    hgw -->|":3128, allowlisted"| squid
    hermes -->|"MCP :8000, proposes plans"| hgw
    mon -->|"alerts"| tg
    smith -->|"notifications"| tg
    squid -->|"approval buttons"| tg
    hgw -->|"plans for the owner to approve"| tg
    hermes -->|"service backup :8007"| pbs
    hgw -->|"service backup :8007"| pbs
    bt -->|"service backup :8007"| pbs
    eng -->|"daily age-encrypted dump"| s3
    hermes -->|"age-encrypted copy"| s3
    hgw -->|"age-encrypted copy"| s3
    bt -->|"age-encrypted copy"| s3
```

| Container | Domain | Id | IP | What it runs | Source |
|---|---|---|---|---|---|
| Proxmox host | `platform` | host | 192.168.0.200 | Proxmox VE, Grafana Alloy, the NAS mount, the Saturday reboot window | `platform/host/host.yaml` |
| control | `control` | CT 201 | 192.168.0.201 | The deploy agent | `control/lxc.yaml:8` |
| monitoring | `monitoring` | CT 202 | 192.168.0.202 | Prometheus, Alertmanager, Grafana, Loki, blackbox exporter; the pilot merge check | `monitoring/lxc.yaml:7` |
| adguard-home-1 | `network` | CT 203 | 192.168.0.203 | AdGuard Home, the primary, configured from Git | `network/lxc.yaml:11` |
| adguard-home-2 | `network` | CT 204 | 192.168.0.204 | AdGuard Home, the replica, synced from the primary | `network/lxc.yaml:21` |
| engram | `ai` | CT 205 | 192.168.0.205 | Engram Cloud, its Postgres, and a Traefik of its own | `ai/lxc.yaml:12` |
| egress-proxy | `network` | CT 206 | 192.168.0.206 | Squid (ports 3128, 3129, 3130) and the approval bot | `network/lxc.yaml:34` |
| smith | `ai` | CT 207 | 192.168.0.207 | The smith daemon | `ai/lxc.yaml:48` |
| tailscale | `network` | CT 208 | 192.168.0.208 | tailscaled, the subnet router in userspace networking | `network/lxc.yaml:167` |
| wireguard | `network` | CT 209 | 192.168.0.209 | The kernel WireGuard VPN server | `network/lxc.yaml:185` |
| traefik | `network` | CT 210 | 192.168.0.210 | The shared Traefik and homepage | `network/lxc.yaml:215` |
| pbs | `storage` | VM 211 | 192.168.0.211 | Proxmox Backup Server | `storage/vm.yaml:11` |
| hermes | `ai` | CT 212 | 192.168.0.212 | Hermes Agent and its Hindsight memory | `ai/lxc.yaml:101` |
| hermes-gateway | `ai` | CT 213 | 192.168.0.213 | The hermes-gateway MCP server | `ai/lxc.yaml:176` |
| backup-test | `storage` | CT 214 | 192.168.0.214 | The test service the service backups prove themselves on | `storage/lxc.yaml:10` |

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
