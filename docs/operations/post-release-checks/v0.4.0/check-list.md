---
title: "Post-release checks: v0.4.0"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# Post-release checks: v0.4.0

Checks of the changes that shipped in v0.4.0, run on the server on 2026-12-15 and archived when they left the live list. Every ticked item passed on v0.4.0; the ones that passed only once the fixes of [v0.4.1](../v0.4.1/check-list.md) were deployed are there. Unticked items stayed in [post-release-checks.md](../../post-release-checks.md). The checks of the earlier releases are in [v0.3.0](../v0.3.0/check-list.md) to [v0.3.3](../v0.3.3/check-list.md).

The first attempt of the deploy, at 19:20, stopped at `tofu apply` with `Error: Overwrite Protected` on `tailscale_acl.policy`: the tailnet policy was Tailscale's default plus a `tagOwners` entry added by hand, and step 3 of [Create the OAuth client](../../network.md#create-the-oauth-client) had not been done. It was imported from the control LXC (`tofu import tailscale_acl.policy acl`), as that step says, and the next run deployed v0.4.0 at 20:09, in 45 minutes. The policy of Git kept the hand-made `tagOwners` entry, so nothing was lost.

Found on v0.4.0 and fixed in v0.4.1: [#296](https://github.com/JSisques/homelab/issues/296) (dry runs of `host.yaml` and `base.yaml` failing on `from_json`), [#299](https://github.com/JSisques/homelab/issues/299) (availability dashboard unreadable with the probes of the routes), [#300](https://github.com/JSisques/homelab/issues/300) (home devices reaching the LAN through the subnet router), [#301](https://github.com/JSisques/homelab/issues/301) (homepage restarting when opened in a browser).

Run every command from any machine on the LAN or the VPN. First, confirm the release is deployed:

```bash
ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service -n 20 -o cat'   # ends with: deploy-agent: v0.4.0 deployed
ssh root@192.168.0.200 'pct exec 201 -- cat /var/lib/deploy-agent/deployed-version'       # v0.4.0
```

## Network

### Tailscale alert ([#207](https://github.com/JSisques/homelab/issues/207))

Stopping `tailscaled` cuts the Tailscale path, so run it from a machine on the LAN whose LAN traffic does not go through Tailscale ([Tailscale on a home device](../../network.md#tailscale-on-a-home-device)). On v0.4.0 it did, and the check cut the PC off the LAN, which [#300](https://github.com/JSisques/homelab/issues/300) fixed in v0.4.1.

- [x] Both metrics are in Prometheus for the `tailscale` instance: `tailscale_backend_running` `1`, and the last contact with the control plane a few seconds old:

  ```bash
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=tailscale_backend_running{job="alloy", instance="tailscale"}' | jq -r '.data.result[].value[1]'
  # 1
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=tailscale_control_last_contact_timestamp_seconds{job="alloy", instance="tailscale"}' | jq -r '.data.result[].value[1]'
  # an epoch of the last minute
  ```

- [x] Stopping `tailscaled` in LXC 208 fired `TailscaleNotConnected` 75 seconds later, and starting it resolved it within 3 minutes; Alertmanager sent both to Telegram, which the owner confirmed:

  ```bash
  ssh root@192.168.0.200 'pct exec 208 -- systemctl stop tailscaled'
  # Telegram: TailscaleNotConnected, within 3 minutes
  ssh root@192.168.0.200 'pct exec 208 -- systemctl start tailscaled'
  # Telegram: the resolution, within 5 minutes
  ```

Details: [domains/monitoring.md](../../observability.md#tailscale-alert).

### WireGuard dynamic DNS ([#210](https://github.com/JSisques/homelab/issues/210))

- [x] `vpn.jsisques.net` resolves to the home's public IP: `dig +short vpn.jsisques.net` and Cloudflare's trace print the same address. The first run logged `created vpn.jsisques.net at <IP>, not proxied, TTL 60`.
- [x] A run with an unchanged IP makes no write to Cloudflare: the runs after the first print no `created` or `updated` line.
- [x] `wireguard_ddns_last_success_timestamp_seconds` of the `wireguard` instance is in Prometheus, about 2 minutes old, and `WireGuardDdnsStale` is inactive ([#211](https://github.com/JSisques/homelab/issues/211)).
- [x] With `CLOUDFLARE_DDNS_API_TOKEN` prefixed with `invalid` in the LXC at 20:17, the runs failed with `HTTP 403: 9109 Invalid access token`, and `WireGuardDdnsStale` fired at 20:50, about 35 minutes after the last success; with the prefix removed, a run succeeded and the alert resolved. The owner confirmed both on Telegram.

Details, with the commands: [domains/network.md](../../network.md#check-the-dynamic-dns-acceptance-criteria).

### Shared Traefik ([#212](https://github.com/JSisques/homelab/issues/212))

- [x] `https://192.168.0.210/` with `Host: anything.homelab.jsisques.net` presents `CN=*.homelab.jsisques.net` from Let's Encrypt, `SSL certificate verify ok`, and answers Traefik's `404`; without a name it presents the same certificate, with `DNS:*.homelab.jsisques.net, DNS:homelab.jsisques.net`.
- [x] `http://` is redirected to `https://`: `308 Permanent Redirect` with `Location: https://anything.homelab.jsisques.net/path`.
- [x] From the Proxmox host, `nmap -Pn -p- 192.168.0.210` shows only `80/tcp` and `443/tcp`; Prometheus reaches `8080` (`up{job="traefik"}` is `1`).

Details, with the commands: [domains/network.md](../../network.md#check-the-traefik-acceptance-criteria).

### Routes of the shared Traefik ([#213](https://github.com/JSisques/homelab/issues/213))

- [x] Every route opens by name over HTTPS from the LAN, with the certificate verified: `grafana 302 0`, `prometheus 302 0`, `alertmanager 200 0`, `adguard-home-1 302 0`, `adguard-home-2 302 0`, `proxmox 200 0`. The same from a VPN stays open.
- [x] Each name resolves to `192.168.0.210` on both AdGuard replicas, and so does `homelab.jsisques.net`.

Details, with the commands: [domains/network.md](../../network.md#check-the-routes-acceptance-criteria).

### Probes of the shared Traefik ([#215](https://github.com/JSisques/homelab/issues/215))

- [x] Every probe is up: the six routes without `own_traefik` and the homepage, each `1`.
- [x] The Traefik metrics are in Prometheus: `up{job="traefik"}` `1`, `traefik_config_reloads_total{job="traefik"}` `3`.
- [x] The certificate of those probes has 89.9 days left, and `CertificateExpiringSoon` is inactive.
- [x] Port `8080` of `192.168.0.210` is closed from the Proxmox host, and Prometheus scrapes it.

Details, with the commands: [domains/network.md](../../network.md#check-the-probes-acceptance-criteria).

## Control

### Deploy progress ([#225](https://github.com/JSisques/homelab/issues/225))

The agent of v0.4.0 ran its own deploy (`deploy-agent: starting the agent of v0.4.0`), so it published from the first step.

- [x] While it was applied, the endpoint showed `deploy_in_progress 1`, `deploy_in_progress_version_info{version="v0.4.0"}` and the current step, which went from `host.yaml` to `base.yaml check`, `base.yaml` and `services.yaml`:

  ```bash
  curl -s http://192.168.0.201:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep '^deploy_in_progress'
  ```

- [x] Once deployed, `deploy_in_progress` is `0`, and `deploy_last_deploy_step_duration_seconds` has the 15 steps, from `checkout` to `health check`, which add up to 2688 seconds, the value of `deploy_last_deploy_duration_seconds`:

  ```bash
  curl -s http://192.168.0.201:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep -E '^deploy_(in_progress |last_deploy)'
  ```

Details: [domains/control.md](../../../features/deploy-agent/operations.md#deploy-progress).

### Deploy in progress row ([#227](https://github.com/JSisques/homelab/issues/227))

- [x] Once deployed, the row shows `Idle` and `Last deploy took 45 mins`, and `Steps` shows a line per step in the order they ran. Steps shorter than the 15-second scrape (`checkout`, `agent`, `tofu init`, `tofu plan`) may have no band.

Details: [domains/monitoring.md](../../observability.md#deploy-agent-dashboard).

### LXC each playbook has finished ([#226](https://github.com/JSisques/homelab/issues/226))

- [x] During `base.yaml`, the endpoint named each LXC and its state, and the done ones grew: `deploy_in_progress_hosts{state="done"}` went from 3 to 9 of 10:

  ```bash
  curl -s http://192.168.0.201:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep -E '^deploy_in_progress_host'
  ```
- [x] The `LXC` and `LXC of the playbook` panels show the same, and the LXC bands of `base.yaml` end at different times.
- [x] The agent's log has a `PLAY RECAP` per playbook, and no `[WARNING]` of the `deploy_progress` callback: `journalctl -u deploy-agent --since today | grep -E 'PLAY RECAP|deploy_progress'`.
- [x] Once deployed, no `deploy_in_progress_host` metric is left.

Details: [domains/control.md](../../../features/deploy-agent/operations.md#deploy-progress).

### Live log of the deploy ([#228](https://github.com/JSisques/homelab/issues/228))

- [x] The `Deploy errors` panel shows the `fatal` lines of the deploy (then the failing dry runs of [#296](https://github.com/JSisques/homelab/issues/296)) and the `not deployed` lines of the failed attempts, with no `Invoked with` line.

Details: [domains/monitoring.md](../../observability.md#deploy-agent-dashboard).

## Monitoring

### Deploy alerts ([#229](https://github.com/JSisques/homelab/issues/229))

- [x] `DeployTakingTooLong` is loaded, healthy and inactive, and stayed inactive during the 45-minute deploy. `DeployFailed` fired for the failed attempts of 19:20 and 19:25.

Details, with the commands: [domains/monitoring.md](../../observability.md#check-the-deploy-alerts-acceptance-criteria).

### Checks panel shows only the service name ([#198](https://github.com/JSisques/homelab/issues/198))

- [x] Stopping the blackbox exporter for 2 minutes turned every box of Checks red, and starting it turned them green again, with the red stretch in Check history; `ProbeFailed` stayed pending and went inactive.

Details, with the commands: [domains/monitoring.md](../../observability.md#check-the-availability-dashboard-acceptance-criteria).

### Availability table ([#199](https://github.com/JSisques/homelab/issues/199))

- [x] The Availability panel is a table that lists every check with its availability and downtime, legible at the default panel size.
- [x] After stopping the blackbox exporter for about 2 minutes, every row shows a downtime of `00:02:00`, and the query of the downtime returns `120` for every check. The availability showed 87-89 % instead of 99.86 % only because the checks had been renamed that evening, so the 24 hours held about 20 minutes of each named series.

Details, with the commands: [domains/monitoring.md](../../observability.md#check-the-availability-dashboard-acceptance-criteria).

### Response time panel readable ([#200](https://github.com/JSisques/homelab/issues/200))

- [x] Its Y axis is logarithmic, from `100 µs` to `10 s`, and the usual response times stay distinguishable next to spikes of seconds.

Details: [domains/monitoring.md](../../observability.md#availability-dashboard).

### Pilot repositories merges alert ([#235](https://github.com/JSisques/homelab/issues/235))

- [x] The timer is active on the monitoring LXC, `pilot_merges_last_success_timestamp_seconds` of the `monitoring` instance is about 2 minutes old, and `PilotMergeCheckStale` is inactive:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- systemctl list-timers pilot-merges-metrics.timer'
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=pilot_merges_last_success_timestamp_seconds{job="alloy", instance="monitoring"}' | jq -r '.data.result[].value[1]'
  # an epoch of the last few minutes
  ```

- [x] There is no `pilot_merges_non_owner_push_timestamp_seconds` sample, and `PilotMainMergedByNonOwner` is inactive.
- [x] With the timer stopped at 20:17, `PilotMergeCheckStale` fired at 20:55, about 40 minutes later (the 30 minutes of threshold plus the 10 minutes of `for`); started again at 20:56, it resolved at the next run. The owner confirmed both on Telegram:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- systemctl stop pilot-merges-metrics.timer'
  # Telegram: PilotMergeCheckStale, after about 40 minutes
  ssh root@192.168.0.200 'pct exec 202 -- systemctl start pilot-merges-metrics.timer'
  # Telegram: the resolution, at the next run (every 5 minutes)
  ```

Details: [domains/monitoring.md](../../observability.md#pilot-repositories-alerts).

### Every target and container

- [x] Every Prometheus target is up (27), each LXC has its Alloy, the three new ones (`tailscale`, `wireguard`, `traefik`) included, and no container is unhealthy.
