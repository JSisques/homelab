---
title: "Post-release checks: v0.3.0"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# Post-release checks: v0.3.0

Checks of the changes that shipped in v0.3.0, run on the server on 2026-12-03 and archived when they left the live list. v0.3.0 itself never finished its deploy: its `services.yaml` failed on the `smith` LXC (fixed in [v0.3.2](../v0.3.2/check-list.md)), so these were run while the agent retried v0.3.0 and v0.3.1, which had applied every LXC but `smith`'s services, and the ones that needed a complete deploy again on v0.3.2. What needed Engram's certificate is in [v0.3.1](../v0.3.1/check-list.md). Every ticked item passed. Unticked items stayed in [post-release-checks.md](../../post-release-checks.md), with the reason given here.

Run every command from any machine on the LAN or the VPN. First, confirm the release is deployed:

```bash
ssh root@192.168.0.200 'pct exec 201 -- journalctl -u deploy-agent.service -n 20 -o cat'   # ends with: deploy-agent: vX.Y.Z deployed
ssh root@192.168.0.200 'pct exec 201 -- cat /var/lib/deploy-agent/deployed-version'       # vX.Y.Z
```

## Network

### AdGuard Home replicas ([#144](https://github.com/JSisques/homelab/issues/144))

- [x] CT `203` and `204` exist with the resources of [ADR-0060](../../../adr/0060-adguard-home-replicas-configured-from-git.md):

  ```bash
  for ct in 203 204; do ssh root@192.168.0.200 "pct config $ct" | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'; done
  # hostname: adguard-home-1 (then -2), cores: 1, memory: 512, rootfs: ...,size=8G, net0: ...ip=192.168.0.203/24 (then .204)..., tags: lxc;network
  ```

- [x] Both replicas resolve `engram.homelab.jsisques.net` to the `engram` LXC, and the rest of the internet:

  ```bash
  for r in 192.168.0.203 192.168.0.204; do dig @$r +short engram.homelab.jsisques.net; done   # 192.168.0.205, twice
  for r in 192.168.0.203 192.168.0.204; do dig @$r +short example.com | head -n 1; done        # an address, twice
  ```

- [x] With the primary stopped, the replica still answers:

  ```bash
  ssh root@192.168.0.200 'pct exec 203 -- docker stop services-adguard-home-1'
  dig @192.168.0.204 +short engram.homelab.jsisques.net   # 192.168.0.205
  ssh root@192.168.0.200 'pct exec 203 -- docker start services-adguard-home-1'
  ```

- [x] A change made on the primary reaches the replica within 5 minutes, and a restart of the primary undoes it. The rewrite was added through the API (`POST /control/rewrite/add`) instead of the web interface; it reached the replica in 270 seconds:

  ```bash
  dig @192.168.0.204 +short check.homelab.jsisques.net   # 192.168.0.250, within 5 minutes
  ssh root@192.168.0.200 'pct exec 203 -- docker restart services-adguard-home-1'
  dig @192.168.0.203 +short check.homelab.jsisques.net   # no 192.168.0.250
  ```

- [x] Every container restarts unless stopped, with its limits:

  ```bash
  ssh root@192.168.0.200 "pct exec 203 -- docker inspect services-adguard-home-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
  # 1000000000 268435456 unless-stopped
  ssh root@192.168.0.200 "pct exec 204 -- docker inspect services-adguard-home-1 services-adguard-home-sync-1 --format '{{.Name}} {{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
  # /services-adguard-home-1 750000000 268435456 unless-stopped
  # /services-adguard-home-sync-1 250000000 67108864 unless-stopped
  ```

- [ ] The router hands out both replicas over DHCP. Not checked: the router has a single DNS field, set to `192.168.0.203`, and no client was checked yet.

