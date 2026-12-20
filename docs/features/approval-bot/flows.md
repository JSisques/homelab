---
title: Approval bot — flows
owner: TBD
sources:
  - network/approval-bot/src/approval_bot/__main__.py
  - network/approval-bot/src/approval_bot/bot.py
  - network/approval-bot/src/approval_bot/access_log.py
  - network/approval-bot/src/approval_bot/telegram.py
verified: dba8480
status: current
---

# Flows

The main loop (`network/approval-bot/src/approval_bot/__main__.py:main`) repeats forever: read the new access-log lines and ask about each denial, `Bot.tick`, then long-poll `getUpdates` and handle every update. The failure of any single Telegram call is logged and skipped; the loop never exits on it, and systemd restarts the unit only if the process dies (`Restart=always`, `RestartSec=10`, `platform/roles/approval_bot/templates/approval-bot.service.j2`).

## A denial reaches the owner

```mermaid
sequenceDiagram
    autonumber
    actor C as Client (smith / hermes browser)
    participant S as Squid
    participant L as AccessLog
    participant B as Bot
    participant T as Telegram (api.telegram.org)
    actor O as Owner

    C->>S: CONNECT example.com:443
    S-->>C: 403 TCP_DENIED
    S->>L: append to /var/log/squid/access.log (approvable requests only)
    loop every loop pass
        B->>L: read_lines() (only bytes appended since last read)
        L-->>B: the denial line
        B->>B: parse_denial: watched client + plain host name?
        alt already approved or already asked (per client)
            B->>B: skip, no question
        else new denial
            B->>T: sendMessage(owner, "The egress proxy denied …", [Allow, Deny])
            alt the call fails (TelegramError / OSError / SubprocessError)
                T--xB: error
                B->>B: log a warning, store nothing; the next denial asks again
            else sent
                T-->>B: message_id
                B->>B: store the open request, save the state
                T->>O: the question with two buttons
            end
        end
    end
```

There is no retry timer for a failed `sendMessage`: the question goes out on the next denial of the same domain, since nothing was stored (`bot.py:Bot.on_denial`). A domain is asked about once per client while its question is open, and an unanswered question is dropped after 24 h so a later denial asks again (`bot.py:REQUEST_SECONDS`, `Bot.tick`).

## The owner answers

```mermaid
sequenceDiagram
    autonumber
    actor O as Owner
    participant T as Telegram
    participant B as Bot
    participant SQ as Squid
    participant F as temporary-<client>.txt

    loop long poll
        B->>T: getUpdates(offset, timeout=poll)
        T-->>B: updates (or the call fails: log, sleep poll, continue)
    end
    B->>B: on_update: offset = max(offset, update_id + 1)
    alt the chat is not the owner's
        B->>B: log "ignored update from chat=…", nothing else
    else callback_query in the owner's chat
        alt approve
            B->>B: approved[client][domain] = now + ttl, save
            B->>F: rewrite from the state (atomic), if it differs
            B->>SQ: squid -k reconfigure (subprocess, 60 s timeout)
            alt reconfigure fails
                SQ--xB: error
                B->>B: log, keep _reconfigure_pending; the next tick retries
            end
            B->>T: editMessageText "Allowed … until …" (buttons removed)
            B->>T: answerCallbackQuery "Allowed for 24 hours"
        else deny
            B->>B: drop the request, save
            B->>T: editMessageText "Denied …"
            B->>T: answerCallbackQuery "Denied"
        end
        note over B,T: a failed edit or answer is logged and skipped; the state was already saved
    end
```

The approval takes effect in Squid as soon as the reconfigure succeeds; open connections are not closed ([ADR-0032](../../adr/0032-hermes-network-egress.md), `platform/roles/squid/tasks/main.yaml` comment on the reconfigure task). A button pressed after the request was dropped gets the reply "This request is no longer open" (`bot.py:CLOSED`, `Bot._answer`).

## Expiry

```mermaid
sequenceDiagram
    autonumber
    participant B as Bot (tick, every loop pass)
    participant S as state.json
    participant F as temporary-<client>.txt
    participant SQ as Squid

    B->>B: now = clock()
    B->>B: approvals with expires <= now, and requests older than 24 h
    alt anything expired or dropped
        B->>S: save (atomic)
    end
    B->>F: rewrite each list from the state, if it differs
    alt a list changed, or a reconfigure is still pending
        B->>SQ: squid -k reconfigure
        alt reconfigure fails
            SQ--xB: error
            B->>B: log "retrying later"; stay pending for the next tick
        end
    end
```

An expired domain is denied again by Squid within seconds of the tick ([ADR-0062](../../adr/0062-approval-bot-systemd-service-with-buttons.md)). The bot also reloads Squid once on start (`Bot.__init__`, `_reconfigure_pending = True`), so a reconfigure that failed before a restart is not lost — the list file may already match the state.

## Failure summary

| Failure | What happens | Code |
|---|---|---|
| `sendMessage` fails | nothing stored; asked again on the next denial | `Bot.on_denial` |
| `getUpdates` fails | logged, the loop sleeps `--poll` seconds and continues | `__main__.py:main` |
| `editMessageText` / `answerCallbackQuery` fails | logged and skipped; the approval or refusal already happened and is saved | `Bot._answer`, `Bot._reply` |
| `squid -k reconfigure` fails | logged; `_reconfigure_pending` stays set, retried on the next tick | `Bot._sync_list` |
| state file missing or unreadable | the bot starts empty and fails closed: every temporary approval is gone; Squid is reloaded once on start | `Bot.__init__` |
| the process dies | systemd restarts it 10 s later; the Telegram offset and the state survive in `state.json` | `approval-bot.service.j2`, `Bot._save` |