# Post-release checks

What to check on the server once the deploy agent has applied a release, for changes that CI and `tofu plan` cannot prove. Each item names the change that added it. Remove an item once it has been checked on a deployed release; the commands stay in the document of its domain.

Run every command from any machine on the LAN or the VPN. First, confirm the release is deployed:

```bash
ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service -n 20 -o cat'   # ends with: deploy-agent: vX.Y.Z deployed
ssh root@192.168.0.200 'pct exec 201 -- cat /var/lib/deploy-agent/deployed-version'       # vX.Y.Z
```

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
