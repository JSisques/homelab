---
title: Approval bot
owner: TBD
sources:
  - network/approval-bot/**
  - platform/roles/approval_bot/**
  - network/lxc.yaml
verified: 1cd2945
status: current
---

# Approval bot


Lets the owner allow, from Telegram, a domain the proxy denied smith or Hermes's browser, for 24 hours, to that client alone ([ADR-0032](../../adr/0032-hermes-network-egress.md), [ADR-0062](../../adr/0062-approval-bot-systemd-service-with-buttons.md)). It is Python with no dependency, in [`network/approval-bot/`](../../../network/approval-bot), installed in the `egress-proxy` LXC by the [`approval_bot` role](../../../platform/roles/approval_bot/tasks/main.yaml) as the systemd service `approval-bot.service`.

1. It reads `/var/log/squid/access.log`. For a `TCP_DENIED` `CONNECT <host>:443` from a client with `temporary: true` in `squid_client_lists`, where `<host>` is a plain host name, it sends the owner a message naming the domain and the client, "The egress proxy denied example.com to hermes", with two buttons, **Allow for 24 hours** and **Deny**. It asks about each domain of each client once while the question is open, and drops an unanswered question after 24 hours. Squid writes to that file only the requests the owner may approve, so a denial of Hermes itself, on `3128`, is never asked about ([#290](https://github.com/JSisques/homelab/issues/290)).
2. **Allow** writes the domain to that client's temporary list, `temporary-<client>.txt`, and runs `squid -k reconfigure`: the domain is allowed at once, to that client alone, and for hermes only on the browse port. 24 hours later the bot removes it and reloads Squid again. Ending it earlier, when the issue ends, needs a signal from smith and is left to a follow-up issue.
3. A button pressed in any chat other than the owner's changes nothing, and is logged.

| Setting | Value |
|---------|-------|
| Secrets | `EGRESS_APPROVAL_TELEGRAM_BOT_TOKEN`, the token of a bot of its own, and `EGRESS_APPROVAL_TELEGRAM_CHAT_ID`, the owner's chat. Only `egress-proxy` declares them ([ADR-0034](../../adr/0034-per-lxc-secrets.md), [ADR-0035](../../adr/0035-hermes-credentials.md)) |
| Start | `approval-bot.path` starts the service once `platform/services.yaml` has written `/opt/services/.secrets`. It restarts 10 seconds after any failure |
| State | `/var/lib/approval-bot/state.json`, the approved domains of each client with their expiry, the open questions and the Telegram offset. Each `temporary-<client>.txt` is rewritten from it, so a domain added to the file by hand is removed. A state written before [#290](https://github.com/JSisques/homelab/issues/290), with one list for all, is read as smith's |
| Telegram | Long polling of `api.telegram.org` from the LXC itself, not through Squid. Nothing listens on the LXC |

## Create the bot

Once, before the deploy of the release that adds it:

1. In Telegram, send `/newbot` to [@BotFather](https://t.me/BotFather), and save the token it answers as `EGRESS_APPROVAL_TELEGRAM_BOT_TOKEN` in the `.env` of the control LXC.
2. Send any message to the new bot, then read the owner's chat ID from it, and save it as `EGRESS_APPROVAL_TELEGRAM_CHAT_ID`:

   ```bash
   curl -s "https://api.telegram.org/bot<token>/getUpdates" | jq '.result[].message.chat.id'   # such as 123456789
   ```

3. Give the bot its picture, [`network/approval-bot/avatar.svg`](../../../network/approval-bot/avatar.svg): render it as a PNG, then send `/setuserpic` to @BotFather, choose the bot and send the PNG as a photo:

   ```bash
   docker run --rm -v "$PWD/network/approval-bot:/in:ro" -v "$PWD:/out" alpine:3.22 sh -c 'apk add -q rsvg-convert && rsvg-convert -w 512 -h 512 /in/avatar.svg -o /out/approval-bot.png'
   ```

After changing the token, the bot needs a restart to read it:

```bash
ssh root@192.168.0.200 'pct exec 206 -- systemctl restart approval-bot'
```

## Logs

Every line of the bot is in the journal of `approval-bot.service`, which Alloy ships to Loki. In Grafana, Explore, Loki, the approvals and expiries:

```logql
{instance="egress-proxy", unit="approval-bot.service"} |~ "approved|expired"
```

| Line | When |
|------|------|
| `asked domain=example.com` | The owner was sent the question |
| `approved domain=example.com expires=2026-12-02T10:00:00Z` | The owner allowed it |
| `refused domain=example.com` | The owner denied it |
| `expired domain=example.com` | Its 24 hours ended, and it was removed |
| `ignored update from chat=<id>` | A message or button from any chat other than the owner's |

## Check the approval bot

After the deploy of the release that adds it, with the [bot created](operations.md#create-the-bot). The `Squid config` CI check already runs the same steps against a fake Telegram API, with approvals of 40 seconds ([repository.md](../../operations/repository.md#ci-checks)).

```bash
ssh root@192.168.0.200 'pct exec 206 -- systemctl is-active approval-bot'   # active
```

A denial reaches the owner, and an approval allows the domain within a minute. With smith's address borrowed by the host as above, request `example.com`, press **Allow for 24 hours** on the message the bot sends, and request it again:

```bash
connect() {
  ssh root@192.168.0.200 'ip addr add 192.168.0.207/32 dev vmbr0
    curl -s -o /dev/null -w "%{http_connect}\n" --interface 192.168.0.207 -x http://192.168.0.206:3128 https://example.com
    ip addr del 192.168.0.207/32 dev vmbr0'
}
connect   # 403, and a Telegram message: The egress proxy denied example.com to smith
connect   # 200, after pressing Allow
ssh root@192.168.0.200 'pct exec 206 -- cat /etc/squid/allowlist/temporary-smith.txt'   # example.com
```

A message from any other Telegram account changes nothing: send the bot any text from it, then:

```bash
ssh root@192.168.0.200 'pct exec 206 -- journalctl -u approval-bot.service --since -10min -o cat' | grep 'ignored update'   # ignored update from chat=<its ID>
```

The approval and, 24 hours later, its expiry are in Loki, and the domain is denied again:

```bash
curl -sG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="egress-proxy", unit="approval-bot.service"} |~ "domain=example.com"' --data-urlencode 'start='$(date -d '-25 hours' +%s)'000000000' | jq -r '.data.result[].values[][1]'
# INFO expired client=smith domain=example.com, then INFO approved client=smith domain=example.com expires=...
connect   # 403
```

Each client has its own temporary list ([#290](https://github.com/JSisques/homelab/issues/290)): `example.com`, approved for smith, is still refused to hermes, on either port, and Hermes's browser is asked about on its own. The `Squid config` CI check runs both:

```bash
ssh root@192.168.0.200 'pct exec 206 -- cat /etc/squid/allowlist/temporary-hermes.txt'   # empty, while smith's holds example.com
```

How Hermes's browser is asked about, and what it reaches once approved, is checked from Telegram in [Check the Hermes code and browser acceptance criteria](../../operations/ai.md#check-the-hermes-code-and-browser-acceptance-criteria).
