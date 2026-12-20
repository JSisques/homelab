---
title: "Post-release checks: v0.4.1"
owner: TBD
sources:
  - TBD
verified: 7ce0f88
status: current
---
# Post-release checks: v0.4.1

Checks of the fixes that shipped in v0.4.1 and of the items of [v0.4.0](../v0.4.0/check-list.md) that needed them or a second deploy, run on the server on 2026-12-15 and archived when they left the live list. v0.4.1 deployed at 22:53, in 38 minutes, with no `fatal` line, its dry runs included. Every ticked item passed. Unticked items stayed in [post-release-checks.md](../../post-release-checks.md).

The fixes: [#297](https://github.com/JSisques/homelab/pull/297) for [#296](https://github.com/JSisques/homelab/issues/296), [#302](https://github.com/JSisques/homelab/pull/302) for [#301](https://github.com/JSisques/homelab/issues/301), [#303](https://github.com/JSisques/homelab/pull/303) for [#300](https://github.com/JSisques/homelab/issues/300), [#304](https://github.com/JSisques/homelab/pull/304) for [#299](https://github.com/JSisques/homelab/issues/299).

Run every command from any machine on the LAN or the VPN. First, confirm the release is deployed:

```bash
ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service -n 20 -o cat'   # ends with: deploy-agent: v0.4.1 deployed
ssh root@192.168.0.200 'pct exec 201 -- cat /var/lib/deploy-agent/deployed-version'       # v0.4.1
```

## Platform

### Dry runs read the state they parse ([#296](https://github.com/JSisques/homelab/issues/296))

- [x] The agent's log of the deploy has no `fatal`, no `[ERROR]` and no `exited with status 2; it does not block` line: the dry runs of `host.yaml` and of `base.yaml`, `smith` included, reach the end.

## Network

### Tailscale policy and split DNS ([#205](https://github.com/JSisques/homelab/issues/205))

- [x] The policy of the tailnet, read from the API, is the one in `network/tailscale/policy.json`: one grant, the owner to `192.168.0.0/24` on every port; `tag:subnet-router` owned only by the owner; `192.168.0.0/23` and `192.168.0.0/24` approved by that tag. The split DNS resolves `homelab.jsisques.net` with `192.168.0.203` and `192.168.0.204`. The deploy updated `tailscale_acl.policy` in place, with no 412.

Details: [domains/network.md](../../network.md#check-the-tailnet-acceptance-criteria).

### Tailscale subnet router ([#206](https://github.com/JSisques/homelab/issues/206))

- [x] The route `192.168.0.0/23` is approved without touching the admin console: the `tailscale` node, tagged `tag:subnet-router`, has it in both `advertisedRoutes` and `enabledRoutes`.
- [x] The redeploy of v0.4.1 left the node logged in, with the same Tailscale IP, `100.64.151.106`, and so did a stop and start of `tailscaled`.

Details, with the commands: [domains/network.md](../../network.md#check-the-subnet-router-acceptance-criteria).

### Home devices reach the LAN directly ([#300](https://github.com/JSisques/homelab/issues/300))

- [x] On the owner's Windows PC, on the home Wi-Fi with Tailscale on and "Use Tailscale subnets" on, `Find-NetRoute -RemoteIPAddress 192.168.0.200` goes through `Wi-Fi`, `192.168.0.0/24`, while Tailscale holds `192.168.0.0/23`. With `tailscaled` stopped in LXC 208 for 25 seconds, its SSH session to `192.168.0.200` stayed open.

Details, with the commands: [domains/network.md](../../network.md#check-the-subnet-router-acceptance-criteria).

### Homepage ([#214](https://github.com/JSisques/homelab/issues/214))

- [x] `https://homelab.jsisques.net` answers `200` with the certificate verified, `/api/services` lists exactly the seven routes with `homepage: true`, and opened in a browser it shows the seven names, each with a green dot. Kept open for minutes, `services-homepage-1` did not restart and logged no `Failed to initialize required config` ([#301](https://github.com/JSisques/homelab/issues/301)).

Details, with the commands: [domains/network.md](../../network.md#check-the-homepage-acceptance-criteria).

### Probes of the shared Traefik ([#215](https://github.com/JSisques/homelab/issues/215))

- [x] Every probe is up with the title of its route: `AdGuard primary web`, `AdGuard replica web`, `Alertmanager via Traefik`, `Grafana via Traefik`, `Prometheus via Traefik`, `Proxmox via Traefik` and `Homepage`, each `1`.

Details, with the commands: [domains/network.md](../../network.md#check-the-probes-acceptance-criteria).

## Control

### Deploy in progress row ([#227](https://github.com/JSisques/homelab/issues/227))

- [x] During the deploy, the `Deploy in progress` row showed `Deploying v0.4.1`, its start `22:15:02`, the elapsed time, the current step `host.yaml check`, the time that step took last time, an estimated end of `22:59:50` from the last deploy's 45 minutes, and the progress.

Details: [domains/monitoring.md](../../observability.md#deploy-agent-dashboard).

### Live log of the deploy ([#228](https://github.com/JSisques/homelab/issues/228))

- [x] During the deploy, the `Deploy log` panel showed the current `TASK` within seconds, newest first, with no `Invoked with` line, and `Deploy errors` stayed empty.

Details: [domains/monitoring.md](../../observability.md#deploy-agent-dashboard).

## Monitoring

### Deploy taking too long alert ([#229](https://github.com/JSisques/homelab/issues/229))

- [x] `DeployTakingTooLong` stayed inactive during the 38-minute deploy of v0.4.1, the deploy after the one that added it.

Details, with the commands: [domains/monitoring.md](../../observability.md#check-the-deploy-alerts-acceptance-criteria).

### Availability checks named after their services ([#197](https://github.com/JSisques/homelab/issues/197), [#299](https://github.com/JSisques/homelab/issues/299))

- [x] `max by (service) (probe_success{job="blackbox"})` returns one series per check, each with a readable name and every one `1`: the eight of #197 and the seven of the routes and the homepage. Checks, Check history, Availability and Response time list them in the same order. The series named after the routes' hostnames, from v0.4.0, stay in the 24-hour views until they age out.

Details, with the commands: [domains/monitoring.md](../../observability.md#check-the-service-names-acceptance-criteria).

### Checks panel shows only the service name ([#198](https://github.com/JSisques/homelab/issues/198))

- [x] Every box of Checks shows the name of its check, legible at the default size, in green, with no `Up` or `Down` text: 15 boxes in two rows.

Details, with the commands: [domains/monitoring.md](../../observability.md#check-the-availability-dashboard-acceptance-criteria).

### Grafana stopped

- [x] With `services-grafana-1` stopped, `ProbeFailed` fired for `Grafana` and `Grafana via Traefik`, and `ContainerDown` for the container; started again, they resolved. Traefik answers a stopped backend `504` after its 30-second dial timeout, not a quick `502`, so homepage's monitor reported `{"status":504,"latency":30001}`.
