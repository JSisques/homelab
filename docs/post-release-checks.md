# Post-release checks

What to check on the server once the deploy agent has applied a release, for changes that CI and `tofu plan` cannot prove. Each item names the change that added it. Remove an item once it has been checked on a deployed release; the commands stay in the document of its domain.

Run every command from any machine on the LAN or the VPN. First, confirm the release is deployed:

```bash
ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service -n 20 -o cat'   # ends with: deploy-agent: vX.Y.Z deployed
ssh root@192.168.0.200 'pct exec 201 -- cat /var/lib/deploy-agent/deployed-version'       # vX.Y.Z
```

## Deploy agent

### Agent of the release ([ADR-0055](decisions/0055-agent-applies-a-release-with-its-own-code.md))

The release that adds it is still applied by the agent before it, so check it on the deploy of the release after it.

- [ ] The deploy is run by the agent of the release, as one process:

  ```bash
  ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service --since -2h -o cat' | grep -E '^deploy-agent: (deploying|starting the agent of|v[0-9.]+ deployed)'
  # deploying vX.Y.Z (deployed: ...), starting the agent of vX.Y.Z, vX.Y.Z deployed
  ```

Details: [domains/control.md](domains/control.md#release-apply).

## Monitoring and observability

### Monitoring LXC ([#83](https://github.com/JSisques/homelab/issues/83))

- [ ] CT `202` exists with the resources of [ADR-0047](decisions/0047-monitoring-stack.md):

  ```bash
  ssh root@192.168.0.200 'pct config 202' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
  # hostname: monitoring, cores: 2, memory: 4096, rootfs: ...,size=32G, net0: ...ip=192.168.0.202/24..., tags: lxc;monitoring
  ```

- [ ] Its Alloy endpoint serves system metrics:

  ```bash
  curl -fs http://192.168.0.202:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep '^node_load1'
  # node_load1 and a value
  ```

- [ ] Docker in it logs to the journal:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- docker info --format "{{.LoggingDriver}}"'   # journald
  ```

- [ ] Nothing is left to apply:

  ```bash
  set -a; . ./.env; set +a
  tofu plan   # No changes
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-acceptance-criteria).

### Prometheus ([#84](https://github.com/JSisques/homelab/issues/84))

- [ ] Every LXC and the host are `up`:

  ```bash
  curl -fs http://192.168.0.202:9090/api/v1/targets | jq -r '.data.activeTargets[] | "\(.labels.instance) \(.health)"'
  # host up, control up, monitoring up
  ```

- [ ] `deploy_last_exit_code` of the control LXC can be queried:

  ```bash
  curl -fs 'http://192.168.0.202:9090/api/v1/query?query=deploy_last_exit_code' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
  # control 0
  ```

- [ ] Retention is 30 days:

  ```bash
  curl -fs http://192.168.0.202:9090/api/v1/status/runtimeinfo | jq -r .data.storageRetention   # 30d
  ```

- [ ] Its limits and restart policy:

  ```bash
  ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-prometheus-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
  # 1000000000 1073741824 unless-stopped
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-prometheus-acceptance-criteria).

### Loki ([#85](https://github.com/JSisques/homelab/issues/85))

- [ ] A push from the LAN is accepted, and can be read back:

  ```bash
  curl -s -o /dev/null -w '%{http_code}\n' -H 'Content-Type: application/json' -X POST http://192.168.0.202:3100/loki/api/v1/push \
    --data "{\"streams\":[{\"stream\":{\"job\":\"check\"},\"values\":[[\"$(date +%s%N)\",\"hello loki\"]]}]}"
  # 204
  curl -fsG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={job="check"}' | jq -r '.data.result[].values[][1]'
  # hello loki
  ```

- [ ] Retention is 30 days, applied by the compactor:

  ```bash
  curl -fs http://192.168.0.202:3100/config | yq '.compactor.retention_enabled, .limits_config.retention_period'   # true, 30d
  ```

- [ ] Its limits and restart policy:

  ```bash
  ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-loki-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
  # 500000000 1073741824 unless-stopped
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-loki-acceptance-criteria).

### Journal shipped to Loki ([#86](https://github.com/JSisques/homelab/issues/86))

- [ ] Every LXC and the host send their journal:

  ```bash
  curl -fsG http://192.168.0.202:3100/loki/api/v1/label/instance/values | jq -r '.data[]'
  # control, host, monitoring
  ```

