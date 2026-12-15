# Post-release checks

What to check on the server once the deploy agent has applied a release, for changes that CI and `tofu plan` cannot prove. Each item names the change that added it. Once an item has passed on a deployed release, move it to [`post-release-checks/<version>/check-list.md`](post-release-checks/), ticked; the commands stay in the document of its domain. The checks of v0.3.0 to v0.3.3 are in [v0.3.0](post-release-checks/v0.3.0/check-list.md), [v0.3.1](post-release-checks/v0.3.1/check-list.md), [v0.3.2](post-release-checks/v0.3.2/check-list.md) and [v0.3.3](post-release-checks/v0.3.3/check-list.md), which the owner reviews on 2026-12-04; the items below are the ones still open.

Run every command from any machine on the LAN or the VPN. First, confirm the release is deployed:

```bash
ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service -n 20 -o cat'   # ends with: deploy-agent: vX.Y.Z deployed
ssh root@192.168.0.200 'pct exec 201 -- cat /var/lib/deploy-agent/deployed-version'       # vX.Y.Z
```

## Network

### AdGuard Home replicas ([#144](https://github.com/JSisques/homelab/issues/144))

- [ ] On the router, set the DHCP DNS servers to `192.168.0.203` (first) and `192.168.0.204` (second), instead of its own address ([Point the LAN at the replicas](domains/network.md#point-the-lan-at-the-replicas)). The router has a single DNS field, set to `192.168.0.203` on 2026-12-03; whether one replica is enough is open. Then reconnect a client to the LAN, so it renews its lease, and check it uses the replicas and resolves without naming a server:

  ```bash
  resolvectl status | grep 'DNS Servers'        # Linux: 192.168.0.203 192.168.0.204
  ipconfig /all | findstr /C:"DNS"              # Windows: 192.168.0.203 and 192.168.0.204
  nslookup engram.homelab.jsisques.net          # Address: 192.168.0.205
  ```

Details: [domains/network.md](domains/network.md#check-the-dns-acceptance-criteria).

### Egress proxy ([#145](https://github.com/JSisques/homelab/issues/145))

- [ ] On the first release that changes `squid_allowlist`, Squid is reloaded, not restarted: the same main process and start time before and after the deploy, and a reconfigure in the journal:

  ```bash
  ssh root@192.168.0.200 'pct exec 206 -- systemctl show -p MainPID -p ActiveEnterTimestamp squid'   # the same values before and after
  ssh root@192.168.0.200 'pct exec 206 -- journalctl -u squid.service --since -1h -o cat' | grep 'Reconfiguring Squid Cache'
  ```

Details: [domains/network.md](domains/network.md#check-the-egress-acceptance-criteria).

### Approval bot ([#146](https://github.com/JSisques/homelab/issues/146))

- [ ] A message to the bot from any other Telegram account changes nothing, and `ignored update from chat=<id>` is in the journal of `approval-bot.service`.
- [ ] 24 hours after an approval, the domain is answered `403` again, and the approval and the expiry are in Loki. `example.com` was approved on 2026-12-03 and expires on 2026-12-04 at 17:34 UTC.

Details, with the commands: [domains/network.md](domains/network.md#check-the-approval-bot).

### Tailscale policy and split DNS ([#205](https://github.com/JSisques/homelab/issues/205))

- [ ] In the admin console, the policy file is the one in `network/tailscale/policy.json`: only the owner reaches `192.168.0.0/24` on every port, `tag:subnet-router` is owned only by the owner, and the routes `192.168.0.0/23` and `192.168.0.0/24` are approved by that tag. In DNS, `homelab.jsisques.net` is resolved by `192.168.0.203` and `192.168.0.204`.
- [ ] A change made in the console is reverted by the next deploy: allow a second user in the console, deploy any release, and the console shows the policy of Git again.

Details: [domains/network.md](domains/network.md#check-the-tailnet-acceptance-criteria).

### Tailscale subnet router ([#206](https://github.com/JSisques/homelab/issues/206))

- [ ] From a phone outside the LAN with only Tailscale on: SSH to `192.168.0.200` works, `http://192.168.0.203/` opens, and `engram.homelab.jsisques.net` resolves to `192.168.0.205`.
- [ ] The route `192.168.0.0/23` is approved without touching the admin console ([#300](https://github.com/JSisques/homelab/issues/300) changed it from `192.168.0.0/24`).
- [ ] A redeploy with no change leaves the node logged in, with the same Tailscale IP.

Details, with the commands: [domains/network.md](domains/network.md#check-the-subnet-router-acceptance-criteria).

### Home devices reach the LAN directly ([#300](https://github.com/JSisques/homelab/issues/300))

- [ ] On a home device with Tailscale on, `192.168.0.0/24` goes through the LAN interface, and stopping `tailscaled` in LXC 208 keeps its SSH session to `192.168.0.200` open. If the device had `tailscale set --accept-routes=false` from the check of the Tailscale alert, turn subnets back on first (`tailscale set --accept-routes=true`, or "Use Tailscale subnets" in the menu).
- [ ] Away from home, the same device still reaches `192.168.0.0/24` through Tailscale.

Details, with the commands: [domains/network.md](domains/network.md#check-the-subnet-router-acceptance-criteria).

### Admin WireGuard VPN ([#209](https://github.com/JSisques/homelab/issues/209))

- [ ] On the router, forward UDP `51820` from the internet to `192.168.0.209`, port `51820` ([Forward the port on the router](domains/network.md#forward-the-port-on-the-router)). The checks below need it.
- [ ] From a phone outside the LAN with only WireGuard on: SSH to `192.168.0.200` works, `http://192.168.0.203/` opens, and `engram.homelab.jsisques.net` resolves to `192.168.0.205`.
- [ ] A peer removed from `network/lxc.yaml` can no longer connect after the deploy.
- [ ] A redeploy with no change does not drop the tunnel of a connected peer.

Details, with the commands: [domains/network.md](domains/network.md#check-the-wireguard-acceptance-criteria).

### WireGuard dynamic DNS ([#210](https://github.com/JSisques/homelab/issues/210))

- [ ] `vpn.jsisques.net` resolves to the home's public IP.
- [ ] With the record set by hand to another address, the next run of the timer restores it, and the update is in Loki.
- [ ] A run with an unchanged IP makes no write to Cloudflare.
- [ ] `wireguard_ddns_last_success_timestamp_seconds` of the `wireguard` instance is in Prometheus and under 6 minutes old, and `WireGuardDdnsStale` is inactive ([#211](https://github.com/JSisques/homelab/issues/211)).
- [ ] With `CLOUDFLARE_DDNS_API_TOKEN` made invalid in the LXC, `WireGuardDdnsStale` fires on Telegram about 35 minutes after the last success, and the right token resolves it.

Details, with the commands: [domains/network.md](domains/network.md#check-the-dynamic-dns-acceptance-criteria).

### Shared Traefik ([#212](https://github.com/JSisques/homelab/issues/212))

- [ ] `https://192.168.0.210/` with `Host: anything.homelab.jsisques.net` presents a valid Let's Encrypt certificate for `*.homelab.jsisques.net`, and a request without a name gets it too.
- [ ] `http://` is redirected to `https://`.
- [ ] Ports other than `80` and `443` of `192.168.0.210` are closed, from any machine but Prometheus, which reaches `8080` ([#215](https://github.com/JSisques/homelab/issues/215)).

Details, with the commands: [domains/network.md](domains/network.md#check-the-traefik-acceptance-criteria).

### Routes of the shared Traefik ([#213](https://github.com/JSisques/homelab/issues/213))

- [ ] Every route opens by name over HTTPS from the LAN and the VPN, with no certificate warning: Grafana, Prometheus, Alertmanager, both AdGuard Home web interfaces and Proxmox.
- [ ] Each name resolves to `192.168.0.210` on both AdGuard replicas.
- [ ] A route added to the list reaches Traefik and AdGuard with one deploy, and nothing else is edited.

Details, with the commands: [domains/network.md](domains/network.md#check-the-routes-acceptance-criteria).

### Homepage ([#214](https://github.com/JSisques/homelab/issues/214))

- [ ] `https://homelab.jsisques.net` opens from the LAN and the VPN with a valid certificate and lists exactly the routes with `homepage: true`, each with a green dot.
- [ ] A stopped service shows red; started again, green.
- [ ] Setting `homepage: true` on a route adds it to the page with one deploy; removing it removes it.

Details, with the commands: [domains/network.md](domains/network.md#check-the-homepage-acceptance-criteria).

### Homepage as a start page ([#305](https://github.com/JSisques/homelab/issues/305))

- [ ] The page shows the services in their categories, each with its title, icon, description and green dot.
- [ ] Each Grafana dashboard has a link that opens it, and a dashboard added to the folder appears after one deploy with nothing else edited.
- [ ] The widgets show live data, none with an error, and the `traefik` LXC declares no secret for them.
- [ ] With the page open in a browser for 5 minutes, `services-homepage-1` does not restart.

Details, with the commands: [domains/network.md](domains/network.md#check-the-homepage-acceptance-criteria).

### Probes of the shared Traefik ([#215](https://github.com/JSisques/homelab/issues/215))

- [ ] Every probe is up: one per route of the list without `own_traefik`, and one for the homepage, each `1`.
- [ ] The Traefik metrics are in Prometheus: `up{job="traefik"}` is `1`, and `traefik_config_reloads_total{job="traefik"}` has a value.
- [ ] The certificate of those probes has more than 14 days left, and `CertificateExpiringSoon` stays inactive.
- [ ] A route added to the list is probed after one deploy, and nothing else is edited.
- [ ] Port `8080` of `192.168.0.210` is closed from any machine but Prometheus, which reaches it alone.

Details, with the commands: [domains/network.md](domains/network.md#check-the-probes-acceptance-criteria).

### Tailscale alert ([#207](https://github.com/JSisques/homelab/issues/207))

Stopping `tailscaled` cuts the Tailscale path while the check runs, so run it from a machine on the LAN whose LAN traffic does not go through Tailscale: a machine without Tailscale, or one with it on once the subnet router advertises `192.168.0.0/23` ([#300](https://github.com/JSisques/homelab/issues/300)). Check it first: `Find-NetRoute -RemoteIPAddress 192.168.0.200` on Windows, or `ip route get 192.168.0.200` on Linux, must not show `Tailscale` or `tailscale0` ([Tailscale on a home device](domains/network.md#tailscale-on-a-home-device)).

- [ ] Once the release that adds it is deployed, both metrics are in Prometheus for the `tailscale` instance:

  ```bash
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=tailscale_backend_running{job="alloy", instance="tailscale"}' | jq -r '.data.result[].value[1]'
  # 1
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=tailscale_control_last_contact_timestamp_seconds{job="alloy", instance="tailscale"}' | jq -r '.data.result[].value[1]'
  # an epoch of the last minute
  ```

- [ ] Stopping `tailscaled` in the LXC fires `TailscaleNotConnected` on Telegram within 3 minutes, and starting it resolves it:

  ```bash
  ssh root@192.168.0.200 'pct exec 208 -- systemctl stop tailscaled'
  # Telegram: TailscaleNotConnected, within 3 minutes
  ssh root@192.168.0.200 'pct exec 208 -- systemctl start tailscaled'
  # Telegram: the resolution, within 5 minutes
  ```

Details: [domains/monitoring.md](domains/monitoring.md#tailscale-alert).

### DNS fallback while the host is down ([#216](https://github.com/JSisques/homelab/issues/216))

- [ ] The runbook was followed once end to end: router to its own DNS, a client resolves `example.com`, router back to the replicas, the client resolves `engram.homelab.jsisques.net` again ([DNS while the host is down](domains/network.md#dns-while-the-host-is-down)).

## AI

### Engram LXC ([#147](https://github.com/JSisques/homelab/issues/147))

- [ ] The owner's PC pushes a memory of `homelab`, and a second PC pulls it.
- [ ] Once the check above passes, delete the copy of the `.env` saved before the Engram keys were added to the control LXC:

  ```bash
  ssh root@192.168.0.200 'pct exec 201 -- rm /etc/deploy-agent/.env.bak-engram'
  ssh root@192.168.0.200 'pct exec 201 -- ls -A /etc/deploy-agent/'   # no .env.bak-engram
  ```

Details, with the commands: [domains/ai.md](domains/ai.md#check-the-acceptance-criteria).

### Engram backup ([#148](https://github.com/JSisques/homelab/issues/148))

- [ ] The morning after the first backup, a second dump made by the timer at `03:30` is in the bucket.

Details, with the commands: [domains/ai.md](domains/ai.md#check-the-backup-acceptance-criteria).

### smith credentials ([#150](https://github.com/JSisques/homelab/issues/150))

- [ ] In `portfolio`, the work App pushes a branch and opens a pull request, but cannot push to `main` ([the commands](domains/ai.md#check-the-credentials-acceptance-criteria)). It needs the `smith: only the owner updates main` ruleset first ([Protect main of the pilot repositories](domains/ai.md#protect-main-of-the-pilot-repositories)): a pull request is required with no approval, the owner squash-merges without bypass, direct pushes are rejected for the owner and the work App, and a merge to `main` by anyone but the owner is alerted on Telegram.

### smith runs the work container ([#153](https://github.com/JSisques/homelab/issues/153))

- [ ] The first time a quota runs out, the journal shows `quota exhausted ... paused until`; if it shows a failed run instead, add the message Claude Code printed to `QUOTA_PATTERNS` in [`rules.py`](../ai/smith/daemon/src/smith_daemon/rules.py).

### gentle-ai in the smith work container ([#157](https://github.com/JSisques/homelab/issues/157))

- [ ] Remove `opencode.ai` from the permanent allowlist ([network.md](domains/network.md#allowlists)): Squid's access log shows no request to it from smith's runs. OpenCode asks `models.opencode.ai`, which is not on it, and the runs work while it is denied.
- [ ] Native review without a terminal: on a run whose change is high risk, gentle-ai reviews it and says so instead of asking.

## Control

### Deploy progress ([#225](https://github.com/JSisques/homelab/issues/225))

The release that ships it is applied by an agent without it, so its run starts at `snapshot`. The checks below are for the deploy after it, whose agent has it from the `checkout` step.

- [ ] While it is applied, the endpoint shows the deploy in progress, its version, its start and its current step, and the step changes as the deploy goes on:

  ```bash
  curl -s http://192.168.0.201:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep '^deploy_in_progress'
  # deploy_in_progress 1, deploy_in_progress_version_info{version="vX.Y.Z"} 1, deploy_in_progress_step_info{step="base.yaml"} 1, ...
  ```

- [ ] Once it is deployed, `deploy_in_progress` is `0`, and `deploy_last_deploy_step_duration_seconds` has the 15 steps, from `checkout` to `health check`, which add up to `deploy_last_deploy_duration_seconds`:

  ```bash
  curl -s http://192.168.0.201:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep -E '^deploy_(in_progress |last_deploy)'
  ```

Details: [domains/control.md](domains/control.md#deploy-progress).

### Deploy in progress row ([#227](https://github.com/JSisques/homelab/issues/227))

- [ ] During that same deploy, the `Deploy in progress` row of `http://192.168.0.202:3000/d/deploy-agent` shows `Deploying vX.Y.Z`, its start, the elapsed time, the current step and an estimated end, from the deploy that shipped it.
- [ ] Once it is deployed, the row shows `Idle` and the duration of that deploy in `Last deploy took`, and `Steps` shows a line per step in the order they ran.

Details: [domains/monitoring.md](domains/monitoring.md#deploy-agent-dashboard).

### LXC each playbook has finished ([#226](https://github.com/JSisques/homelab/issues/226))

The release that ships it is applied by its own agent, which has the callback, so its own deploy already publishes the LXC. Its `base.yaml` and `services.yaml` run with `strategy: free` for the first time.

- [ ] During `base.yaml` of that deploy, the endpoint names each LXC and its state, and the done ones grow as each LXC finishes:

  ```bash
  curl -s http://192.168.0.201:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep -E '^deploy_in_progress_host'
  # deploy_in_progress_host_info{host="grafana",state="done"} 1, ..., deploy_in_progress_hosts{state="done"} 4, ...
  ```

- [ ] The `LXC` and `LXC of the playbook` panels of `http://192.168.0.202:3000/d/deploy-agent` show the same, and the LXC bands of `base.yaml` end at different times.
- [ ] The agent's log of that deploy still has Ansible's output, with a `PLAY RECAP` per playbook, and no `[WARNING]` of the `deploy_progress` callback: `journalctl -u deploy-agent --since today | grep -E 'PLAY RECAP|deploy_progress'`.
- [ ] Once it is deployed, no `deploy_in_progress_host` metric is left.

Details: [domains/control.md](domains/control.md#deploy-progress).

### Live log of the deploy ([#228](https://github.com/JSisques/homelab/issues/228))

- [ ] During a deploy, the `Deploy log` panel of `http://192.168.0.202:3000/d/deploy-agent` shows the current `TASK` within a minute, newest first, with no `Invoked with` line.
- [ ] The `Deploy errors` panel shows the `fatal` lines of that deploy, if any, and no `Invoked with` line.

Details: [domains/monitoring.md](domains/monitoring.md#deploy-agent-dashboard).

## Monitoring

### Deploy taking too long alert ([#229](https://github.com/JSisques/homelab/issues/229))

- [ ] Once the release that adds it is deployed, `DeployTakingTooLong` is loaded, healthy and inactive, and stays inactive during the next deploy if it ends within 50 minutes.

Details, with the commands: [domains/monitoring.md](domains/monitoring.md#check-the-deploy-alerts-acceptance-criteria).

### Probes of Engram, AdGuard Home, the egress proxy and smith ([#155](https://github.com/JSisques/homelab/issues/155))

- [ ] During a run longer than 15 minutes, `SmithHeartbeatStale` stays inactive.

Details, with the commands: [domains/monitoring.md](domains/monitoring.md#check-the-release-3-probes-acceptance-criteria).

### Availability checks named after their services ([#197](https://github.com/JSisques/homelab/issues/197))

- [ ] `max by (service) (probe_success{job="blackbox"})` returns one series per service, every one `1`: `AdGuard primary`, `AdGuard replica`, `Egress proxy`, `Egress proxy registry`, `Engram Cloud`, `Grafana`, `Prometheus` and `Proxmox`.
- [ ] Checks, Check history, Availability and Response time of the availability dashboard show those names, in the same order.

Details, with the commands: [domains/monitoring.md](domains/monitoring.md#check-the-service-names-acceptance-criteria).

### Checks panel shows only the service name ([#198](https://github.com/JSisques/homelab/issues/198))

- [ ] Every box of the Checks panel of the availability dashboard shows the name of its service, legible, in green, with no `Up` or `Down` text.
- [ ] Stopping the blackbox exporter turns every box red within 30 seconds, and green again within 30 seconds after it starts.

Details, with the commands: [domains/monitoring.md](domains/monitoring.md#check-the-availability-dashboard-acceptance-criteria).

### Availability table ([#199](https://github.com/JSisques/homelab/issues/199))

- [ ] The Availability panel of the availability dashboard is a table that lists every service with its availability and downtime, legible at the default panel size.
- [ ] A check down for 15 seconds over the last 24 hours shows green, with a downtime of about `00:00:15`.
- [ ] Stopping the blackbox exporter for about 2 minutes shows that downtime, about `00:02:00`, in every row.

Details, with the commands: [domains/monitoring.md](domains/monitoring.md#check-the-availability-dashboard-acceptance-criteria).

### Response time panel readable ([#200](https://github.com/JSisques/homelab/issues/200))

- [ ] No two lines of the Response time panel of the availability dashboard share a color, and its legend lists the checks from `AdGuard primary` to `Proxmox via Traefik`.
- [ ] Its Y axis is logarithmic: with a check near 5 seconds in the time range, the usual response time of every service is still distinguishable.

Details: [domains/monitoring.md](domains/monitoring.md#availability-dashboard).

### Pilot repositories merges alert ([#235](https://github.com/JSisques/homelab/issues/235))

- [ ] Once the release is deployed, the timer is active on the monitoring LXC, and `pilot_merges_last_success_timestamp_seconds` of the `monitoring` instance is in Prometheus and under 6 minutes old; `PilotMergeCheckStale` is inactive:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- systemctl list-timers pilot-merges-metrics.timer'
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=pilot_merges_last_success_timestamp_seconds{job="alloy", instance="monitoring"}' | jq -r '.data.result[].value[1]'
  # an epoch of the last few minutes
  ```

- [ ] While only the owner has merged, there is no `pilot_merges_non_owner_push_timestamp_seconds` sample, and `PilotMainMergedByNonOwner` is inactive.

- [ ] Stopping the timer fires `PilotMergeCheckStale` on Telegram after about 40 minutes (the 30 minutes of threshold plus the 10 minutes of `for`), and starting it resolves the alert at the next run:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- systemctl stop pilot-merges-metrics.timer'
  # Telegram: PilotMergeCheckStale, after about 40 minutes
  ssh root@192.168.0.200 'pct exec 202 -- systemctl start pilot-merges-metrics.timer'
  # Telegram: the resolution, at the next run (every 5 minutes)
  ```

- [ ] The owner squash-merges a smith pull request in a pilot repository: "The owner squash-merges a smith pull request in a pilot repository without the bypass checkbox showing up." If the checkbox shows, the likely cause is `require_extra_approval_for_unattributed_changes` in the repository's ruleset.
- [ ] That merge is the owner's, so `PilotMainMergedByNonOwner` stays inactive.

Details: [domains/monitoring.md](domains/monitoring.md#pilot-repositories-alerts) and [domains/ai.md](domains/ai.md#protect-main-of-the-pilot-repositories).
