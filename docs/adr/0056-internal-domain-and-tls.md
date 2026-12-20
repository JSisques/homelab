---
title: "ADR-0056: Services are named under `homelab.jsisques.net`, resolved only by AdGuard, with Let's Encrypt certificates from the DNS-01 challenge"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0056: Services are named under `homelab.jsisques.net`, resolved only by AdGuard, with Let's Encrypt certificates from the DNS-01 challenge

- **Status:** Accepted. Amended by [ADR-0075](0075-dns-01-without-a-local-propagation-check.md): Traefik waits for Cloudflare instead of checking the TXT record from the LAN
- **Date:** 2026-11-30
- **Answers:** the internal domain and TLS left open by [ADR-0022](0022-ip-addressing-plan.md)

## Decision

- **Services are named under `homelab.jsisques.net`**, such as `grafana.homelab.jsisques.net`.
- **Their A records exist only in AdGuard.** The public `jsisques.net` zone in Cloudflare holds no A record for them, so the names and private IP addresses of services are not published.
- **Certificates come from Let's Encrypt with the DNS-01 challenge on Cloudflare.** The challenge only writes a TXT record in the public zone, so nothing is exposed to the internet ([ADR-0010](0010-vpn-only-access.md)).
- **The Cloudflare API token can only edit DNS in the `jsisques.net` zone.** It is a key in the `.env`, declared only by the inventories of the LXC containers that request certificates ([ADR-0034](0034-per-lxc-secrets.md)).

## Context

[ADR-0022](0022-ip-addressing-plan.md) gives IP addresses to LXC containers, never to services: services are reached by name through Traefik and the AdGuard DNS. It left open which domain those names use, and how Traefik gets certificates for them.

The owner already holds `jsisques.net` in Cloudflare. A subdomain of a real domain can get certificates from a public CA, which every browser and client already trusts. Names under a private domain such as `home.arpa` cannot.

The HTTP-01 and TLS-ALPN-01 challenges require Let's Encrypt to reach the server from the internet, which [ADR-0010](0010-vpn-only-access.md) forbids. DNS-01 only requires writing a TXT record through the Cloudflare API.

Public A records would add no availability. Every service runs on the same host as AdGuard ([ADR-0016](0016-host-reboot-maintenance-window.md)), so while the host reboots the services are down too, and resolving their names elsewhere does not help.

## Consequences

- Every client trusts the certificates without installing anything, including phones on the VPN.
- A new service needs no DNS change in Cloudflare, only its record in AdGuard.
- Outside the LAN and the VPN, the names do not resolve, and nothing reveals which services exist or their addresses.
- Certificates are logged in the public Certificate Transparency logs. Each name that gets its own certificate becomes public there, though not its address. A wildcard certificate for `*.homelab.jsisques.net` publishes only the wildcard.
- Renewing a certificate needs the Cloudflare API and Let's Encrypt to be reachable from the LXC that requests it. An outage of either delays renewal, not service: certificates last 90 days and renew well before they expire.
- A leaked Cloudflare token lets its holder edit the public `jsisques.net` zone, and so issue certificates for any name in it. The token is limited to DNS in that zone, and only the LXC containers that request certificates receive it.
- A client that does not use AdGuard needs the name some other way, such as an entry in `/etc/hosts`.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Public A records in Cloudflare | Publishes the names and private IP addresses of every service, and adds no availability: the services are down whenever AdGuard is |
| An internal CA | Its root certificate has to be installed on every client, and its own key protected and backed up. Clients that cannot install it show warnings |
| Certificates for IP addresses | IP addresses belong to LXC containers, not services ([ADR-0022](0022-ip-addressing-plan.md)), so one address serves many names. Let's Encrypt does not issue them for private addresses |
