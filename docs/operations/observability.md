---
title: Observability
owner: TBD
sources:
  - monitoring/**
  - platform/roles/alloy/**
verified: 4fbc7a3
status: current
---

# Observability


The LXC where Prometheus, Alertmanager, Grafana, Loki and the blackbox exporter run ([ADR-0047](../adr/0047-monitoring-stack.md)). Grafana Alloy, in every LXC and on the host, is the only collector ([Grafana Alloy](../architecture/deployment.md#grafana-alloy)). This document covers what is built so far: the LXC, Prometheus, Loki, Alertmanager, Grafana and its LXC overview, deploy agent, availability and hermes dashboards, the blackbox exporter, the deploy alerts, the disk alert, the hermes alerts, the host memory alert, the container alerts and the dead man's switch.

## Knowing that it works

The agent cannot be its own watcher, and nothing inside the house can report a power cut ([ADR-0005](../adr/0005-deploy-observability.md)).

```mermaid
flowchart LR
  AG["Deploy agent"] -- "deploy metrics" --> PR["Prometheus"]
  GH["Latest GitHub release"] -- "read every run" --> AG
  PR -- "deploy failed<br/>agent stale<br/>version drift" --> AM["Alertmanager"]
  AM --> TG["Telegram"]
  HL["Homelab"] -- "heartbeat,<br/>only while healthy" --> DMS["Dead man's switch<br/>outside the homelab"]
  DMS -- "heartbeats stopped" --> TG
```

| Failure | Detected by |
|---------|-------------|
| A deploy fails | The agent's metrics, scraped by Prometheus |
| The agent stops running | Prometheus: the agent's metric goes stale |
| The deployed version differs from the latest release | Prometheus: drift alert, comparing the latest release and the deployed version the agent publishes ([ADR-0054](../adr/0054-agent-publishes-the-latest-release-for-the-drift-alert.md)) |
| The whole homelab is down (power, internet, Proxmox) | External dead man's switch: heartbeats stop arriving |

## Monitoring LXC

Defined in [`monitoring/lxc.yaml`](../../monitoring/lxc.yaml) and created, like every LXC, by the [LXC base module](../architecture/deployment.md#lxc-base-module) ([ADR-0025](../adr/0025-lxc-definitions-in-domain-inventories.md)). The deploy agent creates it with the first release that contains it, and configures it like every LXC: Docker, the `journald` log driver and Alloy ([Release apply](../features/deploy-agent/operations.md#release-apply)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Name | `monitoring`, so its OpenTofu address is `module.lxc["monitoring"]` | |
| Address, VMID | `192.168.0.202`, CT `202` | [ADR-0022](../adr/0022-ip-addressing-plan.md) |
| CPU, memory | 2 cores, 4096 MiB, shared by every service, each with its own limits in Docker Compose ([ADR-0002](../adr/0002-lxc-grouping-rule.md)) | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Disk | 32 GB, for 30 days of metrics and logs. Raised in `monitoring/lxc.yaml` if it is not enough, which the [disk alert](observability.md#disk-alert) reports; it cannot shrink ([ADR-0051](../adr/0051-plan-guard-refuses-a-disk-shrink.md)) | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Tags | `lxc`, `monitoring` ([container settings](../architecture/deployment.md#container-settings)) | |
| Secrets | `ALERTMANAGER_TELEGRAM_BOT_TOKEN` and `ALERTMANAGER_TELEGRAM_CHAT_ID`, read by [Alertmanager](observability.md#alertmanager), and `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD`, read by [Grafana](observability.md#grafana), and `ALERTMANAGER_HEALTHCHECKS_PING_URL`, read by Alertmanager for the [dead man's switch](observability.md#dead-mans-switch) | [ADR-0034](../adr/0034-per-lxc-secrets.md) |
| Alloy endpoint | `http://192.168.0.202:12345/api/v0/component/prometheus.exporter.unix.system/metrics`: the system metrics of the LXC | [Grafana Alloy](../architecture/deployment.md#grafana-alloy) |

The `monitoring_lxc` run of the `OpenTofu` CI check fails if `monitoring/lxc.yaml` stops defining `monitoring` at `192.168.0.202`, CT `202`, with 2 cores, 4096 MiB and 32 GB.

### Check the acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
ssh root@192.168.0.200 'pct config 202' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
# hostname: monitoring, cores: 2, memory: 4096, rootfs: ...,size=32G, net0: ...ip=192.168.0.202/24..., tags: lxc;monitoring
curl -fs http://192.168.0.202:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep '^node_load1'
# node_load1 and a value
```

To create it by hand before a release, run [the LXC base module checks](deploy-and-rollback.md#check-the-acceptance-criteria) and [Configure every LXC](../architecture/deployment.md#configure-every-lxc), with the `.env` loaded.

## Prometheus

Collects the metrics of every LXC and of the Proxmox host by scraping their Grafana Alloy endpoint ([ADR-0047](../adr/0047-monitoring-stack.md)). It runs in the Compose project of the `monitoring` LXC, [`monitoring/monitoring/compose.yaml`](../../monitoring/monitoring/compose.yaml), which the deploy agent deploys like every domain's services ([Domain services](../architecture/deployment.md#domain-services)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Image | `prom/prometheus`, pinned in `compose.yaml`, where Renovate updates it | [ADR-0097](../adr/0097-one-playbook-deploys-every-domain-compose-project.md) |
| CPU, memory | 1 core and 1024 MiB, out of the 2 cores and 4096 MiB of the LXC. The rest is left for Alertmanager, Grafana, Loki and the blackbox exporter | [ADR-0002](../adr/0002-lxc-grouping-rule.md) |
| Restart | `unless-stopped` | [ADR-0052](../adr/0052-every-compose-service-restarts-unless-stopped.md) |
| Retention | 30 days (`--storage.tsdb.retention.time=30d`), in the named volume `services_prometheus-data` on the disk of the LXC. No backup | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Web interface and API | `http://192.168.0.202:9090`, with no authentication. Reachable only from the LAN and the VPN | [ADR-0010](../adr/0010-vpn-only-access.md) |
| Scrape interval | 15 seconds | |
| Alerts | Sent to [Alertmanager](observability.md#alertmanager), at `alertmanager:9093`, its service name in the same Compose project | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Alert rules | Every file in [`monitoring/monitoring/prometheus/rules/`](../../monitoring/monitoring/prometheus/rules), such as [`availability.yaml`](observability.md#availability-alert), [`deploy.yaml`](observability.md#deploy-alerts), [`disk.yaml`](observability.md#disk-alert) and [`containers.yaml`](observability.md#container-alerts). Their `promtool` unit tests are in [`monitoring/tests/`](../../monitoring/tests), which is not deployed | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Configuration | [`monitoring/monitoring/prometheus/prometheus.yaml.j2`](../../monitoring/monitoring/prometheus/prometheus.yaml.j2), rendered with every `<domain>/lxc.yaml` at each deploy. The whole folder is mounted at `/etc/prometheus`, so a change to it recreates the container ([Domain services](../architecture/deployment.md#domain-services)) | [ADR-0097](../adr/0097-one-playbook-deploys-every-domain-compose-project.md) |

### Scrape targets

Three jobs: `alloy`, below, `traefik`, the shared reverse proxy's metrics, and `blackbox`, the [availability checks](observability.md#blackbox-exporter). The `alloy` job has the path of the Alloy endpoint, `/api/v0/component/prometheus.exporter.unix.system/metrics`, on port `12345` ([Grafana Alloy](../architecture/deployment.md#grafana-alloy)). Its targets are:

| Target | `instance` label |
|--------|------------------|
| `192.168.0.200:12345`, the Proxmox host | `host` |
| `192.168.0.211:12345`, Proxmox Backup Server, the VM `pbs` ([storage](backups.md)) | `pbs` |
| `<ip>:12345` of every LXC in every `<domain>/lxc.yaml` | The LXC's name, such as `control` or `monitoring` |

A new LXC needs no change here: the next deploy renders the template with its inventory, and Prometheus scrapes it. The `Prometheus config` CI check renders the template the same way, with the rule files next to it, and fails the pull request if `promtool check config` rejects the result or a unit test of `promtool test rules` fails ([CI checks](repository.md#ci-checks)). Every metric an LXC or the host writes to its textfile directory is in the same job, such as `deploy_last_exit_code{instance="control"}` ([Metrics](../features/deploy-agent/operations.md#metrics)) and `host_reboot_required{instance="host"}`.

The `traefik` job scrapes the Prometheus metrics the shared Traefik serves on the `metrics` entry point, port `8080` ([Traefik](network.md#traefik), [#215](https://github.com/JSisques/homelab/issues/215)). Its target is:

| Target | `instance` label |
|--------|------------------|
| `192.168.0.210:8080`, the shared Traefik | `traefik` |

### Check the Prometheus acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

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

Stores the logs of every LXC and of the Proxmox host, which Grafana Alloy reads from the journal and pushes to it ([ADR-0047](../adr/0047-monitoring-stack.md)). It runs in the Compose project of the `monitoring` LXC, [`monitoring/monitoring/compose.yaml`](../../monitoring/monitoring/compose.yaml), which the deploy agent deploys like every domain's services ([Domain services](../architecture/deployment.md#domain-services)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Image | `grafana/loki`, pinned in `compose.yaml`, where Renovate updates it | [ADR-0097](../adr/0097-one-playbook-deploys-every-domain-compose-project.md) |
| CPU, memory | 0.5 cores and 1024 MiB, out of the 2 cores and 4096 MiB of the LXC. The rest is left for Prometheus, Alertmanager, Grafana and the blackbox exporter | [ADR-0002](../adr/0002-lxc-grouping-rule.md) |
| Restart | `unless-stopped` | [ADR-0052](../adr/0052-every-compose-service-restarts-unless-stopped.md) |
| Mode | One process with every component, and one tenant: `auth_enabled: false`, so a push or a query needs no `X-Scope-OrgID` header | |
| Storage | Chunks and a TSDB index on the filesystem, in the named volume `services_loki-data` on the disk of the LXC. No backup | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Retention | 30 days (`limits_config.retention_period: 30d`). The compactor deletes older logs, and only because `compactor.retention_enabled` is `true`: without it, `retention_period` deletes nothing | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Push and query API | `http://192.168.0.202:3100`, with no authentication. Reachable only from the LAN and the VPN. Pushes go to `/loki/api/v1/push` | [ADR-0010](../adr/0010-vpn-only-access.md) |
| Sources | The systemd journal of every LXC and of the host, container logs included, pushed by their Alloy. Each stream has `instance`, the LXC's name or `host`, `unit`, the systemd unit, and, on container logs, `container` ([Grafana Alloy](../architecture/deployment.md#grafana-alloy)) | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Configuration | [`monitoring/monitoring/loki/loki.yaml`](../../monitoring/monitoring/loki/loki.yaml). The whole folder is mounted at `/etc/loki`, so a change to it recreates the container ([Domain services](../architecture/deployment.md#domain-services)) | [ADR-0097](../adr/0097-one-playbook-deploys-every-domain-compose-project.md) |

The `Loki config` CI check fails the pull request if `loki -verify-config`, from the pinned image, rejects the configuration ([CI checks](repository.md#ci-checks)).

### Check the Loki acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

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

Receives the alerts of Prometheus and sends every one to the owner on Telegram, and its resolution too ([ADR-0005](../adr/0005-deploy-observability.md), [ADR-0047](../adr/0047-monitoring-stack.md)). It runs in the same Compose project as Prometheus.

| Setting | Value | Decided by |
|---------|-------|------------|
| Image | `prom/alertmanager`, pinned in `compose.yaml`, where Renovate updates it | [ADR-0097](../adr/0097-one-playbook-deploys-every-domain-compose-project.md) |
| CPU, memory | 0.25 cores and 128 MiB, out of the 2 cores and 4096 MiB of the LXC | [ADR-0002](../adr/0002-lxc-grouping-rule.md) |
| Restart | `unless-stopped` | [ADR-0052](../adr/0052-every-compose-service-restarts-unless-stopped.md) |
| Web interface and API | `http://192.168.0.202:9093`, with no authentication. Reachable only from the LAN and the VPN | [ADR-0010](../adr/0010-vpn-only-access.md) |
| Cluster | None: a single Alertmanager, started with `--cluster.listen-address=` | [ADR-0047](../adr/0047-monitoring-stack.md) |
| State | Silences and the notification log, in the named volume `services_alertmanager-data`. No backup | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Configuration | [`monitoring/monitoring/alertmanager/alertmanager.yaml`](../../monitoring/monitoring/alertmanager/alertmanager.yaml). The whole folder is mounted at `/etc/alertmanager`, so a change to it recreates the container ([Domain services](../architecture/deployment.md#domain-services)). The `Alertmanager config` CI check fails the pull request if `amtool check-config` rejects it ([CI checks](repository.md#ci-checks)) | [ADR-0097](../adr/0097-one-playbook-deploys-every-domain-compose-project.md) |

### Routing

Two receivers: `healthchecks`, only for `Watchdog`, the heartbeat of the [dead man's switch](observability.md#dead-mans-switch), and `telegram` for every other alert. Alerts are grouped by `alertname` and `instance`. Alerts to `telegram` use the default timings of Alertmanager:

| Timing | Value | Effect |
|--------|-------|--------|
| `group_wait` | 30 seconds | The first message of a new group |
| `group_interval` | 5 minutes | A new alert in a group, or a resolution, waits up to this long |
| `repeat_interval` | 4 hours | An alert still firing is sent again |

`Watchdog` has its own route, with the timings of the [heartbeat](observability.md#heartbeat). The `Alertmanager config` CI check fails the pull request if `Watchdog` does not go only to `healthchecks`, or another alert only to `telegram` ([CI checks](repository.md#ci-checks)).

### Telegram

`send_resolved` is on, so a resolved alert sends a second message. The bot token and the chat ID are secrets of the `monitoring` LXC ([ADR-0034](../adr/0034-per-lxc-secrets.md)), declared in [`monitoring/lxc.yaml`](../../monitoring/lxc.yaml):

| `.env` key | Value |
|------------|-------|
| `ALERTMANAGER_TELEGRAM_BOT_TOKEN` | The token of a bot created with [@BotFather](https://t.me/BotFather) |
| `ALERTMANAGER_TELEGRAM_CHAT_ID` | The ID of the owner's chat with that bot. Send the bot any message, then read `message.chat.id` from `https://api.telegram.org/bot<token>/getUpdates` |

The deploy writes both to `/opt/services/.secrets`, and Compose passes them to the container as environment variables. Alertmanager reads a token and a chat ID only from its configuration or from files, so the entrypoint in `compose.yaml` writes them to `/run/telegram/`, a `tmpfs` owned by the `nobody` user Alertmanager runs as, with mode `0600`, removes them from its environment, and starts Alertmanager. Only those files are on a `tmpfs`: the values are also in `/opt/services/.secrets` (`0600`, `root`) and in the container's configuration (`docker inspect`), both readable only by `root` in the LXC, as for every secret of an LXC.

Both keys must be in the `.env` of the control LXC, `/etc/deploy-agent/.env`, before the deploy of the release that adds Alertmanager: a missing one fails the deploy ([Secrets of an LXC](../security/data-classification.md#secrets-of-an-lxc)). Add them to your `.env` and to its backup ([ADR-0006](../adr/0006-secrets-management.md)), then to the copy in the LXC, by editing it or by running the agent playbook again ([Install the agent](../features/deploy-agent/operations.md#install-the-agent)). Check the pair first: `curl -s "https://api.telegram.org/bot<token>/sendMessage" -d chat_id=<chat ID> -d text=test` returns `"ok":true` and the message arrives.

### Check the Alertmanager acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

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

## Grafana

Shows the metrics of Prometheus and the logs of Loki ([ADR-0047](../adr/0047-monitoring-stack.md)). Its data sources and its dashboard folder come from files in Git, so a fresh deploy needs no clicks. It runs in the same Compose project as Prometheus.

| Setting | Value | Decided by |
|---------|-------|------------|
| Image | `grafana/grafana`, pinned in `compose.yaml`, where Renovate updates it | [ADR-0097](../adr/0097-one-playbook-deploys-every-domain-compose-project.md) |
| CPU, memory | 0.25 cores and 512 MiB, out of the 2 cores and 4096 MiB of the LXC | [ADR-0002](../adr/0002-lxc-grouping-rule.md) |
| Restart | `unless-stopped` | [ADR-0052](../adr/0052-every-compose-service-restarts-unless-stopped.md) |
| Web interface | `http://192.168.0.202:3000`, until the `network` domain adds Traefik. Reachable only from the LAN and the VPN | [ADR-0010](../adr/0010-vpn-only-access.md) |
| Users | One, named `GRAFANA_ADMIN_USER` (the owner's, `jsisques`), the Grafana server admin and an Admin of the main organization, with the password `GRAFANA_ADMIN_PASSWORD`. There is no `admin` user. Sign-up is off, the Grafana default | |
| State | Users, preferences and the Grafana database, in the named volume `services_grafana-data`. No backup: everything else is in Git | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Usage reporting, update checks | Off | |
| Provisioning | [`monitoring/monitoring/grafana/provisioning/`](../../monitoring/monitoring/grafana/provisioning), mounted at `/etc/grafana/provisioning`. A change to the folder recreates the container ([Domain services](../architecture/deployment.md#domain-services)) | [ADR-0097](../adr/0097-one-playbook-deploys-every-domain-compose-project.md) |

### Data sources

Created at every start by [`datasources.yaml`](../../monitoring/monitoring/grafana/provisioning/datasources/datasources.yaml). They cannot be edited in the web interface, and `prune: true` deletes a data source removed from the file.

| Name | `uid` | URL | Notes |
|------|-------|-----|-------|
| Prometheus | `prometheus` | `http://prometheus:9090` | The default data source. Its minimum interval is 15 seconds, the scrape interval of [Prometheus](observability.md#prometheus) |
| Loki | `loki` | `http://loki:3100` | |

Both URLs are service names in the same Compose project, so the data sources work from the first start, with no address to change. Dashboards refer to a data source by its `uid`, which must not change.

### Dashboards

Every `*.json` file in [`monitoring/monitoring/grafana/dashboards/`](../../monitoring/monitoring/grafana/dashboards) is a dashboard in the `Homelab` folder (`uid` `homelab`), loaded by [`dashboards.yaml`](../../monitoring/monitoring/grafana/provisioning/dashboards/dashboards.yaml). The folder exists even with no dashboard. A dashboard changed in the web interface cannot be saved: export its JSON, put it in the folder and open a pull request. A file deleted from the folder deletes its dashboard.

The `Grafana provisioning` CI check starts Grafana from the pinned image with these files, and fails the pull request if Grafana stops on a provisioning file, if a data source or the folder is missing, or if a dashboard file cannot be loaded, has no `uid`, is not in the `Homelab` folder, or refers to a data source `uid` that is not provisioned ([CI checks](repository.md#ci-checks)).

| Dashboard | File | `uid` |
|-----------|------|-------|
| [LXC overview](observability.md#lxc-overview-dashboard) | [`lxc-overview.json`](../../monitoring/monitoring/grafana/dashboards/lxc-overview.json) | `lxc-overview` |
| [Deploy agent](observability.md#deploy-agent-dashboard) | [`deploy-agent.json`](../../monitoring/monitoring/grafana/dashboards/deploy-agent.json) | `deploy-agent` |
| [Availability](observability.md#availability-dashboard) | [`availability.json`](../../monitoring/monitoring/grafana/dashboards/availability.json) | `availability` |
| [Hermes](observability.md#hermes-dashboard) | [`hermes.json`](../../monitoring/monitoring/grafana/dashboards/hermes.json) | `hermes` |

### LXC overview dashboard

CPU, memory, disk and network of every LXC and of the Proxmox host, at `http://192.168.0.202:3000/d/lxc-overview`. It reads the system metrics Grafana Alloy collects ([Grafana Alloy](../architecture/deployment.md#grafana-alloy)) from the `alloy` job of [Prometheus](observability.md#scrape-targets), so a new LXC appears in it after the deploy that creates it, with no change to the dashboard.

The `LXC` variable picks the LXCs to show, one or several, by the `instance` label: the LXC's name, or `host`. Its values are the instances with system metrics; `All`, the default, shows every one.

| Panel | What it shows |
|-------|---------------|
| Summary | A row per LXC: its CPUs, CPU used, memory, memory used, the size of `/` and the share of it used, over the last 5 minutes |
| CPU used | The share of the CPUs not idle |
| Memory used | The share of the memory not available (`MemAvailable`), so the page cache counts as free |
| Disk used | The share used of each filesystem the [disk alert](observability.md#disk-alert) watches, with a line at its 90% |
| Network | Bytes per second received, up, and transmitted, down, by the network cards. Loopback, bridges, and the virtual interfaces of LXCs and containers are left out, so no traffic is counted twice |

Inside an LXC, `lxcfs` limits the CPUs and the memory Alloy sees to the LXC's own `cores` and `memory`, so the shares are of the LXC, not of the host. Disk I/O is not shown: inside an LXC, Alloy sees the I/O of the host's disks.

### Check the LXC overview dashboard acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN, with `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD` loaded from the `.env`. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
set -a; . ./.env; set +a
G=http://192.168.0.202:3000

# The dashboard is in the Homelab folder, from Git
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/dashboards/uid/lxc-overview" | jq -r '"\(.dashboard.title) \(.meta.folderUid) \(.meta.provisioned)"'
# LXC overview homelab true

# The LXC variable offers every LXC and the host
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
  -d '{"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"uid":"prometheus"},"expr":"group by (instance) (node_cpu_seconds_total{job=\"alloy\"})","instant":true}]}' \
  | jq -r '.results.A.frames[].schema.fields[1].labels.instance'
# control, host, monitoring
```

Then open `http://192.168.0.202:3000/d/lxc-overview`, pick `monitoring` in `LXC`, and check that every panel shows only `monitoring`, with data in each.

### Deploy agent dashboard

The deploy in progress, which the deploy agent publishes at every step ([Deploy progress](../features/deploy-agent/operations.md#deploy-progress), [ADR-0087](../adr/0087-deploy-progress-textfile.md)), and the state it publishes at the end of every run ([Metrics](../features/deploy-agent/operations.md#metrics), [ADR-0044](../adr/0044-deploy-metrics-file.md)), at `http://192.168.0.202:3000/d/deploy-agent`. It reads the `deploy_*` metrics of the `control` instance of the `alloy` job of [Prometheus](observability.md#scrape-targets), the same ones the [deploy alerts](observability.md#deploy-alerts) use, and colours each panel as its alert fires.

The `Deploy in progress` row comes first ([ADR-0079](../adr/0079-deploy-progress-while-a-release-is-applied.md)). Its estimates use the last deploy that succeeded: a release that changes more LXC than that one takes longer.

| Panel | What it shows |
|-------|---------------|
| State | `Deploying v0.4.0` in blue, from the checkout to the end of the deploy, or `Idle` in green |
| Started at, Elapsed | When the deploy started, and the time since. Elapsed turns orange past 50 minutes, as `DeployTakingTooLong` fires, and red past the hour after which systemd stops the run. A dash when no deploy runs |
| Estimated end, Progress | The start plus the duration of the last successful deploy, and the elapsed time over that duration, at most 100%. `Unknown` before a deploy that succeeded |
| Current step, Step running for | The step the agent runs, such as `base.yaml`, and the time since it started |
| This step last time | How long the current step took in the last successful deploy. `Unknown` before one |
| Last deploy took | How long the last successful deploy took, shown also when no deploy runs. `Unknown` before one |
| Steps | One line per step, in the order they run, with a band while it ran, for every deploy in the time range. A step shorter than the 15-second scrape interval, such as `agent` or `plan guard`, may not show |
| LXC | During the check and the real run of `host.yaml`, `base.yaml` and `services.yaml`, how many LXC of the playbook are done, in green, running, in blue, still pending, and failed, in red when there is one, and their total ([ADR-0088](../adr/0088-deploy-progress-per-lxc.md)). A dash during the other steps and when no deploy runs |
| LXC of the playbook | One line per LXC, by name, with its state during each playbook of the deploys in the time range: `Pending` in grey, `Running` in blue, `Done` in green, `Failed` in red. Each LXC finishes on its own, so their bands end at different times. `host.yaml` has one host, the Proxmox host `pve` |
| Deploy log | The agent's journal from [Loki](observability.md#loki), `{instance="control", unit="deploy-agent.service"}`, newest first: its own `deploy-agent: ...` lines, Ansible's `PLAY`, `TASK` and `PLAY RECAP` lines, and every `fatal: ` line, without the trailing `*****` Ansible pads its headers with. The module-invocation lines (`Invoked with ...`) are left out. A line reaches it within a minute, the dashboard's refresh |
| Deploy errors | The same journal, only Ansible's `fatal: `, `FAILED!`, `[ERROR]` and `ERROR!` lines and the agent's `deploy-agent: ... not deployed` lines, newest first. The patterns are anchored to the forms Ansible prints, so a `--diff` line that only contains `ERROR`, such as `NOERROR`, is left out |

The log panels need no change to the agent: Alloy already ships its journal to Loki ([Grafana Alloy](../architecture/deployment.md#grafana-alloy)). Each playbook runs first with `--check --diff`, which only informs ([ADR-0024](../adr/0024-plan-guard-before-apply.md)): a task that needs the result of an earlier one fails in check mode, so its `fatal` lines show in both panels but do not block the deploy. The agent then logs `ansible-playbook --check --diff ... exited with status N; it does not block, running it for real`. A failed deploy is a `fatal` line of the real run, during a step without `check` in `Steps`, followed by a `deploy-agent: release ... is not deployed` line.

The `Last run` row below it:

| Panel | What it shows |
|-------|---------------|
| Deployed version | The tag in `deployed-version`. `None` until the first deploy, or while the file cannot be read |
| Pending version | The tag in `pending-version`, in orange: a release held above `DEPLOY_MAX_MAJOR` ([ADR-0040](../adr/0040-held-release-record.md)). `None` when no release is held |
| Last exit code | The exit status of the last run: `0 (success)` in green, `1` in red, as `DeployFailed` fires |
| Last success | The time since the last run that exited `0`: green, orange past 15 minutes, three missed runs, and red past the 70 minutes of `DeployAgentStale`. `No data` until the first run that exits `0` |
| Exit code history | The exit code of the last run over the time range, green for `0` and red for `1` |

These metrics change only when a run ends, so during a deploy they show the previous run, and `Last success` turns orange; the `Deploy in progress` row shows the deploy itself.

### Check the deploy agent dashboard acceptance criteria

After a deploy of the release that adds it, with the same variables as the [LXC overview dashboard check](observability.md#check-the-lxc-overview-dashboard-acceptance-criteria). They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# The dashboard is in the Homelab folder, from Git
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/dashboards/uid/deploy-agent" | jq -r '"\(.dashboard.title) \(.meta.folderUid) \(.meta.provisioned)"'
# Deploy agent homelab true

# Its version panel reads the deployed version
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
  -d '{"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"uid":"prometheus"},"expr":"deploy_deployed_version_info{job=\"alloy\", instance=\"control\"}","instant":true}]}' \
  | jq -r '.results.A.frames[].schema.fields[1].labels.version'
# the release just deployed, such as v0.2.0
```

Then open `http://192.168.0.202:3000/d/deploy-agent` and check that it shows that version, `None` as pending, `0 (success)` and a last success in green.

### Availability dashboard

The state and history of every [availability check](observability.md#checks), at `http://192.168.0.202:3000/d/availability`. It replaces a status page ([ADR-0047](../adr/0047-monitoring-stack.md)). It reads the `blackbox` job of [Prometheus](observability.md#scrape-targets), the same series as the [availability alert](observability.md#availability-alert), one box or row per check, named by its `service` label ([Checks](observability.md#checks)). The name comes from the scrape configuration, not from the dashboard, so a new check appears in it after the deploy that adds it, with no change to the dashboard. Every panel lists the checks in the order of their names, `AdGuard primary` first and `Proxmox via Traefik` last, with a `Join by field` and an `Organize fields by name` transformation sorting by the `service` label, or, in the Availability table, a `Merge` and a `Sort by` transformation.

| Panel | What it shows |
|-------|---------------|
| Checks | The result of the last check of each service: one box per service that shows only its name, green while `Up`, red while `Down`, as `ProbeFailed` will fire after 3 minutes `Down`. The boxes wrap into rows at the default size, each at least 200 by 60 pixels with its name at 16, so every name stays legible |
| Check history | The result of each check over the time range, one row per check: green while `Up`, red while `Down`. Only the checks whose `up` was scraped in the 5 minutes before the end of the range, with a `service` label, have a row (`and on(service)` with `last_over_time(...[5m] @ end())`), so the samples from before the `service` label and a check under its old name, after a rename, get none, even within the range. The panel is 16 grid units high, about 600 pixels, so each of the fifteen checks has a row of about 35 pixels with its name legible, and up to about 25 checks still have a row of 20 pixels. Its query is pinned by the promtool tests of [`monitoring/tests/availability-dashboard.yaml`](../../monitoring/tests/availability-dashboard.yaml), which must keep the same expression |
| Availability | A table, one row per service: the share of its checks that succeeded over the time range, with two decimals, and how long it was down, as `hh:mm:ss`. Availability is green at 99.9% or more, orange from 99% to under 99.9% and red under 99%, so a 15-second blip over 24 hours (99.98%) stays green |
| Response time | How long each check took, from the request to the answer. A check gives up after the 5 seconds of its module. The Y axis is logarithmic, so the usual milliseconds of every service stay apart when a check nears 5 seconds. Each service of the [Checks](observability.md#checks) table has its own color of the `palette-classic` palette, given by the order of its name, so no two lines share one, and a new check gets its own color with no change to the dashboard |

Like `ProbeFailed`, every panel but Response time counts a check as `Down` while the blackbox exporter does not answer (`up{job="blackbox"} == 0`), so the checks cannot stop silently.

### Check the availability dashboard acceptance criteria

After a deploy of the release that adds it, with the same variables as the [LXC overview dashboard check](observability.md#check-the-lxc-overview-dashboard-acceptance-criteria). They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# The dashboard is in the Homelab folder, from Git
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/dashboards/uid/availability" | jq -r '"\(.dashboard.title) \(.meta.folderUid) \(.meta.provisioned)"'
# Availability homelab true

# Its Checks panel reads every check, by its service, Up
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
  -d '{"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"uid":"prometheus"},"expr":"max by (service) (probe_success{job=\"blackbox\"} or on(service) up{job=\"blackbox\"})","instant":true}]}' \
  | jq -r '.results.A.frames[] | "\(.schema.fields[1].labels.service) \(.data.values[1][0])"' | sort
# AdGuard primary 1, AdGuard primary web 1, AdGuard replica 1,
# AdGuard replica web 1, Alertmanager via Traefik 1, Egress proxy 1,
# Egress proxy registry 1, Engram Cloud 1, Grafana 1, Grafana via Traefik 1,
# Homepage 1, Prometheus 1, Prometheus via Traefik 1, Proxmox 1,
# Proxmox via Traefik 1

# A failing check is red at a glance: stop the blackbox exporter, so every
# check fails, and start it again within 2 minutes, before ProbeFailed fires
ssh root@192.168.0.200 'pct exec 202 -- docker stop services-blackbox-1'
ssh root@192.168.0.200 'pct exec 202 -- docker start services-blackbox-1'
```

Open `http://192.168.0.202:3000/d/availability` before starting the exporter again: within 30 seconds every box of Checks turns red. After the start, they turn green within 30 seconds, and Check history shows the red stretch on the row of each check. Checks, Check history, Availability and Response time show the names of the [Checks](observability.md#checks) table, from `AdGuard primary` to `Proxmox via Traefik`, in the same order. At the default 24-hour range, Check history has exactly those fifteen rows, each name legible and apart from the next, with no `Value 1` row and no row named after a route's hostname. The same rows from its query:

```bash
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
  -d '{"from":"now-24h","to":"now","queries":[{"refId":"A","datasource":{"uid":"prometheus"},"expr":"max by (service) (probe_success{job=\"blackbox\"} or on(service) up{job=\"blackbox\"}) and on(service) group by (service) (last_over_time(up{job=\"blackbox\", service!=\"\"}[5m] @ end()))","range":true,"intervalMs":60000}]}' \
  | jq -r '.results.A.frames[] | .schema.fields[1].labels.service' | sort
# The fifteen names, from AdGuard primary to Proxmox via Traefik
```

The Availability table counts the downtime from the samples, every 15 seconds, so after a stop of about 2 minutes every row shows a Downtime of about `00:02:00` over the last 24 hours, and an Availability of about 99.86%, orange. The same downtime from its query, in seconds:

```bash
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
  -d '{"from":"now-24h","to":"now","queries":[{"refId":"B","datasource":{"uid":"prometheus"},"expr":"15 * sum_over_time((1 - max by (service) (probe_success{job=\"blackbox\"} or on(service) up{job=\"blackbox\"}))[1d:15s])","instant":true}]}' \
  | jq -r '.results.B.frames[] | "\(.schema.fields[1].labels.service) \(.data.values[1][0])"' | sort
# AdGuard primary 120, ..., Proxmox 120   (about 120 each, plus any other downtime of the day)
```

### Hermes dashboard

The Hermes Agent of the [hermes LXC](ai.md#hermes-lxc) ([ADR-0094](../adr/0094-hermes-personal-assistant.md)), at `http://192.168.0.202:3000/d/hermes`. Its default time range is 30 days, the month the [Hermes alerts](observability.md#hermes-alerts) read. It reads the metrics the hermes role publishes, the container state of the LXC ([Container state](../architecture/deployment.md#container-state), [ADR-0049](../adr/0049-container-state-as-a-textfile-metric.md)), the system metrics of the LXC and of the host, and the gateway's logs from [Loki](observability.md#loki). Below Hermes's own panels, the row `hermes-gateway` shows the [gateway of ADR-0095](../features/hermes-gateway/operations.md#hermes-gateway) ([#291](https://github.com/JSisques/homelab/issues/291)): its heartbeat, its plans and its action log.

| Panel | What it shows |
|-------|---------------|
| Heartbeat age | The time since the gateway last rewrote its state file, which it does about every 30 seconds while it runs. Red past the 5 minutes of `HermesHeartbeatStale`, which also fires while the metric is missing. `No data` before the first start |
| Telegram | `Connected` in green while the Telegram platform of the gateway is connected, `Not connected` in red otherwise. `No data` before the first start |
| Unpriced tokens (1h) | The tokens of a model with no price in Git in the last hour, Hermes's and its Hindsight memory's, which the spend does not count. Red past 0, as `HermesSpendUnpriced` and `HermesHindsightSpendUnpriced` fire on any use |
| Spend per day | The spend in USD of each day, in bars, of the tokens of the models priced in Git: one bar for Hermes, one for its Hindsight memory |
| Tokens per day by kind | The tokens of each day by kind, `input`, `cache_read`, `cache_write` and `output`, of the priced models only |
| Spend over the last 30 days | The spend of the last 30 days, Hermes's and its Hindsight memory's together, the rolling month `HermesBudget` reads, with lines at 80% of the budget and at the budget, `hermes_budget_usd` |
| Containers | The containers of the hermes LXC, from `containers.prom`: running, healthy, only for an image that defines a health check, and the restarts since they were created ([Container alerts](observability.md#container-alerts)) |
| CPU used | The share of the 2 cores of the hermes LXC not idle |
| Memory used | The share of the memory of the hermes LXC not available (`MemAvailable`), so the page cache counts as free. Its limit is 4 GiB |
| Host memory share | The share of the memory of the Proxmox host not available, with the 85% line of `HostMemoryHigh` ([host memory alert](observability.md#host-memory-alert)) |
| Hermes log | The journal of the gateway container of the hermes LXC, from [Loki](observability.md#loki), `{instance="hermes", container="services-hermes-1"}`, newest first |
| Gateway heartbeat age | The time since [hermes-gateway](../features/hermes-gateway/operations.md#hermes-gateway) last wrote its heartbeat, at most 20 seconds apart while its MCP server runs. Red past the 5 minutes of `HermesGatewayHeartbeatStale` ([Hermes gateway alerts](observability.md#hermes-gateway-alerts)). `No data` before the first start |
| Plans waiting for the owner | The plans proposed and not yet approved, rejected or expired: `proposed` less `approved`, `rejected` and `expired` |
| Failed plans (24h) | The plans approved and not carried out in the last 24 hours. Red past 0, as `HermesGatewayPlanFailed` fires on any |
| Plan steps per day | The steps of each day, in bars, one per step: `proposed`, `approved`, `rejected`, `expired`, `done` and `failed` |
| Action log | Every step of every plan, one JSON line each, from [Loki](observability.md#loki), ``{instance="hermes-gateway", unit="hermes-gateway.service"} \|= `"step"` \| json``, newest first: the plan, its kind, the summary the owner read and the result |
| Gateway log | The whole journal of `hermes-gateway.service`, its warnings included |


Moved to [Grafana admin user](../security/auth.md#grafana-admin-user).
### Check the Grafana acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN, with `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD` loaded from the `.env`. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
set -a; . ./.env; set +a
G=http://192.168.0.202:3000

# GRAFANA_ADMIN_USER is the only user, and a Grafana server admin
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/users" | jq -r '.[] | "\(.login) \(.isAdmin)"'
# jsisques true

# Both data sources work, with no clicks
for uid in prometheus loki; do curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/datasources/uid/$uid/health" | jq -r "\"$uid \(.status)\""; done
# prometheus OK, loki OK

# The dashboard folder
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/folders/homelab" | jq -r .title
# Homelab

# Explore can query metrics: up of every target
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
  -d '{"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"uid":"prometheus"},"expr":"up","instant":true}]}' \
  | jq -r '.results.A.frames[].schema.fields[1].labels.instance'
# host, control, monitoring

# Explore can query logs: a line pushed to Loki, read back through Grafana
curl -fsS -H 'Content-Type: application/json' -X POST http://192.168.0.202:3100/loki/api/v1/push \
  --data "{\"streams\":[{\"stream\":{\"job\":\"check\"},\"values\":[[\"$(date +%s%N)\",\"hello grafana\"]]}]}"
curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
  -d '{"from":"now-1h","to":"now","queries":[{"refId":"A","datasource":{"uid":"loki"},"expr":"{job=\"check\"}","queryType":"range"}]}' \
  | jq -r '.results.A.frames[0].data.values[2][]'
# hello grafana

# Limits and restart policy
ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-grafana-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
# 250000000 536870912 unless-stopped
```

Then open `http://192.168.0.202:3000/explore`, sign in as `GRAFANA_ADMIN_USER`, and run `up` with Prometheus and `{job="check"}` with Loki.

## Blackbox exporter

Checks that services answer, from the outside, as a user reaches them ([ADR-0047](../adr/0047-monitoring-stack.md)). Prometheus asks it to probe each URL every 15 seconds, and alerts through [Alertmanager](observability.md#alertmanager) when a check keeps failing. It runs in the same Compose project as Prometheus.

| Setting | Value | Decided by |
|---------|-------|------------|
| Image | `prom/blackbox-exporter`, pinned in `compose.yaml`, where Renovate updates it | [ADR-0097](../adr/0097-one-playbook-deploys-every-domain-compose-project.md) |
| CPU, memory | 0.1 cores and 64 MiB, out of the 2 cores and 4096 MiB of the LXC | [ADR-0002](../adr/0002-lxc-grouping-rule.md) |
| Restart | `unless-stopped` | [ADR-0052](../adr/0052-every-compose-service-restarts-unless-stopped.md) |
| Port | None published. Prometheus reaches it at `blackbox:9115`, its service name, so nobody else on the LAN can make it send requests | |
| DNS | The two AdGuard Home replicas, `192.168.0.203` and `192.168.0.204` (`dns:` in `compose.yaml`), so a name under `homelab.jsisques.net` resolves as it does for the LAN's clients. The LXC itself keeps the router, which does not resolve them | [ADR-0072](../adr/0072-smith-heartbeat-and-probes-of-release-3.md) |
| Modules | [`monitoring/monitoring/blackbox/blackbox.yaml`](../../monitoring/monitoring/blackbox/blackbox.yaml): `http_2xx`, a request that must answer with a 2xx status within 5 seconds, with its certificate verified; `http_2xx_self_signed`, the same without verifying the certificate; `dns_engram`, a UDP query for the `A` record of `engram.homelab.jsisques.net` that must answer `NOERROR` with `192.168.0.205`; and `tcp_connect`, a TCP connection that must open within 5 seconds. The whole folder is mounted at `/etc/blackbox`, so a change to it recreates the container ([Domain services](../architecture/deployment.md#domain-services)). The `Blackbox config` CI check fails the pull request if the exporter rejects it ([CI checks](repository.md#ci-checks)) | [ADR-0097](../adr/0097-one-playbook-deploys-every-domain-compose-project.md) |

### Checks

The checks are the targets of the `blackbox` job of [`prometheus.yaml.j2`](../../monitoring/monitoring/prometheus/prometheus.yaml.j2), each with two labels set next to it: `module`, the module it is probed with, and `service`, the name of the check in the [availability dashboard](observability.md#availability-dashboard) and the [availability alert](observability.md#availability-alert). Both are on `probe_success` and on `up`. The `instance` label is the target probed: a URL, or an address and port.

| `service` | Target | Module |
|-----------|--------|--------|
| `Grafana` | `http://192.168.0.202:3000/api/health` | `http_2xx` |
| `Prometheus` | `http://192.168.0.202:9090/-/healthy` | `http_2xx` |
| `Engram Cloud` | `https://engram.homelab.jsisques.net/health` | `http_2xx`: through Traefik, by the name AdGuard Home resolves, with its Let's Encrypt certificate verified ([ADR-0057](../adr/0057-engram-cloud-lxc-tls-and-backup.md)). Its certificate is watched by the [certificate alert](observability.md#certificate-alert) |
| the `title` of every route of [network/lxc.yaml](../../network/lxc.yaml) but those with their own Traefik | `https://<name>/`, e.g. `https://grafana.homelab.jsisques.net/` | `http_2xx`: through the shared Traefik, with the wildcard certificate verified, so the [certificate alert](observability.md#certificate-alert) watches it too ([ADR-0084](../adr/0084-shared-traefik-and-homepage-from-one-list-of-routes.md)) |
| `Homepage` | `https://homelab.jsisques.net/`, the homepage | `http_2xx`: through the shared Traefik, with the wildcard certificate verified. Not a route of the list, but the [homepage](network.md#homepage) |
| `Proxmox` | `https://192.168.0.200:8006/`, the web interface | `http_2xx_self_signed`: the host serves a self-signed certificate. Certificates for service names come with the `network` domain ([ADR-0056](../adr/0056-internal-domain-and-tls.md)) |
| `Proxmox Backup Server` | `https://192.168.0.211:8007/`, its web interface | `http_2xx_self_signed`, as the host. A failure is the alert "Proxmox Backup Server down" of [ADR-0099](../adr/0099-service-data-backups.md) ([storage](backups.md)) |
| `AdGuard primary` | `192.168.0.203:53` | `dns_engram`: each replica is its own check, so one that stops answering, or lost the `engram` record, is named ([ADR-0060](../adr/0060-adguard-home-replicas-configured-from-git.md)) |
| `AdGuard replica` | `192.168.0.204:53` | `dns_engram` |
| `Egress proxy` | `192.168.0.206:3128` | `tcp_connect`: Squid refuses every client but smith after the connection, so the check only knows its port is open ([ADR-0061](../adr/0061-egress-proxy-squid-from-debian-packages.md)) |
| `Egress proxy registry` | `192.168.0.206:3129` | `tcp_connect`: the port smith's Docker daemon pulls images through ([ADR-0073](../adr/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md)) |

The targets are the addresses a user reaches, so a check also fails when the published port does. The addresses of AdGuard Home and the egress proxy come from their inventories. The route checks are generated from the [routes list](network.md#routes), one per route of `network/lxc.yaml` but those with their own Traefik, named after its `title`, plus the homepage, named `Homepage`: a new route gets its probe with no other change, after one deploy. With both AdGuard Home replicas down, the Engram check fails too, as it does for the LAN's clients. To add a check, add an entry with its target, its `module` and its `service`, with a new module in `blackbox.yaml` if none fits. The [availability dashboard](observability.md#availability-dashboard) shows it after the deploy, with no change to the dashboard. A check with no `service` label is named after its target, by a relabel rule of the job, so it still has its own row.

### Availability alert

[`rules/availability.yaml`](../../monitoring/monitoring/prometheus/rules/availability.yaml) has one alert, `ProbeFailed`, for a check that fails for 3 minutes in a row. It also fires for every check when the blackbox exporter does not answer, so the checks cannot stop silently. Its labels are `job`, `instance`, the target probed, `module` and `service`, so each check is its own message on Telegram, and so is its resolution. Its summary names the service, such as `Egress proxy has failed its availability check for 3 minutes`, and the message lists the labels, so the target probed is in it too.

| Expression | `for` |
|------------|-------|
| `probe_success{job="blackbox"} == 0 or up{job="blackbox"} == 0` | 3 minutes |

Its unit tests, [`monitoring/tests/availability.yaml`](../../monitoring/tests/availability.yaml), cover a check that fails, one that recovers before 3 minutes, a DNS check of one replica and the TCP check of the proxy that fail, and the exporter down, each with the `service` label in the alert's labels and summary.

### Check the blackbox exporter acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# The three checks succeed
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=probe_success' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
# http://192.168.0.202:3000/api/health 1, http://192.168.0.202:9090/-/healthy 1, https://192.168.0.200:8006/ 1

# Stopping Grafana fires ProbeFailed on Telegram after 3 minutes, plus up to
# 30 seconds of group_wait. Start it again, and the resolution arrives
# within 5 minutes
ssh root@192.168.0.200 'pct exec 202 -- docker stop services-grafana-1'
ssh root@192.168.0.200 'pct exec 202 -- docker start services-grafana-1'

# Limits and restart policy
ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-blackbox-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
# 100000000 67108864 unless-stopped
```

### Check the release 3 probes acceptance criteria

After a deploy of the release that adds the checks of Engram Cloud, AdGuard Home and the egress proxy, and smith's heartbeat ([#155](https://github.com/JSisques/homelab/issues/155)), from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# Every check succeeds, the new ones included
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=probe_success' | jq -r '.data.result[] | "\(.metric.instance) \(.metric.module) \(.value[1])"'
# https://engram.homelab.jsisques.net/health http_2xx 1, 192.168.0.203:53 dns_engram 1,
# 192.168.0.204:53 dns_engram 1, 192.168.0.206:3128 tcp_connect 1, and the three earlier checks 1

# The blackbox exporter resolves with AdGuard Home
ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-blackbox-1 --format '{{.HostConfig.Dns}}'"
# [192.168.0.203 192.168.0.204]

# Engram's certificate has more than 14 days left
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=(probe_ssl_earliest_cert_expiry{module="http_2xx"} - time()) / 86400' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
# https://engram.homelab.jsisques.net/health, a number of days above 14

# smith's heartbeat is under 6 minutes old, and the new rules are loaded and inactive
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=time() - smith_heartbeat_timestamp_seconds' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
# smith, a number of seconds below 360
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "certificates" or .name == "smith") | .rules[] | "\(.name) \(.health) \(.state)"'
# CertificateExpiringSoon ok inactive, SmithHeartbeatStale ok inactive

# Stopping smith's daemon while idle fires SmithHeartbeatStale on Telegram
# about 15 minutes after its last beat, so 10 to 16 minutes after the stop,
# plus up to 30 seconds of group_wait. smith-daemon.path starts the service
# again as soon as it stops, so stop both, and no deploy may run meanwhile:
# the smith_daemon role starts it too. Start the path unit again: it starts
# the daemon, whose first poll resolves the alert, within 7 minutes
ssh root@192.168.0.200 'pct exec 207 -- systemctl stop smith-daemon.path smith-daemon.service'
ssh root@192.168.0.200 'pct exec 207 -- systemctl start smith-daemon.path'
```

### Check the service names acceptance criteria

After a deploy of the release that names the checks after their services ([#197](https://github.com/JSisques/homelab/issues/197)), from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# One series per service of the Checks table, every one 1
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=max by (service) (probe_success{job="blackbox"})' | jq -r '.data.result[] | "\(.metric.service) \(.value[1])"' | sort
# AdGuard primary 1, AdGuard primary web 1, AdGuard replica 1,
# AdGuard replica web 1, Alertmanager via Traefik 1, Egress proxy 1,
# Egress proxy registry 1, Engram Cloud 1, Grafana 1, Grafana via Traefik 1,
# Homepage 1, Prometheus 1, Prometheus via Traefik 1, Proxmox 1,
# Proxmox via Traefik 1

# up carries the same names
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=count by (service) (up{job="blackbox"})' | jq -r '.data.result[].metric.service' | sort
# the same fifteen names
```

Then open `http://192.168.0.202:3000/d/availability`: Checks, Check history, Availability and Response time show the fifteen names, from `AdGuard primary` to `Proxmox via Traefik`, in the same order.

## Deploy alerts

Prometheus, not the agent, alerts on a failed deploy, a stale agent, a deploy that runs too long, a held release and drift between the deployed version and the latest release ([ADR-0005](../adr/0005-deploy-observability.md)), from the metrics the deploy agent writes at the end of every run ([Metrics](../features/deploy-agent/operations.md#metrics), [ADR-0044](../adr/0044-deploy-metrics-file.md)) and, for `DeployTakingTooLong`, the progress it publishes while it applies a release ([Deploy progress](../features/deploy-agent/operations.md#deploy-progress), [ADR-0079](../adr/0079-deploy-progress-while-a-release-is-applied.md)). The rules are in [`rules/deploy.yaml`](../../monitoring/monitoring/prometheus/rules/deploy.yaml) and reach the owner on Telegram through [Alertmanager](observability.md#alertmanager). Their labels are `job` and `instance`, `control`, plus `version` for `DeployTakingTooLong`, `DeployVersionHeld` and `DeployDrift`.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `DeployFailed` | `deploy_last_exit_code{job="alloy"} != 0` | None | The last run exited `1`: a deploy that failed, or a run that could not finish, such as GitHub unreachable. The next run that exits `0` resolves it, including one that skips the failed version ([ADR-0041](../adr/0041-failed-versions-record.md)) |
| `DeployAgentStale` | `time() - deploy_last_success_timestamp_seconds{job="alloy", instance="control"} > 70 * 60`, or `absent()` of the same series | 5 minutes | No run has exited `0` for over 70 minutes: the agent stopped running, or keeps failing. Also when the metric is missing, before the first success or while the control LXC is not scraped |
| `DeployTakingTooLong` | `(time() - deploy_in_progress_start_timestamp_seconds{job="alloy"} > 50 * 60) * on(job, instance) group_left(version) deploy_in_progress_version_info{job="alloy"}` | None | A deploy has been in progress for over 50 minutes, before systemd stops it at 1 hour (`TimeoutStartSec=1h`); the 0.3 releases took about 38. Its `version` is the release being applied. Not while no deploy runs: the agent publishes the start only during a deploy. The end of the run, or systemd stopping it, resolves it |
| `DeployVersionHeld` | `max_over_time(deploy_pending_version_info{job="alloy"}[5m]) == 1` | 70 minutes | A release is held above `DEPLOY_MAX_MAJOR` ([ADR-0040](../adr/0040-held-release-record.md)). Raising `DEPLOY_MAX_MAJOR` resolves it once the run that deploys it ends |
| `DeployDrift` | `max_over_time(deploy_latest_version_info{job="alloy"}[5m]) unless on(instance, version) max_over_time(deploy_deployed_version_info{job="alloy"}[5m])` | 70 minutes | The latest release the agent read is not the deployed version ([ADR-0054](../adr/0054-agent-publishes-the-latest-release-for-the-drift-alert.md)): a latest release that failed its deploy and is skipped by every later run ([ADR-0041](../adr/0041-failed-versions-record.md)), a held release, a latest release older than the deployed one ([ADR-0039](../adr/0039-deployed-version-record.md)), or a first deploy that never happens. Not while no release is published. The run that deploys the latest release resolves it |

70 minutes is longer than a deploy takes. A run starts at most 5 minutes after the previous one ends ([`deploy-agent.timer`](../features/deploy-agent/operations.md#install-the-agent)), and systemd stops a run that lasts an hour (`TimeoutStartSec=1h`). The metrics change only when a run ends, so a long but healthy deploy keeps the previous values for that long, and must not fire `DeployAgentStale`. For the same reason, `DeployVersionHeld` and `DeployDrift` wait until the run that deploys the release could have ended. Their `max_over_time` keeps one missed scrape from restarting the 70 minutes.

A held release fires both `DeployVersionHeld` and `DeployDrift`; only `DeployVersionHeld` says what to do. While GitHub cannot be read, the agent keeps the last latest release it read, so an outage does not resolve `DeployDrift`; `DeployFailed` and `DeployAgentStale` report the outage itself.

Their unit tests, [`monitoring/tests/deploy.yaml`](../../monitoring/tests/deploy.yaml), cover a failed run and its recovery, an aging and a missing last success, a deploy of almost an hour, a deploy past 50 minutes and its end, one of 38 minutes followed by the next, no deploy running, a held release across a missed scrape, and a release held for less than 70 minutes. For `DeployDrift`: a latest release that is deployed, one that failed, a held one, one older than the deployed one, nothing deployed yet, no release published, a deploy that ends within 70 minutes, and a missed scrape.

### Check the deploy alerts acceptance criteria

After a deploy of the release that adds them, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# The three rules are loaded and healthy, and none fires
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "deploy") | .rules[] | "\(.name) \(.health) \(.state)"'
# DeployFailed ok inactive, DeployAgentStale ok inactive, DeployVersionHeld ok inactive

# Stopping the agent timer fires DeployAgentStale on Telegram about 75
# minutes after the last successful run: 70 minutes of age, plus 5 of for.
# Start it again, and the resolution arrives within 10 minutes
ssh root@192.168.0.200 'pct exec 201 -- systemctl stop deploy-agent.timer'
ssh root@192.168.0.200 'pct exec 201 -- systemctl start deploy-agent.timer'

# DeployDrift: the latest release the agent read matches GitHub's, and the
# alert is inactive while it is the deployed version
curl -fs https://api.github.com/repos/JSisques/homelab/releases/latest | jq -r .tag_name
curl -fs 'http://192.168.0.202:9090/api/v1/query?query=deploy_latest_version_info' | jq -r '.data.result[].metric.version'
curl -fs 'http://192.168.0.202:9090/api/v1/query?query=deploy_deployed_version_info' | jq -r '.data.result[].metric.version'
# The same tag three times
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "deploy") | .rules[] | select(.name == "DeployDrift") | "\(.name) \(.health) \(.state)"'
# DeployDrift ok inactive

# DeployTakingTooLong: loaded and healthy, and inactive while no deploy runs
# and during a deploy under 50 minutes
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "deploy") | .rules[] | select(.name == "DeployTakingTooLong") | "\(.name) \(.health) \(.state)"'
# DeployTakingTooLong ok inactive
```

## Backup alert

Prometheus alerts when the Engram database has not been backed up for over a day ([ADR-0064](../adr/0064-engram-backup-with-age-to-its-own-bucket.md)), from the metric `engram-backup` writes in the `engram` LXC once a dump is uploaded ([Backup](ai.md#backup)). The rule is in [`rules/backup.yaml`](../../monitoring/monitoring/prometheus/rules/backup.yaml) and reaches the owner on Telegram through [Alertmanager](observability.md#alertmanager). Its labels are `job` and `instance`, `engram`.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `EngramBackupStale` | `time() - engram_backup_last_success_timestamp_seconds{job="alloy", instance="engram"} > 26 * 3600`, or `absent()` of the same series | 5 minutes | No backup has been uploaded for over 26 hours: the timer stopped, or every run fails. Also when the metric is missing, before the [first backup](ai.md#first-backup) or while the `engram` LXC is not scraped. The next backup resolves it |

The backup runs once a day, so a healthy last success is never older than 24 hours plus the time a dump takes; 26 hours leave two for it. A run missed while the LXC was off starts at its next boot.

Its unit tests, [`monitoring/tests/backup.yaml`](../../monitoring/tests/backup.yaml), cover a backup that ages past 26 hours, firing only 5 minutes after, a daily backup and one 25 hours late that never fire, a late backup that resolves it, and a missing metric.

## Service backup alert

Prometheus alerts when a copy of the data of a service has not succeeded for over a day ([ADR-0099](../adr/0099-service-data-backups.md)), from the metric `service-backup` writes in each LXC that backs up its data, one series per copy, once that copy succeeds ([Service backups](backups.md#service-backups)). The rule is in [`rules/service-backup.yaml`](../../monitoring/monitoring/prometheus/rules/service-backup.yaml) and reaches the owner on Telegram through [Alertmanager](observability.md#alertmanager). Its labels are `job`, `instance`, the LXC, and `copy`, `pbs` or `s3`.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `ServiceBackupStale` | `time() - service_backup_last_success_timestamp_seconds{job="alloy"} > 26 * 3600`, or `absent()` of the series of each LXC and copy, which the rule names one by one | 5 minutes | A copy has not succeeded for over 26 hours: its timer stopped, or every run fails, such as with the NAS or Proxmox Backup Server down, a fingerprint that changed, or a revoked access key. Also when the metric of a copy is missing, before its first success or while the LXC is not scraped. The next success of that copy resolves it |

`absent()` cannot know which LXC back up their data, so each one adds its two lines to the rule, and the `Service backup` CI check fails when an LXC that lists the `service_backup` role has not ([Back up a service](backups.md#back-up-a-service)). A failed copy runs again every 15 minutes, so the alert fires only when a copy keeps failing.

Its unit tests, [`monitoring/tests/service-backup.yaml`](../../monitoring/tests/service-backup.yaml), cover a copy that ages past 26 hours while the other stays fresh, firing only 5 minutes after and only for that copy, a daily backup and one 25 hours late that never fire, a late backup that resolves it, one copy that never succeeded, and both metrics missing.

## Certificate alert

Prometheus alerts when a certificate the [blackbox exporter](observability.md#checks) verifies is about to expire, such as Engram's ([ADR-0057](../adr/0057-engram-cloud-lxc-tls-and-backup.md)), from the expiry each `http_2xx` check reads. It also covers the wildcard the [shared Traefik](network.md#traefik) serves: the probes of its routes and of the homepage ([#215](https://github.com/JSisques/homelab/issues/215)) verify that certificate. The rule is in [`rules/certificates.yaml`](../../monitoring/monitoring/prometheus/rules/certificates.yaml) and reaches the owner on Telegram through [Alertmanager](observability.md#alertmanager). Its labels are `job`, `instance`, the URL, `module`, and `service`, the probed host.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `CertificateExpiringSoon` | `probe_ssl_earliest_cert_expiry{job="blackbox", module="http_2xx"} - time() < 14 * 86400` | 10 minutes | The certificate of an `http_2xx` check expires in less than 14 days. Traefik renews a Let's Encrypt certificate 30 days before it expires, so it has failed to renew for over two weeks: read Traefik's log in the LXC. The renewed certificate resolves it |

The self-signed certificate of the Proxmox web interface, checked with `http_2xx_self_signed`, is left out. While a check fails there is no certificate to read, and [`ProbeFailed`](observability.md#availability-alert) reports it instead.

Its unit tests, [`monitoring/tests/certificates.yaml`](../../monitoring/tests/certificates.yaml), cover a certificate with 13 days left, firing only after 10 minutes, ones with exactly 14 and with 60 days left that never fire, the wildcard the shared Traefik serves on its route probes and on the homepage, with 13 days left firing on both only after 10 minutes and with 60 days left never firing, a renewal that resolves it, and a self-signed certificate left out.

## smith alert

Prometheus alerts when smith's daemon stops working, from the heartbeat the `smith` LXC publishes ([Heartbeat](../features/smith-daemon/operations.md#heartbeat), [ADR-0072](../adr/0072-smith-heartbeat-and-probes-of-release-3.md)). The rule is in [`rules/smith.yaml`](../../monitoring/monitoring/prometheus/rules/smith.yaml) and reaches the owner on Telegram through [Alertmanager](observability.md#alertmanager). Its labels are `job` and `instance`, `smith`.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `SmithHeartbeatStale` | `time() - smith_heartbeat_timestamp_seconds{job="alloy", instance="smith"} > 15 * 60`, or `absent()` of the same series | None | The daemon has not ended a poll for over 15 minutes: it is stopped, hangs outside a run, or cannot reach GitHub through the egress proxy. Also when the metric is missing, before the first poll or while the `smith` LXC is not scraped. The next poll resolves it |

The daemon polls every 5 minutes while idle, so 15 minutes are two missed polls, and beats every minute while a run lasts, so a run of up to 2 hours never fires it. It needs no `for`: the age is read from the metric itself, and a series is only missing 5 minutes after its last scrape, so one missed scrape never fires it.

Its unit tests, [`monitoring/tests/smith.yaml`](../../monitoring/tests/smith.yaml), cover a heartbeat that stops, firing after 15 minutes and not at them, an idle daemon and a run of almost 2 hours that never fire, a poll that resolves it, and a missing metric.

## Hermes alerts

Prometheus alerts on the Hermes Agent of the [hermes LXC](ai.md#hermes-lxc): its heartbeat, its spend against its budget, and the tokens of a model it cannot price ([ADR-0094](../adr/0094-hermes-personal-assistant.md)). The metrics come from the collector the [hermes role](../../platform/roles/hermes/tasks/main.yaml) installs in the LXC, [`ai/hermes-metrics/hermes-metrics.py`](../../ai/hermes-metrics/hermes-metrics.py): it runs every minute, reads the gateway state file and the database of Hermes, both without writing to them, and writes `hermes.prom` to the textfile directory, so Alloy publishes the metrics like the rest of the LXC's ([Scrape targets](observability.md#scrape-targets)). The rules are in [`rules/hermes.yaml`](../../monitoring/monitoring/prometheus/rules/hermes.yaml) and reach the owner on Telegram through [Alertmanager](observability.md#alertmanager). Their labels are `job` and `instance`, `hermes`.

| Metric | What it is |
|--------|------------|
| `hermes_heartbeat_timestamp_seconds` | The modification time of `gateway_state.json`, which the gateway rewrites about every 30 seconds while it runs. Published only while the file exists, parses and its state is `running`; omitted otherwise, so `HermesHeartbeatStale` fires on a missing metric |
| `hermes_telegram_connected` | 1 while the Telegram platform of the gateway is connected, else 0 |
| `hermes_spend_usd_total` | The cost in USD of the tokens of `session_model_usage` whose model has a price in Git. Hermes v1.0.4 has no price for `gpt-6.1-terra` and cannot reach models.dev, so the collector prices the tokens itself with the prices in [`platform/roles/hermes/defaults/main.yaml`](../../platform/roles/hermes/defaults/main.yaml): 1 USD per million input tokens, 0.05 cached input, 1.25 cache write and 5 output. Reasoning is billed as output. The collector opens the database read-only and immutable, so it cannot damage Hermes's data, nor create the `-shm` and `-wal` files that as root it would own and the gateway could not open after its next start. Immutable ignores what the write-ahead log holds until the gateway checkpoints it, every 50 writes, so the spend lags by a few messages |
| `hermes_tokens_total{kind=...}` | The tokens of the priced rows only, by kind: `input`, `cache_read`, `cache_write` and `output` |
| `hermes_unpriced_tokens_total` | All tokens of the rows whose model has no price in Git, which the spend does not count |
| `hermes_budget_usd` | The monthly budget of the prepaid credit in Git: 15 USD, with no automatic recharge |
| `hermes_hindsight_spend_usd_total` | The cost in USD of the tokens of Hermes's [Hindsight memory](ai.md#hermes-memory), which counts in the same budget ([#289](https://github.com/JSisques/homelab/issues/289)). Read from the `/metrics` of its daemon, inside the Hermes container, through `docker compose exec`, at the port its profile file records: the input, cached input and output token counters, summed over every label but the model, and priced as Hermes's. The input counter includes the cached tokens. Failed calls are counted too, since a failed call may still have been billed. The counters restart from zero with the daemon, which `increase()` absorbs. Omitted while the daemon cannot be read: before its first start, or while it is down (one line on stderr) |
| `hermes_hindsight_unpriced_tokens_total` | The daemon's tokens of the models with no price in Git |
| `hermes_hindsight_dump_last_success_timestamp_seconds` | When the `hindsight-dump` timer last dumped Hindsight's database for the backups, or found it at rest, in `hermes-hindsight-dump.prom` ([Backup](ai.md#hermes-backup)) |

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `HermesHeartbeatStale` | `time() - hermes_heartbeat_timestamp_seconds{job="alloy", instance="hermes"} > 5 * 60`, or `absent()` of the same series | None | The gateway has not rewritten its state file for over 5 minutes: it is stopped, hangs, or the file does not parse. Also when the metric is missing, before the first start or while the `hermes` LXC is not scraped. The next beat resolves it |
| `HermesBudget` | The sum of `increase(hermes_spend_usd_total{job="alloy", instance="hermes"}[30d])` and of the same over `hermes_hindsight_spend_usd_total`, each given a `source` label first, `> 0.8 * hermes_budget_usd{job="alloy", instance="hermes"}` | None | Hermes and its Hindsight memory have spent over 80% of the 15 USD budget in the last 30 days. The credit does not recharge automatically, and Prometheus keeps 30 days ([ADR-0047](../adr/0047-monitoring-stack.md)), so the rolling 30 days stands for the month. The spend only grows with use, so it needs no `for`. Without the `source` label the two increases would share a label set, which `or` collapses to one; a missing Hindsight series leaves Hermes's spend alone |
| `HermesSpendUnpriced` | `increase(hermes_unpriced_tokens_total{job="alloy", instance="hermes"}[1h]) > 0`, or the counter above 0 with no sample an hour earlier, as when it first appears already above 0 | None | Hermes has used tokens of a model with no price in Git, which the budget alert cannot count, so any use of one alerts |
| `HermesHindsightSpendUnpriced` | The same over `hermes_hindsight_unpriced_tokens_total` | None | Hermes's Hindsight memory has used tokens of a model with no price in Git. A restart of its daemon brings the counter back from zero, and the second line fires as on a first appearance |
| `HermesMemoryDumpStale` | `time() - hermes_hindsight_dump_last_success_timestamp_seconds{job="alloy", instance="hermes"} > 26 * 3600`, or `absent()` of the same series | None | Hindsight's database has not been dumped for the backups for over 26 hours, one late run allowed, so the backups may carry an old or torn copy of it. The deploy runs the dump once, so a missing metric means it never succeeded, or the LXC is not scraped |

The collector runs every minute, so a healthy Hermes shows within a minute plus the scrape interval, and the 5 minutes of the heartbeat are several missed rewrites of the state file. Before the first start neither file exists: the collector removes `hermes.prom`, so `HermesHeartbeatStale` fires on the missing metric. Before the first message the database does not exist: the heartbeat and the budget stay, and the spend counters are omitted, not zero.

Its unit tests, [`monitoring/tests/hermes.yaml`](../../monitoring/tests/hermes.yaml), cover a heartbeat that stops, firing after 5 minutes and not at them, a beat that resolves it, a missing metric, the spend over 80% of the budget firing and one cent below never firing, spend of more than 30 days ago leaving the window, and unpriced tokens firing on any increase of the last hour while a flat counter never fires. For [#289](https://github.com/JSisques/homelab/issues/289) they add the spend of Hermes and Hindsight firing together though neither does alone, one cent below never firing, a Hindsight counter reset absorbed, Hindsight's unpriced tokens firing apart from Hermes's, and a dump over 26 hours old or missing firing while a nightly one never does.

### Check the Hermes alerts acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# The five rules are loaded and healthy, and none fires
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "hermes") | .rules[] | "\(.name) \(.health) \(.state)"'
# HermesHeartbeatStale ok inactive, HermesBudget ok inactive, HermesSpendUnpriced ok inactive,
# HermesHindsightSpendUnpriced ok inactive, HermesMemoryDumpStale ok inactive

# The heartbeat is under 5 minutes old
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=time() - hermes_heartbeat_timestamp_seconds{job="alloy", instance="hermes"}' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
# hermes, a number of seconds below 300

# The budget the HermesBudget alert reads
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=hermes_budget_usd{job="alloy", instance="hermes"}' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
# hermes 15
```

## Hermes gateway alerts

Prometheus alerts on [hermes-gateway](../features/hermes-gateway/operations.md#hermes-gateway), the gateway that carries out the plans Hermes proposes once the owner approves them ([ADR-0095](../adr/0095-hermes-gateways-for-gmail-and-the-nas.md), [#291](https://github.com/JSisques/homelab/issues/291)). The gateway writes its own metrics to `hermes-gateway.prom` in the textfile directory, so Alloy publishes them like the rest of the LXC's ([Scrape targets](observability.md#scrape-targets)). The rules are the group `hermes-gateway` of [`rules/hermes.yaml`](../../monitoring/monitoring/prometheus/rules/hermes.yaml) and reach the owner on Telegram through [Alertmanager](observability.md#alertmanager). Their labels are `job` and `instance`, `hermes-gateway`.

| Metric | What it is |
|--------|------------|
| `hermes_gateway_heartbeat_timestamp_seconds` | When the gateway last turned its loop, at most 20 seconds apart: a long poll of Telegram of 10 seconds, or 10 more after a failed one. Written only while its MCP server runs, so a gateway Hermes cannot reach does not beat |
| `hermes_gateway_plan_steps_total{step=...}` | The steps of every plan: `proposed`, `approved`, `rejected`, `expired`, `done` and `failed`. Every step is present from zero, and the counts are kept in the gateway's state, so a restart does not reset them |

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `HermesGatewayHeartbeatStale` | `time() - hermes_gateway_heartbeat_timestamp_seconds{job="alloy", instance="hermes-gateway"} > 5 * 60`, or `absent()` of the same series | None | The gateway has not beaten for over 5 minutes: it is stopped, hangs, or its MCP server stopped. Also when the metric is missing, before the first start or while the LXC is not scraped |
| `HermesGatewayPlanFailed` | `increase(hermes_gateway_plan_steps_total{job="alloy", instance="hermes-gateway", step="failed"}[1h]) > 0` | None | A plan the owner approved could not be carried out, or the gateway stopped while carrying it out. It fires for an hour; the plan and its result are in the action log of the [Hermes dashboard](observability.md#hermes-dashboard) |

A counter that first appears above zero, as after a restore of the gateway's state on a new LXC, does not fire: those failures are old.

Its unit tests, in [`monitoring/tests/hermes.yaml`](../../monitoring/tests/hermes.yaml), cover a heartbeat that stops, firing after 5 minutes and not at them, a steady one that never fires, a missing one firing at once, and a failed plan firing for an hour while done and rejected ones never do.

The action log has no alert of its own: Loki runs no ruler, so the failure is counted by the gateway and alerted from Prometheus, and Loki keeps the detail.

## Tailscale alert

Prometheus alerts when the Tailscale node is not connected, from the connection metrics the `tailscale` LXC publishes ([Connection metrics](network.md#connection-metrics), [#207](https://github.com/JSisques/homelab/issues/207)). The rule is in [`rules/tailscale.yaml`](../../monitoring/monitoring/prometheus/rules/tailscale.yaml) and reaches the owner on Telegram through [Alertmanager](observability.md#alertmanager). Its labels are `job` and `instance`, `tailscale`.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `TailscaleNotConnected` | `last_over_time(tailscale_backend_running{job="alloy", instance="tailscale"}[10m]) == 0`, or `last_over_time((timestamp(tailscale_control_last_contact_timestamp_seconds{job="alloy", instance="tailscale"}) - tailscale_control_last_contact_timestamp_seconds{job="alloy", instance="tailscale"})[11m:1m]) > 15 * 60`, or `absent_over_time()` of the last-contact series over 10 minutes | None | The node is not `Running`, or has not reached the control plane for over 15 minutes. Also when the metric has had no sample for 10 minutes, or never had one: while the `tailscale` LXC is not scraped. The node `Running` and in contact again resolves it |

The collector runs every minute, so a healthy node is `Running` with a contact at most a minute old; 15 minutes cover a control plane unreachable for a while, while a node that stops fires at once, with no `for`. When both conditions hold, the `or` keeps one series, so the node gets one alert. A failed scrape, such as an Alloy restart, marks the series stale at once, so a plain `absent()` would page on one missed scrape; `absent_over_time()` waits 10 minutes without a sample. The other two clauses read the last value of the last 10 minutes with `last_over_time()`, so through such a gap a firing alert keeps firing instead of resolving falsely. The age of the contact is the time of its last sample minus its value, not `time()` minus its value, so a gap does not age it and a `Running` node is not paged while it is not scraped. That subquery looks back 11 minutes, one step more than `absent_over_time()`, so a firing alert does not resolve for a moment between the two clauses.

Its unit tests, [`monitoring/tests/tailscale.yaml`](../../monitoring/tests/tailscale.yaml), cover a running node in contact that never fires, a node not `Running` that fires at once, a contact exactly 15 minutes old that does not fire and an older one that does, a contact timestamp of 0 meaning never in contact, a metric that never existed, a short scrape gap that does not fire on a healthy node and does not resolve a firing alert, a gap that does not age a contact 10 minutes old, a firing alert that lasts a gap of about 10 minutes with samples between subquery steps, metrics that stop for good and fire after 10 minutes, the resolution when the node is in contact again, and one alert when both conditions hold.

## WireGuard alert

Prometheus alerts when the [dynamic DNS](network.md#dynamic-dns) of `vpn.jsisques.net` keeps failing ([#211](https://github.com/JSisques/homelab/issues/211)), from the metric `wireguard-ddns` writes in the `wireguard` LXC after every successful run. The rule is in [`rules/wireguard.yaml`](../../monitoring/monitoring/prometheus/rules/wireguard.yaml) and reaches the owner on Telegram through [Alertmanager](observability.md#alertmanager). Its labels are `job` and `instance`, `wireguard`.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `WireGuardDdnsStale` | `time() - wireguard_ddns_last_success_timestamp_seconds{job="alloy", instance="wireguard"} > 30 * 60`, or `absent()` of the same series | 5 minutes | No run of the updater has succeeded for over 30 minutes: the timer stopped, or every run fails, such as with a revoked `CLOUDFLARE_DDNS_API_TOKEN`, one without its scope, or a Cloudflare API that keeps failing. Also when the metric is missing, before the first successful run or while the `wireguard` LXC is not scraped. The next successful run resolves it |

A successful run is one that wrote nothing, or whose write succeeded. Runs fail while the record still matches the public IP, so without this alert nothing would show the failures until the IP changes, and then clients outside the LAN cannot connect. The timer runs every 5 minutes, so 30 minutes are 6 failed runs in a row; the 5 minutes of `for` keep a Prometheus restart or one missed scrape from firing it.

Its unit tests, [`monitoring/tests/wireguard.yaml`](../../monitoring/tests/wireguard.yaml), cover runs that keep failing, firing only 5 minutes after the last success is 30 minutes old, a success every 5 minutes and 5 failed runs in a row that never fire, a successful run that resolves it, and a missing metric.

## Disk alert

Prometheus alerts when a filesystem of the host or of any LXC is almost full, such as the 32 GB of the [monitoring LXC](observability.md#monitoring-lxc) ([ADR-0047](../adr/0047-monitoring-stack.md)), from the filesystem metrics Grafana Alloy collects ([Grafana Alloy](../architecture/deployment.md#grafana-alloy)). The rule is in [`rules/disk.yaml`](../../monitoring/monitoring/prometheus/rules/disk.yaml) and reaches the owner on Telegram through [Alertmanager](observability.md#alertmanager). Its labels are `job`, `instance`, the LXC's name or `host`, `mountpoint`, `device` and `fstype`, so each filesystem is its own message, and the message names the LXC and the mount point.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `FilesystemAlmostFull` | `node_filesystem_avail_bytes{job="alloy", fstype!="tmpfs"} / node_filesystem_size_bytes{job="alloy", fstype!="tmpfs"} < 0.10` | 15 minutes | A filesystem has had under 10% free for 15 minutes. Freeing space, or raising the `disk` of the LXC in its `lxc.yaml`, resolves it |

A `tmpfs` is memory, not disk, so it is left out. Every other filesystem Alloy reports is watched, including the NAS share of the host, `/mnt/pve/nas`. `lxcfs` reports a size and a free space of `0`, and `0 / 0` never fires. The 15 minutes keep a short burst, such as a large download, from firing it.

Its unit tests, [`monitoring/tests/disk.yaml`](../../monitoring/tests/disk.yaml), cover the root filesystem of an LXC under 10% for 15 minutes, a filesystem at exactly 10%, a mount point other than `/`, space freed before 15 minutes, and a full `tmpfs` and `lxcfs`.

### Check the disk alert acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# The rule is loaded and healthy, and none fires
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "disk") | .rules[] | "\(.name) \(.health) \(.state)"'
# FilesystemAlmostFull ok inactive

# Every watched filesystem, with its free space
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=node_filesystem_avail_bytes{job="alloy", fstype!="tmpfs"} / node_filesystem_size_bytes{job="alloy", fstype!="tmpfs"}' | jq -r '.data.result[] | "\(.metric.instance) \(.metric.mountpoint) \(.value[1])"'
# host /, control /, monitoring / and the other mount points, each with a fraction
```

## Host memory alert

Prometheus alerts when the Proxmox host uses more than 85% of its memory ([ADR-0094](../adr/0094-hermes-personal-assistant.md)), from the memory metrics Grafana Alloy collects ([Grafana Alloy](../architecture/deployment.md#grafana-alloy)). No host memory alert existed before. The rule is in [`rules/memory.yaml`](../../monitoring/monitoring/prometheus/rules/memory.yaml) and reaches the owner on Telegram through [Alertmanager](observability.md#alertmanager). Its labels are `job` and `instance`, `host`.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `HostMemoryHigh` | `1 - node_memory_MemAvailable_bytes{job="alloy", instance="host"} / node_memory_MemTotal_bytes{job="alloy", instance="host"} > 0.85` | 15 minutes | The host has had over 85% of its memory used for 15 minutes. The share is of the memory not available (`MemAvailable`), so the page cache counts as free. The 15 minutes keep a short burst, such as a backup or a large build, from firing it. Freeing memory, or a reboot, resolves it |

Its unit tests, [`monitoring/tests/memory.yaml`](../../monitoring/tests/memory.yaml), cover a host at 86% of its memory firing after 15 minutes and not at 14, a host at 84% that never fires, and a spike over 85% that is back under it before the 15 minutes are up.

### Check the host memory alert acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# The rule is loaded and healthy, and none fires
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "memory") | .rules[] | "\(.name) \(.health) \(.state)"'
# HostMemoryHigh ok inactive

# The share of the host's memory used
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=1 - node_memory_MemAvailable_bytes{job="alloy", instance="host"} / node_memory_MemTotal_bytes{job="alloy", instance="host"}' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
# host, a fraction under 0.85
```

## Container alerts

Prometheus alerts when a Docker container of any LXC stops or keeps restarting, the failures after a deploy that the deploy agent leaves to monitoring ([ADR-0021](../adr/0021-agent-polling-and-health-check.md), [ADR-0043](../adr/0043-health-check-of-changed-containers.md)). They come from the container state every LXC publishes in `containers.prom` ([Container state](../architecture/deployment.md#container-state), [ADR-0049](../adr/0049-container-state-as-a-textfile-metric.md)), rewritten every minute. The rules are in [`rules/containers.yaml`](../../monitoring/monitoring/prometheus/rules/containers.yaml) and reach the owner on Telegram through [Alertmanager](observability.md#alertmanager). Their labels are `job`, `instance`, the LXC's name, and `name`, the container's, so each container is its own alert, and the message names the LXC and the container: `services-loki-1 on monitoring is down`.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `ContainerDown` | `container_running{job="alloy"} == 0` | 5 minutes | A container has not been running for 5 minutes: stopped, paused, or created and never started. Starting it resolves it |
| `ContainerRestarting` | `increase(container_restart_count{job="alloy"}[15m]) >= 3` | None | Docker restarted a container 3 or more times in 15 minutes, the restart loop of the deploy health check ([ADR-0043](../adr/0043-health-check-of-changed-containers.md)). It resolves after 15 minutes without a restart |

Between restarts a container in a loop is running, so `ContainerDown` alone would miss it. The 5 minutes keep a container that a deploy or a reboot replaces from firing `ContainerDown`. A container recreated by a deploy starts its restart count again at `0`, which is not a restart. A container that was removed, such as by `docker compose down`, leaves `containers.prom` and fires neither.

Their unit tests, [`monitoring/tests/containers.yaml`](../../monitoring/tests/containers.yaml), cover a container stopped for 5 minutes and not 4, one running again within 5 minutes, 3 restarts within 15 minutes and the resolution after them, 2 restarts, restarts spread over more than 15 minutes, and a container recreated with its count back at `0`.

### Check the container alerts acceptance criteria

After a deploy of the release that adds them and of the [container state](../architecture/deployment.md#container-state) timer, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# The rules are loaded and healthy, and none fires
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "containers") | .rules[] | "\(.name) \(.health) \(.state)"'
# ContainerDown ok inactive
# ContainerRestarting ok inactive

# Stopping a container fires ContainerDown on Telegram after about 6 minutes.
# Loki is not probed by the blackbox exporter, so no other alert fires.
ssh root@192.168.0.200 'pct exec 202 -- docker stop services-loki-1'
# Telegram: services-loki-1 on monitoring is down
ssh root@192.168.0.200 'pct exec 202 -- docker start services-loki-1'
# Telegram: the resolution, within about 5 minutes
```

## Pilot repositories alerts

Prometheus alerts when someone other than the owner pushes to `main` of one of the [pilot repositories](../security/data-classification.md#protect-main-of-the-pilot-repositories), and when the check that reads them stops ([ADR-0086](../adr/0086-owner-merges-pilot-pull-requests-without-bypass.md), [#235](https://github.com/JSisques/homelab/issues/235)). The check is a systemd timer of the monitoring LXC that reads the public GitHub Events API of the three repositories, without a token, every 5 minutes: it runs neither in the smith LXC nor with smith's credentials. The rules are in [`rules/pilot-merges.yaml`](../../monitoring/monitoring/prometheus/rules/pilot-merges.yaml) and reach the owner on Telegram through [Alertmanager](observability.md#alertmanager). Their labels are `job` and `instance`, `monitoring`, plus `repository` and `actor` for `PilotMainMergedByNonOwner`, one alert per repository and actor; `PilotMergeCheckStale` is a single alert.

| Alert | Expression | `for` | Fires when |
|-------|------------|-------|------------|
| `PilotMainMergedByNonOwner` | `time() - pilot_merges_non_owner_push_timestamp_seconds{job="alloy", instance="monitoring"} < 7 * 86400` | None | The latest push to `main` of a pilot repository by anyone but the owner is less than 7 days old. A merge of a smith pull request shows the actor `jsisques-smith[bot]`. The Events API keeps about 90 days of events, so an older push never fires it. It resolves once the push is 7 days old |
| `PilotMergeCheckStale` | `time() - pilot_merges_last_success_timestamp_seconds{job="alloy", instance="monitoring"} > 1800`, or `absent()` of the same series | 10 minutes | No run of the check has succeeded for over 30 minutes: the timer stopped, or GitHub cannot be read. Also when the metric is missing, before the first run or while the monitoring LXC is not scraped. The next successful run resolves it |

The timer runs every 5 minutes, so 30 minutes are 6 failed runs in a row, and the 10 minutes of `for` keep a Prometheus restart or one missed scrape from firing the stale alert. An expected alert, a merge the owner knows of, is acknowledged with an Alertmanager silence matching its `alertname` and `repository`, while the owner reads the merge on GitHub.

Its unit tests, [`monitoring/tests/pilot-merges.yaml`](../../monitoring/tests/pilot-merges.yaml), cover a non-owner push an hour old that fires naming the repository and the actor, a push exactly 7 and 8 days old that never fires, a check that runs every 5 minutes that never fires, a last success stuck an hour old that fires only after the 10 minutes of `for`, and a missing metric that fires once the `for` has passed.

## Dead man's switch

Alerts when the homelab cannot alert: the monitoring LXC, Prometheus, Alertmanager, the host, the power or the internet connection is down ([ADR-0005](../adr/0005-deploy-observability.md), [ADR-0047](../adr/0047-monitoring-stack.md)). Prometheus has an alert that always fires, `Watchdog`, and Alertmanager sends it to the ping URL of a [Healthchecks.io](https://healthchecks.io) check at a fixed interval. When the pings stop, Healthchecks.io alerts the owner on Telegram, without going through the homelab.

| Setting | Value | Decided by |
|---------|-------|------------|
| Provider | Healthchecks.io, free plan. Telegram is its only channel on that plan | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Rule | `Watchdog`, `expr: vector(1)`, in [`rules/watchdog.yaml`](../../monitoring/monitoring/prometheus/rules/watchdog.yaml). Its unit test, [`monitoring/tests/watchdog.yaml`](../../monitoring/tests/watchdog.yaml), checks that it fires from the first evaluation with no metric at all | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Receiver | `healthchecks`, a webhook to the ping URL, which Healthchecks.io accepts as a `POST`. `send_resolved` is off: when Prometheus stops, `Watchdog` resolves, and that notification would be one more successful ping | [ADR-0047](../adr/0047-monitoring-stack.md) |
| Ping URL | `ALERTMANAGER_HEALTHCHECKS_PING_URL`, a secret of the `monitoring` LXC, declared in [`monitoring/lxc.yaml`](../../monitoring/lxc.yaml). The entrypoint in `compose.yaml` writes it to `/run/healthchecks/ping-url`, on a `tmpfs`, as for the [Telegram keys](observability.md#telegram), and Alertmanager reads it with `url_file` | [ADR-0034](../adr/0034-per-lxc-secrets.md) |

### Heartbeat

The `Watchdog` route of [`alertmanager.yaml`](../../monitoring/monitoring/alertmanager/alertmanager.yaml) and the check in Healthchecks.io must agree:

| Setting | Value | Effect |
|---------|-------|--------|
| `group_wait` | 0 seconds | The first ping is sent as soon as Alertmanager receives `Watchdog` |
| `group_interval` | 1 minute | How often Alertmanager decides whether to ping again |
| `repeat_interval` | 4 minutes | A ping every 4 to 5 minutes: once 4 minutes have passed, the next decision pings, and Alertmanager logs a ping slightly after its decision, so it can wait one more |
| Period, in Healthchecks.io | 5 minutes | The interval Healthchecks.io expects between pings. Longer than the slowest ping, so the check is never shown as late |
| Grace time, in Healthchecks.io | 5 minutes | How long after a missed ping Healthchecks.io waits before it alerts |

So Healthchecks.io alerts between 10 and 11 minutes after the last ping, and a ping that arrives a few minutes late never alerts. A change to the period needs `repeat_interval` to stay at least a minute shorter.

### Create the Healthchecks.io check

Done once, by hand: Healthchecks.io is outside the homelab and has no configuration in Git.

1. Sign up at [healthchecks.io](https://healthchecks.io) with the owner's account, on the free plan.
2. In **Integrations**, add **Telegram** and follow its steps to connect the owner's chat.
3. Add a check named `homelab watchdog`. In **Schedule**, choose **Simple**, with a **Period** of 5 minutes and a **Grace Time** of 5 minutes ([Heartbeat](observability.md#heartbeat)). In its **Notification Methods**, turn on the Telegram integration.
4. Copy its ping URL, `https://hc-ping.com/<uuid>`, to `ALERTMANAGER_HEALTHCHECKS_PING_URL` in your `.env`, its backup ([ADR-0006](../adr/0006-secrets-management.md)) and the `.env` of the control LXC, `/etc/deploy-agent/.env`, as for the [Telegram keys](observability.md#telegram). It must be there before the deploy of the release that adds the dead man's switch: a missing key fails the deploy ([Secrets of an LXC](../security/data-classification.md#secrets-of-an-lxc)).

Check the URL first: `curl -fsS -m 10 <ping URL>` prints `OK`, and the check shows its first ping. The check stays **new** until then, and does not alert.

### Check the dead man's switch acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](post-release-checks.md) until checked.

```bash
# Watchdog fires in Prometheus
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "watchdog") | .rules[] | "\(.name) \(.health) \(.state)"'
# Watchdog ok firing

# Alertmanager pings Healthchecks.io, and no ping failed
curl -fs http://192.168.0.202:9093/metrics | awk '/^alertmanager_notifications(_failed)?_total\{integration="webhook"/ {print $1, $2}'
# alertmanager_notifications_failed_total{...} 0, alertmanager_notifications_total{...} 1 or more

# Healthchecks.io shows the check as up, with a ping every 4 to 5 minutes:
# open https://healthchecks.io/projects/ and the homelab watchdog check

# Stopping Alertmanager makes Healthchecks.io alert on Telegram 10 to 11
# minutes after the last ping. Start it again: its next ping, within a
# minute, sends the recovery to Telegram
ssh root@192.168.0.200 'pct exec 202 -- docker stop services-alertmanager-1'
ssh root@192.168.0.200 'pct exec 202 -- docker start services-alertmanager-1'
```
