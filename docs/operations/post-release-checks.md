---
title: Post-release checks
owner: TBD
sources:
  - ai/**
  - control/**
  - monitoring/**
  - network/**
  - platform/**
  - storage/**
verified: 8fa3c2a
status: current
---

# Post-release checks

What to check on the server once the deploy agent has applied a release, for changes that CI and `tofu plan` cannot prove. Each item names the change that added it. Once an item has passed on a deployed release, move it to [`post-release-checks/<version>/check-list.md`](post-release-checks), ticked; the commands stay in the document of its domain. The checks of v0.3.0 to v0.3.3 are in [v0.3.0](post-release-checks/v0.3.0/check-list.md), [v0.3.1](post-release-checks/v0.3.1/check-list.md), [v0.3.2](post-release-checks/v0.3.2/check-list.md) and [v0.3.3](post-release-checks/v0.3.3/check-list.md), which the owner reviews on 2026-12-04, those of v0.4.0 and v0.4.1 in [v0.4.0](post-release-checks/v0.4.0/check-list.md) and [v0.4.1](post-release-checks/v0.4.1/check-list.md), run on 2026-12-15, and that of v0.5.0 in [v0.5.0](post-release-checks/v0.5.0/check-list.md), run on 2026-12-22; the items below are the ones still open.

## Before the release

Done before the release is published: without them its deploy stops.

### Hermes keys ([#288](https://github.com/JSisques/homelab/issues/288))

`HERMES_TELEGRAM_CHAT_ID` and `HERMES_NAS_PASSWORD` are already in the laptop's `.env` and the control LXC's. Still missing ([Hermes secrets](../security/data-classification.md#hermes-secrets)):

- [ ] `HERMES_OPENAI_API_KEY`: in the OpenAI platform, a project `hermes` with about 15 USD of prepaid credit, automatic recharge off, and a key restricted to it.
- [ ] `HERMES_TELEGRAM_BOT_TOKEN`: `/newbot` in @BotFather, a bot of Hermes's own.
- [ ] Both keys in the laptop's `.env` and in `/etc/deploy-agent/.env` of the control LXC; `platform/services.yaml` stops the deploy of the hermes LXC while one is empty.
- [ ] The NAS user `hermes`, created in QTS with the password `HERMES_NAS_PASSWORD` of the `.env`.
- [ ] `HERMES_BACKUP_AGE_IDENTITY`, from the laptop's `.env`, saved in the password manager: it is the only copy of what decrypts Hermes's S3 backups.

### Hermes gateway keys ([#291](https://github.com/JSisques/homelab/issues/291))

`HERMES_GATEWAY_BACKUP_AGE_IDENTITY` is already in the laptop's `.env`. Still missing ([Hermes gateway secrets](../security/data-classification.md#hermes-gateway-secrets)):

- [ ] `HERMES_GATEWAY_TELEGRAM_BOT_TOKEN`: `/newbot` in @BotFather, a bot of the gateway's own, never Hermes's; then `/start` in it from the owner's account.
- [ ] `HERMES_GATEWAY_TELEGRAM_CHAT_ID`: the same value as `HERMES_TELEGRAM_CHAT_ID`.
- [ ] Both keys in the laptop's `.env` and in `/etc/deploy-agent/.env` of the control LXC; `platform/services.yaml` stops the deploy of the hermes-gateway LXC while one is empty.
- [ ] `HERMES_GATEWAY_BACKUP_AGE_IDENTITY`, from the laptop's `.env`, saved in the password manager: it is the only copy of what decrypts the gateway's S3 backups.

### Hermes gateway Gmail keys ([#292](https://github.com/JSisques/homelab/issues/292))

([Hermes gateway secrets](../security/data-classification.md#hermes-gateway-secrets))

- [ ] A Google Cloud project with the Gmail API enabled; its OAuth consent screen External, published **In production** (a Testing app's refresh tokens expire in 7 days); an OAuth client of type **Desktop app**: `HERMES_GATEWAY_GMAIL_CLIENT_ID` and `HERMES_GATEWAY_GMAIL_CLIENT_SECRET`.
- [ ] `HERMES_GATEWAY_GMAIL_REFRESH_TOKEN`, printed by the authorize script run on the laptop.
- [ ] The three `HERMES_GATEWAY_GMAIL_` keys in the laptop's `.env` and in `/etc/deploy-agent/.env` of the control LXC; `platform/services.yaml` stops the deploy of the hermes-gateway LXC while one is empty.

## After the release

Run every command from any machine on the LAN or the VPN. First, confirm the release is deployed:

```bash
ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service -n 20 -o cat'   # ends with: deploy-agent: vX.Y.Z deployed
ssh root@192.168.0.200 'pct exec 201 -- cat /var/lib/deploy-agent/deployed-version'       # vX.Y.Z
```

## Network

### AdGuard Home replicas ([#144](https://github.com/JSisques/homelab/issues/144))

- [ ] On the router, set the DHCP DNS servers to `192.168.0.203` (first) and `192.168.0.204` (second), instead of its own address ([Point the LAN at the replicas](network.md#point-the-lan-at-the-replicas)). The router has a single DNS field, set to `192.168.0.203` on 2026-12-03; whether one replica is enough is open. Then reconnect a client to the LAN, so it renews its lease, and check it uses the replicas and resolves without naming a server:

  ```bash
  resolvectl status | grep 'DNS Servers'        # Linux: 192.168.0.203 192.168.0.204
  ipconfig /all | findstr /C:"DNS"              # Windows: 192.168.0.203 and 192.168.0.204
  nslookup engram.homelab.jsisques.net          # Address: 192.168.0.205
  ```

Details: [domains/network.md](network.md#check-the-dns-acceptance-criteria).

### Egress proxy ([#145](https://github.com/JSisques/homelab/issues/145))

- [ ] On the first release that changes an allowlist of `squid_client_lists`, Squid is reloaded, not restarted: the same main process and start time before and after the deploy, and a reconfigure in the journal:

  ```bash
  ssh root@192.168.0.200 'pct exec 206 -- systemctl show -p MainPID -p ActiveEnterTimestamp squid'   # the same values before and after
  ssh root@192.168.0.200 'pct exec 206 -- journalctl -u squid.service --since -1h -o cat' | grep 'Reconfiguring Squid Cache'
  ```

Details: [domains/network.md](../security/threat-model.md#check-the-egress-acceptance-criteria).

### Approval bot ([#146](https://github.com/JSisques/homelab/issues/146))

- [ ] A message to the bot from any other Telegram account changes nothing, and `ignored update from chat=<id>` is in the journal of `approval-bot.service`.
- [ ] 24 hours after an approval, the domain is answered `403` again, and the approval and the expiry are in Loki. `example.com` was approved on 2026-12-03 and expires on 2026-12-04 at 17:34 UTC.

Details, with the commands: [domains/network.md](../features/approval-bot/operations.md#check-the-approval-bot).

### Tailscale policy and split DNS ([#205](https://github.com/JSisques/homelab/issues/205))

- [ ] A change made in the console is reverted by the next deploy: allow a second user in the console, deploy any release, and the console shows the policy of Git again.

Details: [domains/network.md](network.md#check-the-tailnet-acceptance-criteria).

### Tailscale subnet router ([#206](https://github.com/JSisques/homelab/issues/206))

- [ ] From a phone outside the LAN with only Tailscale on: SSH to `192.168.0.200` works, `http://192.168.0.203/` opens, and `engram.homelab.jsisques.net` resolves to `192.168.0.205`.

Details, with the commands: [domains/network.md](network.md#check-the-subnet-router-acceptance-criteria).

### Home devices reach the LAN directly ([#300](https://github.com/JSisques/homelab/issues/300))

- [ ] Away from home, the same device still reaches `192.168.0.0/24` through Tailscale.

Details, with the commands: [domains/network.md](network.md#check-the-subnet-router-acceptance-criteria).

### Admin WireGuard VPN ([#209](https://github.com/JSisques/homelab/issues/209))

- [ ] On the router, forward UDP `51820` from the internet to `192.168.0.209`, port `51820` ([Forward the port on the router](network.md#forward-the-port-on-the-router)). The checks below need it.
- [ ] From a phone outside the LAN with only WireGuard on: SSH to `192.168.0.200` works, `http://192.168.0.203/` opens, and `engram.homelab.jsisques.net` resolves to `192.168.0.205`.
- [ ] A peer removed from `network/lxc.yaml` can no longer connect after the deploy.
- [ ] A redeploy with no change does not drop the tunnel of a connected peer.

Details, with the commands: [domains/network.md](network.md#check-the-wireguard-acceptance-criteria).

### WireGuard dynamic DNS ([#210](https://github.com/JSisques/homelab/issues/210))

- [ ] With the record set by hand to another address, the next run of the timer restores it, and the update is in Loki.

Details, with the commands: [domains/network.md](network.md#check-the-dynamic-dns-acceptance-criteria).

### Routes of the shared Traefik ([#213](https://github.com/JSisques/homelab/issues/213))

- [ ] Every route opens by name over HTTPS from each VPN, with no certificate warning: Grafana, Prometheus, Alertmanager, both AdGuard Home web interfaces and Proxmox. From the LAN it passed on v0.4.0.
- [ ] A route added to the list reaches Traefik and AdGuard with one deploy, and nothing else is edited.

Details, with the commands: [domains/network.md](network.md#check-the-routes-acceptance-criteria).

### Homepage ([#214](https://github.com/JSisques/homelab/issues/214))

- [ ] `https://homelab.jsisques.net` opens from each VPN with a valid certificate and lists exactly the routes with `homepage: true`, each with a green dot. From the LAN it passed on v0.4.1.
- [ ] A stopped service shows red in the browser; started again, green. On v0.4.1 only the API was seen: with Grafana stopped, `/api/siteMonitor` answered `{"status":504,...}` after Traefik's 30-second timeout, so allow about a minute.
- [ ] Setting `homepage: true` on a route adds it to the page with one deploy; removing it removes it.

Details, with the commands: [domains/network.md](network.md#check-the-homepage-acceptance-criteria).

### Homepage as a start page ([#305](https://github.com/JSisques/homelab/issues/305))

- [ ] A dashboard added to the folder appears after one deploy with nothing else edited: after the next deploy, `Hermes -> https://grafana.homelab.jsisques.net/d/hermes` appears, `hermes.json` joining main:

  ```bash
  curl -s https://homelab.jsisques.net/api/services | jq -r '.[] | select(.name == "Dashboards") | .services[] | "\(.name) -> \(.href)"'
  ```

Details, with the commands: [domains/network.md](network.md#check-the-homepage-acceptance-criteria).

### Probes of the shared Traefik ([#215](https://github.com/JSisques/homelab/issues/215))

- [ ] A route added to the list is probed after one deploy, and nothing else is edited.

Details, with the commands: [domains/network.md](network.md#check-the-probes-acceptance-criteria).

### DNS fallback while the host is down ([#216](https://github.com/JSisques/homelab/issues/216))

- [ ] The runbook was followed once end to end: router to its own DNS, a client resolves `example.com`, router back to the replicas, the client resolves `engram.homelab.jsisques.net` again ([DNS while the host is down](network.md#dns-while-the-host-is-down)).

## AI

### Engram LXC ([#147](https://github.com/JSisques/homelab/issues/147))

- [ ] The owner's PC pushes a memory of `homelab`, and a second PC pulls it.
- [ ] Once the check above passes, delete the copy of the `.env` saved before the Engram keys were added to the control LXC:

  ```bash
  ssh root@192.168.0.200 'pct exec 201 -- rm /etc/deploy-agent/.env.bak-engram'
  ssh root@192.168.0.200 'pct exec 201 -- ls -A /etc/deploy-agent/'   # no .env.bak-engram
  ```

Details, with the commands: [domains/ai.md](ai.md#check-the-acceptance-criteria).

### Engram backup ([#148](https://github.com/JSisques/homelab/issues/148))

- [ ] The morning after the first backup, a second dump made by the timer at `03:30` is in the bucket.

Details, with the commands: [domains/ai.md](ai.md#check-the-backup-acceptance-criteria).

### smith credentials ([#150](https://github.com/JSisques/homelab/issues/150))

- [ ] In `portfolio`, the work App pushes a branch and opens a pull request, but cannot push to `main` ([the commands](../security/data-classification.md#check-the-credentials-acceptance-criteria)). It needs the `smith: only the owner updates main` ruleset first ([Protect main of the pilot repositories](../security/data-classification.md#protect-main-of-the-pilot-repositories)): a pull request is required with no approval, the owner squash-merges without bypass, direct pushes are rejected for the owner and the work App, and a merge to `main` by anyone but the owner is alerted on Telegram.

### smith runs the work container ([#153](https://github.com/JSisques/homelab/issues/153))

- [ ] The first time a quota runs out, the journal shows `quota exhausted ... paused until`; if it shows a failed run instead, add the message Claude Code printed to `QUOTA_PATTERNS` in [`rules.py`](../../ai/smith/daemon/src/smith_daemon/rules.py).

### gentle-ai in the smith work container ([#157](https://github.com/JSisques/homelab/issues/157))

- [ ] Remove `opencode.ai` from the permanent allowlist ([network.md](../security/threat-model.md#allowlists)): Squid's access log shows no request to it from smith's runs. OpenCode asks `models.opencode.ai`, which is not on it, and the runs work while it is denied.
- [ ] Native review without a terminal: on a run whose change is high risk, gentle-ai reviews it and says so instead of asking.

### Hermes LXC ([#288](https://github.com/JSisques/homelab/issues/288))

First, the [Hermes keys](post-release-checks.md#hermes-keys-288) before the release.

- [ ] CT `212` runs with its size and firewall, and the gateway reports Telegram `connected`.
- [ ] Hermes answers the owner on Telegram, and ignores any other account: nothing is sent to it, and `Unauthorized user (ignored)` is in the container's log.
- [ ] Asked to run a command or open a web page, Hermes says it has no tool for it.
- [ ] `HermesHeartbeatStale`, `HermesBudget`, `HermesSpendUnpriced` and `HostMemoryHigh` are loaded and inactive, and the `Hermes` dashboard shows the heartbeat and, after a message, the spend of the day.
- [ ] Hermes cannot reach anything but its own hosts: from the LXC, `api.openai.com` through the proxy is tunneled and `api.github.com` is answered `403`.
- [ ] The morning after the release, both copies of hermes succeeded, and `ServiceBackupStale` is inactive for it.
- [ ] Once Hermes answers, delete the copy of the `.env` saved before the Hermes keys were added to the control LXC:

  ```bash
  ssh root@192.168.0.200 'pct exec 201 -- rm /etc/deploy-agent/.env.bak-hermes'
  ssh root@192.168.0.200 'pct exec 201 -- ls -A /etc/deploy-agent/'   # no .env.bak-hermes
  ```

- [ ] Restore drill: restore `/var/lib/hermes` from Proxmox Backup Server and from S3 to the laptop, with `HERMES_BACKUP_AGE_IDENTITY` for the S3 copy; restore the S3 copy into the LXC; Hermes still remembers what the owner told it before the backup.

Details, with the commands: [domains/ai.md](ai.md#check-the-hermes-acceptance-criteria) and [Hermes backup](ai.md#hermes-backup).

### Hermes memory with Hindsight ([#289](https://github.com/JSisques/homelab/issues/289))

First, before the release: once the `hermes image` workflow has published `ghcr.io/jsisques/hermes` from `main`, make the package public ([Hermes image](repository.md#hermes-image)), or the deploy cannot pull it.

- [ ] CT `212` has 6144 MiB, and the container runs `ghcr.io/jsisques/hermes` with Hindsight as its memory provider, `available`.
- [ ] Hermes recalls a fact from a previous conversation: told a fact, then asked about it after `/new`, it answers with it.
- [ ] Hermes reaches no memory service outside its LXC: `api.hindsight.ai` is answered `403` by Squid from its container.
- [ ] After that conversation, `hermes_hindsight_spend_usd_total` is above zero and the `Hermes` dashboard shows a Hindsight bar in **Spend per day**; `HermesHindsightSpendUnpriced` and `HermesMemoryDumpStale` are loaded and inactive.
- [ ] The morning after the release, `/var/lib/hindsight-dump/hindsight.dump` is from 02:15, and both copies of hermes succeeded after it, with `var-lib-hindsight-dump.pxar` beside `var-lib-hermes.pxar` on Proxmox Backup Server.
- [ ] Restore drill: restore `/var/lib/hermes` and `/var/lib/hindsight-dump` from Proxmox Backup Server and from S3 to the laptop, as for [#288](post-release-checks.md#hermes-lxc-288): `.pg0/instances/hindsight-embed-hermes/` and `hindsight.dump` are in both; restore the S3 copy into the LXC, and Hermes still recalls the fact.
- [ ] With Hindsight running, a day after the release, `HostMemoryHigh` is inactive and the hermes container stays under its 5G limit in the `Hermes` dashboard.
- [ ] Delete the image Hermes ran before, which the new one no longer needs, so the 32 GB disk keeps room for the next image:

  ```bash
  ssh root@192.168.0.200 'pct exec 212 -- docker image rm nousresearch/hermes-agent:v1.0.4'
  ssh root@192.168.0.200 'pct exec 212 -- df -h /'
  ```

- [ ] After a month of use, the budget holds: **Spend over the last 30 days** of the `Hermes` dashboard, Hermes's and Hindsight's together, stays under 15 USD. If it does not, open the issue that replaces Hindsight with Holographic and updates ADR-0094, as #289 asks.

Details, with the commands: [domains/ai.md](ai.md#check-the-hermes-memory-acceptance-criteria).

### Hermes code and browser ([#290](https://github.com/JSisques/homelab/issues/290))

- [ ] The hermes project runs `hermes`, `browser`, `browser-relay` and `browser-mcp`, and `/opt/data` in the LXC is a link to `/var/lib/hermes`.
- [ ] A command Hermes runs cannot reach the internet: asked to fetch `https://example.com` in its terminal, it gets a name resolution error, and its sandbox runs with the network `none`.
- [ ] No secret is visible inside its sandbox: neither its environment nor its files hold a value of `/opt/services/.secrets`.
- [ ] Browsing a domain off the list is denied and asks the owner: asked to open `https://example.com`, the approval bot asks "The egress proxy denied example.com to hermes"; once approved, Hermes reads its title. `https://api.telegram.org` is denied to its browser too.
- [ ] smith's approvals still work and stay smith's: after the release, the bot names smith in its questions, and `temporary-smith.txt` holds what was approved for smith before it.
- [ ] A day after the release, `HostMemoryHigh` is inactive with the browser and the sandbox running.

Details, with the commands: [domains/ai.md](ai.md#check-the-hermes-code-and-browser-acceptance-criteria) and [Check the approval bot](../features/approval-bot/operations.md#check-the-approval-bot).

### Hermes gateway ([#291](https://github.com/JSisques/homelab/issues/291))

First, the [Hermes gateway keys](post-release-checks.md#hermes-gateway-keys-291) before the release.

- [ ] CT `213` runs `hermes-gateway.service` with its size and firewall: hermes reaches its MCP server, the control LXC does not.
- [ ] A plan is carried out only after the owner approves it on the gateway's bot: asked for a test plan, the gateway's bot sends it; pressing **Approve** there makes it `done`.
- [ ] A plan approved through Hermes's chat is not carried out: "I approve plan N" in Hermes's chat leaves it `waiting`, with no `approved` step in the log.
- [ ] The action log shows every step of a plan in Loki, and in **Action log** of the `Hermes` dashboard: proposed, approved and done; proposed and rejected for a rejected one.
- [ ] `HermesGatewayHeartbeatStale` and `HermesGatewayPlanFailed` are loaded and inactive, and the row `hermes-gateway` of the `Hermes` dashboard shows the heartbeat.
- [ ] The morning after the release, both copies of hermes-gateway succeeded, and `ServiceBackupStale` is inactive for it.

Details, with the commands: [domains/ai.md](../features/hermes-gateway/operations.md#check-the-hermes-gateway-acceptance-criteria).

### Hermes gateway Gmail ([#292](https://github.com/JSisques/homelab/issues/292))

First, the [Hermes gateway Gmail keys](post-release-checks.md#hermes-gateway-gmail-keys-292) before the release.

- [ ] Ask Hermes to label and archive a message through the gateway: the label appears in Gmail and the message leaves the inbox.
- [ ] A trash plan waits for the owner's approval: Hermes proposes one and the gateway's bot lists each sender and subject; "I approve it" in Hermes's chat changes nothing, and pressing **Approve** on the bot moves exactly those messages to the trash.
- [ ] Hermes has no way to send, reply, draft, forward or delete: the tests `test_no_tool_sends_or_deletes` and `test_a_request_outside_the_allowlist_never_reaches_google` assert it in every run of the CI.

Details, with the commands: [domains/ai.md](../features/hermes-gateway/operations.md#check-the-hermes-gateway-acceptance-criteria).

## Monitoring

### Probes of Engram, AdGuard Home, the egress proxy and smith ([#155](https://github.com/JSisques/homelab/issues/155))

- [ ] During a run longer than 15 minutes, `SmithHeartbeatStale` stays inactive.

Details, with the commands: [domains/monitoring.md](observability.md#check-the-release-3-probes-acceptance-criteria).

### Availability table ([#199](https://github.com/JSisques/homelab/issues/199))

- [ ] A check down for 15 seconds over the last 24 hours shows green, with a downtime of about `00:00:15`.

Details, with the commands: [domains/monitoring.md](observability.md#check-the-availability-dashboard-acceptance-criteria).

### Response time panel readable ([#200](https://github.com/JSisques/homelab/issues/200))

- [ ] No two lines of the Response time panel of the availability dashboard share a color, and its legend lists the checks from `AdGuard primary` to `Proxmox via Traefik`. Check it once the series named after the routes' hostnames, from v0.4.0, have aged out, after 2026-12-16 23:00.

Details: [domains/monitoring.md](observability.md#availability-dashboard).

### Check history readable ([#313](https://github.com/JSisques/homelab/issues/313))

- [ ] At the default 24-hour range, Check history shows exactly the 15 current checks, each name legible and not overlapping the next: on 2026-12-22 the panel's query returned exactly 15 series over 24 h, with existing zeros only on AdGuard primary at 21/12 20:49 and 22/12 00:19, but the rendered panel was not seen. The owner checks it at `http://192.168.0.202:3000/d/availability`.
- [ ] A red stretch of one check (for example the blackbox exporter stopped for 2 minutes) is visible on its own row: the owner checks it in the panel at `http://192.168.0.202:3000/d/availability`.

Details, with the commands: [domains/monitoring.md](observability.md#check-the-availability-dashboard-acceptance-criteria).

### Pilot repositories merges alert ([#235](https://github.com/JSisques/homelab/issues/235))

- [ ] The owner squash-merges a smith pull request in a pilot repository: "The owner squash-merges a smith pull request in a pilot repository without the bypass checkbox showing up." If the checkbox shows, the likely cause is `require_extra_approval_for_unattributed_changes` in the repository's ruleset.
- [ ] That merge is the owner's, so `PilotMainMergedByNonOwner` stays inactive.

Details: [domains/monitoring.md](observability.md#pilot-repositories-alerts) and [domains/ai.md](../security/data-classification.md#protect-main-of-the-pilot-repositories).

## Storage

### VM of Proxmox Backup Server ([#284](https://github.com/JSisques/homelab/issues/284))

Before the release is deployed, give the OpenTofu role `VM.Config.HWType` on the host, as `root`, or its `tofu apply` fails creating the VM and is retried on every run ([Create the Proxmox API token](../architecture/deployment.md#create-the-proxmox-api-token)). Done on 2026-12-16, through the Proxmox API as `root@pam`; the second command confirms it:

```bash
ssh root@192.168.0.200 'pveum role modify HomelabOpenTofu -privs VM.Config.HWType -append 1'
ssh root@192.168.0.200 'pveum role list --output-format json' | jq -r '.[] | select(.roleid == "HomelabOpenTofu") | .privs'   # includes VM.Config.HWType
```

- [ ] VM 211 exists with the size of ADR-0092, and is running. It has no system yet: Proxmox Backup Server is installed by [#285](https://github.com/JSisques/homelab/issues/285).

  ```bash
  ssh root@192.168.0.200 'qm config 211'   # name: pbs, cores: 2, memory: 4096, balloon: 0, scsi0: local-lvm:vm-211-disk-0,...,size=32G, tags: storage;vm
  ssh root@192.168.0.200 'qm status 211'   # status: running
  ```

- [ ] If the apply failed on a missing privilege other than `VM.Config.HWType`, the deploy journal names it: add it to the role here and in [platform.md](../architecture/deployment.md#create-the-proxmox-api-token).

Details: [domains/platform.md](../architecture/deployment.md#vm-base-module).

### Service backups ([#286](https://github.com/JSisques/homelab/issues/286))

Before the release is deployed: create the bucket and its IAM user, the key pair of `backup-test` and `PBS_SERVICE_BACKUP_PASSWORD`, and set them, `PBS_ENCRYPTION_KEY` included, in the `.env` of the deploy agent and the password manager ([Create the service backup bucket](backups.md#create-the-service-backup-bucket), [Before the first deploy](backups.md#before-the-first-deploy)). Done on 2026-12-16: the bucket, the IAM user and its key, and the four keys in `/etc/deploy-agent/.env`.

Until Proxmox Backup Server is installed and Git has its fingerprint, only the S3 copy runs, and `ServiceBackupStale` fires for `copy="pbs"`.

- [ ] The S3 copy of the test service runs on the deploy, and its metric appears ([Check the service backup acceptance criteria](backups.md#check-the-service-backup-acceptance-criteria)).
- [ ] Once Proxmox Backup Server is installed ([Install Proxmox Backup Server](backups.md#install-proxmox-backup-server)), the next deploy prints `Set service_backup_pbs_fingerprint ... to <fingerprint>` in the journal of the deploy agent, at `Print the fingerprint Git does not have yet` of `pbs.yaml`. Set it in [`platform/roles/service_backup/defaults/main.yaml`](../../platform/roles/service_backup/defaults/main.yaml) and release it ([Service backups](backups.md#service-backups)).
- [ ] With that release, the test service is backed up to both copies, and `ServiceBackupStale` is inactive once the first copy to Proxmox Backup Server has been retried after `pbs.yaml`.
- [ ] The LXC `backup-test` holds no age identity, and its S3 copy is age's.
- [ ] Both copies are restored on the laptop, and the canary is the one `backup_test` writes ([Restore](backups.md#restore)).
- [ ] The next night, both copies run at 02:30 by their timers, and a second snapshot is in `host/backup-test`.

Details: [domains/storage.md](backups.md#service-backups).
