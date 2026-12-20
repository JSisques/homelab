---
title: C4 context
owner: TBD
sources:
  - */lxc.yaml
  - platform/**
verified: 36a6566
status: current
---

# C4 context


One Proxmox server runs a small number of LXC containers. OpenTofu creates them, Ansible configures them, and Docker Compose runs the services inside them. An agent inside the LAN applies every release automatically.

## System context

The homelab is one Proxmox server that runs the services declared in this repository. Its only user today is the owner, who reaches it over the LAN and the two VPNs; the planned `games` domain would also be reached by people outside the household ([Catalog](c4-containers.md#catalog)). Every external system below is referenced in the repository; every arrow out starts inside the house ([ADR-0004](../adr/0004-pull-based-deployment.md)).

```mermaid
flowchart LR
    owner(["Owner<br/>uses the homelab over the LAN and the VPNs"])
    homelab["<b>Homelab</b><br/>one Proxmox server running the services from Git"]
    gh["GitHub<br/>code, releases, issues"]
    ghcr["GHCR<br/>container images"]
    s3["AWS S3<br/>state and encrypted backups"]
    tg["Telegram<br/>the bots"]
    hc["healthchecks.io<br/>dead man's switch"]
    tsn["Tailscale<br/>tailnet"]
    oai["OpenAI<br/>model API"]
    ant["Anthropic<br/>Claude API"]
    gmail["Gmail API"]
    nas["NAS<br/>192.168.0.111, CIFS share"]
    cf["Cloudflare<br/>DNS and DDNS"]

    owner -->|"publishes releases, raises issues, approves on Telegram"| homelab
    owner <-->|"alerts, notifications, approval buttons"| tg
    homelab -->|"polls releases and issues"| gh
    homelab -->|"pulls images, via the egress proxy"| ghcr
    homelab -->|"OpenTofu state, age-encrypted backups"| s3
    homelab -->|"alerts, notifications, approval requests"| tg
    homelab -->|"heartbeat"| hc
    homelab -->|"subnet router joins the tailnet"| tsn
    homelab -->|"Hermes model calls, via the egress proxy"| oai
    homelab -->|"smith's Claude calls, via the egress proxy"| ant
    homelab -->|"hermes-gateway reads and labels mail"| gmail
    homelab <-->|"host mounts the share as backup storage"| nas
    homelab -->|"DNS-01 challenge, DDNS updates"| cf
```

The boxes inside the house are in the [Overview](#overview) diagram below, not repeated here.

| System | What for | Where in code |
|--------|----------|---------------|
| GitHub | Code and releases the deploy agent applies; issues and pull requests smith works; CI builds the images | `control/agent/src/deploy_agent/release.py`, `ai/smith/daemon/src/smith_daemon/github.py`, `.github/workflows/` |
| GHCR | The smith work container image ([ADR-0067](../adr/0067-smith-work-container-image-built-by-ci-on-ghcr.md)) and the Hermes image | `network/lxc.yaml` (`registry_allowlist`), `.github/workflows/` |
| AWS S3 | The encrypted OpenTofu state, Engram's daily dump, the age-encrypted service backup copies | `platform/state-bucket/`, `ai/backup-bucket/`, `storage/backup-bucket/` |
| Telegram | Alertmanager alerts, smith notifications, the approval bot, the Hermes and hermes-gateway bots | `monitoring/lxc.yaml`, `ai/smith/daemon/src/smith_daemon/telegram.py`, `network/approval-bot/`, `ai/hermes-gateway/src/hermes_gateway/telegram.py` |
| healthchecks.io | The dead man's switch heartbeat | `monitoring/lxc.yaml` (`ALERTMANAGER_HEALTHCHECKS_PING_URL`), `monitoring/monitoring/compose.yaml:63` |
| Tailscale | The second access path, the subnet router advertising the LAN ([ADR-0082](../adr/0082-tailscale-subnet-router-in-userspace-networking.md)) | `platform/roles/tailscale/`, `tailscale.tf` |
| OpenAI | Hermes Agent's model ([ADR-0094](../adr/0094-hermes-personal-assistant.md)) | `ai/lxc.yaml` (`HERMES_OPENAI_API_KEY`), `network/lxc.yaml` (`api.openai.com`) |
| Anthropic | smith's Claude Code ([ADR-0069](../adr/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)) | `ai/lxc.yaml` (`SMITH_CLAUDE_CODE_OAUTH_TOKEN`), `network/lxc.yaml` (`api.anthropic.com`) |
| Gmail | The hermes-gateway's mail access, read and label only ([ADR-0095](../adr/0095-hermes-gateways-for-gmail-and-the-nas.md)) | `ai/hermes-gateway/src/hermes_gateway/gmail.py`, `ai/lxc.yaml` (`HERMES_GATEWAY_GMAIL_*`) |
| NAS | The host mounts the `homelab` CIFS share as Proxmox backup storage ([ADR-0093](../adr/0093-nas-backup-with-snapshots-and-a-usb-copy.md)) | `platform/host/host.yaml:100` |
| Cloudflare | The DNS-01 wildcard certificate ([ADR-0056](../adr/0056-internal-domain-and-tls.md)) and the DDNS record of `vpn.jsisques.net` | `network/lxc.yaml` (`CLOUDFLARE_DNS_API_TOKEN`, `CLOUDFLARE_DDNS_API_TOKEN`) |

## Overview

```mermaid
flowchart LR
  subgraph internet["Internet"]
    GH["GitHub<br/>code and releases"]
    S3["AWS S3<br/>encrypted OpenTofu state"]
    DMS["Dead man's switch"]
    TG["Telegram"]
  end

  subgraph home["Home LAN"]
    subgraph pve["Proxmox host"]
      CTRL["control LXC<br/>deploy agent + .env"]
      MON["monitoring LXC<br/>Prometheus, Alertmanager, Grafana"]
      DOM["domain LXCs<br/>network, media, tools..."]
    end
    NAS["NAS"]
  end

  CTRL -- "polls releases" --> GH
  CTRL -- "reads and writes state" --> S3
  CTRL -- "OpenTofu + Ansible" --> pve
  MON -- "scrapes metrics" --> CTRL
  MON -- "scrapes metrics" --> DOM
  MON -- "alerts" --> TG
  MON -- "heartbeat, sender not decided" --> DMS
  DMS -- "alerts on silence" --> TG
  pve -- "mounts" --> NAS
```

Every arrow between the house and the internet starts inside the house. Nothing on the internet opens a connection to the homelab ([ADR-0004](../adr/0004-pull-based-deployment.md)).

## Addressing

| Range | Contents |
|-------|----------|
| `.10` – `.199` | Router DHCP. Also holds the NAS at `.111` |
| `.200` | Proxmox host |
| `.201` – `.250` | LXC containers and VMs. `control` is `.201`. The Proxmox VMID equals the last octet |

IP addresses belong to LXC containers, never to services: services are reached by name ([ADR-0022](../adr/0022-ip-addressing-plan.md)).

## Grouping rule

From [ADR-0002](../adr/0002-lxc-grouping-rule.md):

- **Group** services in the same LXC when they share a functional domain.
- **Never group** replicas that exist for redundancy, or services that accept connections from the internet.
- **Always** set CPU and memory limits per container when grouping.

## Removed from the old repository

| Item | Reason |
|------|--------|
| Kubernetes, k3s, Argo CD, Rancher, Kafka, Raspberry Pi workers | Second orchestrator with no benefit ([ADR-0001](../adr/0001-single-deployment-path.md)) |
| obsidian | Not needed |
| portfolio | Hosted elsewhere |
| cloudflared | Nothing needs public HTTP today (YAGNI). Returns when a self-developed app is published ([ADR-0010](../adr/0010-vpn-only-access.md)) |
| Promtail | End of life since 2026-03-02 (Grafana). Replaced by Grafana Alloy in `platform` |
| Portainer | Clicking changes into containers creates drift from Git ([ADR-0047](../adr/0047-monitoring-stack.md)) |
| uptime-kuma | Its checks live in its database, not in Git. Replaced by the blackbox exporter ([ADR-0047](../adr/0047-monitoring-stack.md)) |
| otel-collector | Grafana Alloy already is an OpenTelemetry Collector ([ADR-0047](../adr/0047-monitoring-stack.md)) |
| Tempo | Nothing emits traces yet. Returns with the first self-developed application that needs them ([ADR-0047](../adr/0047-monitoring-stack.md)) |
