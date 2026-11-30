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
