---
title: smith daemon — flows
owner: TBD
sources:
  - ai/smith/daemon/src/smith_daemon/*.py
verified: 50c8399
status: current
---

# Flows

## Poll and work order

`daemon.py:Daemon.serve` loops: run one piece of work, beat the heartbeat only when the poll ended, sleep the interval (`--interval`, default 300 s) only when no work was finished.

```mermaid
sequenceDiagram
    autonumber
    participant S as serve
    participant D as Daemon
    participant G as GitHub
    participant R as rules
    participant W as Smith (worker)
    loop forever
        S->>D: run_once
        alt quota pause active
            D-->>S: False (paused, beat anyway)
        else
            D->>G: repositories (allowlist)
            D->>G: labelled issues: smith:working
            alt an issue is in progress
                D->>G: events, smith pull request
                D->>R: owner_approved / redo_allowed / change_reason
                alt still current
                    D->>W: run(issue, work_prompt)
                else dropped or changed
                    D->>G: remove smith:working, or block
                end
            else review queue pending
                D->>W: review(job)
            else
                D->>G: labelled issues: smith, oldest first
                D->>R: judge(issue)
                alt accepted
                    D->>G: remove smith:blocked, add smith:working
                    D->>W: run(issue, work_prompt)
                else block_reason
                    D->>G: comment + notify + labels (block)
                else ignore_reason
                    D-->>D: log skipped
                end
            end
        end
        S->>S: beat, sleep(interval) if not finished
    end
```

Failure paths: a `GitHubError` (GitHub or the proxy down) or any unexpected exception is logged and retried after the interval instead of a restart loop, and the heartbeat is not beaten (`daemon.py:Daemon.serve`). systemd restarts the whole service forever with `RestartSec=60` (`platform/roles/smith_daemon/templates/smith-daemon.service.j2`), and `smith-daemon.path` holds the first start until the LXC secrets exist (`templates/smith-daemon.path.j2`).

## Issue to pull request

`worker.py:Smith.run`, called by the Daemon for the `smith:working` or just-taken issue.

```mermaid
sequenceDiagram
    autonumber
    participant D as Daemon
    participant W as Smith
    participant G as GitHub
    participant WS as Workspace
    participant C as Docker / work container
    participant T as TelegramNotifier
    D->>W: run(issue, prompt + DELIVERY)
    W->>G: issue_branch(repo, n)
    alt a branch exists without a pull request
        W->>G: block: open the PR by hand or delete the branch
        W-->>D: True (issue blocked, not run again)
    else
        W->>G: default_branch, identity of the owner
        W->>WS: prepare: clone work/ and push.git, branch smith-work
        W->>C: docker run --rm (cpus 2, memory 3g, pids 1024, 2 h)
        Note over C: entrypoint indexes with CodeGraph, waits for<br/>claude-agent models, runs opencode, prints smith-usage
        C-->>W: Outcome(status, timed_out, quota, usage)
        W->>WS: collect: fetch work/ into push.git, new commits or []
        alt quota reported
            W->>W: QuotaPause.start (1 h, file, notify once)
            W-->>D: False (same work retried after the pause)
        else timeout, failure, or no new commit
            W->>G: block: name which failure
            W-->>D: True
        else
            W->>WS: push fast-forward only to type/n-slug
            alt push refused (GitError)
                W->>G: block: GitHub refused the push
                W-->>D: True
            else
                W->>G: create PR (Closes #n), request owner review
                W->>G: comment "smith pushed <sha>: CI attempt 1 of 3."
                W->>G: comment on the issue, remove smith:working
                W->>T: notify: pull request ready for review
                W-->>D: True
            end
        end
        W->>WS: remove both clones (finally)
    end
```

Grounded in `worker.py:Smith.run`, `worker.py:Smith._run`, `worker.py:_failure`, `rules.py:branch_name`, `runner.py:Docker.run`, `workspace.py:Workspace`. No retry inside a run: a failed run blocks the issue, and only the owner applying `smith` again takes it again (`daemon.py:block`). Notification sends get one attempt and are never retried (`telegram.py:TelegramNotifier.notify`); the same fact is also on GitHub as the comment and the label. The run's output goes to the journal only, never to GitHub (`runner.py:Docker.run`).

## Review work on a smith pull request

`worker.py:Smith.pending` builds the queue each poll; `worker.py:Smith._review` does one pull request's work in one run ([ADR-0070](../../adr/0070-smith-runs-the-work-container-and-works-its-pull-requests.md)).

```mermaid
sequenceDiagram
    autonumber
    participant D as Daemon
    participant W as Smith
    participant G as GitHub
    participant R as rules
    participant C as Docker / work container
    D->>W: pending()
    W->>G: smith pull requests of every repo (open, head names an issue)
    W->>R: pending(prs): conflict, red CI, or owner feedback newer than last push
    R-->>W: ReviewJobs, oldest first
    D->>W: review(job)
    W->>R: attempt_number: made = comments - 1
    alt made >= 3 and no new owner feedback
        W->>G: block the PR: CI still failing / conflict remains
    else the issue changed since the label
        W->>G: block the PR: apply smith again, then comment
    else
        W->>G: remove smith:blocked (owner spoke after it), issue text
        W->>C: run on the PR head with issue prompt + review section
        C-->>W: Outcome
        alt quota, failure, or no commit
            W->>G: block the PR, naming why
        else push refused
            W->>G: block the PR
        else
            W->>W: push to the PR head
            W->>G: comment "smith pushed <sha>: CI attempt k of 3. Feedback read at <t>."
            W->>W: notify: smith pushed review work
        end
    end
```

Grounded in `worker.py:Smith.pending`, `worker.py:Smith._review`, `rules.py:pending`, `rules.py:review_section`, `rules.py:attempt_number`, `rules.py:last_push`, `rules.py:blocked_on_owner`. Key guards:

- The prompt's feedback cutoff is read when `pending()` ran (`worker.py:Smith._read_at`): feedback written during a run is still new for the next run, and the attempt comment records that time (`worker.py:attempt_comment`).
- Only the owner's words reach the prompt, and only while nobody else edited them since (`rules.py:owner_comments`, `rules.py:owners_words`).
- Failing check names reach the prompt, never their output (`rules.py:failing_checks`, `rules.py:review_section`).
- The owner's comment after a block resets the attempt counter via the reset point (`rules.py:_reset_point`).

## Block (shared procedure)

`daemon.py:block` for issues, `worker.py:Smith._block_pull_request` for pull requests: the reason is commented first, then the owner is notified, then `smith:working` is removed (issue) and `smith:blocked` is re-applied even when present — so if a label write fails afterwards, the next poll blocks it again, at worst with a second comment, never with none (`daemon.py:block` comment).