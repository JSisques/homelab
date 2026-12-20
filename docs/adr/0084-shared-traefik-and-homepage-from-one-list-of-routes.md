---
title: "ADR-0084: The shared Traefik and homepage run in one LXC, configured from one list of routes"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0084: The shared Traefik and homepage run in one LXC, configured from one list of routes

- **Status:** Accepted
- **Date:** 2026-12-03

## Decision

| What | Decision | Issue |
|------|----------|-------|
| Placement | One LXC `traefik` in `network`: CT `210`, `192.168.0.210`, 1 core, 1 GiB, 8 GB. Traefik and homepage in its Compose project, with per-container limits ([ADR-0002](0002-lxc-grouping-rule.md)) | [#212](https://github.com/JSisques/homelab/issues/212) |
| Entry points | `443` with TLS; `80` only redirects to `443`. No router port forward ([ADR-0010](0010-vpn-only-access.md)) | [#212](https://github.com/JSisques/homelab/issues/212) |
| Certificate | One wildcard certificate `*.homelab.jsisques.net`, which also covers `homelab.jsisques.net`, from Let's Encrypt with the DNS-01 challenge and `CLOUDFLARE_DNS_API_TOKEN` ([ADR-0056](0056-internal-domain-and-tls.md)) | [#212](https://github.com/JSisques/homelab/issues/212), [#214](https://github.com/JSisques/homelab/issues/214) |
| Configuration | Traefik's file provider, from Git. No Docker labels and no Docker socket: the backends live in other LXC containers | [#212](https://github.com/JSisques/homelab/issues/212) |
| Routes | One list in Git: each entry a name under `homelab.jsisques.net`, its backend, and `homepage: true` when it should appear on homepage. The deploy renders from it the Traefik routers, the AdGuard Home rewrites to `192.168.0.210`, the homepage entries and the blackbox probes | [#213](https://github.com/JSisques/homelab/issues/213) |
| First routes | Grafana, Prometheus, Alertmanager, the web interface of both AdGuard Home replicas, and the Proxmox web interface, whose self-signed certificate is not verified for that backend only | [#213](https://github.com/JSisques/homelab/issues/213) |
| Engram | Stays behind its own Traefik ([ADR-0057](0057-engram-cloud-lxc-tls-and-backup.md)). It may be in the list, marked as served by its own Traefik, only for homepage | [#213](https://github.com/JSisques/homelab/issues/213) |
| homepage | At `https://homelab.jsisques.net`, configured from Git. Shows only the entries with `homepage: true`, each with its name and a green or red status. No widgets that need API keys | [#214](https://github.com/JSisques/homelab/issues/214) |
| Monitoring | Traefik's metrics in Prometheus, a blackbox probe for every route, whether it is on homepage or not, and an alert when the certificate expires in less than 14 days | [#215](https://github.com/JSisques/homelab/issues/215) |

## Context

In the previous repository, adding a service touched six places, among them Traefik, Prometheus, blackbox and homepage ([ADR-0002](0002-lxc-grouping-rule.md)). One list from which every one of them is rendered makes a new route one entry.

Not every service is worth a link on homepage: smith has no web interface, and Prometheus or Alertmanager may not be wanted on the front page. Showing a service is therefore opt-in, per entry (the owner, 2026-12-03). Monitoring is not: every route is probed.

Each name with its own certificate is published in the Certificate Transparency logs; a wildcard publishes only the wildcard ([ADR-0056](0056-internal-domain-and-tls.md)). A wildcard does not cover the bare name, which homepage uses, so the certificate lists both.

## Consequences

- A new service behind Traefik is one entry in the list and one deploy.
- The AdGuard rewrites of routed names are rendered, no longer written by hand.
- Every name behind Traefik resolves to one address, so the firewall cannot restrict by service; this is why Engram keeps its own Traefik.
- A failure of the `traefik` LXC makes every routed service unreachable by name, though each still answers on its own address.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Engram behind the shared Traefik | ADR-0057 already rejected it: the firewall cannot restrict by requested host |
| Docker labels as the configuration | The backends are not containers of this LXC |
| A certificate per name | Publishes each service's name in Certificate Transparency |
| Every route on homepage | Shows services nobody opens from there |
| homepage, routes and probes each configured separately | The six places the previous repository had |
