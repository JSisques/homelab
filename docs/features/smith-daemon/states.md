---
title: smith daemon — states
owner: TBD
sources:
  - ai/smith/daemon/src/smith_daemon/*.py
verified: 50c8399
status: current
---

# States

The lifecycle lives on GitHub as labels; the daemon reads it back every poll. Transitions below are performed by the code named in the table, and each judgment is a pure function in `ai/smith/daemon/src/smith_daemon/rules.py`.

## Issue (labels `smith`, `smith:working`, `smith:blocked`)

```mermaid
stateDiagram-v2
    [*] --> labelled: owner applies smith
    labelled --> waiting: not the owner, blocked since, or smith PR exists
    labelled --> working: judge accepts
    labelled --> blocked: missing sections, or foreign edit or rename after the label
    working --> working: still current
    working --> blocked: foreign edit or rename after the label
    working --> done: pull request opened
    working --> labelled: smith dropped, owner did not approve
    blocked --> working: owner removes smith and applies it again
    blocked --> waiting: owner applies smith again but PR rules refuse
    done --> [*]
    waiting --> [*]
```

- `working` means the label `smith:working` is on the issue; the daemon works at most one such issue (`daemon.py:Daemon._current`).
- `done` is not a label: the `smith:working` is removed and the issue keeps only `smith`; its pull request takes over in the review queue (`worker.py:Smith.run`).
- `waiting` is the `ignore_reason` branch of `rules.py:judge`: logged as `skipped`, left untouched.

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | labelled | owner applies `smith` | last application by the owner | the owner; read by `github.py:GitHub.issue_events` |
| labelled | working | a poll finds it oldest first | `Verdict.accepted`; any `smith:blocked` removed first | `daemon.py:Daemon._take` (`judge` → `add_label`) |
| labelled | blocked | missing `Goal` / `Acceptance criteria` / `Out of scope`, or a foreign edit/rename after the label | `Verdict.block_reason` | `daemon.py:Daemon._take` → `daemon.py:block` |
| labelled | waiting | `smith` not applied by the owner, blocked since, or a smith pull request open/merged/closed-not-by-owner-without-relabel | `Verdict.ignore_reason` | `daemon.py:Daemon._take` (log only) |
| working | blocked | edit or rename by anyone but the owner at or after the label application (a tie blocks: GitHub times have one-second resolution) | `daemon.py:Daemon.change_reason` via `rules.py:foreign_change` | `daemon.py:Daemon._still_current` → `Daemon._block` |
| working | done | the issue has a smith pull request and it is not a redo | `redo_allowed` false | `daemon.py:Daemon._still_current` (`remove_label`) |
| working | labelled | `smith` no longer last applied by the owner, or `smith:blocked` newer | `rules.py:owner_approved` false | `daemon.py:Daemon._still_current` (`remove_label`, no block) |
| blocked | working | owner removes `smith` and applies it again after the block | `judge` accepts | `daemon.py:Daemon._take` (`remove_label BLOCKED`, `add_label WORKING`) |
| working | done | pull request opened, review requested, attempt comment posted | run produced commits and the push was accepted | `worker.py:Smith.run` (`remove_label WORKING`) |

## Smith pull request (CI attempts, `smith:blocked`)

```mermaid
stateDiagram-v2
    [*] --> open: opened for an issue
    open --> open: review work pushed, attempt k of 3
    open --> blocked: 3 attempts spent, foreign edit of the issue, run failure, or refused push
    blocked --> open: owner comments or reviews after the block
    open --> merged: owner squash-merges
    open --> closed: closed without merging
    closed --> redo: owner closes and applies smith again
    redo --> [*]
    merged --> [*]
```

- `blocked` is the label `smith:blocked` on the pull request; the pull request stays open (`worker.py:Smith._review`, `_block_pull_request`).
- The attempt counter counts smith's own `smith pushed <sha>: CI attempt <k> of 3.` comments after the reset point — the first owner comment or review newer than the last `smith:blocked`, or the pull request's creation (`rules.py:_reset_point`, `rules.py:attempt_number`, `ATTEMPTS = 3` in `worker.py`).

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| open | blocked | attempts spent (`made >= ATTEMPTS`) with no new owner feedback | red CI or a conflict remains | `worker.py:Smith._review` → `_block_pull_request` |
| open | blocked | the issue was edited or renamed by anyone but the owner since the label | `rules.py:change_reason` | `worker.py:Smith._review` → `_block_pull_request` |
| open | blocked | run failure, timeout, no new commit, or a push GitHub refused | `_failure` / `GitError` | `worker.py:Smith._review` → `_block_pull_request` |
| blocked | open | owner comments or reviews on the pull request after the block | `rules.py:blocked_on_owner` false; label removed in the next review run | `rules.py:blocked_on_owner`; removed in `worker.py:Smith._review` |
| open | merged / closed | the owner merges or closes | — | the owner; read by `github.py:GitHub.smith_pull_request` |
| closed | redo | closed without merging by the owner, and `smith` applied by the owner after the close | `rules.py:redo_allowed` | the owner; the issue is taken again by `daemon.py:Daemon._take` |

A pull request never enters the review queue while `smith:blocked` is on it and no owner word came after (`rules.py:pending` via `rules.py:blocked_on_owner`), and a `mergeable` of `None` is skipped this poll (`rules.py:pending`).

## QuotaPause (daemon-wide)

```mermaid
stateDiagram-v2
    [*] --> running
    running --> paused: a run fails and its last 20 lines carry a usage-limit message
    paused --> running: the timestamp in the file has passed
    running --> paused: another run reports the limit while not paused
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| running | paused | a run reports `usage limit` / `limit reached` in its last `QUOTA_TAIL_LINES = 20` lines and did not end well | `runner.py:Docker.run` (`status != 0 and quota_exhausted`); `rules.py:quota_exhausted` | `daemon.py:QuotaPause.start` (writes the file, 1 hour, notifies once) |
| paused | running | the poll's clock passes the file's timestamp | `daemon.py:QuotaPause.active` false | `daemon.py:Daemon.run_once` (proceeds) |

A poll while paused returns before fetching anything (`daemon.py:Daemon.run_once`), but `serve` still beats the heartbeat (`daemon.py:Daemon.serve`): the alert is about the daemon, not about work ([domains/ai.md](../../domains/ai.md#heartbeat)).

## Work container (one per run)

```mermaid
stateDiagram-v2
    [*] --> running: docker run --rm, label smith.run=1
    running --> running: beats every 60 s while it waits
    running --> removed: exit, or docker stop --time 30 at the timeout
    removed --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | running | `Smith._run` prepares the clones and starts it | at most one at a time (one issue at a time) | `runner.py:Docker.run` |
| running | removed | the run ends, or the timeout (`--run-timeout`, default 7200 s) stops it with `docker stop --time 30` | — | `runner.py:execute`, then `docker rm --force` in `Docker.run`'s `finally` |
| (crash) | removed | leftover from a crash or restart | label `smith.run=1` | `runner.py:Docker.remove_leftovers` at start |

## Findings

- `worker.py:_failure` blocks with the fixed text "the run reached its 2-hour limit", but the timeout is configurable (`--run-timeout`, `__main__.py:_parse_args`, default 7200 s). With a different timeout the comment would name the wrong limit.
- `rules.py:_ATTEMPT` hardcodes `of 3`, matching `worker.py:ATTEMPTS = 3`; changing `ATTEMPTS` alone would silently break `rules.py:attempt_number` / `rules.py:last_push` (they would count no attempt comments).
- The issue diagram's `waiting` state is not a label: an issue can carry `smith` and never be marked, which is by design (`rules.py:judge` returns `ignore_reason`), but the only trace is a `skipped` log line (`daemon.py:Daemon._take`).