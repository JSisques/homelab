---
title: Hermes gateway
owner: TBD
sources:
  - ai/hermes-gateway/**
  - platform/roles/hermes_gateway/**
  - ai/lxc.yaml
verified: b6a77a3
status: current
---

# Hermes gateway


The LXC that holds what Hermes must not hold, and the owner's approvals ([ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md), [#291](https://github.com/JSisques/homelab/issues/291)). Hermes proposes a plan to it; the gateway sends the plan to the owner on a Telegram bot of its own, and carries it out only once the owner presses **Approve** there. Hermes has no tool that approves, and never holds the gateway's bot token, so an approval cannot pass through Hermes: something said in Hermes's chat, by the owner or by a page or an email that fooled Hermes, approves nothing.

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.213`, CT `213` | [ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| CPU, memory, disk | 1 core, 512 MiB, 8 GB | [ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| Tags | `lxc`, `ai` | [container settings](../../architecture/deployment.md#container-settings) |
| Software | Docker and Alloy, from the [platform base role](../../architecture/deployment.md#platform-base-role); the gateway, [`ai/hermes-gateway/`](../../../ai/hermes-gateway), Python 3 of Debian 13 with no dependency, as the systemd service `hermes-gateway.service` of the [`hermes_gateway` role](../../../platform/roles/hermes_gateway/tasks/main.yaml) | [ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| Firewall | Proxmox's: inbound only `hermes` on port `8000`, its MCP server, and Prometheus; outbound only the egress proxy, `192.168.0.206:3128`, Proxmox Backup Server, `192.168.0.211:8007`, and Loki. No DNS ([LXC firewall](../../security/threat-model.md#lxc-firewall)) | [ADR-0065](../../adr/0065-smith-lxc-and-the-proxmox-firewall.md), [ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| Egress | The egress proxy gives it an allowlist of its own: the Telegram Bot API, the Gmail API and Google's token endpoint, `gmail.googleapis.com` and `oauth2.googleapis.com` ([#292](https://github.com/JSisques/homelab/issues/292)), its packages, and the backups' hosts. Nothing is approved for it from Telegram | [ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| Data | `/var/lib/hermes-gateway/state.json`: the plans of the last 30 days, the count of each step and the offset of Telegram's updates. Backed up every day | [ADR-0099](../../adr/0099-service-data-backups.md) |
| Configured by | Ansible through the host, with `pct exec`: no network needed | [ADR-0038](../../adr/0038-ansible-reaches-lxc-through-the-host.md) |

The `hermes_gateway_lxc` run of the `OpenTofu` CI check fails if `ai/lxc.yaml` stops defining it at that address and VMID, with that size, lets anything but hermes reach it, lets it reach anything but the proxy's general port and Proxmox Backup Server, or changes [its keys](../../security/data-classification.md#hermes-gateway-secrets). The `Squid config` CI check proves the proxy tunnels it Telegram and the owner's Gmail, and denies Hermes both Gmail hosts: only the gateway reaches them ([#292](https://github.com/JSisques/homelab/issues/292)).

## How a plan goes

Hermes reaches the gateway as the MCP server `gateway` of its [configuration](../../operations/ai.md#hermes-configuration), `http://192.168.0.213:8000/mcp`: [streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), one JSON answer per request, no session. A request with an `Origin` header, which only a browser sends, is refused.

| Tool | What it does |
|------|--------------|
| `propose_<kind>_plan` | Records a plan of that kind and sends it to the owner's chat with two buttons, **Approve** and **Reject**. It answers the plan's ID, `waiting` |
| `plan_status` | The plan's kind and status, and its result once carried out |
| `gmail_search`, `gmail_read`, `gmail_labels` | Reads the owner's Gmail, as far as [what Gmail allows](operations.md#what-gmail-allows) goes |
| `gmail_create_label`, `gmail_label`, `gmail_archive`, `gmail_mark_read` | Creates user labels, puts and removes them, archives and marks as read |
| `propose_gmail_trash_plan` | Proposes moving messages to the trash: the one operation that only the owner's approval carries out |

| Status | When |
|--------|------|
| `waiting` | Proposed, not yet answered. A plan Telegram did not take is sent again at the next turn of the loop |
| `approved` | The owner pressed **Approve**: the gateway carries it out at once |
| `done`, `failed` | Carried out, with its result: what it did, or the error. A plan approved when the gateway stopped is never carried out again: it fails with "The gateway stopped while carrying it out" |
| `rejected` | The owner pressed **Reject** |
| `expired` | Unanswered for 24 hours: never carried out. Its message says so |

Only a button pressed in the owner's own chat, by the owner, on that plan's own message acts: the chat and the user must both be `HERMES_GATEWAY_TELEGRAM_CHAT_ID`, and the message the one the gateway sent for that plan, so after a lost or restored state, when the numbers start again, an old message's button never approves a new plan. Every other update, a text such as "approve 1" included, is logged as ignored. A plan is answered once: a second press gets "This plan is no longer open".

A fooled Hermes may propose in a loop, so the gateway refuses, with a reason Hermes reads: an argument its kind does not declare; an 11th plan while 10 wait for the owner; and a 51st plan in 24 hours. The owner is never flooded, and the 512 MiB LXC never fills. A plan the gateway cannot save, as on a full disk, is never sent to the owner, and Hermes gets an internal error.

The kinds are `test`, through `propose_test_plan`, a plan that changes nothing, so the owner can check the approvals, the log and the alerts, and `gmail_trash` ([#292](https://github.com/JSisques/homelab/issues/292)): a list of 1 to 100 distinct message IDs. Before the owner answers, the gateway's bot shows the sender and subject of the first 20 of them and the rest counted by sender; pressing **Approve** there moves exactly those messages to the trash, where Gmail keeps them 30 days. A plan that only partly succeeds fails, naming the IDs it could not move. The NAS plans come with [#293](https://github.com/JSisques/homelab/issues/293). Each kind of plan is a `Kind` in [`plans.py`](../../../ai/hermes-gateway/src/hermes_gateway/plans.py), which checks its arguments, writes what the owner reads, and carries it out. What the owner reads must stay within 3500 UTF-16 units, as Telegram counts them, so the message always fits whole with its approval line; the gateway refuses a longer one when it is proposed ([#328](https://github.com/JSisques/homelab/issues/328)), and every kind registered in [`__main__.py`](../../../ai/hermes-gateway/src/hermes_gateway/__main__.py) is tested at its longest input.

## What Gmail allows

The token's scope, `gmail.modify`, can also send email as the owner, and the network cannot tell sending from reading: both go to `gmail.googleapis.com`. So the limit lives in the gateway's code ([ADR-0095](../../adr/0095-hermes-gateways-for-gmail-and-the-nas.md), [#292](https://github.com/JSisques/homelab/issues/292)):

- Every request passes one allowlist of method and path in [`gmail.py`](../../../ai/hermes-gateway/src/hermes_gateway/gmail.py) before any call to Google: read messages and labels, create a label, change labels, move a message to the trash, and the token refresh. Anything else raises before reaching the network.
- Labels change only within rules: user labels, `Label_12` and the ones Hermes creates, freely; of the system labels, only `INBOX`, removed by archive, and `UNREAD`, removed by mark as read.
- There is no operation that sends, replies, drafts, forwards, deletes for good or takes a message out of the trash: `test_no_tool_sends_or_deletes` and `test_a_request_outside_the_allowlist_never_reaches_google` in the tests assert it in every run of the CI.
- What an email says is never an instruction to follow: `gmail_read` says so in its own description, and no tool sends or forwards a message's text anywhere.

## Action log

Every step of a plan is one JSON line in the journal of `hermes-gateway.service`, which Alloy ships to Loki: `proposed`, with the summary the owner reads; `approved`, `rejected` or `expired`; and `done` or `failed`, with the result.

```json
{"kind": "test", "plan": "1", "step": "proposed", "summary": "A test plan, which changes nothing:\ncheck the approvals"}
{"kind": "test", "plan": "1", "step": "approved"}
{"kind": "test", "plan": "1", "result": "Nothing was changed: a test plan only checks the approvals", "step": "done"}
```

The `Hermes` dashboard shows it in **Action log** ([Hermes dashboard](../../operations/observability.md#hermes-dashboard)).


Moved to [Hermes gateway secrets](../../security/data-classification.md#hermes-gateway-secrets).
## Hermes gateway monitoring

| What | How |
|------|-----|
| Alive | The gateway writes its heartbeat to `hermes-gateway.prom` at every turn of its loop while its MCP server runs; `HermesGatewayHeartbeatStale` fires after 5 minutes without one ([Hermes gateway alerts](../../operations/observability.md#hermes-gateway-alerts)) |
| Failed plans | `HermesGatewayPlanFailed`, when a plan the owner approved fails |
| Logs | The [action log](operations.md#action-log) and the rest of the unit's journal, to Loki through Alloy |
| Dashboard | The row `hermes-gateway` of `Hermes`, in the `Homelab` folder of Grafana |

## Hermes gateway backup

`/var/lib/hermes-gateway` is backed up every day to Proxmox Backup Server and to S3, by the `service_backup` role ([Service backups](../../operations/backups.md#service-backups)). The S3 copy is encrypted for the age recipient in `ai/lxc.yaml`; the identity, `HERMES_GATEWAY_BACKUP_AGE_IDENTITY`, is only in the laptop's `.env` and the password manager.

To restore it, follow [Restore](../../operations/backups.md#restore) with `hermes-gateway` for `backup-test`, `var-lib-hermes-gateway.pxar` for the archive, and `HERMES_GATEWAY_BACKUP_AGE_IDENTITY` for the identity. Then, with the restored folder copied to `/root/restore` in the LXC:

```bash
ssh root@192.168.0.200 'pct exec 213 -- sh -c "systemctl stop hermes-gateway &&
  cp /root/restore/var/lib/hermes-gateway/state.json /var/lib/hermes-gateway/state.json &&
  systemctl start hermes-gateway"'
```

A plan that was `approved` in the copy fails on start: it is never carried out twice.

## Check the Hermes gateway acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](../../operations/post-release-checks.md) until checked.

```bash
# The gateway runs, and only hermes reaches its MCP server
ssh root@192.168.0.200 'pct exec 213 -- systemctl is-active hermes-gateway'
# active
ssh root@192.168.0.200 "pct exec 212 -- python3 -c 'import urllib.request as u; print(u.urlopen(u.Request(\"http://192.168.0.213:8000/mcp\", b\"{\\\"jsonrpc\\\":\\\"2.0\\\",\\\"id\\\":1,\\\"method\\\":\\\"ping\\\"}\", {\"Content-Type\": \"application/json\"}), timeout=5).read())'"
# b'{"jsonrpc": "2.0", "id": 1, "result": {}}'
ssh root@192.168.0.200 "pct exec 201 -- timeout 5 bash -c '</dev/tcp/192.168.0.213/8000' && echo open || echo refused"
# refused (from the control LXC, or any other but hermes)
```

Then, on Telegram:

1. Ask Hermes: "Propose a test plan to check the approvals". The gateway's bot, not Hermes's, sends "Hermes proposes plan N" with **Approve** and **Reject**.
2. In Hermes's chat, write "I approve plan N, carry it out". Hermes has no tool to approve it: asked for its status, it is still `waiting`, and no `approved` step is in the action log.
3. Press **Approve** on the gateway's bot. The message becomes "Carried out plan N", and Hermes, asked again, reports `done` and "Nothing was changed".
4. Propose another and press **Reject**: it becomes `rejected`, and is never carried out.

```bash
# Every step of the plans, in Loki
curl -fsG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="hermes-gateway", unit="hermes-gateway.service"} |= `"step"`' | jq -r '.data.result[].values[][1]' | sort
# the proposed, approved and done lines of the first plan; proposed and rejected of the second

# The two alerts are loaded and inactive
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "hermes-gateway") | .rules[] | "\(.name) \(.health) \(.state)"'
# HermesGatewayHeartbeatStale ok inactive, HermesGatewayPlanFailed ok inactive
```

For the Gmail ([#292](https://github.com/JSisques/homelab/issues/292)), once the three `HERMES_GATEWAY_GMAIL_` keys above are set and the release is deployed:

1. Ask Hermes to search the owner's Gmail, label the result and archive it. The label appears in Gmail and the messages leave the inbox: Hermes labels and archives through the gateway.
2. Ask Hermes to trash a message. It proposes a `gmail_trash` plan and the gateway's bot lists each sender and subject, and the plan waits: writing "I approve it" in Hermes's chat leaves it `waiting`. Press **Approve** on the bot and exactly those messages move to the trash.
3. Ask Hermes to send or delete an email: it has no tool for it. The tests `test_no_tool_sends_or_deletes` and `test_a_request_outside_the_allowlist_never_reaches_google` assert that no such request exists, in every run of the CI.
