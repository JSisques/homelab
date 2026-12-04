# Deploy progress per LXC

Objective: implement #226 (for the running playbook, which LXC are done, in progress, failed and the total), as ADR-0079 leaves to its PR, and show it in the `Deploy agent` dashboard. Branch `feat/deploy-progress-hosts` from `origin/main` 74d3952; delivery `single-pr`; runner `pytest` + `ruff` in `control/agent` (python:3.13-slim) and the callback against Debian 13's `ansible-core` 2.19.11 (debian:trixie).

## Specs

- S1 (#226, Scope). "Decide how the agent learns which hosts are done: an Ansible callback plugin, reading the playbook's output as it streams, or running each LXC in its own invocation; record it in the ADR of #225 or a new one". Decided by the user (L2): `strategy: free` in the LXC playbooks plus a notification callback.
- S2 (#226, Scope). "Publish, for the running playbook, the LXC done, the one in progress, and the total"
- S3 (#226, Scope). "Keep the playbook's output in the agent's log as it is today"
- S4 (#226, Acceptance). "During `base.yaml`, the metrics name the finished LXC and the total, and change as each LXC finishes"
- S5 (#226, Acceptance). "A failing LXC is published as failed, and the run still ends as today"
- S6 (#226, Acceptance). "The agent's tests, or a CI check, cover it"
- S7 (#226, DoD). "Documentation updated in the same PR"; "Any new check is added in the same PR as the first code it checks (ADR-0023)"
- S8 (user, L1). "si vas a modificar el panel de grafana en la pr quiero una captura de pantalla de como queda". Assumption: the `Deploy in progress` row of #227 gets the per-LXC panel, since #227 left it for #226.
- S9 (ADR-0079). The progress never stops a deploy: a failed write is reported and skipped.

## Tasks

- T1. S1-S7, S9: callback, `strategy: free` and a done marker in `base.yaml` and `services.yaml`, host metrics in `progress.py`, agent env, unit tests, a real-Ansible test and its CI job, ADR-0088, control.md. Route: inline (no writer trigger). Risk: item 5 (deploy agent and the playbooks it runs). Status: in progress.
- T2. S8: dashboard panel, monitoring.md, post-release checks, screenshot. Route: inline. Status: pending.

## Log

- L1 (2026-12-04, user): "Tenemso que hacer esta issue https://github.com/JSisques/homelab/issues/226 si vas a modificar el panel de grafana en la pr quiero una captura de pantalla de como queda"
- L2: with Ansible's default `linear` strategy every LXC finishes at the end of the play, so done never changes during it. User chose "strategy: free + callback (Recommended)" over keeping linear or one run per LXC.
- L3: ansible-core 2.19.11 `free` strategy sends no per-host end event: a marker task at the end of the LXC play tells the callback a host is done; `v2_playbook_on_stats` settles every host at the end.
