---
title: "ADR-0071: smith notifies the owner on Telegram through Squid, and logs one JSON line per event with the issue and the tokens of each run"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0071: smith notifies the owner on Telegram through Squid, and logs one JSON line per event with the issue and the tokens of each run

- **Status:** Accepted
- **Date:** 2026-12-02
- **Amends:** [ADR-0061](0061-egress-proxy-squid-from-debian-packages.md), on the permanent allowlist; [ADR-0066](0066-smith-credentials-and-pilot-branch-rulesets.md), on smith's keys; [ADR-0068](0068-smith-daemon-service-and-rules.md), on the format of the daemon's log
- **Builds:** [ADR-0030](0030-hermes-issue-to-pull-request-agent.md) and [ADR-0033](0033-hermes-models-and-budget.md), on the notification bot, the log of every GitHub action, and the Claude quota each issue uses

## Decision

**The bot only sends.** The daemon calls the Telegram Bot API's `sendMessage` and no other method, with `SMITH_TELEGRAM_BOT_TOKEN`, to `SMITH_TELEGRAM_CHAT_ID`, the owner's chat with `@JSisquesSmithBot`. It never calls `getUpdates`, so a message sent to the bot is never read and changes nothing. The chat ID is a new key of the `smith` LXC: not a secret, but the owner's, so it stays out of Git. The daemon does not start without both keys.

| When | The message |
|------|-------------|
| A pull request is opened for an issue | `<repo>#<n>: pull request #<pr> is ready for review: https://github.com/<repo>/pull/<pr>` |
| smith pushed review work | `<repo>#<pr>: smith pushed review work: <link>` |
| An issue or a pull request is blocked | `<repo>#<n> blocked: <reason> <link>`, the reason of its comment |
| A run reports an exhausted quota | `<where>: a quota is exhausted. smith stops and tries again at <time> UTC, on the same models.`, once per pause |

Each message gets one attempt: a send that fails is logged as `notify_failed` and never stops the cycle, and it is not retried. A ready pull request and a block still reach the owner on GitHub, through the review request and the `smith is blocked` comment. An exhausted quota has no GitHub counterpart: when that message is lost, the pause is seen only in the log, by its `quota_exhausted` line. The token never reaches a log line.

**Telegram through Squid.** `api.telegram.org` joins the permanent allowlist of the egress proxy, which the daemon reaches through `HTTPS_PROXY`, as it reaches GitHub. Squid allows by source address, so the work container can reach it too, with no token of its own.

**One JSON object per line.** The daemon logs to stderr, which systemd sends to the journal and Grafana Alloy to Loki as `unit="smith-daemon.service"` ([ADR-0005](0005-deploy-observability.md)). Every line has `level` and `msg`, the text the log had before. While the daemon handles an issue, or the pull request of its `smith/<n>` branch, every line also has `issue` (`<owner>/<repo>#<n>`), and `pull_request` for review work. An event adds its fields:

| `event` | Fields |
|---------|--------|
| `github_attempt`, `github_done`, `github_failed` | `method`, `path`, and `status` once GitHub answers |
| `usage`, `usage_unknown` | The tokens of a run: `input`, `output`, `reasoning`, `cache_read`, `cache_write`, `total`, and `steps`, `sessions`, `subagents` |
| `notify`, `notify_failed` | None: `msg` holds the message, or why it failed |
| `quota_exhausted` | `paused_until` |

**The tokens of each run.** After `opencode run`, failed or not, the work container's entrypoint prints `smith-usage: <JSON>` as its last line: what `opencode stats --all --json` reports, every session of the container, subagents included. The container is new for each run, so that is the run's use. Without the stats, the line says `smith-usage: unavailable`. The daemon reads only the last such line, so one the model printed earlier never counts, and leaves those lines out of the usage-limit check of [ADR-0070](0070-smith-runs-the-work-container-and-works-its-pull-requests.md).

So one LogQL query shows what smith did for an issue, and another adds up its quota:

```logql
{unit="smith-daemon.service"} | json | issue="JSisques/skills#7"
sum by (issue) (sum_over_time({unit="smith-daemon.service"} | json | event="usage" | unwrap total [30d]))
```

## Context

- The owner chose on 2026-12-02: the allowlist entry over notifications kept in the log only, and tokens over run time as the measure of quota.
- The `smith` LXC has no DNS and reaches the network only through Squid and Engram Cloud ([ADR-0065](0065-smith-lxc-and-the-proxmox-firewall.md)).
- OpenCode 2.4.3's `run --format json` reports the steps of the main session only, and drops those of its subagents. `opencode stats --all --json` sums every session; in a new container, it starts at zero.
- Claude Code on a subscription has no quota API: tokens are the closest measure the run itself gives.

## Consequences

- An injected instruction in the work container could send data to a bot of its own through `api.telegram.org`, as it already could through `github.com` with a token of its own.
- The journal is no longer `LEVEL message` text: a reader uses `jq`, or Loki's `json` parser. The CI check reads it the same way.
- The tokens are the input, output, reasoning and cache tokens of Claude Code, not the quota Anthropic counts, which it does not publish. They show which issues use the most, and whether a cap is needed ([ADR-0033](0033-hermes-models-and-budget.md)).
- A run that ends before OpenCode starts, or an image older than this decision, logs `usage_unknown`.
- A notification lost while Telegram or the proxy is down is not sent again. For an exhausted quota, the owner learns of the pause only from the log until smith resumes.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Notifications kept in the log only | The owner learns nothing until they look |
| The daemon calling Telegram without the proxy | The LXC has no DNS and no other way out ([ADR-0065](0065-smith-lxc-and-the-proxmox-firewall.md)) |
| `opencode run --format json` | It leaves out the subagents, where most of gentle-ai's work runs, and changes the output the usage-limit check reads |
| The run's duration as the quota | It measures time, not use |
| The issue as a Loki label | A label per issue grows Loki's index; `| json` filters on it without that |
| The chat ID in the role defaults | It is the owner's, in a public repository |
