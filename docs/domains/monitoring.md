# Monitoring

The LXC where Prometheus, Alertmanager, Grafana, Loki and the blackbox exporter run ([ADR-0047](../decisions/0047-monitoring-stack.md)). Grafana Alloy, in every LXC and on the host, is the only collector ([Grafana Alloy](platform.md#grafana-alloy)). This document covers what is built so far: the LXC, Prometheus and Loki.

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

## Prometheus

Collects the metrics of every LXC and of the Proxmox host by scraping their Grafana Alloy endpoint ([ADR-0047](../decisions/0047-monitoring-stack.md)). It runs in the Compose project of the `monitoring` LXC, [`monitoring/monitoring/compose.yaml`](../../monitoring/monitoring/compose.yaml), which the deploy agent deploys like every domain's services ([Domain services](platform.md#domain-services)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Image | `prom/prometheus`, pinned in `compose.yaml`, where Renovate updates it | [ADR-0048](../decisions/0048-one-playbook-deploys-every-domain-compose-project.md) |
| CPU, memory | 1 core and 1024 MiB, out of the 2 cores and 4096 MiB of the LXC. The rest is left for Alertmanager, Grafana, Loki and the blackbox exporter | [ADR-0002](../decisions/0002-lxc-grouping-rule.md) |
| Restart | `unless-stopped` | [ADR-0052](../decisions/0052-every-compose-service-restarts-unless-stopped.md) |
| Retention | 30 days (`--storage.tsdb.retention.time=30d`), in the named volume `services_prometheus-data` on the disk of the LXC. No backup | [ADR-0047](../decisions/0047-monitoring-stack.md) |
| Web interface and API | `http://192.168.0.202:9090`, with no authentication. Reachable only from the LAN and the VPN | [ADR-0010](../decisions/0010-vpn-only-access.md) |
| Scrape interval | 15 seconds | |
| Configuration | [`monitoring/monitoring/prometheus/prometheus.yaml.j2`](../../monitoring/monitoring/prometheus/prometheus.yaml.j2), rendered with every `<domain>/lxc.yaml` at each deploy. The whole folder is mounted at `/etc/prometheus`, so a change to it recreates the container ([Domain services](platform.md#domain-services)) | [ADR-0048](../decisions/0048-one-playbook-deploys-every-domain-compose-project.md) |

### Scrape targets

One job, `alloy`, with the path of the Alloy endpoint, `/api/v0/component/prometheus.exporter.unix.system/metrics`, on port `12345` ([Grafana Alloy](platform.md#grafana-alloy)). Its targets are:

| Target | `instance` label |
|--------|------------------|
| `192.168.0.200:12345`, the Proxmox host | `host` |
| `<ip>:12345` of every LXC in every `<domain>/lxc.yaml` | The LXC's name, such as `control` or `monitoring` |

A new LXC needs no change here: the next deploy renders the template with its inventory, and Prometheus scrapes it. The `Prometheus config` CI check renders the template the same way and fails the pull request if `promtool check config` rejects the result ([CI checks](../repository.md#ci-checks)). Every metric an LXC or the host writes to its textfile directory is in the same job, such as `deploy_last_exit_code{instance="control"}` ([Metrics](control.md#metrics)) and `host_reboot_required{instance="host"}`.

### Check the Prometheus acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

```bash
# Every LXC and the host: up
curl -fs http://192.168.0.202:9090/api/v1/targets | jq -r '.data.activeTargets[] | "\(.labels.instance) \(.health)"'
# host up, control up, monitoring up

# The deploy agent's last exit status
curl -fs 'http://192.168.0.202:9090/api/v1/query?query=deploy_last_exit_code' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
# control 0

# Retention
curl -fs http://192.168.0.202:9090/api/v1/status/runtimeinfo | jq -r .data.storageRetention
# 30d

# Limits and restart policy
ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-prometheus-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
# 1000000000 1073741824 unless-stopped
```

## Loki

Stores the logs of every LXC and of the Proxmox host, which Grafana Alloy reads from the journal and pushes to it ([ADR-0047](../decisions/0047-monitoring-stack.md)). It runs in the Compose project of the `monitoring` LXC, [`monitoring/monitoring/compose.yaml`](../../monitoring/monitoring/compose.yaml), which the deploy agent deploys like every domain's services ([Domain services](platform.md#domain-services)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Image | `grafana/loki`, pinned in `compose.yaml`, where Renovate updates it | [ADR-0048](../decisions/0048-one-playbook-deploys-every-domain-compose-project.md) |
| CPU, memory | 0.5 cores and 1024 MiB, out of the 2 cores and 4096 MiB of the LXC. The rest is left for Prometheus, Alertmanager, Grafana and the blackbox exporter | [ADR-0002](../decisions/0002-lxc-grouping-rule.md) |
| Restart | `unless-stopped` | [ADR-0052](../decisions/0052-every-compose-service-restarts-unless-stopped.md) |
| Mode | One process with every component, and one tenant: `auth_enabled: false`, so a push or a query needs no `X-Scope-OrgID` header | |
| Storage | Chunks and a TSDB index on the filesystem, in the named volume `services_loki-data` on the disk of the LXC. No backup | [ADR-0047](../decisions/0047-monitoring-stack.md) |
| Retention | 30 days (`limits_config.retention_period: 30d`). The compactor deletes older logs, and only because `compactor.retention_enabled` is `true`: without it, `retention_period` deletes nothing | [ADR-0047](../decisions/0047-monitoring-stack.md) |
| Push and query API | `http://192.168.0.202:3100`, with no authentication. Reachable only from the LAN and the VPN. Pushes go to `/loki/api/v1/push` | [ADR-0010](../decisions/0010-vpn-only-access.md) |
| Configuration | [`monitoring/monitoring/loki/loki.yaml`](../../monitoring/monitoring/loki/loki.yaml). The whole folder is mounted at `/etc/loki`, so a change to it recreates the container ([Domain services](platform.md#domain-services)) | [ADR-0048](../decisions/0048-one-playbook-deploys-every-domain-compose-project.md) |

The `Loki config` CI check fails the pull request if `loki -verify-config`, from the pinned image, rejects the configuration ([CI checks](../repository.md#ci-checks)).

### Check the Loki acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

```bash
# A push from the LAN is accepted, and can be read back
curl -s -o /dev/null -w '%{http_code}\n' -H 'Content-Type: application/json' -X POST http://192.168.0.202:3100/loki/api/v1/push \
  --data "{\"streams\":[{\"stream\":{\"job\":\"check\"},\"values\":[[\"$(date +%s%N)\",\"hello loki\"]]}]}"
# 204
curl -fsG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={job="check"}' | jq -r '.data.result[].values[][1]'
# hello loki

# Retention: the compactor deletes logs older than 30 days
curl -fs http://192.168.0.202:3100/config | yq '.compactor.retention_enabled, .limits_config.retention_period'
# true, 30d

# Limits and restart policy
ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-loki-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
# 500000000 1073741824 unless-stopped
```
