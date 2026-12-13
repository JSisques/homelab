# smith-redo-closed-pr

Objective: implement ADR-0080 (#203): the owner asks smith to redo an issue by closing its pull request without merging it and applying `smith` again.
Branch: `feat/smith-redo-closed-pr` (from `origin/main` 10c7ea9). Test runner: `docker run --rm -v "${PWD}:/w" -w /w/ai/smith/daemon python:3.13-slim sh -c "pip install -q -r requirements-dev.txt; pytest -q -p no:cacheprovider"` (host has no Python); CI check `smith-daemon` in `.github/workflows/ci.yml`.

## Specs

- S1 (ADR-0080 table, verbatim):
  | Pull request of smith for the issue | The issue |
  |-------------------------------------|-----------|
  | Open | Is not taken again: its pull request is worked by the review queue |
  | Merged | Is never taken again |
  | Closed without merging, by the owner, with `smith` applied by the owner after the close | Is taken again, as a new issue: a new run, a new pull request, a new attempt count |
  | Closed without merging, by anyone else, or without `smith` applied again | Is not taken again |
- S2 (ADR-0080): "The branch of the closed pull request, if it still exists, does not block the redo: the new run's branch is named after its own first commit ([ADR-0074]), and a push to a name that exists is refused and blocks, as today."
- S3 (ADR-0080 consequences): "The daemon reads who closed a pull request and when, from its timeline, as it reads who applied a label." / "An issue can collect several closed pull requests of smith; only the newest's state counts."
- S4 (#203 acceptance): "An issue whose pull request of smith was closed without merging is taken again, under the conditions the ADR sets, and ends in a new pull request" / "An issue with an open or a merged pull request of smith is never taken again"
- S5 (#203 acceptance + scope): "The daemon's tests cover each case, and `docs/domains/ai.md` describes how to ask smith to redo an issue" / "Implement it in the daemon (`has_smith_pull_request`, `issue_branch`, `judge`), with its tests and the \"smith daemon\" CI check"
- S6 (#203 DoD): "Documentation updated in the same PR" / "Any new check is added in the same PR as the first code it checks (ADR-0023)"
- Assumption A1: the attempt count is keyed on the pull request (rules.py `attempt_number`), so a new pull request restarts it with no change (explorer evidence rules.py:229-238).

## Tasks

T# | S# | files | risk | route | status | commit
- T1 | S3 | `model.py`, `github.py`, `tests/test_github.py` | none | delegated | done (215 passed) | c0e57e0
- T2 | S1, S3, S4 | `rules.py`, `daemon.py`, `tests/conftest.py`, `tests/test_rules.py`, `tests/test_daemon.py` | none | delegated | done (224 passed) | 7e57f7d
- T3 | S2, S5 | `github.py`, `tests/test_github.py` | none | delegated | done (228 passed) | 69e31a6
- T4 | S1, S2, S4, S5, S6 | `.github/workflows/ci.yml` (job `smith-daemon`) | item 5 (CI) | delegated | done (local job run EXIT=0 by worker; parent: YAML parses, 228 passed) | 8a9797b
- T5 | S5, S6 | `docs/domains/ai.md` | none | delegated | done (structural readback) | 7016899

## Log

- L1 (2026-12-13) Input: `https://github.com/JSisques/homelab/issues/203` in full delegation mode. Issue title "Redo a smith issue by closing its pull request without merging it"; owner comment: "The owner confirmed the rules of ADR-0080 on 2026-12-03, accepted in #230: implement them as written there."
- L2 Baseline: 209 passed in Docker `python:3.13-slim`. Old branch feat/pilot-owner-merge already merged as #280; new branch from origin/main.
- L3 Design: `GitHub.smith_pull_request(repo, n) -> SmithPullRequest | None` (newest by number; state open/merged/closed; closer + closed_at from the PR timeline's last `closed` event) replaces `has_smith_pull_request`; `rules.redo_allowed` decides; `judge` and `_still_current` use it; `issue_branch` skips heads of closed unmerged smith pull requests (S2).
- L4 Incident: at 19:10 the worktree was switched to `docs/pilot-merges-post-release` and 0f12263 committed outside this feature; T1-T3 landed there. With the owner's approval, T1-T3 were cherry-picked onto `feat/smith-redo-closed-pr` (c0e57e0, 7e57f7d, 69e31a6) and `docs/pilot-merges-post-release` was set back to 0f12263 (its origin).
- L5 T4: the fake GitHub of `smith-daemon` lacked `state`/`merged_at`, which the new read needs (KeyError after a PR opens); fixed with the redo scenario. The fake docker commits "feat: say hello again" on its second run, so the redo pushes `feat/1-say-hello-again` while `feat/1-say-hello` still exists (S2 end to end). Worker's local Git Bash + Docker Desktop run: EXIT=0.
- L6 Final gentle-ai-verify over 10c7ea9..b8715a0: S1-S5 pass (S4 static only; full `smith-daemon` job not rerun by verify), S6 fail on one blocker: `ruff check` E501 and `ruff format --check` on tests/test_github.py. Advisories: "closed by @," reason with no close event; docs said "apply `smith` again" but the issue still carries `smith`, so it must be removed and applied again.
- L7 Correction round (909ed7c): test_github.py formatted, unknown-closer reason, 5 regression pins (verifier probes), docs say "remove `smith` and apply it again". Recheck limited to the blocker (verifier's reproduction command): RUFF_CHECK=0, RUFF_FORMAT=0, 233 passed; actionlint 1.7.12 EXIT=0. Closed; push and PR are the owner's.
