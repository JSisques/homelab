---
title: Approval bot — README
owner: TBD
sources:
  - network/approval-bot/**
  - platform/roles/approval_bot/**
  - platform/roles/squid/**
verified: 50c8399
status: current
---

# Approval bot

Lets the owner allow, from Telegram, a domain that the egress proxy (Squid) denied to a client, for 24 hours, to that client alone ([ADR-0062](../../adr/0062-approval-bot-systemd-service-with-buttons.md), [ADR-0032](../../adr/0032-hermes-network-egress.md)). It is Python 3.13 standard library only, with no dependency of its own ([`network/approval-bot/pyproject.toml`](../../../network/approval-bot/pyproject.toml)), installed into the `egress-proxy` LXC by the [`approval_bot` Ansible role](../../../platform/roles/approval_bot/tasks/main.yaml) as the systemd service `approval-bot.service`.

Use cases, one line each:

- A client's `CONNECT <host>:443` is denied by Squid; the owner is asked on Telegram whether to allow it, with **Allow for 24 hours** and **Deny** buttons (`network/approval-bot/src/approval_bot/bot.py:Bot.on_denial`).
- The owner presses **Allow**: the domain is written to that client's own temporary allowlist and Squid reloads, so the domain is allowed at once, to that client alone (`bot.py:Bot._answer`).
- The approval expires 24 hours later (`--ttl`, default `DAY_SECONDS`, `__main__.py:_parse_args`); the bot removes it and reloads Squid (`bot.py:Bot.tick`).
- Ending an approval early, when the issue that needed the domain ends, needs a signal from smith and is left to a follow-up issue ([ADR-0062](../../adr/0062-approval-bot-systemd-service-with-buttons.md)).

Who uses it:

- The **owner**, in the Telegram chat named by `EGRESS_APPROVAL_TELEGRAM_CHAT_ID`. Only that chat's button presses act; any other chat's update is logged and changes nothing (`bot.py:Bot.on_update`).
- The **clients** of the proxy with `temporary: true` in `squid_client_lists` — `smith` and `hermes` in [`network/lxc.yaml`](../../../network/lxc.yaml) — whose denials it asks about, and **Hermes's browser** via the browse port. `hermes-gateway` has no temporary list ([ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md)).

## Components (C4 level 3)

```mermaid
flowchart TB
    subgraph lxc["egress-proxy LXC (192.168.0.206)"]
        subgraph unit["approval-bot.service (python -m approval_bot)"]
            main["main loop (__main__.py)"]
            logread["AccessLog + parse_denial (access_log.py)"]
            bot["Bot (bot.py)"]
            tg["Telegram client (telegram.py)"]
        end
        path["approval-bot.path unit"]
        squid["Squid (squid role)"]
        accesslog["/var/log/squid/access.log"]
        state["/var/lib/approval-bot/state.json"]
        lists["/etc/squid/allowlist/temporary-NAME.txt"]
    end
    clients["Clients: smith, hermes browser"]
    owner["Owner (Telegram chat)"]
    tgapi["Telegram Bot API (external)"]

    path -->|"starts the unit when the secrets exist"| unit
    clients -->|"CONNECT host:443"| squid
    squid -->|"approvable denials only"| accesslog
    accesslog --> logread --> bot
    bot -->|"sendMessage / editMessageText / answerCallbackQuery"| tg -->|"HTTPS long poll"| tgapi
    owner <-->|"buttons"| tgapi
    main -->|"getUpdates, tick"| bot
    bot -->|"state, atomic write"| state
    bot -->|"rewrite from state"| lists
    bot -->|"squid -k reconfigure"| squid
```

| Component | Responsibility | Code |
|---|---|---|
| main loop | Parses arguments and env, runs the loop: read new log lines, `tick`, then long-poll Telegram | `network/approval-bot/src/approval_bot/__main__.py:main` |
| AccessLog | Reads only the lines appended to Squid's access log since the last read; survives rotation and truncation | `network/approval-bot/src/approval_bot/access_log.py:AccessLog` |
| parse_denial | Extracts client and domain from a `TCP_DENIED/…  CONNECT <host>:443` line; validates `<host>` as a plain ASCII host name | `network/approval-bot/src/approval_bot/access_log.py:parse_denial` |
| Bot | The state: asks the owner, applies button presses, expires approvals and stale questions, rewrites the temporary lists | `network/approval-bot/src/approval_bot/bot.py:Bot` |
| Telegram | The four Bot API calls the bot uses: `getUpdates`, `sendMessage`, `editMessageText`, `answerCallbackQuery` | `network/approval-bot/src/approval_bot/telegram.py:Telegram` |
| approval_bot role | Copies the code to `/opt/approval-bot/`, writes the two systemd units, starts `approval-bot.path` | `platform/roles/approval_bot/tasks/main.yaml` |
| approval-bot.service | Runs the bot as root, `EnvironmentFile=/opt/services/.secrets`, `Restart=always`, `RestartSec=10`, writes only the state directory and the allowlist directory | `platform/roles/approval_bot/templates/approval-bot.service.j2` |
| approval-bot.path | Starts the service once `platform/services.yaml` has written the LXC's secrets, which happens after the role on the first deploy | `platform/roles/approval_bot/templates/approval-bot.path.j2` |

## External dependencies

| Dependency | What the bot uses it for | Code |
|---|---|---|
| Telegram Bot API (`https://api.telegram.org`) | Asks the owner and reads the answer. Long polling only, no webhook, so nothing listens on the LXC ([ADR-0062](../../adr/0062-approval-bot-systemd-service-with-buttons.md)); reached directly, not through Squid | `network/approval-bot/src/approval_bot/telegram.py:API_URL`, `Telegram._call` |
| Squid | Reloaded after every list change with `squid -k reconfigure`, as a subprocess | `network/approval-bot/src/approval_bot/__main__.py:_reconfigure` |
| systemd | Starts the service when the secrets exist, restarts it on any failure ([ADR-0062](../../adr/0062-approval-bot-systemd-service-with-buttons.md)) | `platform/roles/approval_bot/templates/approval-bot.path.j2`, `approval-bot.service.j2` |
| The LXC secrets file (`/opt/services/.secrets`) | Supplies `EGRESS_APPROVAL_TELEGRAM_BOT_TOKEN` and `EGRESS_APPROVAL_TELEGRAM_CHAT_ID`, declared only by `egress-proxy` ([ADR-0034](../../adr/0034-per-lxc-secrets.md), [ADR-0035](../../adr/0035-hermes-credentials.md)) | `__main__.py:TOKEN`, `CHAT_ID`, `main` |
| Grafana Alloy → Loki | Ships the journal of `approval-bot.service`; `asked`, `approved`, `refused`, `expired` lines are searchable there ([ADR-0047](../../adr/0047-monitoring-stack.md)) | `approval-bot.service.j2` (log comment), `bot.py` (log calls) |

Squid itself is a dependency of the deployment, not of the bot's code: the bot only reads the access log Squid writes and reloads it after writing a list ([`platform/roles/squid/templates/squid.conf.j2`](../../../platform/roles/squid/templates/squid.conf.j2): the `approvable_*` ACLs and the dedicated `access_log` line).

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md)

ADRs: [0032 — Hermes network egress](../../adr/0032-hermes-network-egress.md) · [0061 — Egress proxy Squid from Debian packages](../../adr/0061-egress-proxy-squid-from-debian-packages.md) · [0062 — The approval bot](../../adr/0062-approval-bot-systemd-service-with-buttons.md) · [0073 — Registry port](../../adr/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md) · [0094 — Hermes](../../adr/0094-hermes-personal-assistant.md)