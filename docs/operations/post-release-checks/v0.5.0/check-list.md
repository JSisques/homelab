---
title: "Post-release checks: v0.5.0"
owner: TBD
sources:
  - TBD
verified: aa7097e
status: current
---
# Post-release checks: v0.5.0

Checks of v0.5.0, run on the server on 2026-12-22 and archived when they left the live list. v0.5.0 is a tag on `aa7097e`; it carries [#309](https://github.com/JSisques/homelab/pull/309), [#310](https://github.com/JSisques/homelab/pull/310), [#312](https://github.com/JSisques/homelab/pull/312) for [#305](https://github.com/JSisques/homelab/issues/305), [#314](https://github.com/JSisques/homelab/pull/314) for [#313](https://github.com/JSisques/homelab/issues/313), and the docs of [#306](https://github.com/JSisques/homelab/pull/306). #309 (the owner's phone WireGuard peer) and #310 (the Engram owner token) shipped with no post-release item.

v0.5.0 deployed on 2026-12-22 at 18:55 (Europe/Madrid), in 40 minutes, with `deploy_last_exit_code` 0 and all 11 hosts done, none failed. The checks ran on 2026-12-22 from the LAN with read-only HTTP calls: Prometheus at `http://192.168.0.202:9090`, and the homepage API at `https://homelab.jsisques.net`. Every ticked item passed. The items that stayed open, narrowed, are in [post-release-checks.md](../../post-release-checks.md).

Run every command from any machine on the LAN or the VPN. First, confirm the release is deployed:

```bash
ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service -n 20 -o cat'   # ends with: deploy-agent: v0.5.0 deployed
ssh root@192.168.0.200 'pct exec 201 -- cat /var/lib/deploy-agent/deployed-version'       # v0.5.0
```

## Network

### Homepage as a start page ([#305](https://github.com/JSisques/homelab/issues/305))

- [x] The page shows the services in their categories, each with its title, icon, description and green dot: `/api/services` returned the seven routes in the four groups (Monitoring, Network, Platform and AI), in the order of `network/lxc.yaml`, each with its icon, its description and its siteMonitor, and `/api/siteMonitor?groupName=…&serviceName=…` answered `{"status":200}` for all seven.
- [x] The widgets show live data, none with an error, and the `traefik` LXC declares no secret for them: the Prometheus widget shows 27 targets up, Alertmanager firing 1 (`Watchdog`) and pending 0, the Proxmox widget returned CPU, memory, disk and uptime, and the resources widget answered cpu, memory and disk `200`. `git show v0.5.0:network/lxc.yaml` lists only `CLOUDFLARE_DNS_API_TOKEN` under the traefik secrets.
- [x] Each Grafana dashboard has a link that opens it: Availability, Deploy agent and LXC overview each link to `grafana.homelab.jsisques.net/d/<uid>`, one per JSON of `monitoring/monitoring/grafana/dashboards` at v0.5.0. The other half of the item, a dashboard added to the folder appears after one deploy with nothing else edited, stayed open in [post-release-checks.md](../../post-release-checks.md).
- [x] With the page open in a browser for 5 minutes, `services-homepage-1` does not restart: 10 rounds every 30 s of page, widget and siteMonitor, all `200`; `container_restart_count{instance="traefik",name="services-homepage-1"}` 0 before and after, its `changes(...[6m])` 0, and `min_over_time(probe_success{service="Homepage"}[6m])` 1.

Details, with the commands: [domains/network.md](../../network.md#check-the-homepage-acceptance-criteria).

## Monitoring

### Check history readable ([#313](https://github.com/JSisques/homelab/issues/313))

- [x] No `Value 1` row and no row named after a route's hostname: all 15 series carry `service`, and no `probe_success` without `service` over 24 h. No rename happened in the last 24 hours, so the rename case was not exercised. The two visual items, the 15 legible rows and a red stretch on its own row, stayed open in [post-release-checks.md](../../post-release-checks.md).

Details, with the commands: [domains/monitoring.md](../../observability.md#check-the-availability-dashboard-acceptance-criteria).