---
title: "ADR-0070: smith's daemon runs the work container on two clones, and works its pull requests within 3 CI attempts"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0070: smith's daemon runs the work container on two clones, and works its pull requests within 3 CI attempts

- **Status:** Accepted. Amended by [ADR-0074](0074-smith-commits-as-the-owner-on-conventional-branches.md): the commits carry the owner's identity, and the branch is `<type>/<n>-<slug>`, named after the first commit, instead of `smith/<n>`. Amended by [ADR-0080](0080-redo-a-smith-issue-by-closing-its-pull-request.md): an issue whose pull request the owner closed without merging, and labelled `smith` again, is redone
- **Date:** 2026-12-02
- **Amends:** [ADR-0068](0068-smith-daemon-service-and-rules.md), on the daemon's user and what it may write
- **Builds:** [ADR-0030](0030-hermes-issue-to-pull-request-agent.md), [ADR-0033](0033-hermes-models-and-budget.md), [ADR-0058](0058-smith-agent-daemon-and-work-container.md) and [ADR-0069](0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md), on how an issue becomes a pull request and how the review queue, the CI attempts and the quota are enforced

## Decision

**The daemon's user.** `smith-daemon`, UID `1000`, the work container's user, so the clone it mounts belongs to the container and CodeGraph trusts it. It is in the `docker` group to start the container, which makes it root in the `smith` LXC. systemd gives it `/var/lib/smith-daemon` and nothing else to write.

**A run, on two clones.** In `/var/lib/smith-daemon/runs/<owner>__<repo>/<n>/`, deleted before and after each run:

| Clone | What it is for |
|-------|----------------|
| `work/` | Mounted at `/workspace`, on branch `smith/<n>`: new from the default branch for an issue, the existing branch for review work. The daemon writes the bot's name and noreply email to its config |
| `push.git` | A bare clone the container never sees. After the run, `smith/<n>` is fetched from `work/` over `file://`, which runs only git's `upload-pack` there, and pushed from `push.git` to GitHub, without `--force` |

The installation token reaches git only through the environment of each command (`GIT_CONFIG_COUNT`, `http.https://github.com/.extraHeader`), never argv, a URL or a file, so `work/` never holds it. No hook or configuration the container wrote runs in the daemon.

**The container.** One at a time, named `smith-run-<repo>-<n>` and labelled `smith.run=1`:

```text
docker run --rm --name smith-run-<repo>-<n> --label smith.run=1 --cpus 2 --memory 3g --pids-limit 1024
  --volume <work>:/workspace --add-host engram.homelab.jsisques.net:192.168.0.205
  --env HTTPS_PROXY=http://192.168.0.206:3128 ... --env CLAUDE_CODE_OAUTH_TOKEN --env ENGRAM_CLOUD_TOKEN
  --env ENGRAM_PROJECT=<repo> ghcr.io/jsisques/smith-work-container:<tree>
  opencode run --agent gentle-orchestrator --auto <prompt>
```

The two credentials go in the docker CLI's environment, from `SMITH_CLAUDE_CODE_OAUTH_TOKEN` and `SMITH_ENGRAM_TOKEN`; docker gets no other secret of the LXC. A run lasts at most 2 hours, then `docker stop`. The container is removed after every run, whatever happened, and any labelled `smith.run=1` when the daemon starts. The image tag is the Git tree of `ai/smith/work-container` at the deployed commit ([ADR-0067](0067-smith-work-container-image-built-by-ci-on-ghcr.md)).

**What a run leads to.** The run's output goes to the journal only: it can carry text from the repository, so no comment repeats it.

| The run | smith |
|---------|-------|
| Fails and reports Claude Code's usage limit in its last lines | Pauses all work for 1 hour, kept in `/var/lib/smith-daemon/quota-paused-until`, notifies once, then tries the same work again on the same models |
| Reaches 2 hours, fails, or makes no new commit on `smith/<n>` | Blocks the issue, or the pull request for review work, naming which |
| Made commits GitHub refuses, such as a change to `.github/workflows/`, which the work app may not make | Blocks the issue or the pull request: the same run would be refused again |
| Made commits | Pushes them; for an issue, opens the pull request (title: the first commit; body: `Closes #<n>` and the commits), asks the owner to review it, and removes `smith:working` from the issue |

