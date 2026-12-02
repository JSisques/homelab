Objective: issue #153, smith runs the work container on an accepted issue and turns it into a pull request, then keeps working the review queue (red CI, the owner's review comments, merge conflicts) within 3 CI attempts, and stops on an exhausted quota (ADR-0030, ADR-0033, ADR-0058, ADR-0068, ADR-0069).
Branch: feat/smith-work-runs. Delivery: ask-on-risk; work-unit commits, U1 (daemon code) then U2 (role, CI, docs).
Test runner: pytest and ruff in `ai/smith/daemon/` (CI job "Python"); the CI job "smith daemon" run locally (Docker Desktop, Git Bash or the docker:cli harness); ansible-lint/yamllint as CI runs them; actionlint; lychee --offline.

## Specs

- S1: "The daemon clones the repository on a branch and starts the work container with the worktree mounted and only its three credentials". Since ADR-0069 there are two: `CLAUDE_CODE_OAUTH_TOKEN` and `ENGRAM_CLOUD_TOKEN`, plus `ENGRAM_PROJECT` (not a credential).
- S2: "When the container ends, the daemon pushes, opens a pull request linked to the issue, and requests the owner's review"
- S3: "At most 3 CI attempts per pull request. After the third failure it comments where it got stuck, leaves the pull request open and applies `smith:blocked`"
- S4: "Review queue: red CI, the owner's review comments and merge conflicts, until the pull request is merged or closed"
- S5: "A quota that runs out stops the work and notifies. It resumes when the quota renews and never switches model"
- S6: "The container is removed after every run"
- AC1: "Tests with a fake GitHub: the attempt counter, the review queue order, the quota stop"
- AC2: "On the server, a test issue in a pilot repository ends in a pull request linked to it". Needs the deploy, the image and the real token: post-release check.
- AC3: "No container is left after a run (`docker ps -a`)"
- DoD1: "Documentation updated in the same PR, as the documentation policy requires"
- DoD2: "Any new check is added in the same PR as the first code it checks (ADR-0023)"
- S7 (from ADR-0068, "Left for #153, before the prompt reaches a model"): a comment is filtered by its author, not by who last edited it. Only comments whose author is the owner AND whose last editor (if edited) is the owner reach any prompt, issue or pull request.

### Owner decisions (L2)

- D1 Docker: the daemon runs as a fixed system user with UID 1000 (the work container's user), in the `docker` group, with a state directory `/var/lib/smith-daemon`. Root-equivalent in the LXC, accepted.
- D2 Run limit: 2 hours per container run, then `docker stop`, a comment on where it stopped, and `smith:blocked`. Resources: `--cpus 2 --memory 3g`.
- D3 Quota: after a run reports an exhausted quota, no container starts for 1 hour; then the same work is tried again. Never another model.
- D4 Review queue order: oldest smith pull request first (by creation); one run per pull request handles everything pending on it (conflict, red CI, owner feedback together).

### Design (parent decisions, binding for writers)

- Branch: `smith/<issue number>`. Base: the repository's default branch.
- Git credentials never touch a file the container can read. The daemon passes the installation token per command (`git -c http.extraHeader="Authorization: Basic <base64 of x-access-token:TOKEN>"`), never in a URL, a config file or argv of a long-lived process.
- Two clones per run, under `<state>/runs/<owner>__<repo>__<number>/` (deleted at the start and at the end of each run): `work/`, mounted at `/workspace` (owned by UID 1000), and `push.git`, a bare clone the container never sees. After the container ends, the daemon fetches `smith/<n>` from `work/` into `push.git` over `file://` (`-c protocol.file.allow=always`) and pushes from `push.git`, so no hook or config the container wrote ever runs in the daemon. A push is fast-forward only; never `--force`.
- Commit identity in `work/`: `user.name = <bot login>` and `user.email = <bot user id>+<bot login>@users.noreply.github.com`, written to the clone's config by the daemon before the run; the bot login is `<app slug>[bot]` from `GET /app`, its ID from `GET /users/<bot login>`.
- Container run: `docker run --rm --name smith-run-<repo>-<n> --label smith.run=1 --cpus 2 --memory 3g --pids-limit 1024 -v <work>:/workspace --add-host engram.homelab.jsisques.net:<engram ip> -e HTTPS_PROXY -e HTTP_PROXY -e NO_PROXY (only when configured) -e CLAUDE_CODE_OAUTH_TOKEN -e ENGRAM_CLOUD_TOKEN -e ENGRAM_PROJECT=<repo name> <image> opencode run --agent gentle-orchestrator --auto <prompt>`. Token values go in the docker CLI's environment (copied from `SMITH_CLAUDE_CODE_OAUTH_TOKEN` and `SMITH_ENGRAM_TOKEN`), never in argv. The command must be `opencode run` as the first two arguments (the entrypoint's model wait keys on it).
- After every run, and at daemon start, `docker rm -f` every container labelled `smith.run=1` (AC3, S6).
- Run output (stdout and stderr) goes to the journal through the daemon's log, never to a GitHub comment: it can carry text from the repository. A comment names only what happened (timeout, exit status, no commit, quota, the failing check names).
- Quota detection: the run's output matches Claude Code's usage-limit messages, case-insensitive patterns kept in one constant (such as `usage limit` and `limit reached`; never transient errors like `overloaded`). The patterns are an assumption until a real limit is seen (post-release). The pause survives a restart: `<state>/quota-paused-until` holds the time.
- Outcome of an issue run: quota → pause, notify once, issue stays `smith:working`; timeout → block; non-zero exit → block; no new commit on `smith/<n>` → block; else push, open the pull request (title: subject of the first new commit; body: `Closes #<n>` and the list of commit subjects), request the owner's review, post the attempt comment (below), comment the pull request link on the issue, remove `smith:working`, notify. The prompt tells the model to commit with Conventional Commits and never to push.
- An issue with a `smith/<n>` pull request (any state) is not taken again: `judge` ignores it (`ignore_reason`), so a finished issue is not redone on the next poll.
- Attempts: every push to `smith/<n>` is followed by a pull request comment from smith: `smith pushed <sha>: CI attempt <k> of 3.` The counter is the number of those comments, authored by the bot login, after the reset point: the first owner comment (issue comment or review) newer than the last `smith:blocked` applied to the pull request, or the pull request's creation. When CI on the head is red and the counter is 3: comment where it got stuck (the names of the failing checks), apply `smith:blocked` to the pull request, notify, and leave it open. A pull request with `smith:blocked` is not worked until the owner comments after that label; that comment resets the counter and removes the label.
- Review queue `pending()`: the open pull requests whose head ref is `smith/<n>` and whose author is the bot login, across the repositories, oldest first, that have work: a merge conflict (`mergeable == false`; `null` means unknown, skip this poll), red CI on the head (a check run concluded `failure` or `timed_out`), or owner feedback newer than smith's last push (issue comments, reviews and review comments on the pull request, filtered by S7). A run handles all of it: the prompt is the issue's prompt (work_prompt) plus a `## Review work` section naming the conflict (merge `origin/<base>` and resolve), the failing check names (never their output), and the owner's feedback (body, and path and line for review comments).
- Daemon order is unchanged (ADR-0030): the issue in progress, then the review queue, then the next issue. The quota pause applies to all three.

