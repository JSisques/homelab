---
title: "ADR-0059: Release 3 ships `ai` with only the pieces of `network` it needs"
owner: TBD
sources:
  - TBD
verified: 7ce0f88
status: current
---
# ADR-0059: Release 3 ships `ai` with only the pieces of `network` it needs

- **Status:** Accepted
- **Date:** 2026-11-30
- **Amends:** [ADR-0012](0012-rollout-order.md), on one domain per release and the order of the remaining domains

## Decision

**Release 3 ships `network` and `ai` together.**

From `network`, it builds only what `ai` needs:

| Built in release 3 | Comes in a later release |
|--------------------|--------------------------|
| `adguard-home-1`, `adguard-home-2` + `adguard-home-sync` | `traefik` + `homepage` |
| `egress-proxy` + approval bot | `wireguard`, `tailscale` |

**Traefik is not needed yet.** Engram Cloud has a Traefik of its own that terminates its TLS ([ADR-0057](0057-engram-cloud-lxc-tls-and-backup.md)), and smith reaches only Engram Cloud and the egress proxy ([ADR-0032](0032-hermes-network-egress.md)).

**The VPN waits.** Until WireGuard or Tailscale exists, the owner's PC syncs with Engram Cloud only from the LAN.

Everything else in ADR-0012 stands: each release is verified before the next one starts, and a domain goes in once the domains it depends on exist.

## Context

ADR-0012 adds one domain per release and left the order of the remaining domains open ([open questions](../open-questions.md)). `ai` depends on `network`:

- **smith reaches the internet only through the egress proxy**, and the approval bot is how the owner allows a domain outside its allowlist ([ADR-0032](0032-hermes-network-egress.md)).
- **Engram Cloud's name exists only in AdGuard.** Its certificate is issued for a name under `homelab.jsisques.net`, whose A records live only in AdGuard ([ADR-0056](0056-internal-domain-and-tls.md)), so no client can reach it by that name without AdGuard.

The rest of `network` serves nothing in `ai`. Building all of it first would delay `ai` by a whole release, with Traefik, homepage and two VPNs that nothing yet uses.

## Consequences

- `ai` is running one release earlier.
- Release 3 is larger than one domain, and a failure in it may come from either one.
- `docs/operations/network.md` describes only the pieces built in release 3, and grows when the rest is added.
- Services keep being reached by IP address and port until Traefik exists, as `monitoring` already is ([domains/monitoring.md](../operations/observability.md)).
- The owner cannot sync with Engram Cloud from outside home until WireGuard or Tailscale exists.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| All of `network` in release 3, `ai` in release 4 | Delays `ai` a whole release for pieces it does not use |
| The pieces `ai` needs in release 3, `ai` in release 4 | AdGuard and the egress proxy would ship with no client to prove they work |
| `ai` behind the shared Traefik of `network` | Engram Cloud already has its own TLS terminator, and smith must not reach the shared Traefik ([ADR-0057](0057-engram-cloud-lxc-tls-and-backup.md)) |
| A VPN in release 3 | Nothing in `ai` needs it. Syncing from the LAN is enough to start |
