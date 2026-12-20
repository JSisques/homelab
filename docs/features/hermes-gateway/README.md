---
title: Hermes gateway
owner: TBD
sources:
  - ai/hermes-gateway/**
  - platform/roles/hermes_gateway/**
verified: 8fa3c2a
status: current
---

# Hermes gateway

The gateway between Hermes and what Hermes must not hold ([ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md)).
It runs as the systemd service `hermes-gateway.service` in its own LXC
(`192.168.0.213`, CT 213 — `ai/lxc.yaml:hermes-gateway`), Python 3 of Debian 13 with no
dependency (`ai/hermes-gateway/pyproject.toml`). Hermes reaches it as the MCP server
`gateway`, streamable HTTP at `/mcp` with no session (`ai/hermes-gateway/src/hermes_gateway/mcp.py:server`),
and the owner approves its plans on a Telegram bot of the gateway's own, never through
Hermes (`ai/hermes-gateway/src/hermes_gateway/plans.py:Gateway`).

Use cases:

- Read, search, label, archive and mark as read the owner's Gmail, within one allowlist
  of requests (`ai/hermes-gateway/src/hermes_gateway/gmail.py:ALLOWED`); nothing sends,
  replies or deletes for good.
- Carry out the one Gmail change that needs approval, moving messages to the trash,
  only once the owner presses **Approve** on the gateway's bot
  (`ai/hermes-gateway/src/hermes_gateway/gmail_tools.py:trash_kind`).
- Offer `test`, a plan that changes nothing, so the owner can check the approvals, the
  log and the alerts (`ai/hermes-gateway/src/hermes_gateway/plans.py:TEST`).
- Log every step of every plan as one JSON line for Loki, and write a heartbeat and
  step counters for Prometheus (`ai/hermes-gateway/src/hermes_gateway/plans.py:Gateway._step`,
  `Gateway._write_metrics`).

NAS plans (QNAP MCP server) are decided in [ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md)
but not yet in the code: the kinds registered at start are `test` and `gmail_trash` only
(`ai/hermes-gateway/src/hermes_gateway/__main__.py:kinds`).

## Components (C4 level 3)

```mermaid
flowchart TB
    hermes["Hermes (hermes LXC, external)"]
    owner["Owner (Telegram, external)"]
    subgraph lxc["hermes-gateway LXC (CT 213)"]
        mcp["MCP server<br/>mcp.py"]
        gw["Gateway<br/>plans.py"]
        kinds["Kinds: test, gmail_trash<br/>plans.py, gmail_tools.py"]
        tg["Telegram client<br/>telegram.py"]
        gm["Gmail client<br/>gmail.py"]
        state[("state.json<br/>/var/lib/hermes-gateway")]
        prom[("hermes-gateway.prom<br/>Alloy textfile dir")]
    end
    tgapi["Telegram Bot API (external)"]
    gmailapi["Gmail API and Google token endpoint (external)"]
    prometheus["Prometheus (external)"]

    hermes -->|"HTTP POST /mcp"| mcp --> gw --> kinds
    gw --> state
    gw --> tg -->|"HTTPS via egress proxy"| tgapi -->|"buttons"| owner
    owner -->|"Approve / Reject"| tgapi
    kinds --> gm -->|"HTTPS via egress proxy"| gmailapi
    gw --> prom --> prometheus
```

| Component | Responsibility | Code |
|---|---|---|
| MCP server | JSON-RPC over one POST per request at `/mcp`; refuses requests with an `Origin` header (a browser); offers `propose_<kind>_plan`, the direct Gmail tools and `plan_status`; has no approve, reject or carry-out tool | `ai/hermes-gateway/src/hermes_gateway/mcp.py:handle`, `_handler` |
| Gateway | Records plans, enforces the caps, sends them to the owner, acts only on the owner's button, expires and forgets plans, writes state and metrics; one lock serialises MCP threads and the bot loop, deliberately, so a plan is sent and carried out once | `ai/hermes-gateway/src/hermes_gateway/plans.py:Gateway` |
| Kinds | What a plan is: `summarize` checks arguments and writes what the owner reads, `carry_out` does the work | `ai/hermes-gateway/src/hermes_gateway/plans.py:Kind`, `gmail_tools.py:trash_kind`, `plans.py:TEST` |
| Telegram client | The few Bot API methods: `getUpdates` long-poll, `sendMessage`, `editMessageText`, `answerCallbackQuery`; error text never holds the token | `ai/hermes-gateway/src/hermes_gateway/telegram.py:Telegram` |
| Gmail client | Gmail API with the owner's refresh token, every request passing the `ALLOWED` allowlist before the network; user labels free, system labels only `INBOX` and `UNREAD`, removed only | `ai/hermes-gateway/src/hermes_gateway/gmail.py:Gmail`, `ALLOWED` |
| Bot loop | One turn per second-ish: ticks the gateway (expiry, resend, forgetting, metrics), long-polls Telegram, dispatches updates; exits 1 when the MCP server stops | `ai/hermes-gateway/src/hermes_gateway/__main__.py:serve` |

The OAuth refresh token is obtained once, on the owner's laptop, with PKCE against
Google's consent page (`ai/hermes-gateway/src/hermes_gateway/authorize.py:main`); the
OAuth app must be published, since a Testing app's refresh tokens expire in 7 days
([ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md)).

## Deployment

The `hermes_gateway` role copies `ai/hermes-gateway/src/hermes_gateway/*.py` to
`/opt/hermes-gateway` and writes the two units
(`platform/roles/hermes_gateway/tasks/main.yaml`): `hermes-gateway.service` reads the
LXC's secrets with `EnvironmentFile`, waits for them with `ConditionPathExists`, runs
hardened (`ProtectSystem=strict`, no capabilities) and is retried forever
(`RestartSec=10`); `hermes-gateway.path` starts the service once
`platform/services.yaml` has written the secrets
(`platform/roles/hermes_gateway/templates/hermes-gateway.service.j2`,
`hermes-gateway.path.j2`). The secrets are the gateway's own bot token, the owner's
chat ID and the three Gmail keys, held only by this LXC
([ADR-0034](../../adr/0034-per-lxc-secrets.md); the keys are listed in
[Hermes gateway secrets](../../security/data-classification.md#hermes-gateway-secrets)).

## External dependencies

| Depends on | What for | Where it says so |
|---|---|---|
| Telegram Bot API | The plan messages and the owner's buttons | `telegram.py:API_URL`; allowlisted for this LXC only ([Hermes gateway](operations.md#hermes-gateway)) |
| Gmail API, `gmail.googleapis.com` | Search, read, labels, batchModify, trash | `gmail.py:API_URL`, `ALLOWED` |
| Google token endpoint, `oauth2.googleapis.com` | Refresh token to access tokens | `gmail.py:TOKEN_URL` |
| Egress proxy, `192.168.0.206:3128` | The only way out; the LXC has no DNS and the unit sets `HTTPS_PROXY` | `hermes-gateway.service.j2`, `platform/roles/hermes_gateway/tasks/main.yaml` (asserts `egress_proxy`) |
| Proxmox firewall | Inbound: `hermes` on port 8000 and Prometheus only ([ADR-0065](../../adr/0065-smith-lxc-and-the-proxmox-firewall.md)) | `ai/lxc.yaml:hermes-gateway`, [Hermes gateway](operations.md#hermes-gateway) |
| Grafana Alloy and Loki | Journal to Loki (the action log), textfile metrics scrape | `plans.py:Gateway._step`, `Gateway._write_metrics` |
| `service_backup` role | `/var/lib/hermes-gateway` backed up every day ([ADR-0099](../../adr/0099-service-data-backups.md)) | `ai/lxc.yaml:hermes-gateway.service_backup_paths` |

## Depends on / used by

- Uses: Telegram Bot API, Gmail API, Google's token endpoint, the egress proxy, Alloy's textfile directory.
- Used by: Hermes, as the MCP server `gateway` of its configuration, `http://192.168.0.213:8000/mcp`
  (`ai/hermes/hermes/config.yaml`; [Hermes configuration](../../operations/ai.md#hermes-configuration));
  the owner, in the gateway's bot chat.

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) ·
ADRs: [0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md) (the decision),
[0094](../../adr/0094-hermes-personal-assistant.md) (Hermes),
[0034](../../adr/0034-per-lxc-secrets.md) (secrets per LXC) ·
Domain: [Hermes gateway](operations.md#hermes-gateway)