## Tasks

- T1 [S1, S2, S5, S6, S7, AC1, AC3 (unit)] U1, first delegated (context backstop), then inline (L4): daemon code in `ai/smith/daemon/`: GitHub port additions, git workspace, container runner, worker, review queue, quota pause, attempt counter, comment-edit filter, `__main__` flags; tests with the fake GitHub, a fake git and a fake docker. Status: done. GREEN: 123 tests, ruff check and format clean. RED: the writer's rule tests came first; for the inline modules, code came before some tests, so evidence is by mutation instead: 8 of 8 mutations killed (no 3-attempt block, tokens in argv, no quota pause, blocked PR worked, forced push, container not removed, edited comments in the prompt, issue with a PR taken again)
- T2 [S1, S6, AC3, DoD2] U2 inline: `smith_daemon` role (UID 1000 user in the docker group, StateDirectory, image tag from the Git tree, proxy by address and Engram host passed to runs, git installed), CI job "smith daemon" extended end to end (local Git remote, recording fake docker that commits in the clone). Status: done (19e5ed9). Job run locally (docker:cli harness, Docker Desktop): PASS, second deploy changed=0. RED: tokens in docker's argv fails with "a credential is in the argv of docker". First runs caught real issues in the harness: ProtectSystem=strict makes /srv read-only (remote moved to the state dir), `GET /app` uses the JWT (auth check widened). actionlint, ansible-lint 26.11.1 clean; no line over 160
- T3 [DoD1] U2 inline: ADR-0070 (amends 0068), ai.md (Daemon section, acceptance commands), repository.md (smith daemon check), post-release checks (AC2, AC3, quota patterns on the server), decisions README. Status: done. lychee --offline 0 errors; git diff --check clean

## Log

- L1 (2026-12-02, user): "TEnemos que hacer la issue https://github.com/JSisques/homelab/issues/153". #157 done first (L2 of odd/tasks/smith-gentle-ai.md), merged as #184 ("Mergeado").
- L2 (2026-12-02, user answers): Docker "Grupo docker (Recomendado)"; run limit "2 horas (Recomendado)"; quota "Reintentar cada hora (Recomendado)"; review queue "PR más antigua primero (Recomendado)".
- L4 (2026-12-02): the first writer died on "Timed out waiting for response headers" with no change; resumed, it wrote the pure rules (rules.py, model.py, test_rules.py, 91 tests green) and was cancelled. User: "Hazlo tu". The parent finished U1 inline: review editors (S7) and the blocked-PR skip added to the rules; github.py, workspace.py, runner.py, worker.py, daemon.py (QuotaPause, block), __main__.py.
- L3: Risk: item 2 (GitHub App token handling, what the container can reach, root-equivalent daemon), item 4 (one run at a time, pause and retries), item 5 (role, CI). Independent verifier required.
