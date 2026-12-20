---
title: Hermes gateway — states
owner: TBD
sources:
  - ai/hermes-gateway/src/hermes_gateway/plans.py
verified: 8fa3c2a
status: current
---

# States

One entity has a lifecycle: the plan (`plan.status`, `plans.py`). The state file's
other fields (`offset`, `counts`) are counters, not lifecycles. Note that the first
action-log step, `proposed` (`plans.py:STEPS`), is not a status: a plan's status
starts at `waiting` when it is recorded.

## Plan

```mermaid
stateDiagram-v2
    [*] --> waiting: propose recorded and saved (propose)
    waiting --> approved: owner presses Approve on the plan's own message (_answer)
    waiting --> rejected: owner presses Reject on the plan's own message (_answer)
    waiting --> expired: unanswered for 24 h (tick)
    approved --> done: carry_out returned (answer press)
    approved --> failed: carry_out raised (answer press)
    approved --> failed: gateway stopped mid carry-out (__init__ on start)
    waiting --> waiting: message never sent; resent each tick (tick)
    done --> [*]: forgotten after 30 days (tick)
    failed --> [*]: forgotten after 30 days (tick)
    rejected --> [*]: forgotten after 30 days (tick)
    expired --> [*]: forgotten after 30 days (tick)
```

Guards on the approve and reject transitions (`plans.py:Gateway._answer`), all of
them required: the update's chat and sender must both be the owner's chat ID
(`on_update` logs any other update as ignored), the action must be `approve` or
`reject`, the plan must exist, be `waiting`, and have a `message_id`, and the
pressed button must be on exactly that message, so after a lost or restored state
an old message's button never approves a new plan. Anything else gets
`CLOSED`, "This plan is no longer open".

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | waiting | Hermes calls `propose_<kind>_plan` | kind exists; arguments all declared; caps: < 10 waiting, < 50 in 24 h (`_check_caps`); summary computed and within `SUMMARY_BUDGET` (3500 UTF-16 units, else `PlanError` "propose a smaller plan"); plan saved before it is sent | `Gateway.propose` |
| waiting | approved | Owner presses **Approve** | guards above | `Gateway._answer` (sets `APPROVED`, saves before carrying out) |
| waiting | rejected | Owner presses **Reject** | guards above | `Gateway._answer`, then `_finish` |
| waiting | expired | 24 h since `proposed` without an answer (`WAIT_SECONDS`) | — | `Gateway.tick`, then `_finish`; the message is edited to say it expired |
| approved | done | `Kind.carry_out` returned | — | `Gateway._answer`, then `_finish` with the result text |
| approved | failed | `carry_out` raised any `Exception` | — | `Gateway._answer`, then `_finish`; the error text is the result |
| approved | failed | Gateway restarted while the plan was approved and unfinished | — | `Gateway.__init__`: "The gateway stopped while carrying it out"; it is never carried out twice |
| done, failed, rejected, expired | (forgotten) | 30 days since `finished` (`KEEP_SECONDS`) | — | `Gateway.tick` deletes the plan from state |

The save order is the invariant: a plan is saved `approved` before `carry_out`
starts and `done`/`failed` after, so a crash in between fails the plan on the next
start instead of carrying it out twice (`plans.py:Gateway._answer` comments).

## Findings

- A `waiting` plan whose message never reached the owner (`message_id` null, e.g.
  the bot was blocked or Telegram was unreachable for a day) expires like any
  other: the code lets a plan expire unseen, and its `result` stays null, so
  Hermes's `plan_status` shows `expired` with no result and the owner never saw a
  button to press (`plans.py:Gateway.tick`, `_ask`; `_ask` only warns and retries).
- A finished plan whose edit fails (Telegram unreachable) keeps its **Approve** /
  **Reject** buttons in the chat: the status is terminal, and any press gets
  `CLOSED`, so this is cosmetic, but the owner may see stale buttons
  (`plans.py:Gateway._answer` catches `_FAILURES` around `edit_message`).
- No state allows a way back: the only transition out of a final step is being
  forgotten, and `__init__` on start touches only `approved` plans. Checked
  against `plans.py`; no unreachable or resurrectable state found.