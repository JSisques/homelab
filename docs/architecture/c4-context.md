---
title: C4 context
owner: TBD
sources:
  - */lxc.yaml
  - platform/**
verified: 1cd2945
status: current
---

# C4 context


One Proxmox server runs a small number of LXC containers. OpenTofu creates them, Ansible configures them, and Docker Compose runs the services inside them. An agent inside the LAN applies every release automatically.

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
