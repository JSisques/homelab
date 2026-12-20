---
title: smith LXC
owner: TBD
sources:
  - ai/smith/**
  - platform/roles/smith_daemon/**
  - ai/lxc.yaml
verified: 4fbc7a3
status: current
---

# smith LXC


Where smith, the issue-to-pull-request agent, runs ([ADR-0058](../../adr/0058-smith-agent-daemon-and-work-container.md)). It holds Docker, its network, [its credentials](../../security/data-classification.md#smith-credentials) and [the daemon](operations.md#daemon). The [work container image](operations.md#work-container-image) is published to GHCR; how the daemon runs it comes with [#153](https://github.com/JSisques/homelab/issues/153).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.207`, CT `207`, the only client the egress proxy accepts | [ADR-0061](../../adr/0061-egress-proxy-squid-from-debian-packages.md) |
| CPU, memory, disk | 2 cores, 4096 MiB, 32 GB | [ADR-0065](../../adr/0065-smith-lxc-and-the-proxmox-firewall.md) |
| Tags | `lxc`, `ai` | [container settings](../../architecture/deployment.md#container-settings) |
| Software | Docker and Alloy, from the [platform base role](../../architecture/deployment.md#platform-base-role) | [ADR-0017](../../adr/0017-platform-includes-the-host.md) |
| Firewall | Proxmox's: nothing inbound but Prometheus; outbound only the egress proxy, `192.168.0.206:3128` and its registry port `3129`, Engram Cloud, `192.168.0.205:443`, and Loki. No DNS ([LXC firewall](../../security/threat-model.md#lxc-firewall)) | [ADR-0032](../../adr/0032-hermes-network-egress.md), [ADR-0065](../../adr/0065-smith-lxc-and-the-proxmox-firewall.md), [ADR-0073](../../adr/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md) |
| `/etc/hosts` | `egress-proxy.homelab.jsisques.net` and `engram.homelab.jsisques.net`, in a block marked `homelab: names reached with no DNS` | [ADR-0065](../../adr/0065-smith-lxc-and-the-proxmox-firewall.md) |
| Configured by | Ansible through the host, with `pct exec`: no network needed | [ADR-0038](../../adr/0038-ansible-reaches-lxc-through-the-host.md) |

The `smith_lxc` run of the `OpenTofu` CI check fails if `ai/lxc.yaml` stops defining it at that address and VMID, with that size, or lets it reach anything but the proxy and Engram Cloud. It also checks [its credentials](../../security/data-classification.md#smith-credentials).


Moved to [smith egress](../../security/threat-model.md#smith-egress).

Moved to [smith credentials](../../security/data-classification.md#smith-credentials).
## Work container image

The disposable container where OpenCode with gentle-ai implements an issue and runs its tests, one per run, built from [`ai/smith/work-container/`](../../../ai/smith/work-container) ([ADR-0058](../../adr/0058-smith-agent-daemon-and-work-container.md), [ADR-0067](../../adr/0067-smith-work-container-image-built-by-ci-on-ghcr.md), [ADR-0069](../../adr/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)). Each release's new tag replaces the old one on the LXC after its first run, when the daemon removes the other images of the repository ([ADR-0077](../../adr/0077-smith-work-container-image-holds-only-what-it-runs.md)).

| What | Value |
|------|-------|
| Image | `ghcr.io/jsisques/smith-work-container:<tag>`, where the tag is `git rev-parse HEAD:ai/smith/work-container`. Published from `main` by the [`smith work container image` workflow](../../operations/repository.md#smith-work-container-image) |
| Label | `net.jsisques.homelab.smith.work-container="1"`, the image's own label, set in the [Dockerfile](../../../ai/smith/work-container/Dockerfile). The daemon removes the dangling images with it ([Daemon](operations.md#daemon)); images built before the label existed are not caught |
| Build | OpenCode, Claude Code, CodeGraph and gentle-ai are each installed in a stage of their own, which BuildKit builds in parallel, and copied into the image with `COPY --link`. Claude Code, which Renovate updates almost every day, is copied last, so its new version rebuilds only its own stage and layer. npm's and apt's caches are cache mounts, so they speed up local builds and are never in a layer. gentle-ai's release is downloaded with `ADD` and checked in a `busybox` stage, with no package manager. A cold build went from 55 s to 34 s, and a new Claude Code version from 54 s to 23 s, for an image of the same size, 2.08 GB (local measurements, Docker 29) |
| Contents | Node 24, pnpm, OpenCode 2 (only `@opencode/cli-linux-x64`, the Linux x64 glibc build the `@opencode/cli` launcher picks on a CPU with AVX2; not its baseline and musl builds, [ADR-0077](../../adr/0077-smith-work-container-image-holds-only-what-it-runs.md)), Claude Code, CodeGraph, gentle-ai, `engram` and the Playwright MCP server, each pinned in the [Dockerfile](../../../ai/smith/work-container/Dockerfile) and updated by Renovate; `git` and `ripgrep` |
| pnpm | The `corepack` shim of the Node base image, not a global npm install ([ADR-0077](../../adr/0077-smith-work-container-image-holds-only-what-it-runs.md)). The pinned version and its native binary are in the `node` user's corepack cache, so it runs with no network. A clone whose `packageManager` asks for another version downloads it at run time from `registry.npmjs.org` through the egress proxy (`NODE_USE_ENV_PROXY=1` makes corepack's Node use `HTTPS_PROXY`); with no network that fails with an error naming the version, never with the pinned one in its place. It saves no space: pnpm 12 runs a native binary of 59 MB either way |
| User, working directory | `node` (UID `1000`), `/workspace`: the clone the daemon prepares |
| gentle-ai | Installed while the image is built, for OpenCode, with the `engram`, `skills`, `gga` and `persona` components. Never Context7, a remote MCP server that would be a way out for the Claude token. Native review stays on; gentle-ai's telemetry is off |
| Models | Every agent on Claude, through OpenCode's `claude-agent` provider, which runs the Claude Code binary: Opus for `gentle-orchestrator`, `gentle-ai-verify`, `jd-judge-a`, `review-refuter` and `review-risk`; Sonnet for every other agent. Set in [`opencode.json`](../../../ai/smith/work-container/opencode.json), with variant `medium`. The build fails if gentle-ai writes an agent that file gives no model. The image connects `claude-agent` (no credential: Claude Code reads the token) and disables the `opencode` provider, so a run never falls back to a model of `opencode.ai`. The entrypoint holds an `opencode run` until Claude Code has listed its models, some 30 seconds, and fails it after 2 minutes |
| gentle-ai plugins | Model variants, the native review transport, the skill registry and the telemetry hook. Not its Engram plugin, which would import a `.engram/` committed to the clone. The build fails if gentle-ai adds a plugin [`configure.mjs`](../../../ai/smith/work-container/configure.mjs) does not list |
| CodeGraph | Only the Linux x64 bundle npm installs, with its own Node and native kernel. Of the `tree-sitter-wasms` grammars, only `objc` and `solidity`: CodeGraph reads every other one from its own copy, so the build deletes the 34 others there, and web-tree-sitter's debug build and C sources, 303 MB down to 257 MB ([ADR-0077](../../adr/0077-smith-work-container-image-holds-only-what-it-runs.md)). On a clone, the entrypoint runs `gentle-ai codegraph init --cwd /workspace` before the command, after deleting any `.codegraph/` the clone holds, and deletes the index when the run ends. A failed init stops the run. OpenCode reaches the index through `codegraph serve --mcp` |
| Engram | OpenCode and Claude Code start `engram mcp`, whose autosync pushes to `https://engram.homelab.jsisques.net` through `POST /sync/mutations/push` ([ADR-0031](../../adr/0031-hermes-engram-memory-scope.md)). The entrypoint enrolls `ENGRAM_PROJECT`, and after the command waits, up to 2 minutes, for autosync to push what the run saved; if it cannot, it says so on stderr. [`AGENTS.md`](../../../ai/smith/work-container/AGENTS.md), added after gentle-ai's rules, tells the model to start every `topic_key` with `smith/` |
| Type errors | No language server: OpenCode 2 runs none ([ADR-0090](../../adr/0090-smith-checks-types-with-the-repository-commands-not-language-servers.md)). [`AGENTS.md`](../../../ai/smith/work-container/AGENTS.md) tells the model to run the repository's own typecheck, lint and test commands before it finishes, and to fix what they report |
| Playwright | `@playwright/mcp`, started by OpenCode with [`playwright-mcp.json`](../../../ai/smith/work-container/playwright-mcp.json), which is root's, and `PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright`, set only for it, so a clone's own Playwright keeps its browsers. Its browser is Chrome Headless Shell, the revision its `playwright-core` names, installed while the image is built, with only the libraries it links and one font: 534 MB of the image ([ADR-0091](../../adr/0091-playwright-in-the-smith-work-container.md)). It opens only `localhost`, `127.0.0.1` and `[::1]`, on any port: its proxy is a closed port on loopback, so no request to another host leaves it, not even through the egress proxy in `HTTPS_PROXY`, and Playwright's allowed origins refuse opening one. It writes snapshots and screenshots to `/tmp/playwright-mcp`, never to the clone |
| Credentials | None in the image. Passed by each run with `docker run -e`, never a GitHub or Telegram one |
| Usage | After `opencode run`, failed or not, the entrypoint prints `smith-usage: <JSON>` as the last line: the sessions, subagents, steps and tokens of `opencode stats --all --json`, every session of this new container, or `smith-usage: unavailable`. The daemon logs it under the issue ([Logs](operations.md#logs)) |

What each run passes:

| Variable | Value |
|----------|-------|
| `CLAUDE_CODE_OAUTH_TOKEN` | `SMITH_CLAUDE_CODE_OAUTH_TOKEN` |
| `ENGRAM_CLOUD_TOKEN` | `SMITH_ENGRAM_TOKEN` |
| `ENGRAM_PROJECT` | The Engram project of the repository, one granted to smith in [Managed users](../../operations/ai.md#managed-users): `skills`, `portfolio` or `agent-radar`. Without it, memories stay in the container and are lost with it |

The container also needs `--add-host engram.homelab.jsisques.net:192.168.0.205`, since it has no DNS; root's Docker CLI gives it the proxy by address ([smith egress](../../security/threat-model.md#smith-egress)). The LXC's Docker daemon pulls the image through the egress proxy's registry port, from `ghcr.io` and `pkg-containers.githubusercontent.com`, which the container itself cannot reach ([smith egress](../../security/threat-model.md#smith-egress), [network.md](../../security/threat-model.md#allowlists)).

The `smith work container` CI check builds the image and fails if a version is not the pinned one, an OpenCode build other than `@opencode/cli-linux-x64` is in it, CodeGraph cannot load one of its grammars, an agent is set to another model than `opencode.json` gives it, a run of the orchestrator does not reach `claude-agent`'s Opus, an MCP server other than Engram's, CodeGraph's and Playwright's is configured or one of them does not connect, the browser does not read a page on `localhost`, is not refused another host, or lets a page's request or a redirect reach it or the egress proxy, a plugin other than the four is loaded, a `.engram/` in the clone reaches Engram, native review is off, gentle-ai's telemetry is on, a run on a clone does not start from a new index or leaves one, a failed run on a clone does not end with the usage line of its session, or a GitHub credential is in it. The `Engram config` check saves a memory through `engram mcp` in it, and fails unless it reaches the granted project attributed to smith, and a project not granted is refused ([repository.md](../../operations/repository.md#ci-checks)).

## Daemon

`smith-daemon.service` takes the issues the owner labelled `smith`, one at a time, blocks the ones the rules of [ADR-0030](../../adr/0030-hermes-issue-to-pull-request-agent.md) refuse, runs the [work container](operations.md#work-container-image) on the others, and turns each into a pull request it keeps working until it is merged or closed. Code in [`ai/smith/daemon/`](../../../ai/smith/daemon), installed by the [`smith_daemon` role](../../../platform/roles/smith_daemon/tasks/main.yaml) with Debian's `python3-cryptography` and `git` ([ADR-0068](../../adr/0068-smith-daemon-service-and-rules.md), [ADR-0070](../../adr/0070-smith-runs-the-work-container-and-works-its-pull-requests.md)). It starts once the secrets exist. It runs as `smith-daemon`, UID `1000`, in the `docker` group, which makes it root in the LXC, and writes only `/var/lib/smith-daemon`.

| Rule | What the daemon does |
|------|----------------------|
| Polling | Every 5 minutes while idle, at once after finishing work. Only the repositories `jsisques-smith` is installed on |
| The label | Takes an issue only when the last `smith` in its timeline was applied by `JSisques`. Otherwise logs `skipped` and leaves it untouched |
| Sections | `Goal`, `Acceptance criteria` and `Out of scope`, as headings of any level outside code blocks. A missing or empty one blocks the issue and the comment names it |
| Later edits | An edit or a title change by anyone but the owner after the label blocks the issue, even while smith works on it |
| Comments | Only the owner's reach a prompt, and only while nobody else has edited them since |
| Work order | The `smith:working` issue, then the review queue, then the oldest labelled issue across the repositories. A `smith:working` issue without the owner's `smith` loses `smith:working` and is not worked on. Only the newest pull request of smith for the issue counts, one authored by `jsisques-smith[bot]` whose head names the issue ([ADR-0074](../../adr/0074-smith-commits-as-the-owner-on-conventional-branches.md)). Open, the issue is not taken again: its pull request is worked by the review queue. Merged, it is never taken again. Closed without merging, it is taken again only when `JSisques` closed it and applied `smith` again after the close ([ADR-0080](../../adr/0080-redo-a-smith-issue-by-closing-its-pull-request.md)); closed by anyone else, or without `smith` applied again after the close, it is not taken again |
| A run | Clones the repository twice in `/var/lib/smith-daemon/runs/`: `work/`, mounted at `/workspace` on a local branch, or on the pull request's branch for review work, and a bare clone the container never sees. Runs the work container with `--cpus 2 --memory 3g` for at most 2 hours, with `CLAUDE_CODE_OAUTH_TOKEN`, `ENGRAM_CLOUD_TOKEN` and `ENGRAM_PROJECT`, and removes it and both clones after. The GitHub token reaches git only through its environment. The commits carry the owner's name and noreply email, from `GET /users/JSisques`, as author and committer |
| Old images | After every run, removes the images of the work container's repository other than the tag it runs, with `docker image rm` and never `--force`, so the image of a run in progress stays. It also removes the dangling images with the label [`net.jsisques.homelab.smith.work-container`](operations.md#work-container-image), by ID and never forced: an image whose tag moved keeps the label, and the repository listing no longer sees it. It removes nothing unless the tag it runs is in the listing, and it beats the heartbeat after the listing and after each removal ([ADR-0077](../../adr/0077-smith-work-container-image-holds-only-what-it-runs.md), [#221](https://github.com/JSisques/homelab/issues/221)) |
| The pull request | Fetches the new commits from `work/` into the bare clone, pushes them without `--force` to `<type>/<n>-<slug>`, named after the first commit, such as `feat/34-add-post-release-checks-skill`, opens the pull request titled with that commit and with `Closes #<n>`, asks `JSisques` to review it, comments `smith pushed <sha>: CI attempt 1 of 3. Feedback read at <time>.`, and removes `smith:working` from the issue |
| A run with nothing to push | A timeout, a failure, no new commit, or a push GitHub refuses (a change to `.github/workflows/`, for one) blocks the issue, or the pull request for review work, naming which. The run's output goes to the journal, never to GitHub |
| The review queue | The open smith pull requests with a conflict, red CI on the head, or the owner's feedback newer than smith's last push, oldest first. One run handles all of a pull request's work, and its prompt names the conflict, the failing checks (never their output) and the feedback |
| CI attempts | Every push to a pull request of smith is an attempt, counted from smith's attempt comments. Red CI or a conflict after the third: smith says which in a comment, applies `smith:blocked` to the pull request and leaves it open. The owner's next comment there resets the count |
| Review work and the issue | An edit to the issue by anyone but the owner since the label blocks its pull request too: apply `smith` to the issue again, then comment on the pull request |
| A branch without a pull request | When a write to GitHub failed after the push, or someone started the issue on a branch named after it, the next poll blocks the issue instead of running, and the comment names the branch: open the pull request from it by hand, or delete it and apply `smith` again. The branch of a smith pull request closed without merging does not count, and does not block a redo: the redo's branch is named after its own first commit, and a push to a name that already exists is refused and blocks ([ADR-0080](../../adr/0080-redo-a-smith-issue-by-closing-its-pull-request.md)) |
| Quota | A run that fails and reports Claude Code's usage limit in its last lines pauses all work for 1 hour, kept in `/var/lib/smith-daemon/quota-paused-until`, and notifies once. Then the same work is tried again, on the same models |

A blocked issue gets `smith:blocked` and the comment `smith is blocked: <reason>`. To take it again, fix the issue if needed, then **remove `smith` and apply it again**: the daemon removes `smith:blocked` and judges it again. A blocked pull request moves again when the owner comments on it.

**To redo an issue** ([ADR-0080](../../adr/0080-redo-a-smith-issue-by-closing-its-pull-request.md)): close its pull request without merging it, then **remove `smith` and apply it again**, both as `JSisques`; the daemon takes it as new: a new run, a new pull request, and a new attempt count. A pull request closed by mistake, or by someone else, is not redone on its own. If the redo's first commit has the same subject, its branch name exists, so delete the old branch first.

### Notifications

smith's bot, `@JSisquesSmithBot`, sends the owner's chat (`SMITH_TELEGRAM_CHAT_ID`) one message per event, through the egress proxy ([ADR-0071](../../adr/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)). It only sends: the daemon never reads the bot's messages, so writing to it changes nothing.

| When | The message |
|------|-------------|
| A pull request is opened for an issue | `JSisques/skills#7: pull request #9 is ready for review: https://github.com/JSisques/skills/pull/9` |
| smith pushed review work | `JSisques/skills#9: smith pushed review work: https://github.com/JSisques/skills/pull/9` |
| An issue or a pull request is blocked | `JSisques/skills#7 blocked: <reason> https://github.com/JSisques/skills/issues/7` |
| A run reports an exhausted quota | `JSisques/skills#7: a quota is exhausted. smith stops and tries again at 14:05 UTC, on the same models.`, once per pause |

Each message gets one attempt. A send that fails is a `notify_failed` line in the log, is not retried, and the daemon goes on. A ready pull request and a block are also on GitHub, as the review request and the `smith is blocked` comment; an exhausted quota is only in the log, as its `quota_exhausted` line.

### Logs

The daemon logs one JSON object per line to the journal, and Grafana Alloy ships it to Loki as `unit="smith-daemon.service"`. Every line has `level` and `msg`; while it handles an issue, or the pull request of the branch that names it, every line also has `issue`, and `pull_request` for review work. Every GitHub request is logged before it is sent and with its result, and every run with the tokens it used:

```text
{"event": "github_attempt", "method": "POST", "path": "/repos/JSisques/skills/issues/7/labels", "level": "INFO", "msg": "github attempt POST /repos/JSisques/skills/issues/7/labels", "issue": "JSisques/skills#7"}
{"event": "github_done", "method": "POST", "path": "/repos/JSisques/skills/issues/7/labels", "status": 200, "level": "INFO", "msg": "github done POST /repos/JSisques/skills/issues/7/labels status=200", "issue": "JSisques/skills#7"}
{"level": "INFO", "msg": "taken JSisques/skills#7", "issue": "JSisques/skills#7"}
{"level": "INFO", "msg": "run start smith-run-skills-7 image=ghcr.io/jsisques/smith-work-container:<tree>", "issue": "JSisques/skills#7"}
{"event": "usage", "input": 52000, "output": 9000, "reasoning": 0, "cache_read": 1800000, "cache_write": 140000, "total": 2001000, "steps": 120, "sessions": 4, "subagents": 3, "level": "INFO", "msg": "usage of smith-run-skills-7: 2001000 tokens", "issue": "JSisques/skills#7"}
{"level": "INFO", "msg": "opened JSisques/skills#9 for JSisques/skills#7", "issue": "JSisques/skills#7"}
```

| `event` | Fields |
|---------|--------|
| `github_attempt`, `github_done`, `github_failed` | `method`, `path`, and `status` once GitHub answers |
| `usage` | `input`, `output`, `reasoning`, `cache_read`, `cache_write`, `total`, `steps`, `sessions`, `subagents`. `usage_unknown` when the run printed no usage line |
| `notify`, `notify_failed` | The message, or why it failed, in `msg` |
| `quota_exhausted` | `paused_until` |

In Grafana's **Explore**, with Loki, what smith did for an issue, and the tokens each issue used, review work included:

```logql
{unit="smith-daemon.service"} | json | issue="JSisques/skills#7"
sum by (issue) (sum_over_time({unit="smith-daemon.service"} | json | event="usage" | unwrap total [30d]))
```

The tokens are Claude Code's, every agent and subagent of the run, cache included: not the quota Anthropic counts, which it does not publish, but the measure that shows which issues use the most ([ADR-0033](../../adr/0033-hermes-models-and-budget.md)).

### Heartbeat

Prometheus alerts when the daemon stops working, from a heartbeat ([ADR-0072](../../adr/0072-smith-heartbeat-and-probes-of-release-3.md)):

| Piece | What it does |
|-------|--------------|
| `/var/lib/smith-daemon/heartbeat` | An empty file. The daemon moves its modification time forward after every poll that ends, and every minute while a run lasts. A poll that fails, such as GitHub or the egress proxy down, does not move it; one paused by an exhausted quota does |
| `smith-heartbeat.timer` | Every minute, runs `smith-heartbeat.service`, which runs `/usr/local/sbin/smith-heartbeat` as `root`: it writes the file's time as `smith_heartbeat_timestamp_seconds` to `smith.prom` in the [textfile directory](../../architecture/deployment.md#grafana-alloy). Before the first poll there is no file, and `smith.prom` is removed. Installed by the `smith_daemon` role, which runs the script once and fails if it does |
| `SmithHeartbeatStale` | Fires when the heartbeat is older than 15 minutes, or missing ([smith alert](../../operations/observability.md#smith-alert)) |

The daemon cannot write the textfile directory, which only `root` can, so the timer publishes for it. A run beats while it lasts, so a run of up to 2 hours never fires the alert.

The `Python` CI check runs its tests, and the `smith daemon` check applies the role in Debian 13 and runs it against a fake GitHub and a fake Telegram, then checks the heartbeat in `smith.prom` ([repository.md](../../operations/repository.md#ci-checks)).

### Check the daemon acceptance criteria

After the deploy, with the three labels in the pilot repository. In `skills`, open an issue with the three sections, from `gh` on the owner's PC, and label it:

```bash
gh issue create -R JSisques/skills -t "smith: pick-up test" -b $'### Goal\n\nCheck smith takes this issue.\n\n### Acceptance criteria\n\n- [ ] smith applies smith:working\n\n### Out of scope\n\nEverything.'
gh issue edit -R JSisques/skills <number> --add-label smith
```

Within 5 minutes it is `smith:working`; once the run ends, it has a pull request (#153):

```bash
gh issue view -R JSisques/skills <number> --json labels --jq '[.labels[].name] | sort | join(",")'
# smith,smith:working while the run lasts, then smith
ssh root@192.168.0.200 'pct exec 207 -- journalctl _SYSTEMD_UNIT=smith-daemon.service --since "-3 hours" -o cat' |
  jq -rR --arg issue "JSisques/skills#<number>" 'fromjson? | select(.issue == $issue) | .msg' | grep -E "^(taken|run (start|end)|usage|opened|notify) "
# taken JSisques/skills#<number>
# run start smith-run-skills-<number> ...
# run end smith-run-skills-<number> status=0 timed_out=False
# usage of smith-run-skills-<number>: <tokens> tokens
# opened JSisques/skills#<pr> for JSisques/skills#<number>
# notify JSisques/skills#<number>: pull request #<pr> is ready for review: https://github.com/JSisques/skills/pull/<pr>
gh pr view -R JSisques/skills <pr> --json headRefName,body,reviewRequests --jq '.headRefName, (.body | split("\n")[0]), [.reviewRequests[].login]'
# <type>/<number>-<slug>, Closes #<number>, ["JSisques"]
gh api repos/JSisques/skills/pulls/<pr>/commits --jq '.[] | "\(.author.login) \(.committer.login)"'
# JSisques JSisques, for every commit
ssh root@192.168.0.200 'pct exec 207 -- docker ps -a --filter label=smith.run=1 --format "{{.Names}}"'
# nothing: no run container is left
ssh root@192.168.0.200 'pct exec 207 -- ls /var/lib/smith-daemon/runs/JSisques__skills'
# nothing: the clones of the run are gone
```

The phone gets one message from `@JSisquesSmithBot` with the link to the pull request (#154). Send the bot any message: nothing changes, and the journal gets no line about it. In Grafana's **Explore**, `{unit="smith-daemon.service"} | json | issue="JSisques/skills#<number>"` shows the same lines, the `usage` one included.

Then close the pull request and the issue:

```bash
gh pr close -R JSisques/skills <pr> --delete-branch
gh issue close -R JSisques/skills <number>
```

## Check the GHCR egress acceptance criteria

After the deploy of the release that brings the registry port to both the egress proxy and the `smith` LXC ([ADR-0073](../../adr/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md)), with `<tag>` the tag of the deployed commit, `git rev-parse HEAD:ai/smith/work-container`:

```bash
ssh root@192.168.0.200 'pct exec 207 -- docker info --format "{{.HTTPSProxy}}"'   # http://egress-proxy.homelab.jsisques.net:3129
ssh root@192.168.0.200 'pct exec 207 -- iptables -S DOCKER-USER'
# -A DOCKER-USER -d 192.168.0.206/32 -p tcp -m tcp --dport 3129 -j REJECT --reject-with tcp-reset, first
ssh root@192.168.0.200 'pct exec 207 -- docker pull ghcr.io/jsisques/smith-work-container:<tag>'   # pulled

cat > /tmp/smith-ghcr.sh <<'EOF'
for host in ghcr.io pkg-containers.githubusercontent.com; do
  exec 3<>/dev/tcp/192.168.0.206/3128
  printf 'CONNECT %s:443 HTTP/1.1\r\nHost: %s:443\r\n\r\n' "$host" "$host" >&3
  echo "$host on 3128: $(head -n 1 <&3)"
  exec 3>&-
  (exec 3<>/dev/tcp/192.168.0.206/3129) 2>/dev/null && echo "$host on 3129: open" || echo "$host on 3129: refused"
done
EOF
scp /tmp/smith-ghcr.sh root@192.168.0.200:/tmp/smith-ghcr.sh
ssh root@192.168.0.200 'pct push 207 /tmp/smith-ghcr.sh /root/smith-ghcr.sh && rm /tmp/smith-ghcr.sh'
ssh root@192.168.0.200 'pct exec 207 -- docker run --rm -v /root/smith-ghcr.sh:/smith-ghcr.sh:ro --entrypoint bash ghcr.io/jsisques/smith-work-container:<tag> /smith-ghcr.sh'
# ghcr.io on 3128: HTTP/1.1 403 Forbidden, ghcr.io on 3129: refused, and the same for pkg-containers.githubusercontent.com
ssh root@192.168.0.200 'pct exec 207 -- rm /root/smith-ghcr.sh'
```

## Check the smith acceptance criteria

After the deploy that creates the LXC, from any machine on the LAN. The base role does not install `curl`; the template has `wget` and `dig`:

```bash
ssh root@192.168.0.200 'pct config 207' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
# hostname: smith, cores: 2, memory: 4096, rootfs: ...,size=32G, net0: ...,firewall=1,...ip=192.168.0.207/24..., tags: ai;lxc
ssh root@192.168.0.200 'cat /etc/pve/firewall/207.fw'   # enable: 1, policy_in: DROP, policy_out: DROP, and the rules of ADR-0065

cat > /tmp/smith-net.sh <<'EOF'
try() { timeout 5 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null && echo "$1:$2 open" || echo "$1:$2 blocked"; }
https_proxy=http://${PROXY:-egress-proxy.homelab.jsisques.net}:3128 wget -q -O /dev/null https://github.com && echo "github.com through the proxy ok"
try 1.1.1.1 443
for resolver in 1.1.1.1 192.168.0.203 192.168.0.1; do
  dig +time=2 +tries=1 @$resolver github.com >/dev/null 2>&1 && echo "DNS $resolver answers" || echo "DNS $resolver blocked"
done
try 192.168.0.200 8006; try 192.168.0.200 22   # the Proxmox host
try 192.168.0.201 12345                         # the deploy agent's LXC
try 192.168.0.111 445                           # the NAS
try 192.168.0.205 443                           # Engram Cloud
EOF
scp /tmp/smith-net.sh root@192.168.0.200:/tmp/smith-net.sh
ssh root@192.168.0.200 'pct push 207 /tmp/smith-net.sh /root/smith-net.sh && rm /tmp/smith-net.sh'
ssh root@192.168.0.200 'pct exec 207 -- bash /root/smith-net.sh'
# github.com through the proxy ok, 1.1.1.1:443 blocked, DNS ... blocked (three times),
# every LAN address blocked, 192.168.0.205:443 open
```

The same from inside a Docker container in the LXC. No registry is on the allowlist, so the image is made from the LXC's own files; the container reaches the proxy by address:

```bash
ssh root@192.168.0.200 'pct exec 207 -- bash -c "tar -C / -c --one-file-system bin etc lib lib64 sbin usr | docker import - smith-check"'
ssh root@192.168.0.200 'pct exec 207 -- docker run --rm -v /root/smith-net.sh:/smith-net.sh:ro -e PROXY=192.168.0.206 smith-check bash /smith-net.sh'
# the same answers as above
ssh root@192.168.0.200 'pct exec 207 -- docker image rm smith-check'
```

Its logs reach Loki:

```bash
curl -sG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="smith"}' --data-urlencode 'limit=3' | jq -r '.data.result[].values[][1]'
# three recent lines of smith's journal
```

The owner's PC pushes a memory and pulls it back: save one with `mem_save` in the `homelab` project, run the push of [Sync from the owner's PC](../../operations/ai.md#sync-from-the-owners-pc), and check it arrives on a second PC with the pull.


Moved to [Check the credentials acceptance criteria](../../security/data-classification.md#check-the-credentials-acceptance-criteria).
## Check the work container acceptance criteria

Once the `smith work container image` workflow has published the image of `main`, and the `smith` LXC has its credentials. From a clone of this repository on the LAN, up to date with `main`. The run reads the keys from the LXC's `.secrets` and passes them by name, so no value is printed or written to a command line:

```bash
tag=$(git rev-parse origin/main:ai/smith/work-container)
ssh root@192.168.0.200 "pct exec 207 -- bash -s $tag" <<'EOF'
set -a; . /opt/services/.secrets; set +a
image=ghcr.io/jsisques/smith-work-container:$1
docker pull -q "$image"                    # pulled with no credential, through the proxy
export CLAUDE_CODE_OAUTH_TOKEN=$SMITH_CLAUDE_CODE_OAUTH_TOKEN ENGRAM_CLOUD_TOKEN=$SMITH_ENGRAM_TOKEN
run() {
  docker run --rm --add-host engram.homelab.jsisques.net:192.168.0.205 \
    -e CLAUDE_CODE_OAUTH_TOKEN -e ENGRAM_CLOUD_TOKEN -e ENGRAM_PROJECT=skills "$image" "$@" </dev/null
}
run claude -p 'Reply with OK'                                   # OK
run opencode run --agent gentle-orchestrator 'Reply with OK'    # OK, from claude-agent/opus: the token reaches Claude Code through OpenCode
run sh -c 'env | cut -d= -f1 | grep -E "^(GH_|GITHUB)" || echo no GitHub variable'   # no GitHub variable
run opencode run --agent gentle-orchestrator 'Save an Engram memory titled "Work container check" with the content "Saved from the smith work container", then reply with its topic_key'
# smith/..., a topic_key with the smith/ prefix
EOF
```

The memory reaches `skills`, attributed to smith. From the owner's PC, as in [Sync from the owner's PC](../../operations/ai.md#sync-from-the-owners-pc):

```bash
engram sync --cloud --import --project skills
engram search "Work container check" --project skills   # the memory, with its smith/ topic_key
```
