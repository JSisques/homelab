---
title: "ADR-0076: Post-release checks are archived per release, under the release that brought each change"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0076: Post-release checks are archived per release, under the release that brought each change

- **Status:** Accepted
- **Date:** 2026-12-03

## Decision

[`docs/operations/post-release-checks.md`](../operations/post-release-checks.md) is the live list: only the checks still open. A check that passed on the server moves, ticked, to `docs/operations/post-release-checks/<version>/check-list.md`, and is never deleted.

| Rule | |
|------|--|
| Which release | The one that brought the change the check proves, even when the check ran on a later deploy. A check that needed a fix of a later release goes under that release |
| One round, several releases | Split into one file per release. Each file says on which deploy its checks ran, and links the files of the same round |
| What a file keeps | The commands and expected output of the live list, and, where the server differed, what was seen: a different value, a workaround, a cause |
| Unticked items | Kept in the file, with why they are still open, and also in the live list |
| Archived before running | Only when the owner asks. The file says so, and the owner ticks the items after checking |

## Context

v0.2.1's checks were rescued from history into `docs/operations/post-release-checks/v0.2.1/` ([#166](https://github.com/JSisques/homelab/pull/166)), as the owner wants passed checklists kept. On 2026-12-03 one round of checks spanned three releases: v0.3.0 never finished its deploy, v0.3.1 fixed Engram's certificate, and v0.3.2 the deploy itself. The owner asked to split them by release ([#201](https://github.com/JSisques/homelab/pull/201)), and to archive v0.3.3's before running it, to check it the next day ([#204](https://github.com/JSisques/homelab/pull/204)).

## Consequences

- The history of what was checked on each release, and what the server showed, stays in the repository.
- A check moves between two files in the PR that archives it; the live list never grows with passed items.
- A file can hold unticked items, so "archived" does not mean "passed": only a ticked item does.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Deleting passed items from the live list | The owner wants them kept |
| One file per round of checks, whatever releases it spans | A release's file would not say what that release changed |
| Archiving under the release of the deploy that ran the check | A check would land under a release that changed nothing it proves |
