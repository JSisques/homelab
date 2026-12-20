---
title: "ADR-0085: The LAN accepts no DNS during planned host reboots, and falls back to the router by hand when the host fails"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0085: The LAN accepts no DNS during planned host reboots, and falls back to the router by hand when the host fails

- **Status:** Accepted. Amends [ADR-0016](0016-host-reboot-maintenance-window.md)
- **Date:** 2026-12-03

## Decision

- **Planned reboots are accepted.** The host reboots only in the window of ADR-0016, Saturday at 04:00, only when an update needs it and no deploy runs. The LAN has no DNS for those few minutes.
- **An unplanned host failure has a manual fallback.** The external dead man's switch already alerts when the host does not come back ([ADR-0005](0005-deploy-observability.md)). The owner then sets the router's DHCP to hand out the router itself as DNS server, and back to `192.168.0.203` and `192.168.0.204` once the host is up. A runbook in [network.md](../operations/network.md) holds both steps ([#216](https://github.com/JSisques/homelab/issues/216)).

## Context

Both AdGuard Home replicas live on the Proxmox host ([ADR-0060](0060-adguard-home-replicas-configured-from-git.md)): their redundancy covers the failure of one LXC, not of the host. While the host is down, the LAN cannot resolve any name, so the household has no internet, though the connection itself works.

A planned reboot is short and happens when nobody uses the homelab. An unplanned failure, such as a power cut or broken hardware, can last until the owner is home.

## Consequences

- Planned reboots cost a few minutes without DNS at night.
- During the fallback the household browses without ad blocking, and names under `homelab.jsisques.net` do not resolve; those services are down with the host anyway.
- The fallback is a manual step, and must be undone, or the LAN keeps browsing without AdGuard.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| The router as a permanent third DNS server | Clients do not honour the order of DNS servers: some would ask the router while AdGuard is up, and internal names and blocking would fail at random |
| A third AdGuard Home replica off the host, on the NAS or other hardware | Real redundancy, but on hardware this repository does not manage, for a risk the fallback already covers |