- [ ] The deploy agent's logs and a container's logs can be filtered by LXC:

  ```bash
  curl -fsG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="control", unit="deploy-agent.service"}' | jq -r '.data.result[].values[][1]' | head -3
  # deploy-agent: vX.Y.Z ...
  curl -fsG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="monitoring", container="services-loki-1"}' | jq -r '.data.result[].values[][1]' | head -3
  # Loki's own log lines
  ```

- [ ] Alloy has no access to the Docker socket:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- runuser -u alloy -- test -w /var/run/docker.sock; echo $?'   # 1
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-loki-acceptance-criteria).

### Alertmanager ([#87](https://github.com/JSisques/homelab/issues/87))

Before the release is deployed, `ALERTMANAGER_TELEGRAM_BOT_TOKEN` and `ALERTMANAGER_TELEGRAM_CHAT_ID` must be in the `.env` of the control LXC, or the deploy fails ([Telegram](domains/monitoring.md#telegram)).

- [ ] Prometheus sends its alerts to Alertmanager:

  ```bash
  curl -fs http://192.168.0.202:9090/api/v1/alertmanagers | jq -r '.data.activeAlertmanagers[].url'
  # http://alertmanager:9093/api/v2/alerts
  ```

- [ ] A test alert reaches the owner on Telegram within 30 seconds:

  ```bash
  curl -fsS -X POST -H 'Content-Type: application/json' http://192.168.0.202:9093/api/v2/alerts \
    -d '[{"labels":{"alertname":"TelegramTest","instance":"test"}}]'
  ```

- [ ] Its resolution reaches the owner within 5 minutes. Send it only after the first message arrives:

  ```bash
  curl -fsS -X POST -H 'Content-Type: application/json' http://192.168.0.202:9093/api/v2/alerts \
    -d "[{\"labels\":{\"alertname\":\"TelegramTest\",\"instance\":\"test\"},\"endsAt\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\"}]"
  ```

- [ ] No notification to Telegram failed:

  ```bash
  curl -fs http://192.168.0.202:9093/metrics | awk '/^alertmanager_notifications_failed_total\{integration="telegram"/ {s += $2} END {print s + 0}'
  # 0
  ```

- [ ] Its limits and restart policy:

  ```bash
  ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-alertmanager-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
  # 250000000 134217728 unless-stopped
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-alertmanager-acceptance-criteria).

### Grafana ([#88](https://github.com/JSisques/homelab/issues/88))

Before the release is deployed, `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD` must be in the `.env` of the control LXC, or the deploy fails ([Admin password](domains/monitoring.md#admin-user)). Run the commands with it loaded:

```bash
set -a; . ./.env; set +a
G=http://192.168.0.202:3000
```

- [ ] `GRAFANA_ADMIN_USER` is the only user, and a Grafana server admin:

  ```bash
  curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/users" | jq -r '.[] | "\(.login) \(.isAdmin)"'
  # jsisques true
  ```

- [ ] Both data sources work, with no clicks:

  ```bash
  for uid in prometheus loki; do curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/datasources/uid/$uid/health" | jq -r "\"$uid \(.status)\""; done
  # prometheus OK, loki OK
  ```

- [ ] The `Homelab` dashboard folder exists:

  ```bash
  curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/folders/homelab" | jq -r .title   # Homelab
  ```

- [ ] Explore can query metrics:

  ```bash
  curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
    -d '{"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"uid":"prometheus"},"expr":"up","instant":true}]}' \
    | jq -r '.results.A.frames[].schema.fields[1].labels.instance'
  # host, control, monitoring
  ```

- [ ] Explore can query logs:

  ```bash
  curl -fsS -H 'Content-Type: application/json' -X POST http://192.168.0.202:3100/loki/api/v1/push \
    --data "{\"streams\":[{\"stream\":{\"job\":\"check\"},\"values\":[[\"$(date +%s%N)\",\"hello grafana\"]]}]}"
  curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
    -d '{"from":"now-1h","to":"now","queries":[{"refId":"A","datasource":{"uid":"loki"},"expr":"{job=\"check\"}","queryType":"range"}]}' \
    | jq -r '.results.A.frames[0].data.values[2][]'
  # hello grafana
  ```

- [ ] Its limits and restart policy:

  ```bash
  ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-grafana-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
  # 250000000 536870912 unless-stopped
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-grafana-acceptance-criteria).

### LXC overview dashboard ([#94](https://github.com/JSisques/homelab/issues/94))

After the Grafana checks above, with the same variables loaded.

- [ ] The dashboard is in the `Homelab` folder, provisioned from Git:

  ```bash
  curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/dashboards/uid/lxc-overview" | jq -r '"\(.dashboard.title) \(.meta.folderUid) \(.meta.provisioned)"'
  # LXC overview homelab true
  ```

- [ ] Its `LXC` variable offers every LXC and the host:

  ```bash
  curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
    -d '{"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"uid":"prometheus"},"expr":"group by (instance) (node_cpu_seconds_total{job=\"alloy\"})","instant":true}]}' \
    | jq -r '.results.A.frames[].schema.fields[1].labels.instance'
  # control, host, monitoring
  ```

- [ ] In `http://192.168.0.202:3000/d/lxc-overview`, picking `monitoring` in `LXC` shows only `monitoring`, with data in every panel.

Details: [domains/monitoring.md](domains/monitoring.md#check-the-lxc-overview-dashboard-acceptance-criteria).

### Deploy agent dashboard ([#95](https://github.com/JSisques/homelab/issues/95))

After the Grafana checks above, with the same variables loaded.

- [ ] The dashboard is in the `Homelab` folder, provisioned from Git:

  ```bash
  curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/dashboards/uid/deploy-agent" | jq -r '"\(.dashboard.title) \(.meta.folderUid) \(.meta.provisioned)"'
  # Deploy agent homelab true
  ```

- [ ] Its version panel reads the deployed version:

  ```bash
  curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
    -d '{"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"uid":"prometheus"},"expr":"deploy_deployed_version_info{job=\"alloy\", instance=\"control\"}","instant":true}]}' \
    | jq -r '.results.A.frames[].schema.fields[1].labels.version'
  # the release just deployed, such as v0.2.0
  ```

- [ ] `http://192.168.0.202:3000/d/deploy-agent` shows that version, `None` as pending, `0 (success)` and a last success in green.

Details: [domains/monitoring.md](domains/monitoring.md#check-the-deploy-agent-dashboard-acceptance-criteria).

### Blackbox exporter ([#89](https://github.com/JSisques/homelab/issues/89))

- [ ] The three checks succeed:

  ```bash
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=probe_success' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
  # http://192.168.0.202:3000/api/health 1, http://192.168.0.202:9090/-/healthy 1, https://192.168.0.200:8006/ 1
  ```

- [ ] Stopping Grafana fires `ProbeFailed` on Telegram after about 3 minutes, and starting it again sends the resolution within 5 minutes:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- docker stop services-grafana-1'
  ssh root@192.168.0.200 'pct exec 202 -- docker start services-grafana-1'
  ```

- [ ] Its limits and restart policy:

  ```bash
  ssh root@192.168.0.200 "pct exec 202 -- docker inspect services-blackbox-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
  # 100000000 67108864 unless-stopped
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-blackbox-exporter-acceptance-criteria).

### Availability dashboard ([#96](https://github.com/JSisques/homelab/issues/96))

After the Grafana and blackbox exporter checks above, with the same variables loaded.

- [ ] The dashboard is in the `Homelab` folder, provisioned from Git:

  ```bash
  curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" "$G/api/dashboards/uid/availability" | jq -r '"\(.dashboard.title) \(.meta.folderUid) \(.meta.provisioned)"'
  # Availability homelab true
  ```

- [ ] Its Checks panel reads every check, `Up`:

  ```bash
  curl -fsS -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" -H 'Content-Type: application/json' "$G/api/ds/query" \
    -d '{"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"uid":"prometheus"},"expr":"max by (instance) (probe_success{job=\"blackbox\"} or on(instance) up{job=\"blackbox\"})","instant":true}]}' \
    | jq -r '.results.A.frames[] | "\(.schema.fields[1].labels.instance) \(.data.values[1][0])"'
  # http://192.168.0.202:3000/api/health 1, http://192.168.0.202:9090/-/healthy 1, https://192.168.0.200:8006/ 1
  ```

- [ ] A failing check is red at a glance: with `http://192.168.0.202:3000/d/availability` open, stop the blackbox exporter, check that every check shows `Down` in red within 30 seconds, and start it again within 2 minutes, before `ProbeFailed` fires:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- docker stop services-blackbox-1'
  ssh root@192.168.0.200 'pct exec 202 -- docker start services-blackbox-1'
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-availability-dashboard-acceptance-criteria).

### Deploy alerts ([#90](https://github.com/JSisques/homelab/issues/90))

- [ ] The three rules are loaded and healthy, and none fires:

  ```bash
  curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "deploy") | .rules[] | "\(.name) \(.health) \(.state)"'
  # DeployFailed ok inactive, DeployAgentStale ok inactive, DeployVersionHeld ok inactive
  ```

- [ ] Stopping the agent timer fires `DeployAgentStale` on Telegram about 75 minutes after the last successful run, and starting it again sends the resolution within 10 minutes:

  ```bash
  ssh root@192.168.0.200 'pct exec 201 -- systemctl stop deploy-agent.timer'
  ssh root@192.168.0.200 'pct exec 201 -- systemctl start deploy-agent.timer'
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-deploy-alerts-acceptance-criteria).

### Deploy drift alert ([#126](https://github.com/JSisques/homelab/issues/126))

- [ ] `deploy_latest_version_info` matches the latest GitHub release, and the deployed version:

  ```bash
  curl -fs https://api.github.com/repos/JSisques/homelab/releases/latest | jq -r .tag_name
  curl -fs 'http://192.168.0.202:9090/api/v1/query?query=deploy_latest_version_info' | jq -r '.data.result[].metric.version'
  curl -fs 'http://192.168.0.202:9090/api/v1/query?query=deploy_deployed_version_info' | jq -r '.data.result[].metric.version'
  # The same tag three times
  ```

- [ ] `DeployDrift` is loaded, healthy and inactive while they match:

  ```bash
  curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "deploy") | .rules[] | select(.name == "DeployDrift") | "\(.name) \(.health) \(.state)"'
  # DeployDrift ok inactive
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-deploy-alerts-acceptance-criteria).

