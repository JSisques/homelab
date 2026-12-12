# Generate Traefik routes and AdGuard rewrites from one list (#213)

Objective: one list of routes in Git renders the Traefik routers and services of the shared Traefik and the AdGuard Home rewrites to `192.168.0.210` (ADR-0084). Branch: `feat/traefik-routes-list` (from `origin/main` d5be180). Delivery: `ask-on-risk`. Test runners: pytest/ruff for the check, the `Traefik config` and `AdGuard Home config` CI steps run locally with Docker, lychee for docs.

## Specs

Quoted verbatim from issue #213 "Generate Traefik routes and AdGuard rewrites from one list".

- S1: "One list of routes in Git, each entry a name under `homelab.jsisques.net`, its backend (address, port, scheme), and `homepage: true` when it should appear on homepage (opt-in: absent means it does not)."
- S2: "From it the deploy renders: The Traefik router and service of each route (#212)"
- S3: "The AdGuard Home rewrite of each name to `192.168.0.210`, in the primary's configuration, so the replica gets it through sync (ADR-0060)"
- S4: "The homepage entries (#214, only entries with `homepage: true`) and the blackbox probes (#215, every route) read the same list"
- S5: "Engram keeps its own Traefik and its rewrite to `192.168.0.205` (ADR-0057). It may be in the list marked as served by its own Traefik, so no router or rewrite is rendered for it, only its `homepage` flag is read"
- S6: "The routes of today: Grafana, Prometheus and Alertmanager, in the `monitoring` LXC; The web interface of `adguard-home-1` and `adguard-home-2`; The Proxmox web interface, `https://192.168.0.200:8006`, whose self-signed certificate is not verified for that backend only"
- S7: "A CI check that fails when two routes share a name, a name is outside `homelab.jsisques.net`, or a backend skips TLS verification without being marked so in the list"
- S8: "`docs/domains/network.md`: how to add a route"
- S9 (acceptance, post-release): "After the release, every route opens by name over HTTPS from the LAN and the VPN, with no certificate warning"
- S10 (acceptance): "Each name resolves to `192.168.0.210` on both AdGuard replicas"
- S11 (acceptance): "A route added to the list reaches Traefik and AdGuard with one deploy, and nothing else is edited"
- S12 (definition of done): "Documentation updated in the same PR, as the [documentation policy](https://github.com/JSisques/homelab/blob/main/docs/README.md#documentation-policy) requires" and "Any new check is added in the same PR as the first code it checks (ADR-0023)"

Assumptions (not in the issue):
- A1: the list is `routes` of the `traefik` host in `network/lxc.yaml`, as the WireGuard `peers`: every template sees it as `hostvars['traefik'].routes`, so #214 and #215 read it the same way (S4).
- A2: a name is one label under `homelab.jsisques.net`: the wildcard covers one level only, so a deeper name would get a certificate warning (S9).
- A3: no route sets `homepage` yet: which ones appear is #214's decision. The check only requires it to be a boolean.
- A4: Engram is in the list with `own_traefik: true` and no backend (S5); its rewrite to `192.168.0.205` stays written in the primary's file.
- A5: the check lives in `network/routes/`, not `network/traefik/`, which `platform/services.yaml` copies whole into the LXC.

## Tasks

| ID | S# | Files | Risk | Route | Status | Commit |
|----|----|-------|------|-------|--------|--------|
| T1 | S7 | `network/routes/**`, `.github/workflows/ci.yml` (Python job) | item 5 (CI) | inline | done | a92c1f8 |
| T2 | S1, S2, S5, S6, S7 (rendered config), S11 | `network/lxc.yaml`, `network/traefik/traefik/dynamic.yaml.j2`, `.github/workflows/ci.yml` (Traefik job) | item 5 (CI) | inline | done | 60519d8 |
| T3 | S3, S10, S11 | `network/adguard-home-1/adguard-home/AdGuardHome.yaml.j2`, `.github/workflows/ci.yml` (AdGuard job) | item 5 (CI); a broken render breaks LAN DNS, caught by the CI job | inline | done | 60519d8 |
| T4 | S4, S8, S9, S12 | `docs/**` | none (passive docs) | inline | done | (docs commit) |

## Log

- L1 (2026-12-11) Original request: "Tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/213"; the requirements are the issue body quoted in Specs.
- L2 Exploration: `platform/services.yaml` renders `<domain>/<lxc>/**/*.j2` with every inventory (hostvars of every LXC) and recreates the services whose folder changed, so a list change re-renders `dynamic.yaml` and `AdGuardHome.yaml` and recreates Traefik and adguard-home-1 in one deploy (S11). CI renders the same way with `platform/services-render.yaml` (AdGuard job). Backends: Grafana `192.168.0.202:3000`, Prometheus `:9090`, Alertmanager `:9093` (published by `monitoring/monitoring/compose.yaml`), AdGuard web `:80` on `.203` and `.204`, Proxmox `https://192.168.0.200:8006`.
- L3 Evidence. T1: pytest RED 36 failed (no script), GREEN 36 passed; ruff check and format clean (python:3.13-slim). T2/T3: rendered with `platform/services-render.yaml` in `debian:trixie` (ansible-core 2.19): six routers and services, one `serversTransports.proxmox` with `insecureSkipVerify`, six rewrites to `.210`, Engram neither routed nor rewritten to `.210`. Filtering uses a `namespace` loop with `default(false)` instead of `rejectattr`, which strict undefined would trip on routes without `own_traefik`. The `traefik` and `adguard-home` jobs ran step by step (bash -e, `GITHUB_ENV` applied) in `docker:29-dind`: GREEN all 7 + 4 steps; RED on a mutated copy (base templates of `origin/main`, a duplicate route, `serversTransport.insecureSkipVerify` in `traefik.yaml`): `Check the routes` fails, `Check every route is routed` reports a 404 per route, `Check both replicas` reports each name resolving elsewhere on both replicas. actionlint rc 0. T4: lychee offline with fragments 0 errors.
- L5 Independent verification (gentle-ai-verify, baseline d5be180, HEAD f21d9a8): S1-S8, S10 (offline), S12 met; S11 met by playbook logic; S9-S11 live parts post-release. No blockers. Its probes kept in `network/routes/tests/test_routes_check_probes.py`. Advisory 1 taken: TCP servers transports (`tcp.serversTransports.*.tls.insecureSkipVerify`, static `tcpServersTransport`) were not checked: RED 2 failed / 41 passed, GREEN 43 passed. Advisories left: a duplicate name renders duplicate YAML keys (CI still fails in `Check the routes`); the dig check sees public answers when a rewrite is missing (still fails).
- L6 Native review (lineage review-96dd74a5282573f0, lenses risk/reliability, consent granted, base d5be180 to 7839902): approved and acknowledged. Advisory, left as follow-ups: the Proxmox hop skips TLS verification as S6 asks, and could pin the Proxmox certificate (`rootCAs` or server name) instead (R1); the template has no guard of its own against duplicate names, which the check stops first (R3).
- L4 Not covered (post-release, S9-S11 on the real LXCs): names opening over HTTPS without warning from the LAN and both VPNs, resolution on both replicas, a route added in one deploy. Follow-ups outside #213: Grafana's `GF_SERVER_ROOT_URL` is still `http://192.168.0.202:3000`, so the links Grafana builds (alerts) keep the address; whether `homepage` is set per route is #214's choice (A3).
