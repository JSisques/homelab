---
title: "ADR-0037: Tailscale is a second access path alongside WireGuard"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0037: Tailscale is a second access path alongside WireGuard

- **Status:** Accepted. Placement proposed. Amended by [ADR-0082](0082-tailscale-subnet-router-in-userspace-networking.md): the placement is accepted, in userspace networking, with the policy managed by OpenTofu
- **Date:** 2026-11-29

## Decision

1. **Tailscale is added as an alternative way into the homelab.** It does not replace WireGuard: both VPNs from [ADR-0010](0010-vpn-only-access.md) stay.
2. **Its purpose is redundancy.** If WireGuard fails, the homelab is still reachable through Tailscale, and the other way round.
3. **The same access rules apply to both paths.** Restrictions are enforced on the server, in Git ([ADR-0010](0010-vpn-only-access.md), rule 3). The Tailscale access policy (the tailnet policy file) lives in this repository and is pushed to Tailscale from Git, never edited in the Tailscale admin console.

**Proposed:** Tailscale runs in its own LXC in the `network` domain, as a subnet router, separate from the `wireguard` LXC.

## Context

[ADR-0010](0010-vpn-only-access.md) left WireGuard as the only way in. A failure in the `wireguard` LXC, its configuration, or the router port forward locks the owner out until they are back home.

Tailscale connects outbound to its coordination servers and traverses NAT, falling back to Tailscale's relay servers. It needs no router port forward, so it does not depend on the pieces WireGuard depends on.

**Two paths are redundant only if they do not fail together.** If both run in the same LXC, one failure takes down both.

## Consequences

- The owner can still reach the homelab when WireGuard fails.
- No new router port forward: the public surface does not grow.
- Tailscale access depends on an external service and account. That is why WireGuard stays.
- Two access policies must stay consistent: the WireGuard firewall rules and the Tailscale policy file. A rule loosened in one opens a way around the other.
- The Tailscale auth key is a secret, handled as in [ADR-0006](0006-secrets-management.md) and [ADR-0034](0034-per-lxc-secrets.md).

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Replace WireGuard with Tailscale | Access would depend entirely on an external service and account |
| Run Tailscale in the `wireguard` LXC | One failure would take down both paths |
| Edit the Tailscale policy in its admin console | The policy would live outside Git ([ADR-0010](0010-vpn-only-access.md), rule 3) |