Details: [domains/network.md](../../network.md#check-the-dns-acceptance-criteria).

### Egress proxy ([#145](https://github.com/JSisques/homelab/issues/145))

- [x] CT `206` exists with the resources of [ADR-0061](../../../adr/0061-egress-proxy-squid-from-debian-packages.md), and Squid runs:

  ```bash
  ssh root@192.168.0.200 'pct config 206' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
  # hostname: egress-proxy, cores: 1, memory: 512, rootfs: ...,size=8G, net0: ...ip=192.168.0.206/24..., tags: lxc;network
  ssh root@192.168.0.200 'pct exec 206 -- squid -k check && echo running'   # running
  ```

- [x] From smith's address `api.github.com` is tunneled and `example.com` is denied; any other LAN client is refused. The `smith` LXC existed by then, so the `CONNECT` was sent from it instead of from an address the host borrowed:

  ```bash
  ssh root@192.168.0.200 'pct exec 207 -- bash -c '\''for d in api.github.com example.com; do exec 3<>/dev/tcp/192.168.0.206/3128; printf "CONNECT %s:443 HTTP/1.1\r\nHost: %s:443\r\n\r\n" $d $d >&3; echo "$d $(head -n1 <&3)"; exec 3>&-; done'\'''
  # api.github.com HTTP/1.1 200 Connection established, example.com HTTP/1.1 403 Forbidden
  curl -s -o /dev/null -w '%{http_connect}\n' -x http://192.168.0.206:3128 https://api.github.com   # 403
  ```

- [x] The denial of `example.com` is in Loki with its domain:

  ```bash
  curl -sG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="egress-proxy", unit="squid.service"} |= "CONNECT example.com:443"' | jq -r '.data.result[].values[][1]'
  # ... 192.168.0.207 TCP_DENIED/403 ... CONNECT example.com:443 ...
  ```

- [ ] Squid is reloaded, not restarted, on the first release that changes `squid_allowlist`. Not checked: no release has changed it yet.

Details: [domains/network.md](../../../security/threat-model.md#check-the-egress-acceptance-criteria).

### Approval bot ([#146](https://github.com/JSisques/homelab/issues/146))

- [x] The bot runs: `ssh root@192.168.0.200 'pct exec 206 -- systemctl is-active approval-bot'` answers `active`.
- [x] A denial of `example.com` from smith's address sends the owner a Telegram message, and after **Allow for 24 hours** the same `CONNECT` is no longer denied. It was answered `503`, not `200`: Squid tunnels it (`TCP_TUNNEL`) but cannot resolve `example.com`, because the router answers `REFUSED` for that one name. The approval itself works.
- [ ] A message to the bot from any other Telegram account changes nothing. Not checked: it needs a second account.
- [ ] 24 hours later, `example.com` is denied again. Not checked yet: the approval expires on 2026-12-04 at 17:34 UTC.

Details, with the commands: [domains/network.md](../../../features/approval-bot/operations.md#check-the-approval-bot).

## AI

### Engram LXC ([#147](https://github.com/JSisques/homelab/issues/147))

The managed admin `jsisques` and `smith` were created after the first deploy, through Engram Cloud's own address inside its Compose network, since its certificate was not issued yet ([v0.3.1](../v0.3.1/check-list.md)). The admin token is in the owner's password manager, and smith's in the `.env` as `SMITH_ENGRAM_TOKEN`.

- [x] CT `205` exists with the resources of [ADR-0063](../../../adr/0063-engram-lxc-compose-and-managed-users.md), and every container restarts unless stopped:

  ```bash
  ssh root@192.168.0.200 'pct config 205' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
  # hostname: engram, cores: 2, memory: 1024, rootfs: ...,size=16G, net0: ...ip=192.168.0.205/24..., tags: ai;lxc
  ssh root@192.168.0.200 'pct exec 205 -- docker inspect -f "{{.Name}} {{.HostConfig.RestartPolicy.Name}}" services-traefik-1 services-engram-1 services-postgres-1'
  # /services-traefik-1 unless-stopped, /services-engram-1 unless-stopped, /services-postgres-1 unless-stopped
  ```

- [x] `8080` and `5432` are closed from the LAN:

  ```bash
  for port in 8080 5432; do timeout 3 bash -c "exec 3<>/dev/tcp/192.168.0.205/$port" 2>/dev/null && echo "$port open" || echo "$port closed"; done
  # 8080 closed, 5432 closed
  ```

- [x] smith's token pulls `skills` with `200` and `homelab` with `403` (again over HTTPS in [v0.3.1](../v0.3.1/check-list.md)).
- [ ] The owner's PC pushes a memory of `homelab`, and a second PC pulls it. Not checked: it needs the second PC.
- [ ] Delete the copy of the `.env` saved before the Engram keys were added to the control LXC. Not done: it waits for the check above.

Details, with the commands: [domains/ai.md](../../ai.md#check-the-acceptance-criteria).

### Engram backup ([#148](https://github.com/JSisques/homelab/issues/148))

The first backup was started by hand: `engram-backup: uploaded s3://jsisques-homelab-engram-backup/engram/2026-12-03T184924Z.dump.age, 37634 bytes`.

- [x] A dump is in the bucket, and it is an age file (`age-encryption.org/v1`). Listed and read with the backup's own key: the `.env`'s AWS key is OpenTofu's, which cannot list that bucket.
- [x] `EngramBackupStale` is loaded and inactive, and the log of `engram-backup.service` is in Loki.
- [x] The backup's access key lists the backup bucket and gets `AccessDenied` on the state bucket.
- [ ] The next morning, a second dump made by the timer at `03:30` is in the bucket. Not checked yet.

Details, with the commands: [domains/ai.md](../../ai.md#check-the-backup-acceptance-criteria).

### smith LXC and the Proxmox firewall ([#149](https://github.com/JSisques/homelab/issues/149))

- [x] The datacenter firewall is on, accepting by default, and the host's own firewall is off; the host and every LXC without a firewall answer as before:

  ```bash
  ssh root@192.168.0.200 'pvesh get /cluster/firewall/options --output-format json; pvesh get /nodes/pve/firewall/options --output-format json'
  # {"enable":1,"policy_in":"ACCEPT","policy_out":"ACCEPT",...} {"enable":0,...}
  ```

- [x] CT `207` exists with the resources of [ADR-0065](../../../adr/0065-smith-lxc-and-the-proxmox-firewall.md), its interface through the firewall, and Docker running behind the proxy. Docker reports `:3129`, its registry port since [ADR-0073](../../../adr/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md):

  ```bash
  ssh root@192.168.0.200 'pct config 207' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
  # hostname: smith, cores: 2, memory: 4096, rootfs: ...,size=32G, net0: ...,firewall=1,...ip=192.168.0.207/24..., tags: ai;lxc
  ssh root@192.168.0.200 'pct exec 207 -- docker info --format "{{.HTTPSProxy}}"'   # http://egress-proxy.homelab.jsisques.net:3129
  ```

- [x] From the LXC, and from a Docker container in it: `github.com` through the proxy works; `1.1.1.1:443`, every DNS server, the Proxmox host, the deploy agent's LXC and the NAS are blocked; Engram Cloud answers on `443`.
- [x] The logs of `smith` reach Loki.
- [x] `engram`'s firewall accepts only `443` and Prometheus:

  ```bash
  ssh root@192.168.0.200 'cat /etc/pve/firewall/205.fw'   # enable: 1, policy_in: DROP, the 443 and 12345 rules
  ```

Details, with the commands: [domains/ai.md](../../../features/smith-daemon/operations.md#check-the-smith-acceptance-criteria).

### smith credentials ([#150](https://github.com/JSisques/homelab/issues/150))

`SMITH_ENGRAM_TOKEN` was empty when v0.3.0 was published, so `services.yaml` stopped on the `smith` LXC until the managed users existed and the token was in both `.env` files.

- [x] The work App is installed on `agent-radar`, `portfolio` and `skills` only, not on `homelab`.
- [x] In `skills` and `agent-radar`, the work App pushes a branch and opens a pull request, but cannot push to `main`, nor merge, before or after the owner approves; `main` is unchanged. The test pull requests (`skills#36`, `agent-radar#20`) were closed and their branches deleted.
- [ ] The same in `portfolio`. Not checked: `portfolio` has no `smith: only the owner updates main` ruleset; its `protect-main` blocks pushes to `main` but asks for no approval. Applying the ruleset is the owner's decision.
- [x] `jsisques-smith-notify` opens an issue in `homelab` (`homelab#193`, closed) and cannot push (`HTTP 403`).
- [x] Only CT `207` holds the `SMITH_` keys, in a file only root reads. Six keys since [#154](https://github.com/JSisques/homelab/issues/154):

  ```bash
  ssh root@192.168.0.200 'for ct in $(pct list | awk "NR > 1 {print \$1}"); do echo "$ct $(pct exec $ct -- sh -c "cut -d= -f1 /opt/services/.secrets 2>/dev/null | grep -c ^SMITH_")"; done'
  # 207 6, every other CT 0
  ssh root@192.168.0.200 'pct exec 207 -- stat -c "%a %U" /opt/services/.secrets'   # 600 root
  ```

Details, with the commands: [domains/ai.md](../../../security/data-classification.md#check-the-credentials-acceptance-criteria).

### smith work container image ([#151](https://github.com/JSisques/homelab/issues/151))

- [x] The `smith` LXC pulls `ghcr.io/jsisques/smith-work-container:<tag>` through the proxy, with no credential.
- [x] In the container, `claude -p` answers with `SMITH_CLAUDE_CODE_OAUTH_TOKEN`, and no GitHub variable is in its environment.

Details, with the commands: [domains/ai.md](../../../features/smith-daemon/operations.md#check-the-work-container-acceptance-criteria).

### smith runs the work container ([#153](https://github.com/JSisques/homelab/issues/153))

- [x] `smith-daemon.service` runs as UID 1000 in the `docker` group:

  ```bash
  ssh root@192.168.0.200 'pct exec 207 -- sh -c "stat -c %u:%G /proc/\$(systemctl show -p MainPID --value smith-daemon.service)"'
  # 1000:docker
  ```

- [x] An issue labelled `smith` by the owner ends in a pull request from `smith/<n>` that closes it, with the owner asked to review it: `agent-radar#9` became `agent-radar#19`, and `skills#34` became `skills#35`. Each run ends with `cycle failed: DELETE .../labels/smith%3Aworking -> 404`: the next cycle reads `smith:working` again before GitHub's list catches up with its removal; it works again 5 minutes later.
- [x] No container is left after the run, and `/var/lib/smith-daemon/runs/` holds no clone, only the empty folder of the repository.
- [ ] The first time a quota runs out, the journal shows `quota exhausted ... paused until`. Not checked: no quota has run out yet.

### smith notifies on Telegram and logs to Loki ([#154](https://github.com/JSisques/homelab/issues/154))

- [x] CT `207` holds six `SMITH_` keys.
- [x] A run that ends in a pull request sends one Telegram message with its link (`notify ... pull request #19 is ready for review`).
- [x] In Loki, `{unit="smith-daemon.service"} | json | issue="JSisques/skills#34"` shows the GitHub requests of that issue and one `usage` line whose `total` is above 0 (`406188`).
- [x] Squid's access log shows the daemon's `CONNECT api.telegram.org:443` from `192.168.0.207`.

### gentle-ai in the smith work container ([#157](https://github.com/JSisques/homelab/issues/157))

- [x] `opencode run --agent gentle-orchestrator 'Reply with OK'` answers `OK`, from `gentle-orchestrator · opus`, with `SMITH_CLAUDE_CODE_OAUTH_TOKEN` alone.
- [ ] Squid's access log shows no request to `opencode.ai` from those runs, and it leaves the permanent allowlist. Checked, not done: no request to `opencode.ai`, but OpenCode asks `models.opencode.ai`, which the runs do without; removing `opencode.ai` from the allowlist is a change of its own.
- [ ] Native review without a terminal on a high-risk run. Not checked: no run has been high risk yet.

The memory check of this section needed Engram's certificate: [v0.3.1](../v0.3.1/check-list.md).

### smith daemon ([#152](https://github.com/JSisques/homelab/issues/152))

- [x] `smith-daemon.service` is active on CT `207`, as `smith-daemon`:

  ```bash
  ssh root@192.168.0.200 'pct exec 207 -- systemctl show -p ActiveState,User smith-daemon.service'
  # ActiveState=active, User=smith-daemon
  ```

- [x] An issue with the three sections, labelled `smith` by the owner, gets `smith:working` within 5 minutes, and the journal shows the attempt and `taken`.
- [x] The same request is in Loki, under `unit="smith-daemon.service"`.

Details, with the commands: [domains/ai.md](../../../features/smith-daemon/operations.md#check-the-daemon-acceptance-criteria).

### smith's GHCR egress only for its Docker daemon ([#181](https://github.com/JSisques/homelab/issues/181))

- [x] Docker on CT `207` uses `http://egress-proxy.homelab.jsisques.net:3129`, and `DOCKER-USER` holds the rule that rejects `192.168.0.206:3129`.
- [x] From the `smith` LXC, `docker pull ghcr.io/jsisques/smith-work-container:<tag>` works.
- [x] From the work container, a `CONNECT` to `ghcr.io` and to `pkg-containers.githubusercontent.com` on `3128` is answered `403`, and a connection to `3129` is refused. The two denials reached the approval bot; they must not be approved.
- [x] After a reboot of CT `207`, the rule is back before `smith-daemon.service` runs a container: `docker.service` adds it in `ExecStartPost`, and the daemon starts after it.
- [x] `192.168.0.206:3129` has `probe_success` `1` in Prometheus.

Details, with the commands: [domains/ai.md](../../../features/smith-daemon/operations.md#check-the-ghcr-egress-acceptance-criteria).

## Monitoring

### Probes of Engram, AdGuard Home, the egress proxy and smith ([#155](https://github.com/JSisques/homelab/issues/155))

- [x] `192.168.0.203:53`, `192.168.0.204:53`, `192.168.0.206:3128` and the three earlier checks have `probe_success` `1`. Engram's is in [v0.3.1](../v0.3.1/check-list.md).
- [x] The blackbox exporter container uses `192.168.0.203` and `192.168.0.204` as its DNS servers.
- [x] `SmithHeartbeatStale` is `ok inactive`.
- [x] `smith.prom` is published: `time() - smith_heartbeat_timestamp_seconds` for `smith` is below 360 seconds (`192`), and `smith-heartbeat.timer` is active on CT `207`.
- [ ] During a run longer than 15 minutes, `SmithHeartbeatStale` stays inactive. Not checked: the runs lasted 4 to 8 minutes.
- [ ] Stopping smith's daemon while idle fires `SmithHeartbeatStale`, and starting it again resolves it. Not checked on v0.3.0: stopping `smith-daemon.service` alone is undone at once by `smith-daemon.path`, and while v0.3.0 and v0.3.1 were retried, each deploy started the daemon again. Run on [v0.3.2](../v0.3.2/check-list.md).

Details, with the commands: [domains/monitoring.md](../../observability.md#check-the-release-3-probes-acceptance-criteria).
