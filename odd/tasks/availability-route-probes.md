# Availability dashboard readable with the route probes (#299)

Objective: one readable, unique name and its own color per blackbox check, legible Checks panel. Branch: `feat/availability-route-probes`. Test runner: pytest (`network/routes`, Docker `python:3.13-slim`), JSON readback, promtool (Docker).

## Specs

- S1: "`max by (service) (probe_success{job=\"blackbox\"})` returns one readable name per check, none repeated in another style"
- S2: "Checks shows every name legible at the default size; no two lines of Response time share a color"
- S3: "Adding a route with one deploy adds its check with a readable name and its own color, and nothing else is edited"
- S4: "Update the service names check in `monitoring.md` and the `promtool`/dashboard tests that pin the names"
- S5 (user decision, L2): keep all probes; each route gets a distinct readable `title` in the route list of `network/lxc.yaml` (e.g. "Grafana via Traefik"), which the template uses for `service`.
- Assumption A1: Response time drops the fixed `byName` colors and uses the `palette-classic` order, so every series, including a later route, gets a distinct color without edits (S2, S3).
- Assumption A2: `routes_check.py` requires a non-empty `title` on every route that is probed (not `own_traefik`), so a route cannot be added without a readable name (S3).

## Tasks

T1 | S3,S5,A2 | network/routes/routes_check.py, network/routes/tests/test_routes_check.py, network/lxc.yaml (titles + schema comment, same commit so CI stays green) | Risk: item 3 (route list schema consumed by CI) | done, delegated | eb9e56f
T2 | S1,S5 | monitoring/monitoring/prometheus/prometheus.yaml.j2 (route and homepage probes use readable titles) | Risk: none | done, delegated | 186d49c
T3 | S2,A1 | monitoring/monitoring/grafana/dashboards/availability.json | Risk: none | done, delegated | e62493c
T4 | S4 | docs/domains/monitoring.md, docs/domains/network.md, docs/repository.md | Risk: none | done, delegated | f172375
T5 | S2,S4 | docs/post-release-checks.md:263 (legend ends at `Proxmox via Traefik`) | Risk: none | done, delegated | 3f177da
T6 | S4,S3 | monitoring/tests/certificates.yaml (verifier blocker), network/routes/tests/test_routes_check.py (verifier probes) | Risk: none | done, delegated | see Log

## Log

- L1 (2026-12-15) Input: https://github.com/JSisques/homelab/issues/299 — "Keep the availability dashboard readable with the probes of the Traefik routes". Goal, Problem, Scope and Acceptance criteria as in the issue body; quoted in S1-S4.
- L2 (2026-12-15) User decision on duplicates (grafana/prometheus/proxmox routes share a backend with the direct checks): "Distinct route titles (Recommended)": keep all 15 probes; each route gets a title such as "Grafana via Traefik" or "AdGuard primary web".
- L3 Explore map: route loop `prometheus.yaml.j2:72-77` (`service: {{ route.name }}`), homepage probe `:80-83`; routes `network/lxc.yaml:158-199`; `routes_check.py:36` ROUTE_KEYS rejects unknown keys; dashboard Checks panel id 1 `availability.json:17-58`, Response time id 4 overrides `:191-200`; docs `monitoring.md:534-549`. Base commit 846cfc4.
- L4 Gates (parent re-run): T1 Docker pytest network/routes 50 passed, ruff clean; routes_check on real routes "OK: 7 route(s) ... each title once" (worker). T1 first worker run produced no changes; one retry succeeded. T2 render + `promtool check config` SUCCESS, rendered service labels: Grafana, Prometheus, Engram Cloud, 6 route titles, Homepage, Proxmox, AdGuard primary/replica, Egress proxy, Egress proxy registry. T3 JSON check OK (panel 4 overrides [], palette-classic; panel 1 valueSize 16, minViz 200x60, h 8; no overlap); Grafana 13.3.2 provisioned it with no dashboard error (worker). T4/T5 passive docs: readback, no "eight names" left.
- L5 Final verify (Opus, 846cfc4..3f177da): S1, S2 (offline), S3, S5, A1, A2 PASS; S4 FAIL: `monitoring/tests/certificates.yaml` still pinned `proxmox.homelab.jsisques.net` and `homelab.jsisques.net` as service. Live Grafana rendering of Checks unverified (no image/network in the verifier). Advisory, out of scope: a route title equal to a fixed check name (e.g. `Grafana`, `Homepage`) passes routes_check and would merge series; surrounding spaces in a title are kept.
- L6 Correction T6: labels replaced by `Proxmox via Traefik` / `Homepage`; 2 verifier regression tests added. Recheck: promtool 11/11 SUCCESS, 0 old labels in monitoring/tests, pytest 52 passed.