### Dead man's switch ([#91](https://github.com/JSisques/homelab/issues/91))

Before the release is deployed, create the Healthchecks.io check and put its ping URL in `ALERTMANAGER_HEALTHCHECKS_PING_URL` in the `.env` of the control LXC, or the deploy fails ([Create the Healthchecks.io check](domains/monitoring.md#create-the-healthchecksio-check)).

- [ ] `Watchdog` fires, and Alertmanager pings Healthchecks.io with no failure:

  ```bash
  curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "watchdog") | .rules[] | "\(.name) \(.health) \(.state)"'
  # Watchdog ok firing
  curl -fs http://192.168.0.202:9093/metrics | awk '/^alertmanager_notifications(_failed)?_total\{integration="webhook"/ {print $1, $2}'
  # failed 0, total 1 or more
  ```

- [ ] Healthchecks.io shows the `homelab watchdog` check as up.

- [ ] Stopping Alertmanager makes Healthchecks.io alert on Telegram 10 to 11 minutes after the last ping, and starting it again sends the recovery within a minute:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- docker stop services-alertmanager-1'
  ssh root@192.168.0.200 'pct exec 202 -- docker start services-alertmanager-1'
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-dead-mans-switch-acceptance-criteria).

### Disk alert ([#92](https://github.com/JSisques/homelab/issues/92))

- [ ] `FilesystemAlmostFull` is loaded, healthy and inactive:

  ```bash
  curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "disk") | .rules[] | "\(.name) \(.health) \(.state)"'
  # FilesystemAlmostFull ok inactive
  ```

- [ ] It watches the filesystems of the host and of every LXC, including `/` of `monitoring`:

  ```bash
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=node_filesystem_avail_bytes{job="alloy", fstype!="tmpfs"} / node_filesystem_size_bytes{job="alloy", fstype!="tmpfs"}' | jq -r '.data.result[] | "\(.metric.instance) \(.metric.mountpoint) \(.value[1])"'
  # host /, control /, monitoring / and the other mount points, each with a fraction
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-disk-alert-acceptance-criteria).

### Container state metrics ([#98](https://github.com/JSisques/homelab/issues/98))

- [ ] The timer runs in every LXC, and the one with no containers serves an empty set:

  ```bash
  ssh root@192.168.0.200 'for ct in $(pct list | awk "NR>1 {print \$1}"); do pct exec $ct -- systemctl is-active container-metrics.timer container-metrics.service; done'
  # active, then inactive (not failed), for each LXC
  curl -fs http://192.168.0.201:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep -c '^container_'
  # 0
  ```

- [ ] `monitoring` serves the three metrics for its containers:

  ```bash
  curl -fs http://192.168.0.202:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep '^container_'
  # container_running, container_restart_count and, for an image with a health check, container_healthy, per container
  ```

- [ ] Stopping a container sets its running metric to `0` within a minute:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- docker stop services-blackbox-1'; sleep 70
  curl -fs http://192.168.0.202:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep '^container_running{name="services-blackbox-1"}'
  # container_running{name="services-blackbox-1"} 0
  ssh root@192.168.0.200 'pct exec 202 -- docker start services-blackbox-1'
  ```

Details: [domains/platform.md](domains/platform.md#container-state).

### Container alerts ([#93](https://github.com/JSisques/homelab/issues/93))

After the container state metrics above are checked.

- [ ] `ContainerDown` and `ContainerRestarting` are loaded, healthy and inactive:

  ```bash
  curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "containers") | .rules[] | "\(.name) \(.health) \(.state)"'
  # ContainerDown ok inactive
  # ContainerRestarting ok inactive
  ```

- [ ] Stopping a container fires the alert on Telegram, naming the LXC and the container, and starting it resolves it:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- docker stop services-loki-1'
  # Telegram, after about 6 minutes: services-loki-1 on monitoring is down
  ssh root@192.168.0.200 'pct exec 202 -- docker start services-loki-1'
  # Telegram, within about 5 minutes: the resolution
  ```

Details: [domains/monitoring.md](domains/monitoring.md#check-the-container-alerts-acceptance-criteria).

## Network

### AdGuard Home replicas ([#144](https://github.com/JSisques/homelab/issues/144))

Before the deploy, the `.env` of the control LXC needs `ADGUARD_ADMIN_PASSWORD` and `ADGUARD_ADMIN_PASSWORD_HASH` ([Admin user](domains/network.md#admin-user)).

- [ ] CT `203` and `204` exist with the resources of [ADR-0060](decisions/0060-adguard-home-replicas-configured-from-git.md):

  ```bash
  for ct in 203 204; do ssh root@192.168.0.200 "pct config $ct" | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'; done
  # hostname: adguard-home-1 (then -2), cores: 1, memory: 512, rootfs: ...,size=8G, net0: ...ip=192.168.0.203/24 (then .204)..., tags: lxc;network
  ```

- [ ] Both replicas resolve `engram.homelab.jsisques.net` to the `engram` LXC, and the rest of the internet:

  ```bash
  for r in 192.168.0.203 192.168.0.204; do dig @$r +short engram.homelab.jsisques.net; done   # 192.168.0.205, twice
  for r in 192.168.0.203 192.168.0.204; do dig @$r +short example.com | head -n 1; done        # an address, twice
  ```

- [ ] With the primary stopped, the replica still answers:

  ```bash
  ssh root@192.168.0.200 'pct exec 203 -- docker stop services-adguard-home-1'
  dig @192.168.0.204 +short engram.homelab.jsisques.net   # 192.168.0.205
  ssh root@192.168.0.200 'pct exec 203 -- docker start services-adguard-home-1'
  ```

- [ ] A change made on the primary reaches the replica within 5 minutes, and a restart of the primary undoes it: add the rewrite `check.homelab.jsisques.net` to `192.168.0.250` at `http://192.168.0.203/` (Filters, DNS rewrites), then:

  ```bash
  dig @192.168.0.204 +short check.homelab.jsisques.net   # 192.168.0.250, within 5 minutes
  ssh root@192.168.0.200 'pct exec 203 -- docker restart services-adguard-home-1'
  dig @192.168.0.203 +short check.homelab.jsisques.net   # no 192.168.0.250
  ```

- [ ] Every container restarts unless stopped, with its limits:

  ```bash
  ssh root@192.168.0.200 "pct exec 203 -- docker inspect services-adguard-home-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
  # 1000000000 268435456 unless-stopped
  ssh root@192.168.0.200 "pct exec 204 -- docker inspect services-adguard-home-1 services-adguard-home-sync-1 --format '{{.Name}} {{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
  # /services-adguard-home-1 750000000 268435456 unless-stopped
  # /services-adguard-home-sync-1 250000000 67108864 unless-stopped
  ```

- [ ] On the router, set the DHCP DNS servers to `192.168.0.203` (first) and `192.168.0.204` (second), instead of its own address ([Point the LAN at the replicas](domains/network.md#point-the-lan-at-the-replicas)). Then reconnect a client to the LAN, so it renews its lease, and check it uses both replicas and resolves without naming a server:

  ```bash
  resolvectl status | grep 'DNS Servers'        # Linux: 192.168.0.203 192.168.0.204
  ipconfig /all | findstr /C:"DNS"              # Windows: 192.168.0.203 and 192.168.0.204
  nslookup engram.homelab.jsisques.net          # Address: 192.168.0.205
  ```

Details: [domains/network.md](domains/network.md#check-the-dns-acceptance-criteria).