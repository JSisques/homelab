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
- T1 | S3 | `model.py`, `github.py`, `tests/test_github.py` | none | delegated | pending | -
- T2 | S1, S3, S4 | `rules.py`, `daemon.py`, `tests/conftest.py`, `tests/test_rules.py`, `tests/test_daemon.py` | none | delegated | pending | -
- T3 | S2, S5 | `github.py`, `worker.py`?, `tests/test_github.py`, `tests/test_worker.py` | none | delegated | pending | -
- T4 | S4, S5, S6 | `.github/workflows/ci.yml` (job `smith-daemon`) | item 5 (CI) | delegated | pending | -
- T5 | S5, S6 | `docs/domains/ai.md` | none | delegated | pending | -

## Log

- L1 (2026-12-13) Input: `https://github.com/JSisques/homelab/issues/203` in full delegation mode. Issue title "Redo a smith issue by closing its pull request without merging it"; owner comment: "The owner confirmed the rules of ADR-0080 on 2026-12-03, accepted in #230: implement them as written there."
- L2 Baseline: 209 passed in Docker `python:3.13-slim`. Old branch feat/pilot-owner-merge already merged as #280; new branch from origin/main.
- L3 Design: `GitHub.smith_pull_request(repo, n) -> SmithPullRequest | None` (newest by number; state open/merged/closed; closer + closed_at from the PR timeline's last `closed` event) replaces `has_smith_pull_request`; `rules.redo_allowed` decides; `judge` and `_still_current` use it; `issue_branch` skips heads of closed unmerged smith pull requests (S2).
