# Agent applies a release with the code of that release

Objective: after checking out a release tag, the deploy agent applies it with that tag's own code, so a new deploy step ships with the release that adds it. Branch `fix/agent-applies-release-with-its-code`; delivery `single-pr`; runner `pytest` + `ruff` in `control/agent`.

## Specs

- S1. Root cause (observed on v0.2.0): the v0.1.0 agent checked out `v0.2.0` but ran its in-memory steps, so `platform/services.yaml` (#99) never ran and `v0.2.0` was recorded as deployed with no monitoring services.
- S2. User decision: "Arreglo de fondo (Recomendado)": `fix(control)`: after the checkout, the agent applies the release with the tag's code (a new process from the tag, keeping its lock and state), with its ADR, tests and docs. Work on a branch and open the PR; the user merges.
- S3. Design: after `git checkout`, under the deploy lock, the agent replaces itself (`os.execv`) with `python -m deploy_agent <same options> --deploy <tag>`. The new process adopts the lock only if it holds `<tag>`, runs snapshot, tofu, playbooks and health check, records the outcome, publishes metrics and removes the lock. Messages and exit statuses stay as documented in control.md, plus `starting the agent of <tag>` before the exec.
- S4. A failure to start the new process is a step failure: `release <tag> is not deployed: cannot start the agent of <tag>: <reason>`, lock removed, not marked as failed.
- S5. `--deploy <tag>` without a lock holding `<tag>`: `release <tag> is not deployed: the deploy lock <path> does not hold <tag>`, exit `1`, nothing runs, lock untouched.
- S6. Docs: new ADR-0055 (extends ADR-0042 and ADR-0045), its index row, control.md (flowchart, steps, situations), post-release check, unit comment.

## Tasks

- T1. S3-S5: agent code and tests. Route: inline (no writer trigger). Risk: item 5 (deploy agent). Status: done, commit f4d8ec8. RED: 107 errors + 1 failure (`deploy.relaunch` missing); GREEN: 186 passed, ruff clean (python:3.13-slim).
- T2. S6: ADR-0055, docs, post-release check. Route: inline. Status: done, commit f4d8ec8.
- T3. Independent verifier (item 5), native review (assess: high, review_due), PR. Status: done. Verifier: no blockers, findings 1-3 fixed in amended commit 67732ea (187 passed). Native review: unavailable (`immutable_review_transport_unsupported`, OpenCode 2.4.1). PR #136, pending user merge; then v0.2.1 and the post-release checks.

## Log

- L1 (2026-11-30, user): "Voy a hacer la release de la v0.2.0 de esta PR, básicamente necesito que hagas todo de la lista de checks que tenemos post release" ... then, on the finding of S1, chose "Sacar una v0.2.1", then "Arreglo de fondo (Recomendado)".
- L2: v0.2.0 deploy journal: `ansible-playbook --check --diff platform/base.yaml exited with status 2; it does not block, running it for real`, `no container changed`, `v0.2.0 deployed`; no `services.yaml` run; CT 202 has no containers and no `/opt/services`.
- L3: v0.2.1 itself is deployed by the v0.2.0 agent, which already runs `services.yaml`, so it recovers the monitoring stack; the exec takes effect from the release after it.
