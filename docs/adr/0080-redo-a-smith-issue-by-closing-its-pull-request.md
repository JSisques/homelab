---
title: "ADR-0080: The owner asks smith to redo an issue by closing its pull request without merging it"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0080: The owner asks smith to redo an issue by closing its pull request without merging it

- **Status:** Accepted. Amends [ADR-0070](0070-smith-runs-the-work-container-and-works-its-pull-requests.md) and [ADR-0074](0074-smith-commits-as-the-owner-on-conventional-branches.md)
- **Date:** 2026-12-03

## Decision

Implemented in [#203](https://github.com/JSisques/homelab/issues/203):

| Pull request of smith for the issue | The issue |
|-------------------------------------|-----------|
| Open | Is not taken again: its pull request is worked by the review queue |
| Merged | Is never taken again |
| Closed without merging, by the owner, with `smith` applied by the owner after the close | Is taken again, as a new issue: a new run, a new pull request, a new attempt count |
| Closed without merging, by anyone else, or without `smith` applied again | Is not taken again |

The branch of the closed pull request, if it still exists, does not block the redo: the new run's branch is named after its own first commit ([ADR-0074](0074-smith-commits-as-the-owner-on-conventional-branches.md)), and a push to a name that exists is refused and blocks, as today.

## Context

Today an issue with a pull request of smith in any state is never taken again (ADR-0070, ADR-0074), so a finished issue is not redone on the next poll. To redo `agent-radar#9` and `skills#34` after [#196](https://github.com/JSisques/homelab/pull/196), on 2026-12-03, their pull requests were closed, their branches deleted, and the same text opened again as `agent-radar#21` and `skills#37`. The owner asked for a way to redo an issue in place, and confirmed these rules on 2026-12-03.

## Consequences

- Redoing an issue is closing its pull request and applying `smith` again, both by the owner: a pull request closed by mistake, or by someone else, is not redone on its own.
- The daemon reads who closed a pull request and when, from its timeline, as it reads who applied a label.
- An issue can collect several closed pull requests of smith; only the newest's state counts.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Opening a new issue with the same text, as on 2026-12-03 | Splits the history of one request across issues |
| Any pull request closed without merging means redo | A pull request closed by mistake, or by someone else, would start a run on its own |
| A `smith:redo` label | One more label, when closing the pull request already says the work was not wanted |
