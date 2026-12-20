---
title: Approval bot — data model
owner: TBD
sources:
  - network/approval-bot/src/approval_bot/bot.py
  - network/approval-bot/src/approval_bot/access_log.py
  - platform/roles/approval_bot/templates/approval-bot.service.j2
  - platform/roles/squid/templates/squid.conf.j2
verified: 7ce0f88
status: current
---

# Data model

The bot has no database. Its entities are the sections of one JSON state file and the temporary allowlist files Squid reads.

```mermaid
erDiagram
    STATE ||--o{ APPROVAL : "approved: client -> domain -> expiry"
    STATE ||--o{ REQUEST : "requests: open questions"
    APPROVAL ||--o{ LIST_FILE : "synced to temporary-NAME.txt"
    STATE {
        int offset "id of the next Telegram update to ask for"
        int next_id "id the next request gets"
    }
    APPROVAL {
        string client "one of --client names"
        string domain "validated plain host name"
        float expires "epoch seconds"
    }
    REQUEST {
        string id "str of next_id at creation"
        string client
        string domain
        float asked "epoch seconds the question was sent"
        int message_id "Telegram message holding the buttons"
    }
    LIST_FILE {
        string client "file temporary-NAME.txt"
    }
```

## Data dictionary

Written to `/var/lib/approval-bot/state.json` by `Bot._save` (`network/approval-bot/src/approval_bot/bot.py`), atomically via `_write_atomically` (temp file + `rename`, mode `0644`, so Squid never reads half of it). The path comes from `--state` (`__main__.py:_parse_args`); the service sets it to `/var/lib/approval-bot/state.json` inside the unit's `StateDirectory` (`platform/roles/approval_bot/templates/approval-bot.service.j2`).

| Entity.field | Type | Meaning | Valid values | Units / precision | Written by |
|---|---|---|---|---|---|
| state.offset | int | Telegram update id of the next `getUpdates` call | Telegram update ids, monotonic | — | `Bot.on_update` |
| state.next_id | int | Id the next request gets; only raised after a question was actually sent | ≥ 1 (starts at 1) | — | `Bot.__init__`, `Bot.on_denial` |
| approval (client) | string | The client the domain is allowed to | one of the `--client` names passed on the command line | — | `Bot._answer` on approve |
| approval (domain) | string | The allowed host, lower-cased | a plain ASCII host name: lowercase labels and a letters-only TLD, ≤ 253 chars, so an IP address never matches (`access_log.py:_HOST`, `_MAX_HOST`) | — | `Bot._answer` on approve |
| approval (expiry) | float | When the approval ends | epoch seconds; removed when `expires <= now` | epoch seconds | `Bot._answer` (`clock() + ttl_seconds`) |
| request (client, domain) | string | What the question is about | same validation as an approval | — | `Bot.on_denial` |
| request (asked) | float | When the question was sent; the request is dropped when `asked + REQUEST_SECONDS <= now`, so a later denial asks again | epoch seconds | epoch seconds | `Bot.on_denial` |
| request (message_id) | int | The Telegram message the buttons live on, edited with the answer | Telegram message id | — | `Bot.on_denial`, from `Telegram.send_message` |

### temporary-\<client\>.txt

One file per client with `temporary: true`, in `/etc/squid/allowlist/` (`--lists-dir`; the default of both `__main__.py:_parse_args` and `platform/roles/approval_bot/defaults/main.yaml:approval_bot_lists_dir`).

| Field | Type | Meaning | Written by |
|---|---|---|---|
| one line per approval | text | The approved domain, sorted, one per line; no expiry is recorded in the file | `Bot._sync_list`, atomically, only when the content differs from the state; every entry the bot did not approve is therefore removed |

Squid reads it as a `dstdomain -n` ACL per client (`platform/roles/squid/templates/squid.conf.j2`, `acl temporary_<name>`). The `squid` role only creates each file empty when missing, never overwriting it (`platform/roles/squid/tasks/main.yaml`, "Create the temporary allowlists, empty", `force: false`).

### Access log lines (read-only)

`AccessLog.read_lines` reads only the bytes appended since the last read, restarting from the beginning when the file is rotated or truncated (identity is `st_dev`/`st_ino`; `access_log.py:AccessLog`). `parse_denial` keeps a line only when it is a `TCP_DENIED/*` `CONNECT <host>:443` from a watched client address and `<host>` is a plain host name; anything else — an allowed request, another method or port, an IP, an unwatched client, a malformed line — yields `None`. Squid writes only the approvable requests to this file (`squid.conf.j2`, `acl approvable_*` and the `access_log daemon:/var/log/squid/access.log squid approvable` line).

## Money rules

None: the bot handles no money.

## Retention

- An approval is kept until its expiry (`expires <= now`), then removed by `Bot.tick`; nothing purges the state file itself.
- A request unanswered for `REQUEST_SECONDS` (24 h, `bot.py:REQUEST_SECONDS`) is dropped by `Bot.tick`, so the next denial asks again.
- The Telegram offset is the only value kept without bound across restarts; it only grows.
- Losing the state file, or one the bot cannot read, starts the bot empty — it fails closed, and every temporary approval is gone (`Bot.__init__`, [ADR-0062](../../adr/0062-approval-bot-systemd-service-with-buttons.md)).
- A state written before [#290](https://github.com/JSisques/homelab/issues/290), where `approved` mapped domain to expiry with no client, is read as the first client's (`--client` order; smith's), and requests without a `client` likewise (`Bot.__init__`).