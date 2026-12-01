Objective: issue #152, smith's daemon: it polls GitHub and applies the deterministic rules of ADR-0030 before any work reaches a model (ADR-0058).
Branch: feat/smith-daemon. Delivery: single-pr (one behaviour; size exception explained if over 400 lines).
Test runner: pytest and ruff in `ai/smith/daemon/` (the CI job "Python"), ansible-lint/yamllint as CI runs them, lychee --offline.

## Specs

- S1: "Python in this repository, installed by Ansible like the deploy agent (ADR-0045)"
- S2: "Polls GitHub every 5 minutes, and at once after finishing work"
- S3: "Takes an issue only when the owner applied `smith`, checked in the issue timeline"
- S4: "Checks the three sections: Goal, Acceptance criteria, Out of scope. A missing one applies `smith:blocked` and says which"
- S5: "An edit by anyone other than the owner after the label applies `smith:blocked` and notifies"
- S6: "Comments not written by the owner never reach the work prompt"
- S7: "One issue at a time, marked `smith:working`. Order: the current issue, then the review queue, then the next issue"
- S8: "Logs every action it attempts on GitHub"
- AC1: "Tests: a label applied by someone else is ignored; a missing section blocks with the right message; a later edit by someone else blocks; a comment by someone else is filtered out; the work order holds"
- AC2: "On the server, a labelled test issue in a pilot repository is picked up within one polling interval". Needs the deploy and a pilot repository: post-release check.
- DoD1: "Documentation updated in the same PR, as the documentation policy requires"
- DoD2: "Any new check is added in the same PR as the first code it checks (ADR-0023)"
- Assumption A1: running the work container, the review queue's contents (red CI, review comments, conflicts) and Telegram are #153 and #154. Here the daemon has the seams: a worker that ends with the issue still `smith:working`, a review queue that is empty, and a notifier that logs.
- Assumption A2: a blocked issue is taken again only when the owner applies `smith` again after `smith:blocked` (ADR-0030: "waits for the owner to apply `hermes` again").

## Tasks

- T1 [S2-S8, AC1] inline: package `ai/smith/daemon/` (rules, GitHub client with App auth, daemon loop) and its tests. Status: done (4c4ad8e). RED: ModuleNotFoundError; GREEN: 39 tests, ruff clean. Mutations (label by anyone, no section check, no edit check, all comments, no review queue, no attempt log) each fail tests
- T2 [S1, DoD2] inline: `smith_daemon` Ansible role, systemd units, `ai/lxc.yaml`; the project joins the CI job "Python"; new CI job "smith daemon". Status: done (7e4c43e). Job run locally (Git Bash, Docker Desktop): green; RED with DynamicUser removed ("runs as root"); first run caught a wrong fake (issue order). actionlint clean, ansible-lint 0 failures
- T3 [DoD1, AC2] inline: ADR-0068, ai.md (Daemon section and its acceptance commands), decisions README, repository.md, post-release checks. Status: done (see Log). lychee --offline 0 errors; gitleaks main..HEAD no leaks

## Log

- L1 (2026-12-01, user): "tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/152 pulleate main primero"
- L2: decisions in ADR-0068: Debian's python3-cryptography for the RS256 JWT; installed by a platform role like the approval bot (not a clone: only the deploy agent deploys itself); body edits from GraphQL userContentEdits, title changes from `renamed`; re-blocking re-applies `smith:blocked` so a still-wrong issue is blocked once; DynamicUser.
- L4: independent verifier: S1, S2, S4-S8, DoD1-2 met; AC2 unverified (server). Blocker B1: `_current` worked on any `smith:working` issue without checking the owner applied `smith` (S3 bypass, ADR-0030 threat). Advisory A1: a non-JSON answer escaped as ValueError and crash-looped. Fix: `owner_approved` re-checked for the issue in progress, which loses `smith:working` otherwise; malformed answers are `GitHubError`; `serve` logs any other error and waits. RED: 3 probes failed; GREEN: 66 tests; CI job green locally. Verifier probes added as tests/test_verifier_probes.py. Left as advisories: headings inside code fences count (A2), an owner's comment edited by someone with write access reaches the prompt (A3), same-second label tie (A4); GraphQL `token` auth and `userContentEdits` original node need the real API (post-release).
- L5: verifier recheck: B1 met, A1 resolved, no new blockers; its 8 regression probes added (tests/test_in_progress_probes.py).
- L6: native review (risk, resilience, reliability; owner granted). risk and resilience captured; the reliability capture was refused as not admissible, then every relaunch was refused with `lens_already_in_progress` while STATUS kept reoffering the slot. Owner chose "Continuar sin reportar": decline ran once (`declined_this_candidate`), no receipt. Reviewer findings acted on anyway: a same-second foreign edit blocks; a block comments and notifies before writing labels; headings in code fences do not count (A2 closed); token renewal tested. RED 3, GREEN 77; CI job green locally. Recorded in ADR-0068 for #153: owner comments edited by others (A3), and the daemon's environment holding every LXC secret.
- L3: Risk: item 2 (the deterministic filters and the GitHub App key) and item 5 (new CI job, new apt dependency). Independent verifier required.
