---
title: "ADR-0062: The approval bot is a stdlib Python service in the egress-proxy LXC, answered with Telegram buttons"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0062: The approval bot is a stdlib Python service in the egress-proxy LXC, answered with Telegram buttons

- **Status:** Accepted. Amended by [ADR-0094](0094-hermes-personal-assistant.md): it asks about every client with `temporary: true` in `squid_client_lists`, not `squid_clients`, names the client, and writes each one's approvals to its own `temporary-<client>.txt` ([#290](https://github.com/JSisques/homelab/issues/290))
- **Date:** 2026-12-01

## Decision

| Topic | Decision |
|-------|----------|
| Code | `network/approval-bot/`, Python 3.13 standard library only, like the deploy agent ([ADR-0020](0020-deploy-agent-in-python.md)). Its tests run in the `Python` CI check |
| How it is installed | The Ansible role `platform/roles/approval_bot`, listed after `squid` in the `lxc_roles` of `egress-proxy` ([ADR-0061](0061-egress-proxy-squid-from-debian-packages.md)). It copies the code to `/opt/approval-bot/` and runs it as the systemd service `approval-bot.service`, as root, allowed to write only its state and `/etc/squid/allowlist/` |
| Start | `approval-bot.path` starts the service once `/opt/services/.secrets` exists, since `platform/services.yaml` writes it after the role on the first deploy |
| Secrets | `EGRESS_APPROVAL_TELEGRAM_BOT_TOKEN` and `EGRESS_APPROVAL_TELEGRAM_CHAT_ID`, declared only by `egress-proxy` ([ADR-0034](0034-per-lxc-secrets.md), [ADR-0035](0035-hermes-credentials.md)). A bot of its own, not Alertmanager's |
| What it asks about | A `TCP_DENIED` `CONNECT <host>:443` in `/var/log/squid/access.log`, from an address in `squid_clients`, where `<host>` is a plain host name. Each domain once, while its question is open; an unanswered question is dropped after 24 hours |
| How the owner answers | Two inline buttons under the message, **Allow for 24 hours** and **Deny**. A button pressed in any chat other than the owner's is logged and changes nothing. Telegram is long-polled; no webhook, so nothing listens on the LXC |
| Expiry | 24 hours after the approval ([#146](https://github.com/JSisques/homelab/issues/146)). Ending it when the issue ends ([ADR-0032](0032-hermes-network-egress.md)) needs a signal from smith and is left to a follow-up issue |
| State | `/var/lib/approval-bot/state.json`: every approved domain with its expiry, the open questions and the Telegram update offset. `temporary.txt` is rewritten from it, so an entry the bot did not approve is removed, and Squid is reloaded with `squid -k reconfigure`, retried until it succeeds |
| Logs | `asked`, `approved ... expires=`, `refused`, `expired` and `ignored update from chat=` lines in the journal of `approval-bot.service`, which Alloy ships to Loki ([ADR-0047](0047-monitoring-stack.md)) |

## Context

- [ADR-0032](0032-hermes-network-egress.md) gives the approval bot its own token, held only by the proxy LXC, and accepts replies only from the owner's chat.
- Squid runs from the Debian packages, not Compose ([ADR-0061](0061-egress-proxy-squid-from-debian-packages.md)). A second role in the same LXC follows the same path, and needs no change to the deploy agent.
- The host of a `CONNECT` is whatever the client wrote. smith processes untrusted text, so the host is checked to be a plain host name before it reaches a message or the list file.

## Consequences

- An approved domain is allowed as soon as the owner presses the button, and denied again within seconds of its expiry.
- The owner reads the domain itself: the access log carries no reason, so the message cannot give one until smith sends it.
- A deleted or renamed module of the bot stays in `/opt/approval-bot/` until removed by hand; it is never imported.
- A rotated token reaches the bot on its next restart: `systemctl restart approval-bot`.
- Losing the state file, or a state file the bot cannot read, removes every temporary approval, which fails closed. Squid is also reloaded once on every start, so a reconfigure that failed before a restart is not lost.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| `python-telegram-bot` or another library | A dependency to install and update in the LXC for four API calls |
| A webhook | Telegram would have to reach the LXC from the internet |
| Replying with text, such as `/approve example.com` | The owner would type the domain, and a typo approves another one |
| Expiries written as comments in `temporary.txt` | Squid's file would hold state, and a hand edit could keep an entry forever |
| Reading denials from the journal instead of the file | ADR-0032 and ADR-0061 already give the bot the access log |
