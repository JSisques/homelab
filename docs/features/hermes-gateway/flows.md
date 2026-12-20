---
title: Hermes gateway — flows
owner: TBD
sources:
  - ai/hermes-gateway/src/hermes_gateway/**
verified: 50c8399
status: current
---

# Flows

The gateway holds one lock through its calls to Telegram on purpose, so a plan is
sent once and carried out once; a slow Telegram (each call at most 10 s) also
slows the MCP server (`plans.py:Gateway` docstring).

## Propose a plan (`propose_gmail_trash_plan`)

```mermaid
sequenceDiagram
    autonumber
    actor H as Hermes (MCP client)
    participant M as MCP server (mcp.py)
    participant G as Gateway (plans.py)
    participant GM as Gmail client (gmail.py)
    participant T as Telegram client (telegram.py)
    H->>M: tools/call propose_gmail_trash_plan
    M->>G: propose("gmail_trash", arguments)
    G->>G: caps check (_check_caps): < 10 waiting, < 50 in 24 h
    G->>GM: metadata of each message (summarize, outside the lock)
    GM-->>G: sender, subject of each
    G->>G: caps checked again; plan recorded and state saved
    G->>T: sendMessage to the owner with Approve / Reject
    T-->>G: message_id
    G-->>M: {plan, kind, status: waiting}
    M-->>H: result (or isError text)
```

Failure paths (`plans.py:Gateway.propose`, `_check_caps`, `_ask`;
`mcp.py:_call_tool`):

- Unknown kind, undeclared argument, invalid arguments (`PlanError`, e.g. more
  than `MAX_MESSAGES = 100` IDs or duplicates, `gmail_tools.py:summarize_trash`)
  or a cap reached: the tool answer is `isError` with the reason; nothing is sent
  to the owner and no state is written.
- The caps are checked before the summary, "so a plan they refuse must cost
  nothing, however often a fooled Hermes proposes it", and again in the block that
  records it, counting the proposals being summarized (`_proposing`), so
  concurrent proposals cannot all take the last place.
- The state is saved before the owner is asked; if the save fails (`OSError`) the
  plan is removed, its number given back, and MCP answers an internal error
  (`mcp.py:do_POST`): a plan the gateway could not keep is never sent.
- If `sendMessage` fails (`TelegramError`, `OSError`), the plan stays `waiting`
  with `message_id` null and is resent at the next `tick`
  (`plans.py:Gateway._ask`, `tick`).

## Owner approves or rejects

```mermaid
sequenceDiagram
    autonumber
    actor O as Owner (Telegram)
    participant T as Telegram Bot API
    participant L as Bot loop (__main__.py:serve)
    participant G as Gateway (plans.py)
    participant K as Kind carry_out (gmail_tools.py)
    loop every turn
        L->>G: tick() — expire, resend, forget, metrics
        L->>T: getUpdates(offset, poll) — long poll, 10 s
        T-->>L: callback_query from the owner
    end
    L->>G: on_update(update)
    G->>G: guard: chat and sender are the owner, plan waiting, message matches
    alt approve
        G->>G: status = approved, state saved
        G->>K: carry_out(arguments)
        alt all messages trashed
            K-->>G: "Moved N messages to the trash"
            G->>G: _finish(done, result)
        else any GmailError
            K-->>G: raises, naming up to 5 failed IDs
            G->>G: _finish(failed, "GmailError: moved X of N ...")
        end
        G->>T: editMessageText "Carried out / Failed plan N"
    else reject
        G->>G: _finish(rejected)
        G->>T: editMessageText "Rejected plan N"
    end
    G->>T: answerCallbackQuery
```

Failure paths (`plans.py:Gateway.on_update`, `_answer`, `_finish`;
`gmail_tools.py:_carry_out_trash`):

- An update from any other chat or user, or a plain text such as "approve 1":
  logged as ignored, no reply acts (`on_update`). Only a button on the plan's own
  message passes (`_answer`); anything else gets `CLOSED`.
- The trash is moved one message at a time; partial success fails the whole plan,
  naming up to `FAILURES_NAMED = 5` IDs and counting the rest — the messages
  already moved stay in the trash, since there is no un-trash operation
  (`gmail.py` has none, `ALLOWED`).
- A failure of `carry_out` is the plan's result, never a crash of the gateway
  (`_answer` catches `Exception`).
- If the edit of the message fails, it is logged and the answer to the button
  still goes out; the plan's state is already final (`_answer`, `_reply`).
- A failed plan raises the `HermesGatewayPlanFailed` alert through its metrics
  count ([Hermes gateway monitoring](../../domains/ai.md#hermes-gateway-monitoring)).

## Direct Gmail call (`gmail_read`, `gmail_label`, …)

```mermaid
sequenceDiagram
    autonumber
    actor H as Hermes (MCP client)
    participant M as MCP server (mcp.py)
    participant TL as Tool (gmail_tools.py)
    participant GM as Gmail client (gmail.py)
    participant GO as Google (Gmail API, token endpoint)
    H->>M: tools/call gmail_read {message}
    M->>TL: call(arguments) — argument checks first
    TL->>GM: read(message)
    GM->>GM: ALLOWED check: method + path must match the allowlist
    GM->>GO: POST /token (refresh, cached until 60 s before expiry)
    GM->>GO: GET messages/{id}?format=full
    alt HTTP 401
        GM->>GO: new token, retry once
    end
    GO-->>GM: message
    GM-->>TL: body cut at MAX_BODY = 20000 chars, attachment names
    TL-->>M: {id, from, to, subject, date, snippet, labels, body, attachments}
    M-->>H: result (or isError text)
```

Failure paths (`gmail.py:Gmail._request`, `_call`, `_token`; `mcp.py:_call_direct`):

- A path outside `ALLOWED` raises `GmailError` before any network call;
  `test_a_request_outside_the_allowlist_never_reaches_google`
  (`ai/hermes-gateway/tests/test_gmail.py:37`) asserts it for every method and
  path pair.
- Unreachable Google or a timeout becomes `GmailError` naming only the exception
  type and reason, never a token or secret (`_call`).
- A revoked or expired access token gets one retry with a fresh token (`_request`).
- Each tool checks its own arguments before calling Gmail, "so a bad argument is
  a tool error even if gmail.py checked nothing" (`gmail_tools.py` comment);
  `PlanError` and `GmailError` both come back as `isError` tool content
  (`mcp.py:_call_tool`).

## Restart, crash recovery and the heartbeat

```mermaid
sequenceDiagram
    autonumber
    participant S as systemd
    participant M as __main__.py:main
    participant G as Gateway (plans.py)
    participant T as Telegram client
    S->>M: hermes-gateway.service (ConditionPathExists: secrets, RestartSec 10)
    M->>G: load state.json (unreadable: start empty, open plans lost)
    G->>G: every approved plan fails: "The gateway stopped while carrying it out"
    M->>M: MCP server thread starts (serve_forever)
    loop until the MCP server stops
        M->>G: tick(alive) — heartbeat only while alive
        M->>T: getUpdates; TelegramError: warn, sleep, continue
    end
    M-->>S: exit 1 "the MCP server stopped"; systemd restarts it
```

Grounded in `__main__.py:main`, `serve`; `plans.py:Gateway.__init__`, `tick`;
`platform/roles/hermes_gateway/templates/hermes-gateway.service.j2`
(`Restart=always`, `RestartSec=10`, `ConditionPathExists` on the secrets file that
`hermes-gateway.path` waits for). The heartbeat stops with the MCP server, so
`HermesGatewayHeartbeatStale` (5 minutes) catches a gateway whose MCP server died
([Hermes gateway monitoring](../../domains/ai.md#hermes-gateway-monitoring)).