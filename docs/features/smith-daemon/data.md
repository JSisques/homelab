---
title: smith daemon — data model
owner: TBD
sources:
  - ai/smith/daemon/src/smith_daemon/*.py
  - platform/roles/smith_daemon/**
verified: 50c8399
status: current
---

# Data model

The daemon keeps almost nothing of its own: the state of an issue and its pull request lives on GitHub (labels, comments, branches), and the daemon's local state is three things under `/var/lib/smith-daemon` (`__main__.py:main`, `--state-dir`): the run clones, the quota pause and the heartbeat.

```mermaid
erDiagram
    STATE_DIR ||--o| PAUSE_FILE : "quota-paused-until"
    STATE_DIR ||--o| HEARTBEAT_FILE : "heartbeat"
    STATE_DIR ||--o{ RUN : "runs/<repo>/<n>/"
    RUN ||--|| WORK_CLONE : "work/"
    RUN ||--|| PUSH_CLONE : "push.git/"
    ISSUE ||--o{ GH_COMMENT : has
    SMITH_PULL_REQUEST ||--o{ GH_COMMENT : has
    SMITH_PULL_REQUEST ||--o{ GH_REVIEW : has
    JOB }o--|| SMITH_PULL_REQUEST : "review job"
    ISSUE ||--o| SMITH_PULL_REQUEST : "branch names the issue"
```

The entities on the right are read from GitHub per poll into frozen in-memory dataclasses (`ai/smith/daemon/src/smith_daemon/model.py`); nothing is cached to disk.

## Data dictionary — local state

| Entity.field | Type | Meaning | Valid values | Written by |
|---|---|---|---|---|
| PAUSE_FILE | one ISO-8601 timestamp | Until when all work is paused after a quota exhaustion; naive times are read as UTC (`daemon.py:QuotaPause.until`) | Any parseable timestamp | `daemon.py:QuotaPause.start` |
| HEARTBEAT_FILE | file mtime | Last poll that ended, or last minute of a run; published as `smith_heartbeat_timestamp_seconds` by the root timer | — | `heartbeat.py:Heartbeat.beat` |
| RUN | directory | `runs/<repo with / as __>/<issue n>/`, removed before each prepare and after each run | — | `workspace.py:Workspace.prepare`, `workspace.py:remove` |
| WORK_CLONE | git working tree | Mounted at `/workspace` in the container; branch `smith-work` (issue) or the PR head (review work); author/committer set to the owner | — | `workspace.py:Workspace.prepare` |
| PUSH_CLONE | bare clone | The container never sees it; receives the work branch as `refs/smith/candidate` over `file://` | — | `workspace.py:Workspace.collect` |

## Data dictionary — GitHub-side state the daemon writes

| Entity.field | Type | Meaning | Valid values | Written by |
|---|---|---|---|---|
| issue labels `smith` | GitHub label | The owner's hand: only the owner's application counts | applied by `JSisques` | the owner, judged by `rules.py:owner_approved`, `rules.py:judge` |
| issue labels `smith:working` | GitHub label | The issue being worked; at most one across the repositories | — | added in `daemon.py:Daemon._take`, removed in `Smith.run` and `daemon.py:Daemon._still_current` |
| issue/PR labels `smith:blocked` | GitHub label | The daemon refuses the item; re-applied even when present so the owner's next comment is newer | — | `daemon.py:block`, `worker.py:Smith._block_pull_request` |
| issue/PR comment | GitHub comment | `smith is blocked: <reason>` | free text, decided in code | `daemon.py:block`, `worker.py:Smith._block_pull_request` |
| PR comment | GitHub comment | `smith pushed <sha>: CI attempt <k> of 3.` plus `Feedback read at <time>.` | k from `rules.py:attempt_number` | `worker.py:attempt_comment`, posted in `Smith.run` / `Smith._review` |
| PR head branch | git ref | `<type>/<n>-<slug>` from the first commit's Conventional Commit subject, slug cut at 48 chars | `rules.py:branch_name`, `rules.py:_SLUG_LENGTH` | pushed in `worker.py:Smith.run` |

## Data dictionary — in-memory models (`model.py`)

`Issue`, `Event`, `Comment`, `CheckRun`, `Review`, `ReviewComment`, `SmithPullRequest`, `PullRequest` are frozen dataclasses reduced from GitHub's answers by `github.py` (`_issue`, `_comment`, `_review`, `_review_comment`). Notable fields:

- `SmithPullRequest.state`: `open`, `merged` or `closed` without merging, with `closed_by`/`closed_at` from its timeline (`github.py:GitHub.smith_pull_request`, [ADR-0080](../../adr/0080-redo-a-smith-issue-by-closing-its-pull-request.md)).
- `PullRequest.mergeable`: `None` (unknown) skips the pull request this poll (`rules.py:pending`).
- GraphQL writes logins with `[bot]` so smith recognises its own comments (`github.py:_actor`).

## Money rules

Not applicable: the daemon handles no money and no currency.

## Retention

- Run clones and the run container: removed after every run — `workspace.py:Workspace.remove` (in a `finally` of `Smith.run` / `Smith._review`), the container with `--rm` plus `docker rm --force` in `runner.py:Docker.run`; containers left by a crash are removed at start (`runner.py:Docker.remove_leftovers`).
- Old work container images: removed after every run, never forced, and never unless the running tag is in the listing; dangling images carrying the label `net.jsisques.homelab.smith.work-container` are removed by ID (`runner.py:Docker.remove_old_images`, [ADR-0077](../../adr/0077-smith-work-container-image-holds-only-what-it-runs.md)).
- `PAUSE_FILE` and `HEARTBEAT_FILE`: kept across restarts (that is the point); nothing deletes them.
- Secrets: only the environment of the daemon and of each `docker` command; git tokens travel only in `GIT_CONFIG_*` environment (`workspace.py:_auth`), never in argv, a URL or a file.