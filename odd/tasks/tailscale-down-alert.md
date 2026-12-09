# Alert when Tailscale is not connected (#207)

Branch `feat/tailscale-down-alert` from `origin/main` (2175e08). Tests run in Docker (no local Python): pytest in `network/tailscale`, `promtool test rules`, ansible-lint. Delivery: `ask-on-risk`.

## Specs

- S1: "A textfile metric written by a systemd timer in the `tailscale` LXC, like the smith heartbeat (#155): whether `tailscale status --json` reports `BackendState` `Running`, and the time the node was last in contact with the control plane"
- S2: "Alloy publishes it with the rest of the LXC's metrics"
- S3: "An alert, routed like every other one, when the node is not `Running` or has not reached the control plane for 15 minutes"
- S4: "`docs/domains/network.md` and the alert list of the monitoring docs; the check also in `docs/post-release-checks.md`"
- S5: "`promtool` tests for the new alert"
- S6: "After the release, the metric is in Prometheus, and stopping `tailscaled` fires the alert"
- S7: "Documentation updated in the same PR, as the documentation policy requires" and "Any new check is added in the same PR as the first code it checks (ADR-0023)"

Design and assumptions:

- A1: `tailscale status --json` has no "last contact" time for the node itself. `Self.Online` is "whether node is connected to the control plane" (`ipn/ipnstate/ipnstate.go`; set from `health.GetInPollNetMap()` in `ipn/ipnlocal/local.go`). The collector records the time of the last run that saw `BackendState` `Running` and `Self.Online` true, and keeps the previous value otherwise (0 = never).
- A2: Metrics: `tailscale_backend_running` (1 or 0) and `tailscale_control_last_contact_timestamp_seconds`, in `tailscale.prom`.
- A3: The 15 minutes apply to the control-plane clause; a node that is not `Running` fires at once (no `for:`).

## Tasks

| T | S | files | risk | status | commit |
|---|---|---|---|---|---|
| T1 | S1, S7 | `platform/roles/tailscale/files/tailscale-metrics.py`, `network/tailscale/tests/test_metrics.py` | none | done | 24ff523 |
| T2 | S1, S2, S4 | `platform/roles/tailscale/files/tailscale-metrics.{service,timer}`, `platform/roles/tailscale/tasks/main.yaml`, `docs/domains/network.md` | none | done | d040602 |
| T3 | S3-S7 | `monitoring/monitoring/prometheus/rules/tailscale.yaml`, `monitoring/tests/tailscale.yaml`, `docs/domains/monitoring.md`, `docs/post-release-checks.md` | none | done | 7c4569b |

Route: every task is delegated to `gentle-ai-worker` (Full Delegation Mode, requested by the user).

## Log

- L1 (2026-12-09), original input: "https://github.com/JSisques/homelab/issues/207", with Full Delegation Mode instructions (the orchestrator never writes source; explore and workers run one at a time; one final verify; no push, PR or merge).
- L2: issue #207 title "Alert when Tailscale is not connected"; depends on #206, merged as #258.
- L3: exploration (engram `exploration/issue-207-tailscale-alert`): model is `platform/roles/smith_daemon` heartbeat and `rules/smith.yaml`; Alloy already runs on every LXC with textfile directory `/var/lib/alloy/textfile`.
- L4 (2026-12-10): gates passed for T1-T3 (pytest 41 passed, ansible-lint 0 failures on the role, promtool 9 files SUCCESS).
- L5 (2026-12-10): final verify of 2175e08..77d9ebf: S1-S3, S5, S7 met, S6 met by code (live check pending release). One blocker, post-release check timings, fixed in 3c7c476 and rechecked.
- L6 (2026-12-10): advisories not acted on: check mode fails to start the not-yet-installed timer on the first release (information only, ADR-0024; same as smith); a maintenance reboot may send one alert and its resolution (A3).
- L7 (2026-12-10): native review (resilience, reliability) of 2175e08..9108a35 approved and acknowledged. Advisory follow-ups, not fixed: R3-001 the keep-previous-timestamp tests are not deterministic (seed a fixed old value); R3-002 missing binary, timeout and invalid JSON are untested; R4-001 absent() with no `for` can page on a brief scrape gap.
- L8 (2026-12-10): user asked to fix the advisory findings and open the PR. R3-001/R3-002 fixed in 039f0a1 (seeded old timestamp; missing binary, invalid JSON and timeout tested; TAILSCALE_STATUS_TIMEOUT override). R4-001 fixed in 3cd09d2 (absent_over_time 10m); its review found a false resolution of a firing alert through a scrape gap, corrected in c360a7a (last_over_time 10m) and validated. Native review approved and acknowledged. Advisory left: a non-integer TAILSCALE_STATUS_TIMEOUT crashes the collector (test-only override).
- L9 (2026-12-10): user asked to close the two open items. Age read at the last sample (timestamp(x) - x over [10m:1m]) in 5137c2f, invalid timeout falls back to 30 in c307725; review approved and acknowledged. Its two advisories fixed too: subquery widened to [11m:1m] in 3664148, timeout capped at 3600 in ccfc29f; review of that last slice declined by the user.