An issue with a `smith/<n>` pull request, in any state, is not taken again, and one still `smith:working` loses the label instead of running. An issue whose `smith/<n>` branch exists without a pull request, because a write to GitHub failed after the push, is blocked before any run: a new run could not push over it, and the owner opens the pull request or deletes the branch.

The run's commits are fetched only from the `.git` directory the clone made: a `.git` file in `work/` naming another repository leaves nothing to push. A usage limit counts only in the last 20 lines of the output, where Claude Code stops, so a file the run printed cannot pause smith.

**The review queue.** The open pull requests from `smith/<n>` authored by `jsisques-smith[bot]`, oldest first. One has work when it has a merge conflict, red CI on its head (a check run concluded `failure` or `timed_out`), or the owner's feedback newer than smith's last push. One run handles all of a pull request's work. Its prompt is the issue's, plus the conflict, the failing check names, never their output, and the feedback. A mergeability GitHub has not computed yet waits for the next poll.

**CI attempts.** After every push to `smith/<n>`, smith comments `smith pushed <sha>: CI attempt <k> of 3. Feedback read at <time>.`, the time it read the feedback that run worked on: feedback written during a run is newer, and is worked by the next one. GraphQL writes an app's login without `[bot]`, so smith adds it back to know its own comments. The count is smith's own comments after the reset point: the owner's first comment or review after the last `smith:blocked` on the pull request, or its creation. When 3 attempts are made and CI on the head is still red, or a conflict remains, smith says which in a comment, applies `smith:blocked` to the pull request, notifies, and leaves it open; only the owner's feedback is worked past the third. A blocked pull request is not worked until the owner comments on it.

**The issue's text is checked again for review work.** Its title and body reach every review prompt, so an edit by anyone but the owner since the owner's `smith` blocks the pull request, as it blocks an issue ([ADR-0030](0030-hermes-issue-to-pull-request-agent.md)). The owner applies `smith` to the issue again and comments on the pull request.

**Comments reach a prompt only if the owner wrote them and nobody else edited them since**, for issues and pull requests alike. The REST API does not say who edited a comment; GraphQL's `editor` does. This closes what [ADR-0068](0068-smith-daemon-service-and-rules.md) left for this issue.

## Context

- The owner chose on 2026-12-02: the `docker` group over rootless Docker, 2 hours per run, a retry after 1 hour when a quota runs out, and the oldest pull request first in the review queue.
- `gentle-ai codegraph init` refuses a clone owned by another user ([ADR-0069](0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)).
- Git's `upload-pack`, which a `file://` fetch runs in the source repository, does not run hooks or the commands that configuration can set from the repository.
- Claude Code's usage-limit message has not been seen on the server yet. The patterns smith reads it by are in one constant of the daemon.

## Consequences

- A token cannot be read from `/workspace`, and nothing the container writes runs with the daemon's rights. The container still holds the Claude token and the Engram token ([ADR-0058](0058-smith-agent-daemon-and-work-container.md)).
- Whoever controls the daemon controls the LXC, through Docker. The daemon already holds the GitHub App keys and the Telegram token there.
- The work of an issue stops at its pull request: the issue keeps `smith` and loses `smith:working`, and is not taken again.
- The attempt count lives in the pull request's comments, so it survives a restart, and the owner can read it.
- A quota pause also stops the review queue, and every quota stop costs a run of at most a few minutes when it is retried before the quota is back.
- A run can produce a pull request that does not pass CI; that is the first of its 3 attempts.
- The state directory survives restarts: a pause stays a pause.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Rootless Docker for the daemon | Another daemon to install and keep, with its own proxy and network, for an LXC that holds nothing beyond the daemon's own keys |
| The token in the clone's remote URL | The container would read it from `.git/config` |
| Pushing from `work/` | Hooks and configuration the container wrote would run as the daemon, with the token in reach |
| Counting attempts in a local file | Lost with the LXC, and invisible to the owner |
| Reading the quota's reset time from Claude Code's message | It breaks when the message changes |
| Copying the run's output into a comment | It can carry instructions or secrets from the repository |
| A run per kind of review work | A pull request would need several runs, and wait for others |
