# Deploy progress while a release is applied

Objective: implement #225 (the agent publishes its progress) and then #227 (the `Deploy in progress` row of the `Deploy agent` dashboard), as ADR-0079 decides. Branches `feat/deploy-progress-metrics` (#225), then one for #227; delivery `single-pr` per issue; runner `pytest` + `ruff` in `control/agent`, run in `python:3.13-slim`.

## Specs

- S1 (#225, Scope). "A second textfile, separate from the end-of-run metrics, rewritten atomically at every step transition, as the end-of-run file is (ADR-0044); removed, or set to idle, when the run ends, fails, or is stopped"
- S2 (#225, Scope). "Its metrics, named in the PR, at least: a deploy in progress with its version; the start of the run; the current step and its start"
- S3 (#225, Scope). "The steps are the agent's own: check out, start of the agent of the release, `tofu init`, `tofu plan`, plan guard, `tofu apply`, collections, and each playbook (`host.yaml`, `base.yaml`, `services.yaml`) in its `--check --diff` and its real run, then the health check". Assumption: the container snapshot before `tofu init` is its own step, `snapshot`, as control.md already lists it.
- S4 (#225, Scope). "At the end of a run that deployed, keep the duration of each step and of the whole run, so the next run can be estimated". Assumption: "deployed" means the release was recorded as deployed.
- S5 (#225, Scope). "The agent of the release (ADR-0055) keeps writing the same file after it takes over"
- S6 (#225, Scope). "Record it in an ADR that amends ADR-0044"
- S7 (#225, Acceptance). "During a deploy, the metrics name the version, the start, the current step and its start, and change within seconds of each step change"; "After the run, the progress shows no deploy in progress, whether it succeeded, failed or was stopped by systemd"; "The durations of the last deploy's steps are published after it"; "The agent's tests cover each step transition and the end of a run in each outcome"
- S8 (ADR-0079). "on a failed write it logs and goes on, as the end-of-run file does, so the progress never stops a deploy"
- S9 (#227). "A `Deploy in progress` row at the top of the dashboard": state `Idle` or `Deploying <version>`, start and elapsed, current step and how long, estimated end and percentage from the last deploy's step durations (`Unknown` before there is one), a state timeline of the steps. Per-LXC step waits for #226. The user asked: "si vas a modificar el panel de grafana en la pr quiero una captura de pantalla de como queda".

## Tasks

- T1. S1-S8: progress textfile in the agent, tests, ADR-0087, control.md. Route: inline (no writer trigger). Risk: item 5 (deploy agent). Status: done. RED: `ImportError: cannot import name 'progress'` (test_progress.py); GREEN: 202 passed, ruff clean (python:3.13-slim); lychee offline 0 errors.
- T1 delivery: PR #240 (native review approved, lenses resilience + reliability, acknowledged).
- T2. S9: dashboard row, CI dashboard checks, docs, screenshot in the PR. Route: inline. Branch `feat/deploy-progress-dashboard`, stacked on #240. Risk: none (dashboard and docs). Status: done. Checks: Grafana 13.3.2 + Prometheus v3.16.0 locally with synthetic backfilled data, three scenarios (deploying, idle, unknown), no provisioning error; JSON parses; lychee 0 errors. Per-LXC step left for #226.

## Log

- L1 (2026-12-04, user): "Tenemso que hacer esta issue https://github.com/JSisques/homelab/issues/227 si vas a modificar el panel de grafana en la pr quiero una captura de pantalla de como queda"
- L2: #227 depends on #225 (open, metrics not implemented) and #226 (open). Proposed doing #225 first; user: "Si".
- L3: baseline 187 passed (python:3.13-slim, origin/main 7e93fa6).
- L4: independent verifier (item 5): S1-S8 met; 17 existing situations identical to the baseline. Blocker B1: a hand-edited `last-deploy-steps` with a quote, backslash or duplicate step made `deploy-progress.prom` invalid. Fixed: `_parse` accepts only `[a-z.]+( [a-z.]+)*` names, each once. Advisories: A2 (SIGKILL by hand) and A1 (a release that reverts the progress) documented; A3 (clock set back) clamps durations at 0; A4 (lock check race) left, the oneshot unit prevents concurrent runs. Recheck: the verifier's B1 cases as tests, RED 4 failed, GREEN 220 passed.
- L5: Steps panel: `joinByField` in `outer` mode keeps the previous value across gaps, so every band ran to the end of the deploy; `outerTabular` keeps real nulls. Steps shorter than the 15 s scrape interval (`agent`, `plan guard`) may not show.
