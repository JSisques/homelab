---
title: smith daemon — README
owner: TBD
sources:
  - ai/smith/daemon/src/smith_daemon/*.py
  - platform/roles/smith_daemon/**
verified: 50c8399
status: current
---

# smith daemon

The daemon turns GitHub issues the owner labelled `smith` into pull requests, and keeps working each smith pull request until it is merged or closed, within 3 CI attempts ([ADR-0030](../../adr/0030-hermes-issue-to-pull-request-agent.md), [ADR-0070](../../adr/0070-smith-runs-the-work-container-and-works-its-pull-requests.md)). One issue at a time, marked `smith:working` (`ai/smith/daemon/src/smith_daemon/daemon.py:Daemon.run_once`). It runs in the smith LXC as `smith-daemon.service`, installed by the [`smith_daemon` role](../../../platform/roles/smith_daemon/tasks/main.yaml) ([ADR-0068](../../adr/0068-smith-daemon-service-and-rules.md)); the LXC, its network and its credentials are in [domains/ai.md](../../domains/ai.md#smith-lxc).

## Users

- The owner (`JSisques`, `platform/roles/smith_daemon/defaults/main.yaml:smith_daemon_owner`): labels issues `smith`, comments, reviews the pull requests, and receives every notification on Telegram. Only his labels and comments count (`ai/smith/daemon/src/smith_daemon/rules.py:owner_approved`, `rules.py:owners_words`).
- The pilot repositories, which are the repositories the work app `jsisques-smith` is installed on — the allowlist (`ai/smith/daemon/src/smith_daemon/github.py:GitHub.repositories`; installed on `skills`, `portfolio` and `agent-radar`, [domains/ai.md](../../domains/ai.md#create-the-github-apps)).
- On-call / the monitoring stack: reads the daemon's JSON logs in Loki and the `SmithHeartbeatStale` alert ([domains/ai.md](../../domains/ai.md#logs), [domains/ai.md](../../domains/ai.md#heartbeat)).

## Components (C4 level 3)

```mermaid
flowchart TB
    subgraph lxc["smith LXC — smith-daemon.service"]
        main["__main__.main (entry point)"]
        daemon["Daemon: work order and labels"]
        rules["rules: pure decision functions"]
        smith["Smith: worker and review queue"]
        workspace["Workspace: clones and push"]
        docker["Docker: runs the work container"]
        pause["QuotaPause: file-backed pause"]
        beat["Heartbeat: state file mtime"]
        gh["GitHub: REST and GraphQL client"]
        tg["TelegramNotifier: send only"]
        logs["JsonFormatter: one JSON line per log"]
    end
    main --> daemon --> smith
    daemon --> rules
    smith --> rules
    smith --> workspace
    smith --> docker
    daemon --> pause
    daemon --> beat
    smith --> gh
    smith --> tg
    gh -->|"HTTPS_PROXY (ADR-0032)"| proxy["Egress proxy (external)"]
    tg -->|"HTTPS_PROXY"| proxy
    proxy --> github["GitHub API (external, app jsisques-smith)"]
    proxy --> telegram["Telegram Bot API (external, sendMessage only)"]
    docker -->|"docker run --rm"| wc["Work container, image from GHCR (external build)"]
    wc -->|"ENGRAM_CLOUD_TOKEN"| engram["Engram Cloud (external, container only)"]
    logs --> loki["journald, then Loki via Alloy (external)"]
```

| Component | Responsibility | Code |
|---|---|---|
| Entry point | Parses arguments, checks the environment, wires everything, serves | `ai/smith/daemon/src/smith_daemon/__main__.py:main` |
| Daemon | Poll loop: the `smith:working` issue, then the review queue, then the oldest labelled issue; the `smith`, `smith:working`, `smith:blocked` labels; the block procedure | `ai/smith/daemon/src/smith_daemon/daemon.py:Daemon`, `daemon.py:block` |
| rules | Every decision, as pure functions: who applied the label, the three required sections, later edits, the work prompt, the review queue, the attempt count | `ai/smith/daemon/src/smith_daemon/rules.py` (no model decides any of them, [ADR-0058](../../adr/0058-smith-agent-daemon-and-work-container.md)) |
| Smith | The `Worker` and `ReviewQueue`: prepares the run, pushes, opens and comments on the pull request; what a comment says is decided here, never copied from the run's output | `ai/smith/daemon/src/smith_daemon/worker.py:Smith` |
| Workspace | Two clones per run (`work/` for the container, `push.git` bare for the daemon), fetch over `file://`, fast-forward-only push | `ai/smith/daemon/src/smith_daemon/workspace.py:Workspace` |
| Docker | Runs the work container with limits, beats while it waits, prunes old images, reads the usage line | `ai/smith/daemon/src/smith_daemon/runner.py:Docker`, `runner.py:read_usage` |
| GitHub | The app's REST and GraphQL client: JWT auth, installation tokens, every request logged before and after | `ai/smith/daemon/src/smith_daemon/github.py:GitHub` |
| TelegramNotifier | Sends the owner's notifications, logs every failure, never retries, never reads | `ai/smith/daemon/src/smith_daemon/telegram.py:TelegramNotifier` |
| QuotaPause | Pauses all work 1 hour when a run reports Claude Code's usage limit; kept in a file so a restart does not end it | `ai/smith/daemon/src/smith_daemon/daemon.py:QuotaPause` |
| Heartbeat | Touches a state file after every poll and every minute of a run | `ai/smith/daemon/src/smith_daemon/heartbeat.py:Heartbeat` |
| JsonFormatter | One JSON object per line on stderr; `issue`/`pull_request` on every line while handling one | `ai/smith/daemon/src/smith_daemon/logs.py:JsonFormatter`, `logs.py:about` |

## External dependencies

- **GitHub API** (`https://api.github.com`, `github.py:API_URL`), as the app `jsisques-smith`: JWT signed by `SMITH_WORK_APP_PRIVATE_KEY`, per-installation tokens; reached only through the egress proxy ([ADR-0032](../../adr/0032-hermes-network-egress.md), [ADR-0066](../../adr/0066-smith-credentials-and-pilot-branch-rulesets.md)).
- **Telegram Bot API** (`telegram.py:API_URL`): `sendMessage` only, to the owner's chat, through the proxy ([ADR-0071](../../adr/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)).
- **Docker daemon** in the LXC: runs the work container image `ghcr.io/jsisques/smith-work-container:<tag>` ([ADR-0067](../../adr/0067-smith-work-container-image-built-by-ci-on-ghcr.md)); the image and its contents are in [domains/ai.md](../../domains/ai.md#work-container-image), and `ai/smith/work-container/` is its source. The image is a dependency the daemon never reads; only `runner.py:Docker.run`'s argv and `runner.py:remove_old_images` touch it.
- **Engram Cloud**: reached only from the work container, with `ENGRAM_CLOUD_TOKEN` and `ENGRAM_PROJECT` (`runner.py:TOKENS`, `runner.py:Docker.run`); the daemon only passes them through.
- **systemd**: `smith-daemon.path` starts the service once the LXC secrets exist (`platform/roles/smith_daemon/templates/smith-daemon.path.j2`); `smith-daemon.service` restarts forever (`templates/smith-daemon.service.j2`, `Restart=always`); `smith-heartbeat.timer`, as root, publishes the heartbeat metric ([ADR-0072](../../adr/0072-smith-heartbeat-and-probes-of-release-3.md), `platform/roles/smith_daemon/files/smith-heartbeat.sh`).
- **journald/Loki**: the JSON logs, queried by `issue` ([ADR-0071](../../adr/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md), [domains/ai.md](../../domains/ai.md#logs)).

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · Domain: [smith LXC](../../domains/ai.md#smith-lxc) · ADRs: [0030](../../adr/0030-hermes-issue-to-pull-request-agent.md), [0058](../../adr/0058-smith-agent-daemon-and-work-container.md), [0068](../../adr/0068-smith-daemon-service-and-rules.md), [0070](../../adr/0070-smith-runs-the-work-container-and-works-its-pull-requests.md), [0071](../../adr/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md), [0072](../../adr/0072-smith-heartbeat-and-probes-of-release-3.md), [0074](../../adr/0074-smith-commits-as-the-owner-on-conventional-branches.md), [0077](../../adr/0077-smith-work-container-image-holds-only-what-it-runs.md), [0080](../../adr/0080-redo-a-smith-issue-by-closing-its-pull-request.md)