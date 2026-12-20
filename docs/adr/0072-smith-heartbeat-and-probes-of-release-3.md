---
title: "ADR-0072: smith's heartbeat is a file its daemon beats and a root timer publishes, and the blackbox exporter resolves names with AdGuard Home"
owner: TBD
sources:
  - TBD
verified: 7ce0f88
status: current
---
# ADR-0072: smith's heartbeat is a file its daemon beats and a root timer publishes, and the blackbox exporter resolves names with AdGuard Home

- **Status:** Accepted
- **Date:** 2026-12-03
- **Extends:** [ADR-0047](0047-monitoring-stack.md), which checks services from the outside with the blackbox exporter, and [ADR-0049](0049-container-state-as-a-textfile-metric.md), whose pattern, a root process writing a textfile Alloy serves, it reuses

## Decision

| Topic | Decision |
|-------|----------|
| What beats | `smith-daemon` moves the modification time of `/var/lib/smith-daemon/heartbeat` forward after every poll that ends, and **every minute while a run of the work container lasts**. A poll that fails, such as GitHub or the egress proxy down, does not beat. A poll paused by an exhausted quota does |
| Who publishes | `smith-heartbeat.timer`, every minute, runs `/usr/local/sbin/smith-heartbeat` as `root`, which writes the file's time as `smith_heartbeat_timestamp_seconds` to `smith.prom` in the Alloy textfile directory, through a temporary file it renames. Before the first beat it removes `smith.prom`. Installed by the `smith_daemon` role |
| Alert | `SmithHeartbeatStale`: the heartbeat is older than 15 minutes, or missing |
| Name resolution of the checks | The blackbox exporter container uses the two AdGuard Home replicas as its DNS servers (`dns:` in `compose.yaml`), so `https://engram.homelab.jsisques.net/health` is probed by the name, as the LAN's clients reach it |
| Certificate alert | `CertificateExpiringSoon`: a certificate of an `http_2xx` check, the checks whose certificate is verified, with less than 14 days left |

## Context

Release 3 adds Engram Cloud, the AdGuard Home replicas, the egress proxy and smith ([ADR-0059](0059-release-3-builds-only-the-network-pieces-ai-needs.md)); #155 asks to know when any of them stops working.

A run of the work container blocks the daemon's loop for up to 2 hours ([ADR-0070](0070-smith-runs-the-work-container-and-works-its-pull-requests.md)), far longer than the 15 minutes of the alert. A heartbeat written only by polls would fire on every long run. The daemon runs as `smith-daemon`, and the textfile directory is writable only by `root` ([platform.md](../architecture/deployment.md#grafana-alloy)).

Every LXC inherits the router as its DNS server, which does not resolve names under `homelab.jsisques.net` ([network.md](../operations/network.md)).

## Consequences

- An alert means the daemon is stopped, hangs outside a run, or cannot reach GitHub for 15 minutes: never that it is busy. A run that hangs is bounded by its own 2-hour timeout, not by this alert.
- Alloy still writes nothing and reads nothing of the daemon's state; the daemon's own user never writes outside `/var/lib/smith-daemon`.
- A second small script and timer to maintain, in the `smith_daemon` role.
- With both AdGuard Home replicas down, the Engram check fails too, as it does for every client of the LAN; each replica has its own check, which names the cause.
- Prometheus, Grafana and the Proxmox host keep being probed by address, so they do not depend on AdGuard Home.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| The time of the last poll only, as #155 words it | Fires on every run longer than 15 minutes |
| Alerting after the 2-hour run timeout plus a margin | A daemon stopped while idle would go unseen for over 2 hours |
| A thread that beats on its own clock | Beats while the loop hangs, so it hides the failure the alert is for |
| Giving `smith-daemon` write access to the textfile directory | Opens `/var/lib/alloy` to another user, against the rule that only `root` writes there |
| `extra_hosts` for `engram.homelab.jsisques.net` in the blackbox container | Probes an address written in Git, not the name the LAN resolves, so a lost DNS record would go unseen by the Engram check |
