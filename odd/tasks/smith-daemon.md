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

- T1 [S2-S8, AC1] inline: package `ai/smith/daemon/` (rules, GitHub client with App auth, daemon loop) and its tests. Status: pending
- T2 [S1, DoD2] inline: `smith_daemon` Ansible role, systemd units, `ai/lxc.yaml`; the project joins the CI job "Python". Status: pending
- T3 [DoD1, AC2] inline: ADR for the dependency and the daemon's rules, ai.md, decisions README, repository.md, post-release checks. Status: pending

## Log

- L1 (2026-12-01, user): "tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/152 pulleate main primero"
