---
title: "ADR-0083: The admin WireGuard VPN runs in the kernel, in its own LXC, with its peers and rules in Git"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0083: The admin WireGuard VPN runs in the kernel, in its own LXC, with its peers and rules in Git

- **Status:** Accepted. Amends [ADR-0010](0010-vpn-only-access.md): accepts the admin VPN of its proposed layout
- **Date:** 2026-12-03

## Decision

| What | Decision | Issue |
|------|----------|-------|
| Placement | Its own LXC `wireguard` in `network`: CT `209`, `192.168.0.209`, 1 core, 512 MiB, 8 GB. Not with Tailscale, so the two ways in do not fail together ([ADR-0037](0037-tailscale-second-access-path.md)) | [#209](https://github.com/JSisques/homelab/issues/209) |
| Software | Kernel WireGuard and the `wireguard-tools` Debian package, configured by a `wireguard` role from Git. The Proxmox host loads the `wireguard` module at boot (`modules-load.d`, from the host role), because an LXC cannot load kernel modules. No web interface | [#209](https://github.com/JSisques/homelab/issues/209) |
| Tunnel | `10.10.0.0/24`, the server at `10.10.0.1`, UDP `51820`. Clients use `192.168.0.203` and `192.168.0.204` as DNS servers | [#209](https://github.com/JSisques/homelab/issues/209) |
| Peers | Each device is an entry in `network/lxc.yaml` with its name, public key and tunnel address. The server's private key is `WIREGUARD_PRIVATE_KEY`, declared only by this LXC ([ADR-0034](0034-per-lxc-secrets.md)). Client private keys never enter the repository: a local script generates a client's key pair and prints its configuration and QR code | [#209](https://github.com/JSisques/homelab/issues/209) |
| Access | Forwarding and masquerade from `wg0` to the LAN, with nftables rules in Git: admin peers reach all of `192.168.0.0/24`, the same access as the tailnet policy ([ADR-0082](0082-tailscale-subnet-router-in-userspace-networking.md)); anything else is dropped | [#209](https://github.com/JSisques/homelab/issues/209) |
| Exposure | A router port forward of UDP `51820` to `192.168.0.209`, a manual step | [#209](https://github.com/JSisques/homelab/issues/209) |
| Endpoint | `vpn.jsisques.net`, an `A` record not proxied by Cloudflare, kept at the home's dynamic public IP by a timer in the LXC. It uses `CLOUDFLARE_DDNS_API_TOKEN`, a token of its own declared only by this LXC, not the certificates' `CLOUDFLARE_DNS_API_TOKEN` ([ADR-0056](0056-internal-domain-and-tls.md)) | [#210](https://github.com/JSisques/homelab/issues/210) |
| Monitoring | Textfile metrics of whether `wg0` is up and whether `vpn.jsisques.net` matches the public IP, with an alert for each | [#211](https://github.com/JSisques/homelab/issues/211) |

## Context

ADR-0010 proposed an admin VPN in `network` and requires access rules on the server, in Git, never in a web interface. The previous repository used `wg-easy`, whose allowed IPs lived in its web interface.

`wireguard-go`, WireGuard in userspace, needs `/dev/net/tun`, which only `root@pam` may pass through to an LXC ([ADR-0082](0082-tailscale-subnet-router-in-userspace-networking.md)). Kernel WireGuard needs only the module loaded on the host; an unprivileged LXC can then create the interface in its own network namespace.

Without masquerade, the router would need a route back to `10.10.0.0/24`, set by hand outside Git. With it, the LAN sees one address, `192.168.0.209`, as it sees `192.168.0.208` for Tailscale.

The home's public IP is assumed dynamic. Clients need a name for it, and `jsisques.net` is already in Cloudflare.

## Consequences

- Every access rule and every peer is in Git: a peer removed from `network/lxc.yaml` can no longer connect after the deploy.
- Adding a device is generating its key pair locally and committing its public key.
- The public surface grows by one UDP port, as ADR-0010 foresaw.
- `vpn.jsisques.net` publishes the home's public IP in the public zone.
- A leak of the DDNS token lets its holder edit the zone, as the certificates' token does; they are separate so each LXC holds only its own.
- The host role gains a module to load at boot.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| `wg-easy` or any web interface | Its rules live outside Git (ADR-0010, rule 3) |
| `wireguard-go` | Needs `/dev/net/tun`, which only `root@pam` may pass through |
| Client private keys in the `.env` or the repository | They belong on the client; the server needs only the public key |
| A route on the router back to the tunnel | A manual setting outside Git; masquerade needs none |
| The certificates' Cloudflare token for DDNS | One leak would reach both uses, and the `traefik` LXC would hold a token it does not need, or this one a token for certificates |
