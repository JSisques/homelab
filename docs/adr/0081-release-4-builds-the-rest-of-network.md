---
title: "ADR-0081: Release 4 builds the rest of `network`, starting with Tailscale"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0081: Release 4 builds the rest of `network`, starting with Tailscale

- **Status:** Accepted. Amends [ADR-0012](0012-rollout-order.md)
- **Date:** 2026-12-03

## Decision

Release 4 builds what release 3 left out of `network` ([ADR-0059](0059-release-3-builds-only-the-network-pieces-ai-needs.md)), except the friends VPN, which belongs to `games` ([ADR-0010](0010-vpn-only-access.md)). The pieces are defined in this order:

| Order | Piece | Decided by | Issues |
|-------|-------|------------|--------|
| 1 | Tailscale, the second way in | [ADR-0082](0082-tailscale-subnet-router-in-userspace-networking.md) | [#205](https://github.com/JSisques/homelab/issues/205) to [#207](https://github.com/JSisques/homelab/issues/207) |
| 2 | WireGuard, the admin VPN | [ADR-0083](0083-admin-wireguard-vpn-configured-from-git.md) | [#209](https://github.com/JSisques/homelab/issues/209) to [#211](https://github.com/JSisques/homelab/issues/211) |
| 3 | The shared Traefik and homepage | [ADR-0084](0084-shared-traefik-and-homepage-from-one-list-of-routes.md) | [#212](https://github.com/JSisques/homelab/issues/212) to [#215](https://github.com/JSisques/homelab/issues/215) |
| 4 | DNS while the host is down | [ADR-0085](0085-dns-while-the-host-is-down.md) | [#216](https://github.com/JSisques/homelab/issues/216) |

Tailscale goes first at the owner's choice (2026-12-03). [#205](https://github.com/JSisques/homelab/issues/205), its access policy, is also the base of the admin VPN: both VPNs give the same access.

## Context

After release 3, the order of the remaining domains was open ([open questions](../open-questions.md)). Every domain with a web interface needs Traefik in front and the VPN to reach it from outside, so building another domain first would mean provisional access that is rebuilt later. Until now nothing let the owner reach the homelab from outside the LAN, although the documentation says services are reached "from the LAN and the VPN".

The alternative was a domain with persistent data, such as `tools` or `media`: visible value sooner, but it first needs the service data backups that are still undecided.

## Consequences

- The homelab can be reached from outside once release 4 is deployed, and services by name over HTTPS.
- The order of the domains after `network` stays open.
- Release 4 adds three LXC containers: `tailscale` (`208`), `wireguard` (`209`) and `traefik` (`210`).

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| A domain with persistent data first | Needs the undecided service data backups, and access to it would be rebuilt once Traefik and the VPN exist |
| WireGuard before Tailscale | The owner preferred Tailscale first |
