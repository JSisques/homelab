# Monitoring

The LXC where Prometheus, Alertmanager, Grafana, Loki and the blackbox exporter run ([ADR-0047](../decisions/0047-monitoring-stack.md)). Grafana Alloy, in every LXC and on the host, is the only collector ([Grafana Alloy](platform.md#grafana-alloy)). This document covers what is built so far: the LXC, still without services.

## Monitoring LXC

Defined in [`monitoring/lxc.yaml`](../../monitoring/lxc.yaml) and created, like every LXC, by the [LXC base module](platform.md#lxc-base-module) ([ADR-0025](../decisions/0025-lxc-definitions-in-domain-inventories.md)). The deploy agent creates it with the first release that contains it, and configures it like every LXC: Docker, the `journald` log driver and Alloy ([Release apply](control.md#release-apply)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Name | `monitoring`, so its OpenTofu address is `module.lxc["monitoring"]` | |
| Address, VMID | `192.168.0.202`, CT `202` | [ADR-0022](../decisions/0022-ip-addressing-plan.md) |
| CPU, memory | 2 cores, 4096 MiB, shared by every service, each with its own limits in Docker Compose ([ADR-0002](../decisions/0002-lxc-grouping-rule.md)) | [ADR-0047](../decisions/0047-monitoring-stack.md) |
| Disk | 32 GB, for 30 days of metrics and logs. Raised in `monitoring/lxc.yaml` if it is not enough; it cannot shrink ([ADR-0051](../decisions/0051-plan-guard-refuses-a-disk-shrink.md)) | [ADR-0047](../decisions/0047-monitoring-stack.md) |
| Tags | `lxc`, `monitoring` ([container settings](platform.md#container-settings)) | |
| Secrets | None yet. The Healthchecks.io ping URL arrives with Alertmanager ([ADR-0034](../decisions/0034-per-lxc-secrets.md)) | |
| Alloy endpoint | `http://192.168.0.202:12345/api/v0/component/prometheus.exporter.unix.system/metrics`: the system metrics of the LXC | [Grafana Alloy](platform.md#grafana-alloy) |

The `monitoring_lxc` run of the `OpenTofu` CI check fails if `monitoring/lxc.yaml` stops defining `monitoring` at `192.168.0.202`, CT `202`, with 2 cores, 4096 MiB and 32 GB.

### Check the acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

```bash
ssh root@192.168.0.200 'pct config 202' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
# hostname: monitoring, cores: 2, memory: 4096, rootfs: ...,size=32G, net0: ...ip=192.168.0.202/24..., tags: lxc;monitoring
curl -fs http://192.168.0.202:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep '^node_load1'
# node_load1 and a value
```

To create it by hand before a release, run [the LXC base module checks](platform.md#check-the-acceptance-criteria) and [Configure every LXC](platform.md#configure-every-lxc), with the `.env` loaded.
