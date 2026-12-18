Objective: issue #291, the LXC hermes-gateway (CT 213) with its own Telegram approval bot, plans Hermes proposes over MCP, and the action log in Loki (ADR-0095).
Branch: feat/hermes-gateway from origin/main be1be90. Delivery: ask-on-risk (forecast about 1,500 authored lines, most of them tests).
Test runner: pytest + ruff (Python CI job), tofu test (platform/lxc/tests), promtool test rules (monitoring/tests), the Squid config CI job, ansible-lint, lychee.

## Specs

- S1: "The LXC `hermes-gateway` in `ai/lxc.yaml`: CT `213`, `192.168.0.213`, 1 core, 512 MiB, 8 GB. Reached only by `hermes` and Prometheus"
- S2: "A Telegram bot of its own: it sends each plan to the owner, who approves or rejects it there; only then is it carried out. Hermes never relays an approval"
- S3: "Every plan proposed, approved, rejected and carried out, with its result, to Loki; an alert when a carried-out plan fails; a heartbeat; both on the `Hermes` dashboard"
- S4: "Its data declared for the backups of #286"
- S5: "The decisions are recorded in ADR-0095: do not write a new ADR; update it only if the implementation changes a decision"
- S6 (L2, owner's choice): until #292 and #293 add the Gmail and NAS plans, the gateway offers Hermes one harmless plan, a test plan that changes nothing, so the whole flow can be checked after the release.
- AC1: "A plan is carried out only after the owner approves it on the gateway's bot"
- AC2: "A plan approved through Hermes's chat is not carried out"
- AC3: "The action log shows every step of a plan in Loki"

Design (L3, assumptions from the repository's patterns):
- Service: Python 3.13 standard library only, `ai/hermes-gateway/`, a systemd unit from the role `hermes_gateway`, as the approval bot (no Docker in 512 MiB).
- Hermes reaches it as the MCP server `gateway` (streamable HTTP, JSON answers) at `http://192.168.0.213:8000/mcp`. Tools: `propose_test_plan`, `plan_status`. No tool approves: approvals exist only as button presses on the gateway's bot in the owner's chat.
- Secrets `HERMES_GATEWAY_TELEGRAM_BOT_TOKEN`, `HERMES_GATEWAY_TELEGRAM_CHAT_ID`, only in hermes-gateway; Telegram through the egress proxy with a Squid client list of its own (api.telegram.org only).
- Log: one JSON line per step (`proposed`, `approved`, `rejected`, `expired`, `done`, `failed`) to the journal, which Alloy ships to Loki.
- Metrics: `hermes-gateway.prom` in Alloy's textfile directory: heartbeat timestamp and a counter per step; alerts `HermesGatewayHeartbeatStale` and `HermesGatewayPlanFailed`.
- Data: `/var/lib/hermes-gateway` (plans state), backed up by `service_backup`.

## Tasks

- T1 [S2, S3, S6, AC1, AC2] inline: ai/hermes-gateway (MCP server, plans, bot, action log, metrics) with pytest. Status: done. Tests written after the code (new package, no prior behaviour); RED shown by mutation instead: dropping the sender check fails 1 test (AC2), allowing a second approval 3, no expiry 1, no restart recovery 1. GREEN: 64 passed, ruff check/format clean (python:3.13-slim).
- T2 [S1, S2] inline: network: Squid client list for hermes-gateway (temporary: false, registry_allowlist: []), Squid CI job expectations for 192.168.0.213, docs/domains/network.md. Risk: item 2 (egress guard). Status: code done; Squid job run pending (worker).
- T3 [S1, S4, S6] inline: ai/lxc.yaml, role hermes_gateway, hermes outbound to 213:8000, Hermes config (mcp_servers.gateway, toolset) and compose NO_PROXY, .env.example, tftest (new run, HERMES_GATEWAY_ rule), ci.yml PROJECTS. Risk: item 2 (credentials, firewall). Status: code done; tofu 44/44 passed, fmt clean. Role run in Debian 13 pending (worker).
- T4 [S3, S4, AC3] inline: rules group hermes-gateway (HermesGatewayHeartbeatStale, HermesGatewayPlanFailed), ServiceBackupStale lines, promtool tests, `Hermes` dashboard row (ids 50-56), docs/domains/monitoring.md. Status: done. RED: new tests against the old rules failed (both alerts; gateway absent() backup case); GREEN: promtool 15/15 SUCCESS, check rules SUCCESS.
- T5 [all] inline: docs (ai.md section Hermes gateway, network.md, post-release checks), full checks, verifier (item 2), commits. Status: done. Commits: 9ccb52d (T2), e2b398f (T1), a53f907 (T3), e9280d6 (T4). Worker checks (L5) all green; verifier (L6) found B1, fixed in the correction commit.

## Log

- L1 (2026-12-18, user): "Tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/291"
- L2 (2026-12-18, user): chose "Harmless test plan (Recommended)": Hermes gets one MCP tool that proposes a do-nothing plan, so the flow can be checked after release; #292/#293 add their kinds of plan.
- L3 (evidence): no Loki ruler exists, so the failed-plan alert is a Prometheus rule over a textfile counter. Only the hermes LXC may declare `HERMES_` keys (platform/lxc/tests/inventory.tftest.hcl:477-480): the assertion is narrowed so `HERMES_GATEWAY_` keys belong to hermes-gateway only. docs/domains/monitoring.md:399 said the gateways join the dashboard in #292; the issue puts them there now.
- L4 (decisions while implementing): the service's texts say `hermes-gateway`, because Hermes Agent already calls its own Telegram process "gateway" (HermesHeartbeatStale). The backup gets its own age key pair, per the `<LXC>_BACKUP_AGE_IDENTITY` convention of .env.example: public key in ai/lxc.yaml, identity appended to the laptop's .env only (owner must save it in the password manager). References to Hermes mounting its NAS share were labelled #291 but belong to #293; corrected. HermesGatewayPlanFailed has no first-appearance clause, so a restored state with old failures does not fire. No ADR change: the implementation follows ADR-0095.
- L5 (worker checks, 2026-12-18): Squid job emulated in Docker: role run 2 changed=0, 42/42 expectations (gateway: api.telegram.org 200; OpenAI, GitHub, example.com 403; ghcr.io 403 on 3129; 403 on 3130), squid -k parse 0. hermes_gateway role in Debian 13 + systemd: run 2 changed=0, the .path starts the service once the secrets exist, MCP lists propose_test_plan and plan_status, a proposal reaches a fake Telegram API, hermes-gateway.prom 0644 with heartbeat and six steps, state dir 0700, JSON step in the journal, systemd-analyze exposure 4.9 OK. ansible-lint 26.11.1 exit 0 (two old warnings), actionlint 1.7.12 exit 0, lychee offline 0 errors, gitleaks no leaks, Grafana 13.3.2 provisions hermes.json (22 panels) with no error. tofu 44/44, promtool 15/15.
- L6 (verifier, 2026-12-18): S1-S6, AC2, AC3 pass (live parts after release); AC1 failed on B1: a button press was matched to a plan by its number alone, so after a lost or restored state (IDs restart) an old message's Approve carried out a new plan. Fix: a press acts only when its message is the plan's own (and never on an unsent plan). RED: the verifier's probe and an unsent-plan case failed on the old plans.py; GREEN: 66 passed, ruff clean. Recheck limited to B1: the verifier's probe, added as test_a_button_of_another_message_does_not_approve, passes. Advisories kept: A1 the lock is held during Telegram calls (MCP stalls while Telegram is slow, nothing unsafe); A2 an OSError saving kills the MCP request or the process (systemd restarts it; a redelivered press then approves once, safely); A3 every container of hermes, the browser included, reaches 213:8000 (Origin refused, and a plan still needs the owner's press); A4 a group chat ID never approves (fails closed).
- L7 (native review, 2026-12-18): assess high (item 2 escalated, review_due), consent granted by the owner, lenses risk and reliability, approved and acknowledged (lineage review-1f82b6c77b25ae60, authority burned) on be1be90..71c594b. Non-blocking follow-ups: R1 no cap or rate limit on proposals, and the arguments are stored as sent (additionalProperties not enforced on the server): a fooled Hermes could spam the owner and fill the 512 MiB LXC, never approve; R3 the main loop (backoff, exit when the MCP thread dies), a failing state write and the lock held during Telegram calls are untested. Next: push and PR are the owner's decision.
