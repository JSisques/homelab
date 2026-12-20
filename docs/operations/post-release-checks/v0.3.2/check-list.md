---
title: "Post-release checks: v0.3.2"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# Post-release checks: v0.3.2

Checks run on the server on 2026-12-03, after the deploy of v0.3.2, the first of the 0.3 releases to finish, and archived when they left the live list. v0.3.0 and v0.3.1 failed at `services.yaml` on the `smith` LXC: the playbook took `ai/smith/`, the code of smith's daemon and work container, as its Compose project. [#192](https://github.com/JSisques/homelab/pull/192), released in v0.3.2, deploys only a folder with a `compose.yaml`. The checks of the changes of the earlier releases are in [v0.3.0](../v0.3.0/check-list.md) and [v0.3.1](../v0.3.1/check-list.md). Every ticked item passed.

Run every command from any machine on the LAN or the VPN.

## Deploy agent

### The deploy finishes ([#192](https://github.com/JSisques/homelab/pull/192))

- [x] v0.3.2 is deployed, and the next run has nothing to do:

  ```bash
  ssh root@192.168.0.200 'pct exec 201 -- cat /var/lib/deploy-agent/deployed-version'   # v0.3.2
  ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service -n 5 -o cat' | grep 'deploy-agent:'
  # deploy-agent: v0.3.2 is already deployed, nothing to do
  ```

- [x] The deploy alerts resolve, and the latest release, the one the agent read and the deployed one are the same:

  ```bash
  curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "deploy") | .rules[] | "\(.name) \(.health) \(.state)"'
  # DeployFailed, DeployAgentStale, DeployVersionHeld and DeployDrift: ok inactive
  for q in deploy_latest_version_info deploy_deployed_version_info; do curl -fs "http://192.168.0.202:9090/api/v1/query?query=$q" | jq -r '.data.result[].metric.version'; done
  # v0.3.2, twice
  ```

- [x] The `smith` LXC gets its secrets and is skipped as having no Compose project. The copies of `ai/smith/` that the failed runs left in `/opt/services/` were removed by hand, keeping `.secrets`:

  ```bash
  ssh root@192.168.0.200 'pct exec 207 -- ls -A /opt/services'   # .secrets
  ```

Details: [domains/platform.md](../../../architecture/deployment.md).

### Agent of the release ([ADR-0055](../../../adr/0055-agent-applies-a-release-with-its-own-code.md))

Added in v0.2.1, and checkable only on the deploy of a later release. v0.3.2's was the first that finished.

- [x] The deploy is run by the agent of the release, as one process:

  ```bash
  ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service --since -2h -o cat' | grep -E '^deploy-agent: (deploying|starting the agent of|v[0-9.]+ deployed)'
  # deploying v0.3.2 (deployed: v0.2.1), starting the agent of v0.3.2, v0.3.2 deployed
  ```

Details: [domains/control.md](../../../features/deploy-agent/operations.md#release-apply).

## Monitoring

### smith's heartbeat ([#155](https://github.com/JSisques/homelab/issues/155))

Shipped in v0.3.0, and checkable only once no deploy started the daemon again ([v0.3.0](../v0.3.0/check-list.md)).

- [x] Stopping smith's daemon while idle fires `SmithHeartbeatStale` on Telegram, and starting it again resolves it. `smith-daemon.path` starts the service again as soon as it stops, so both are stopped, and only the path unit is started. Stopped at 22:45:36, firing after 11 minutes, inactive 1 minute after the start:

  ```bash
  ssh root@192.168.0.200 'pct exec 207 -- systemctl stop smith-daemon.path smith-daemon.service'
  ssh root@192.168.0.200 'pct exec 207 -- systemctl start smith-daemon.path'
  ```

Details: [domains/monitoring.md](../../observability.md#check-the-release-3-probes-acceptance-criteria).
