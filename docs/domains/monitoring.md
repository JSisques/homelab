# Monitoring

The LXC where Prometheus, Alertmanager, Grafana, Loki and the blackbox exporter run ([ADR-0047](../decisions/0047-monitoring-stack.md)). Grafana Alloy, in every LXC and on the host, is the only collector ([Grafana Alloy](platform.md#grafana-alloy)). This document covers what is built so far: the LXC, Prometheus, Loki and Alertmanager.

## Monitoring LXC

Defined in [`monitoring/lxc.yaml`](../../monitoring/lxc.yaml) and created, like every LXC, by the [LXC base module](platform.md#lxc-base-module) ([ADR-0025](../decisions/0025-lxc-definitions-in-domain-inventories.md)). The deploy agent creates it with the first release that contains it, and configures it like every LXC: Docker, the `journald` log driver and Alloy ([Release apply](control.md#release-apply)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Name | `monitoring`, so its OpenTofu address is `module.lxc["monitoring"]` | |
| Address, VMID | `192.168.0.202`, CT `202` | [ADR-0022](../decisions/0022-ip-addressing-plan.md) |
| CPU, memory | 2 cores, 4096 MiB, shared by every service, each with its own limits in Docker Compose ([ADR-0002](../decisions/0002-lxc-grouping-rule.md)) | [ADR-0047](../decisions/0047-monitoring-stack.md) |
| Disk | 32 GB, for 30 days of metrics and logs. Raised in `monitoring/lxc.yaml` if it is not enough; it cannot shrink ([ADR-0051](../decisions/0051-plan-guard-refuses-a-disk-shrink.md)) | [ADR-0047](../decisions/0047-monitoring-stack.md) |
| Tags | `lxc`, `monitoring` ([container settings](platform.md#container-settings)) | |
| Secrets | `ALERTMANAGER_TELEGRAM_BOT_TOKEN` and `ALERTMANAGER_TELEGRAM_CHAT_ID`, read by [Alertmanager](#alertmanager). The Healthchecks.io ping URL arrives with the dead man's switch | [ADR-0034](../decisions/0034-per-lxc-secrets.md) |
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
| Alerts | Sent to [Alertmanager](#alertmanager), at `alertmanager:9093`, its service name in the same Compose project | [ADR-0047](../decisions/0047-monitoring-stack.md) |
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
| Sources | The systemd journal of every LXC and of the host, container logs included, pushed by their Alloy. Each stream has `instance`, the LXC's name or `host`, `unit`, the systemd unit, and, on container logs, `container` ([Grafana Alloy](platform.md#grafana-alloy)) | [ADR-0047](../decisions/0047-monitoring-stack.md) |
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

# The journal of every LXC and of the host arrives, labelled by instance
curl -fsG http://192.168.0.202:3100/loki/api/v1/label/instance/values | jq -r '.data[]'
# control, host, monitoring

# The deploy agent's logs, filtered by LXC and unit
curl -fsG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="control", unit="deploy-agent.service"}' | jq -r '.data.result[].values[][1]' | head -3
# deploy-agent: vX.Y.Z is already deployed, nothing to do

# A container's logs, filtered by LXC and container
curl -fsG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="monitoring", container="services-loki-1"}' | jq -r '.data.result[].values[][1]' | head -3
# Loki's own log lines

# Alloy has no access to the Docker socket: in every LXC
ssh root@192.168.0.200 'pct exec 202 -- id alloy'
# groups=...(alloy),...(adm),...(systemd-journal): no docker
ssh root@192.168.0.200 'pct exec 202 -- runuser -u alloy -- test -w /var/run/docker.sock; echo $?'
# 1

# Limits and restart policy
ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-loki-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
# 500000000 1073741824 unless-stopped
```

## Alertmanager

Receives the alerts of Prometheus and sends every one to the owner on Telegram, and its resolution too ([ADR-0005](../decisions/0005-deploy-observability.md), [ADR-0047](../decisions/0047-monitoring-stack.md)). It runs in the same Compose project as Prometheus.

| Setting | Value | Decided by |
|---------|-------|------------|
| Image | `prom/alertmanager`, pinned in `compose.yaml`, where Renovate updates it | [ADR-0048](../decisions/0048-one-playbook-deploys-every-domain-compose-project.md) |
| CPU, memory | 0.25 cores and 128 MiB, out of the 2 cores and 4096 MiB of the LXC | [ADR-0002](../decisions/0002-lxc-grouping-rule.md) |
| Restart | `unless-stopped` | [ADR-0052](../decisions/0052-every-compose-service-restarts-unless-stopped.md) |
| Web interface and API | `http://192.168.0.202:9093`, with no authentication. Reachable only from the LAN and the VPN | [ADR-0010](../decisions/0010-vpn-only-access.md) |
| Cluster | None: a single Alertmanager, started with `--cluster.listen-address=` | [ADR-0047](../decisions/0047-monitoring-stack.md) |
| State | Silences and the notification log, in the named volume `services_alertmanager-data`. No backup | [ADR-0047](../decisions/0047-monitoring-stack.md) |
| Configuration | [`monitoring/monitoring/alertmanager/alertmanager.yaml`](../../monitoring/monitoring/alertmanager/alertmanager.yaml). The whole folder is mounted at `/etc/alertmanager`, so a change to it recreates the container ([Domain services](platform.md#domain-services)). The `Alertmanager config` CI check fails the pull request if `amtool check-config` rejects it ([CI checks](../repository.md#ci-checks)) | [ADR-0048](../decisions/0048-one-playbook-deploys-every-domain-compose-project.md) |

### Routing

One receiver, `telegram`, for every alert. Alerts are grouped by `alertname` and `instance`, with the default timings of Alertmanager:

| Timing | Value | Effect |
|--------|-------|--------|
| `group_wait` | 30 seconds | The first message of a new group |
| `group_interval` | 5 minutes | A new alert in a group, or a resolution, waits up to this long |
| `repeat_interval` | 4 hours | An alert still firing is sent again |

### Telegram

`send_resolved` is on, so a resolved alert sends a second message. The bot token and the chat ID are secrets of the `monitoring` LXC ([ADR-0034](../decisions/0034-per-lxc-secrets.md)), declared in [`monitoring/lxc.yaml`](../../monitoring/lxc.yaml):

| `.env` key | Value |
|------------|-------|
| `ALERTMANAGER_TELEGRAM_BOT_TOKEN` | The token of a bot created with [@BotFather](https://t.me/BotFather) |
| `ALERTMANAGER_TELEGRAM_CHAT_ID` | The ID of the owner's chat with that bot. Send the bot any message, then read `message.chat.id` from `https://api.telegram.org/bot<token>/getUpdates` |

The deploy writes both to `/opt/services/.secrets`, and Compose passes them to the container as environment variables. Alertmanager reads a token and a chat ID only from its configuration or from files, so the entrypoint in `compose.yaml` writes them to `/run/telegram/`, a `tmpfs` owned by the `nobody` user Alertmanager runs as, with mode `0600`, removes them from its environment, and starts Alertmanager. Only those files are on a `tmpfs`: the values are also in `/opt/services/.secrets` (`0600`, `root`) and in the container's configuration (`docker inspect`), both readable only by `root` in the LXC, as for every secret of an LXC.

Both keys must be in the `.env` of the control LXC, `/etc/deploy-agent/.env`, before the deploy of the release that adds Alertmanager: a missing one fails the deploy ([Secrets of an LXC](platform.md#secrets-of-an-lxc)). Add them to your `.env` and to its backup ([ADR-0006](../decisions/0006-secrets-management.md)), then to the copy in the LXC, by editing it or by running the agent playbook again ([Install the agent](control.md#install-the-agent)). Check the pair first: `curl -s "https://api.telegram.org/bot<token>/sendMessage" -d chat_id=<chat ID> -d text=test` returns `"ok":true` and the message arrives.

### Check the Alertmanager acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

```bash
# Prometheus sends its alerts to Alertmanager
curl -fs http://192.168.0.202:9090/api/v1/alertmanagers | jq -r '.data.activeAlertmanagers[].url'
# http://alertmanager:9093/api/v2/alerts

# A test alert reaches the owner on Telegram within 30 seconds
curl -fsS -X POST -H 'Content-Type: application/json' http://192.168.0.202:9093/api/v2/alerts \
  -d '[{"labels":{"alertname":"TelegramTest","instance":"test"}}]'

# Its resolution reaches the owner within 5 minutes. Send it only after the
# first message arrives: a resolution inside group_wait suppresses both
curl -fsS -X POST -H 'Content-Type: application/json' http://192.168.0.202:9093/api/v2/alerts \
  -d "[{\"labels\":{\"alertname\":\"TelegramTest\",\"instance\":\"test\"},\"endsAt\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\"}]"

# No failed notification
curl -fs http://192.168.0.202:9093/metrics | awk '/^alertmanager_notifications_failed_total\{integration="telegram"/ {s += $2} END {print s + 0}'
# 0

# Limits and restart policy
ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-alertmanager-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
# 250000000 134217728 unless-stopped
```
