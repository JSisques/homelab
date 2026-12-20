---
title: Approval bot — states
owner: TBD
sources:
  - network/approval-bot/src/approval_bot/bot.py
verified: 50c8399
status: current
---

# States

The bot holds two entities with a lifecycle: an open **request** (a question sent to the owner) and an **approval** (a domain allowed to one client until an expiry). Both live in the state file, see [data.md](data.md).

## Request

A request is created when a denial is seen and the domain is not already approved or already asked about for that client (`bot.py:Bot.on_denial`).

```mermaid
stateDiagram-v2
    [*] --> open: denial seen, question sent
    open --> approved: owner presses Allow
    open --> denied: owner presses Deny
    open --> dropped: unanswered for REQUEST_SECONDS (24 h)
    approved --> [*]
    denied --> [*]
    dropped --> [*]
    note right of dropped
        A button pressed afterwards gets
        "This request is no longer open"
        (CLOSED) and changes nothing.
    end note
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | open | a `TCP_DENIED CONNECT <host>:443` line for a watched client | the domain is not already approved or asked for that client; `Telegram.send_message` succeeded | `Bot.on_denial` |
| — | — | `send_message` failed (`TelegramError`, `OSError`, `subprocess.SubprocessError`) | nothing is stored; the denial is asked again the next time it appears in the log | `Bot.on_denial` (except `_FAILURES`) |
| open | approved | owner pressed **Allow** in the owner's chat | the request still exists, and the chat of the update is the owner's | `Bot._answer` |
| open | denied | owner pressed **Deny** in the owner's chat | same guards | `Bot._answer` |
| open | dropped | `tick`: `asked + REQUEST_SECONDS <= now` | — | `Bot.tick` |
| open | (unchanged) | a button press after the request was dropped, or an update from another chat | replied with `CLOSED` / logged `ignored update from chat=` | `Bot._answer`, `Bot.on_update` |

An update from a chat other than `EGRESS_APPROVAL_TELEGRAM_CHAT_ID` never changes any state, only the offset (`Bot.on_update`).

## Approval

An approval exists from the moment the owner presses **Allow** until its expiry.

```mermaid
stateDiagram-v2
    [*] --> active: owner presses Allow
    active --> expired: tick sees expires <= now
    expired --> [*]
    note right of active
        In Squid's temporary-<client>.txt
        only while active, applied to
        that client alone.
    end note
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | active | owner pressed **Allow** | the request existed and came from the owner's chat | `Bot._answer`: `approved[client][domain] = clock() + ttl_seconds`, then `_save` and `_sync_list` |
| active | expired | `tick`: `expires <= now` | — | `Bot.tick`: deletes the entry, logs `expired client=… domain=…`, saves, and `_sync_list` removes it from the file and reloads Squid |

A failed `squid -k reconfigure` does not change the state: the domain stays approved in the state and in the list file, and the reload is retried on the next tick (`Bot._sync_list`, `_reconfigure_pending`).

## Findings

- **No early end of an approval.** Once active, an approval can only end by expiry; there is no "revoke" transition. [ADR-0062](../../adr/0062-approval-bot-systemd-service-with-buttons.md) leaves ending it when the issue ends to a follow-up issue (it needs a signal from smith), and removing the client from `squid_client_lists` drops its approvals on the next start (`Bot.__init__`, `_keep`). The diagram's intent (the domain stops being allowed when the issue ends) is therefore not reachable from the code today.
- **The 24 h request lifetime is fixed.** `REQUEST_SECONDS = DAY_SECONDS` (`bot.py`) is not the `--ttl` value: a deployment that changes `--ttl` (`approval_bot_ttl_seconds`, `platform/roles/approval_bot/defaults/main.yaml`) changes how long approvals last, but questions are still dropped after 24 h. Grounded in code; whether it should follow `--ttl` is a policy question.
- Nothing in the code lets a terminal state leave: approved, denied, dropped and expired entries are deleted from the state or replaced, and no path writes them back.