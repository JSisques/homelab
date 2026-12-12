# Traefik probes and certificate alert (#215)

Objective: probe every route of the shared Traefik, scrape its metrics and alert on its certificate. Branch `feat/traefik-probes` (base `276b737`). Runners: Docker (promtool from the compose pin, `tofu test` and pytest in containers, as in `docs/repository.md`).

## Specs

- S1: "Traefik's Prometheus metrics, scraped by Prometheus"
- S2: "A blackbox HTTPS probe per route of the list of #213, generated from it, so a new route gets its probe with no other change; and one for `https://homelab.jsisques.net`"
- S3: "An alert when the certificate served by Traefik expires in less than 14 days, like Engram's (#155)"
- S4: "The alert list of the monitoring docs and `docs/domains/network.md`; the checks also in `docs/post-release-checks.md`"
- S5: "`promtool` tests for every new alert"
- S6: "After the release, every probe is up, and the Traefik metrics are in Prometheus" (live, post-release)
- S7: "A route added to the list of #213 is probed after one deploy"
- S8: "Documentation updated in the same PR, as the [documentation policy](https://github.com/JSisques/homelab/blob/main/docs/README.md#documentation-policy) requires"
- S9: "Any new check is added in the same PR as the first code it checks (ADR-0023)"

Assumptions:
- A1: routes with `own_traefik: true` (Engram) are not behind the shared Traefik and keep their existing probe; they get no route probe.
- A2: the route probes use the `http_2xx` module (verified TLS), so the existing `CertificateExpiringSoon` rule (#155) already covers the certificate served by Traefik; S3/S5 are met by extending its promtool test with a Traefik route case, not by a duplicate rule.
- A3: Traefik metrics go on a dedicated entrypoint `metrics` on port 8080, published by Compose and opened in the CT 210 firewall only to Prometheus (192.168.0.202).
- A4: S9 is met by CI checks: the Traefik job checks the metrics endpoint answers, the Prometheus job checks the rendered config has one probe per route.

## Tasks

| ID | S# | Files | Route | Risk | Status | Commit |
|----|----|-------|-------|------|--------|--------|
| T1 | S1, S8 | network/lxc.yaml, platform/lxc/tests/inventory.tftest.hcl, docs/domains/network.md | worker | item 2 (firewall rule) | done (tofu test RED 27/28 → GREEN 28/28) | cdb079a |
| T2 | S1, S8, S9 | network/traefik/traefik/traefik.yaml, network/traefik/compose.yaml, .github/workflows/ci.yml, docs/domains/network.md | worker | item 5 (CI) | done (/metrics RED exit 52 → GREEN; actionlint ok); verify T1-T2 running | 9babc71 |
| T3 | S1, S8 | monitoring/monitoring/prometheus/prometheus.yaml.j2, docs/domains/monitoring.md | worker | none | done (render RED no job → GREEN 192.168.0.210:8080; promtool ok) | 5da14ac |
| T4 | S2, S7, S8, S9 | monitoring/monitoring/prometheus/prometheus.yaml.j2, .github/workflows/ci.yml, docs/domains/monitoring.md | worker | item 5 (CI) | done (CI check RED 7 missing → GREEN; neg/extra fail; S7 copy-tree route rendered; promtool ok) | a346fee |
| T5 | S3, S5, S8 | monitoring/monitoring/prometheus/rules/certificates.yaml, monitoring/tests/certificates.yaml, docs/domains/monitoring.md | worker | none | done (no RED: rule already matches, A2; mutation of new case fails, real passes; promtool 10/10) | fae9538 |
| T6 | S4, S6, S7, S8 | docs/domains/network.md, docs/post-release-checks.md | worker | none | done (docs readback; promtool --experimental promql format ok; lychee offline 0 errors) | 1e99c0e |
| T7 | S8, S9 | docs/repository.md, .github/workflows/ci.yml | worker | item 5 (CI) | done (yq RED flags bad routers → GREEN empty on real render; 8080/ 404; actionlint ok) | 607cac5 |
| T8 | S8, S9 | docs/repository.md, .github/workflows/ci.yml | worker | item 5 (CI) | done (L5 advisories; pipefail RED no annotation → GREEN 7 errors; actionlint ok) | 51b418e |

## Log

- L1 (2026-12-12): Full delegation mode, input `https://github.com/JSisques/homelab/issues/215`. Issue body:

  > ## Goal
  >
  > Know when the shared Traefik, its certificate or any route behind it stops working (ADR-0005, ADR-0047).
  >
  > ## Scope
  >
  > - Traefik's Prometheus metrics, scraped by Prometheus
  > - A blackbox HTTPS probe per route of the list of #213, generated from it, so a new route gets its probe with no other change; and one for `https://homelab.jsisques.net`
  > - An alert when the certificate served by Traefik expires in less than 14 days, like Engram's (#155)
  > - The alert list of the monitoring docs and `docs/domains/network.md`; the checks also in `docs/post-release-checks.md`
  >
  > ## Acceptance criteria
  >
  > - [ ] `promtool` tests for every new alert
  > - [ ] After the release, every probe is up, and the Traefik metrics are in Prometheus
  > - [ ] A route added to the list of #213 is probed after one deploy
  >
  > ## Depends on
  >
  > - #212
  > - #213
  >
  > ## Definition of done
  >
  > - [ ] Documentation updated in the same PR, as the [documentation policy](https://github.com/JSisques/homelab/blob/main/docs/README.md#documentation-policy) requires
  > - [ ] Any new check is added in the same PR as the first code it checks (ADR-0023)

- L2: Exploration. Routes at `network/lxc.yaml:171-195` (`hostvars['traefik'].routes`); deploy renders every template with all inventories and recreates a service whose rendered files changed (`control/agent/src/deploy_agent/deploy.py:207-216`, `platform/services.yaml:259-274,326-331`), so S7 needs only the template loop. CT 210 firewall drops all but 80/443 (`network/lxc.yaml:146-153`, `platform/lxc/main.tf:190-194`), asserted by `platform/lxc/tests/inventory.tftest.hcl:334-337`. `ProbeFailed` (`rules/availability.yaml:11-15`) and `CertificateExpiringSoon` (`rules/certificates.yaml:13-17`) already match every `job="blackbox"` / `module="http_2xx"` target. No generic alert for a down scrape target exists (not requested; not added).
- L3: Verify T1-T2 (cdb079a..9babc71): S1 met, S9 met, S8 partial. Blocker: `docs/repository.md:152` still says the `Traefik config` check fails on any port but 80 and 443 and omits the metrics check. Advisory probe: CI step asserting every router pins `websecure` alone and `http://127.0.0.1:8080/` answers 404. Both go to T7.
- L4 (2026-12-12, user): "No lances una verificacion por step solo una al final". From here on: no per-task verifier, only the final one over the whole range.
- L5: Final verify 276b737..1e99c0e: no blockers. S1-S5, S7-S9 met (S3/S5 under A2, mutation of the rule fails the new cases); S6 live-only. L3 blocker confirmed fixed. Advisories: repository.md Prometheus-config clause over-claims; probe-check grep aborts unannotated under pipefail (still fails); duplicates pass (harmless, not fixed). The first two go to a follow-up fix (T8).
- L6 (2026-12-12, user): "Cuando acabes todo crea la pr".
- L8: PR #277 CI: `ansible-lint` failed on yamllint line-length (>160) at ci.yml:187,203 and monitoring/tests/certificates.yaml:76,105. Wrapped with identical behavior (ae4ff1a); ansible-lint 26.11.1 exit 0 locally, promtool 10/10.
- L7: T8 done (51b418e). All tasks committed; S6 and the live part of S7 are post-release checks (docs/post-release-checks.md, #215 entry).
