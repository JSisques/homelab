---
title: Hermes gateway — data model
owner: TBD
sources:
  - ai/hermes-gateway/src/hermes_gateway/plans.py
  - ai/hermes-gateway/src/hermes_gateway/gmail.py
  - platform/roles/hermes_gateway/templates/hermes-gateway.service.j2
verified: 8fa3c2a
status: current
---

# Data model

The gateway has no database. Its persisted state is one JSON file,
`/var/lib/hermes-gateway/state.json` (`plans.py:Gateway._save`, path default in
`__main__.py:_parse_args`), written atomically by `plans.py:_write_atomically`
(temp file, then `replace`, so no reader sees half of it). The metrics file
`/var/lib/alloy/textfile/hermes-gateway.prom` is derived from the same state
(`plans.py:Gateway._write_metrics`). The secrets the gateway reads from
`EnvironmentFile` are never written to either file (`gmail.py`, `telegram.py` keep
them only in memory; error text holds neither the token nor the client secret).

```mermaid
erDiagram
    STATE ||--o{ PLAN : "plans, keyed by ID"
    STATE ||--|| COUNTS : "counts, one per step"
    PLAN ||--o| TG_MESSAGE : "sent to, edited"
    STATE {
        int offset "id of the next Telegram update to ask for"
        int next_id "id the next plan gets; increments only when a plan is recorded"
    }
    PLAN {
        string kind "test or gmail_trash"
        object arguments "only what the kind's schema declares"
        string summary "what the owner reads before approving"
        string status "waiting, approved, rejected, expired, done, failed"
        float proposed "when it was proposed, epoch seconds"
        int_or_null message_id "the Telegram message, null until sent"
        string_or_null result "the outcome once finished"
        float_or_null finished "when it reached a final step"
    }
    COUNTS {
        int per_step "one counter per step in STEPS"
    }
    TG_MESSAGE {
        int message_id "external: the plan's message in the owner's chat"
    }
```

## Data dictionary

| Entity.field | Type | Meaning | Valid values | Units / precision | Written by |
|---|---|---|---|---|---|
| state.offset | int | Next Telegram update to ask for; restored on start so updates are not re-answered | ≥ 0 | update IDs | `Gateway.on_update` (`max(offset, update_id + 1)`) |
| state.next_id | int | Plan ID counter; given back if the save fails, so a refused plan does not use up its number | ≥ 1 | — | `Gateway.propose` |
| state.counts | object | How many times each step happened; one `hermes_gateway_plan_steps_total` line each in the metrics file | keys: `proposed`, `approved`, `rejected`, `expired`, `done`, `failed` | events | `Gateway._step` |
| plan.kind | string | Which `Kind` carries it out | `test`, `gmail_trash` (`__main__.py:main` registers them; a plan whose kind vanished fails with a readable reason) | — | `Gateway.propose` |
| plan.arguments | object | What the kind acts on; only the arguments its `input_schema` declares are kept, the rest are refused | e.g. `gmail_trash`: `messages`, 1 to 100 distinct IDs (`gmail_tools.py:trash_kind`, `gmail.py:MAX_MESSAGES`) | — | `Gateway.propose`, checked against `Kind.input_schema` |
| plan.summary | string | What the owner reads on the bot before answering; for trash plans, the first 20 sender and subject lines and the rest counted by sender, within `SUMMARY_BUDGET` UTF-16 units | free text | UTF-16 units (`utf16_length`) | `Kind.summarize` (`gmail_tools.py:summarize_trash`, `plans.py:_summarize_test`) |
| plan.status | string | Lifecycle state, see [states](states.md) | `waiting`, `approved`, `rejected`, `expired`, `done`, `failed` (`plans.py:WAITING`, `APPROVED`, `STEPS`) | — | `Gateway.propose`, `_answer`, `_finish`, `tick`, `__init__` |
| plan.proposed | float | When the proposal was recorded; the 24-hour expiry and the daily cap count from it | epoch seconds | seconds | `Gateway.propose` (`WAIT_SECONDS`, `DAY_SECONDS`) |
| plan.message_id | int or null | The Telegram message carrying the plan's buttons; a button acts only on a press on that message, so a restored state's restarted numbers cannot mis-approve | Telegram message ID | — | `Gateway._ask` (`Telegram.send_message`) |
| plan.result | string or null | The outcome once finished: what it did, or the error text | free text | — | `Gateway._finish` |
| plan.finished | float or null | When it reached a final step; the 30-day retention counts from it | epoch seconds | seconds | `Gateway._finish` |
| metrics.heartbeat | float | `hermes_gateway_heartbeat_timestamp_seconds`, written only while the MCP server is alive | epoch seconds | seconds | `Gateway._write_metrics` via `tick` |

Telegram message text is cut to 4096 UTF-16 units with a `\n[cut]` marker before
sending or editing (`plans.py:_fit`, `MAX_TEXT`), so an edit is never refused for
its length, which would leave a finished plan's buttons in the chat. A summary must stay within `SUMMARY_BUDGET`, 3500 UTF-16 units (`plans.py`): `Gateway.propose` refuses a longer one, so the rest of `MAX_TEXT` always holds the gateway's own lines and the approval line and a plan the owner reads is never cut (#328).

## Money rules

Not applicable: the gateway holds no monetary entity.

## Retention

- Plans are forgotten 30 days after they finish (`plans.py:KEEP_SECONDS`,
  `Gateway.tick` deletes them); an unanswered plan expires after 24 hours
  (`plans.py:WAIT_SECONDS`) and is then kept the same 30 days.
- The caps bound the state's size while it lives: at most `MAX_WAITING = 10` plans
  waiting and `MAX_PER_DAY = 50` in 24 hours, plus what a day's finished plans add
  (`plans.py:_check_caps`; the comment says a fooled Hermes can neither flood the
  chat nor fill the 512 MiB LXC).
- The whole directory `/var/lib/hermes-gateway` is backed up every day by the
  `service_backup` role ([ADR-0099](../../adr/0099-service-data-backups.md);
  `ai/lxc.yaml:hermes-gateway.service_backup_paths`). An unreadable state file on
  start loses only open plans, which Hermes can propose again
  (`plans.py:Gateway.__init__`).