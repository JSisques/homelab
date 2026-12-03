# Post-release checks

What to check on the server once the deploy agent has applied a release, for changes that CI and `tofu plan` cannot prove. Each item names the change that added it. Remove an item once it has been checked on a deployed release; the commands stay in the document of its domain. The checks that passed on each release are archived in [post-release-checks/](post-release-checks/), one `<version>/check-list.md` per release.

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

### Egress proxy ([#145](https://github.com/JSisques/homelab/issues/145))

- [ ] CT `206` exists with the resources of [ADR-0061](decisions/0061-egress-proxy-squid-from-debian-packages.md), and Squid runs:

  ```bash
  ssh root@192.168.0.200 'pct config 206' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
  # hostname: egress-proxy, cores: 1, memory: 512, rootfs: ...,size=8G, net0: ...ip=192.168.0.206/24..., tags: lxc;network
  ssh root@192.168.0.200 'pct exec 206 -- squid -k check && echo running'   # running
  ```

- [ ] From smith's address, borrowed by the host until the `smith` LXC exists, `api.github.com` is tunneled and `example.com` is denied; any other LAN client is refused:

  ```bash
  ssh root@192.168.0.200 'ip addr add 192.168.0.207/32 dev vmbr0
    for d in api.github.com example.com; do
      curl -s -o /dev/null -w "$d %{http_connect}\n" --interface 192.168.0.207 -x http://192.168.0.206:3128 https://$d
    done
    ip addr del 192.168.0.207/32 dev vmbr0'
  # api.github.com 200, example.com 403
  curl -s -o /dev/null -w '%{http_connect}\n' -x http://192.168.0.206:3128 https://api.github.com   # 403
  ```

- [ ] The denial of `example.com` is in Loki with its domain:

  ```bash
  curl -sG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="egress-proxy", unit="squid.service"} |= "CONNECT example.com:443"' | jq -r '.data.result[].values[][1]'
  # ... 192.168.0.207 TCP_DENIED/403 ... CONNECT example.com:443 ...
  ```

- [ ] On the first release after it that changes `squid_allowlist`, Squid is reloaded, not restarted: the same main process and start time before and after the deploy, and a reconfigure in the journal:

  ```bash
  ssh root@192.168.0.200 'pct exec 206 -- systemctl show -p MainPID -p ActiveEnterTimestamp squid'   # the same values before and after
  ssh root@192.168.0.200 'pct exec 206 -- journalctl -u squid.service --since -1h -o cat' | grep 'Reconfiguring Squid Cache'
  ```

Details: [domains/network.md](domains/network.md#check-the-egress-acceptance-criteria).

### Approval bot ([#146](https://github.com/JSisques/homelab/issues/146))

Before the deploy, the `.env` of the control LXC needs `EGRESS_APPROVAL_TELEGRAM_BOT_TOKEN` and `EGRESS_APPROVAL_TELEGRAM_CHAT_ID` ([Create the bot](domains/network.md#create-the-bot)).

- [ ] The bot runs: `ssh root@192.168.0.200 'pct exec 206 -- systemctl is-active approval-bot'` answers `active`.
- [ ] A denial of `example.com` from smith's address sends the owner a Telegram message, and after **Allow for 24 hours** the same `CONNECT` is answered `200` within a minute.
- [ ] A message to the bot from any other Telegram account changes nothing, and `ignored update from chat=<id>` is in the journal of `approval-bot.service`.
- [ ] 24 hours later, `example.com` is answered `403` again, and the approval and the expiry are in Loki.

Details, with the commands: [domains/network.md](domains/network.md#check-the-approval-bot).

## AI

### Engram LXC ([#147](https://github.com/JSisques/homelab/issues/147))

Before the deploy, the `.env` of the control LXC needs `ENGRAM_CLOUD_TOKEN`, `ENGRAM_JWT_SECRET`, `ENGRAM_CLOUD_TOKEN_PEPPER`, `ENGRAM_POSTGRES_PASSWORD` and `CLOUDFLARE_DNS_API_TOKEN` ([Secrets](domains/ai.md#secrets)). After it, create the managed admin and smith once ([Managed users](domains/ai.md#managed-users)), keep the admin token in the password manager, and put smith's token in the `.env` as `SMITH_ENGRAM_TOKEN` ([smith credentials](domains/ai.md#smith-credentials)).

- [ ] CT `205` exists with the resources of [ADR-0063](decisions/0063-engram-lxc-compose-and-managed-users.md), and every container restarts unless stopped:

  ```bash
  ssh root@192.168.0.200 'pct config 205' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
  # hostname: engram, cores: 2, memory: 1024, rootfs: ...,size=16G, net0: ...ip=192.168.0.205/24..., tags: ai;lxc
  ssh root@192.168.0.200 'pct exec 205 -- docker inspect -f "{{.Name}} {{.HostConfig.RestartPolicy.Name}}" services-traefik-1 services-engram-1 services-postgres-1'
  # /services-traefik-1 unless-stopped, /services-engram-1 unless-stopped, /services-postgres-1 unless-stopped
  ```

- [ ] From the LAN, Engram Cloud answers with a valid Let's Encrypt certificate, and `8080` and `5432` are closed:

  ```bash
  curl -v https://engram.homelab.jsisques.net/health 2>&1 | grep -E 'issuer|SSL certificate verify|"status"'
  # issuer: C=US; O=Let's Encrypt; ..., SSL certificate verify ok, {"service":"engram-cloud","status":"ok"}
  for port in 8080 5432; do timeout 3 bash -c "exec 3<>/dev/tcp/192.168.0.205/$port" 2>/dev/null && echo "$port open" || echo "$port closed"; done
  # 8080 closed, 5432 closed
  ```

- [ ] smith's token pulls `skills` with `200` and `homelab` with `403`.
- [ ] The owner's PC pushes a memory of `homelab`, and a second PC pulls it.
- [ ] Once every check above passes, delete the copy of the `.env` saved before the Engram keys were added to the control LXC:

  ```bash
  ssh root@192.168.0.200 'pct exec 201 -- rm /etc/deploy-agent/.env.bak-engram'
  ssh root@192.168.0.200 'pct exec 201 -- ls /etc/deploy-agent/'   # no .env.bak-engram
  ```

Details, with the commands: [domains/ai.md](domains/ai.md#check-the-acceptance-criteria).

### Engram backup ([#148](https://github.com/JSisques/homelab/issues/148))

Before the deploy, create the key pair, the bucket and its IAM user ([Create the backup bucket](domains/ai.md#create-the-backup-bucket)), and add `ENGRAM_BACKUP_AWS_ACCESS_KEY_ID`, `ENGRAM_BACKUP_AWS_SECRET_ACCESS_KEY` and `ENGRAM_BACKUP_AGE_IDENTITY` to the `.env` of the control LXC. Right after it, start the [first backup](domains/ai.md#first-backup) by hand.

- [ ] A dump is in the bucket, and it is an age file.
- [ ] `EngramBackupStale` is loaded and inactive, and the log of `engram-backup.service` is in Loki.
- [ ] The backup's access key lists the backup bucket and gets `AccessDenied` on the state bucket.
- [ ] The next morning, a second dump made by the timer at `03:30` is in the bucket.

Details, with the commands: [domains/ai.md](domains/ai.md#check-the-backup-acceptance-criteria).

### smith LXC and the Proxmox firewall ([#149](https://github.com/JSisques/homelab/issues/149))

The deploy turns on the datacenter firewall and reboots the `engram` LXC once, to put its interface through it ([Firewall](domains/platform.md#firewall)).

- [ ] The datacenter firewall is on, accepting by default, and the host's own firewall is off; the host and every LXC without a firewall answer as before (Grafana, Prometheus and the Proxmox web interface probes stay up):

  ```bash
  ssh root@192.168.0.200 'pvesh get /cluster/firewall/options --output-format json; pvesh get /nodes/pve/firewall/options --output-format json'
  # {"enable":1,"policy_in":"ACCEPT","policy_out":"ACCEPT",...} {"enable":0,...}
  ```

- [ ] CT `207` exists with the resources of [ADR-0065](decisions/0065-smith-lxc-and-the-proxmox-firewall.md), its interface through the firewall, and Docker running behind the proxy:

  ```bash
  ssh root@192.168.0.200 'pct config 207' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
  # hostname: smith, cores: 2, memory: 4096, rootfs: ...,size=32G, net0: ...,firewall=1,...ip=192.168.0.207/24..., tags: ai;lxc
  ssh root@192.168.0.200 'pct exec 207 -- docker info --format "{{.HTTPSProxy}}"'   # http://egress-proxy.homelab.jsisques.net:3128
  ```

- [ ] From the LXC, and from a Docker container in it: `github.com` through the proxy works; `1.1.1.1:443`, every DNS server, the Proxmox host, the deploy agent's LXC and the NAS are blocked; Engram Cloud answers on `443`.
- [ ] The logs of `smith` reach Loki.
- [ ] `engram` still answers from the LAN with its certificate, and its firewall accepts only `443` and Prometheus:

  ```bash
  curl -s https://engram.homelab.jsisques.net/health   # {"service":"engram-cloud","status":"ok"}
  ssh root@192.168.0.200 'cat /etc/pve/firewall/205.fw'   # enable: 1, policy_in: DROP, the 443 and 12345 rules
  ```

Details, with the commands: [domains/ai.md](domains/ai.md#check-the-smith-acceptance-criteria).

### smith credentials ([#150](https://github.com/JSisques/homelab/issues/150))

Release it only after the release with the `engram` and `smith` LXCs (v0.3.0) is deployed: smith's Engram token can only be issued by a running Engram Cloud, and an empty declared key stops the deploy of the `smith` LXC. Before merging the pull request, in this order:

1. The `engram` LXC passes its checks above, and the managed admin and `smith` exist ([Managed users](domains/ai.md#managed-users)). The last call of step 2 prints smith's token: `SMITH_ENGRAM_TOKEN` in the owner's `.env`.
2. The owner's `.env` sets the five `SMITH_` keys `ai/lxc.yaml` declares ([smith credentials](domains/ai.md#smith-credentials)). `SMITH_WORK_APP_PRIVATE_KEY`, `SMITH_NOTIFY_APP_PRIVATE_KEY`, `SMITH_TELEGRAM_BOT_TOKEN` and `SMITH_CLAUDE_CODE_OAUTH_TOKEN` are set since 2026-12-01; `SMITH_OPENCODE_API_KEY` stays out until the OpenCode Go account exists.
3. The copy of the `.env` in the control LXC gets them, by editing it or by running the agent playbook again ([Install the agent](domains/control.md#install-the-agent)). Every key reads `set`, and no value is printed:

   ```bash
   ssh root@192.168.0.200 "pct exec 201 -- awk -F= '/^SMITH_/ {print \$1, (\$2 == \"\" ? \"empty\" : \"set\")}' /etc/deploy-agent/.env"
   # SMITH_WORK_APP_PRIVATE_KEY set, SMITH_NOTIFY_APP_PRIVATE_KEY set, SMITH_TELEGRAM_BOT_TOKEN set,
   # SMITH_ENGRAM_TOKEN set, SMITH_OPENCODE_API_KEY empty, SMITH_CLAUDE_CODE_OAUTH_TOKEN set
   ```

4. The ruleset is on `main` of the three pilot repositories ([Protect main of the pilot repositories](domains/ai.md#protect-main-of-the-pilot-repositories)).

After the deploy:

- [ ] The Apps pass their checks: `jsisques-smith` is installed only on the pilot repositories and cannot push to `main` nor merge, before or after the owner approves; `jsisques-smith-notify` opens an issue in `homelab` and cannot push ([the commands](domains/ai.md#check-the-credentials-acceptance-criteria)).
- [ ] Only CT `207` holds the `SMITH_` keys, in a file only root reads:

  ```bash
  ssh root@192.168.0.200 'for ct in $(pct list | awk "NR > 1 {print \$1}"); do echo "$ct $(pct exec $ct -- sh -c "cut -d= -f1 /opt/services/.secrets 2>/dev/null | grep -c ^SMITH_")"; done'
  # 207 5, every other CT 0
  ssh root@192.168.0.200 'pct exec 207 -- stat -c "%a %U" /opt/services/.secrets'   # 600 root
  ```

Details, with the commands: [domains/ai.md](domains/ai.md#check-the-credentials-acceptance-criteria).

### smith work container image ([#151](https://github.com/JSisques/homelab/issues/151))

After the merge, the `smith work container image` workflow publishes the image. Before checking, if GitHub created the package private, make it public once ([repository.md](repository.md#smith-work-container-image)). After the deploy that adds `ghcr.io` and `pkg-containers.githubusercontent.com` to the allowlist:

- [ ] The `smith` LXC pulls `ghcr.io/jsisques/smith-work-container:<tag>` through the proxy, with no credential.
- [ ] In the container, `claude -p` answers with `SMITH_CLAUDE_CODE_OAUTH_TOKEN`, and no GitHub variable is in its environment.
- [ ] A memory saved through `opencode run` reaches `skills` with a `smith/` `topic_key`. Replaced by the gentle-ai check below: there is no OpenCode Go key ([ADR-0069](decisions/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)).

Details, with the commands: [domains/ai.md](domains/ai.md#check-the-work-container-acceptance-criteria).

### smith runs the work container ([#153](https://github.com/JSisques/homelab/issues/153))

After the deploy, once the `smith work container image` workflow has published the image of the deployed commit, and after the gentle-ai checks below:

- [ ] `smith-daemon.service` runs as UID 1000 in the `docker` group:

  ```bash
  ssh root@192.168.0.200 'pct exec 207 -- sh -c "stat -c %u:%G /proc/\$(systemctl show -p MainPID --value smith-daemon.service)"'
  # 1000:docker
  ```

- [ ] A test issue in `skills`, labelled `smith` by the owner, ends in a pull request that closes it, with the owner asked to review it; from `smith/<n>` before the release of [ADR-0074](decisions/0074-smith-commits-as-the-owner-on-conventional-branches.md), from `<type>/<n>-<slug>` with commits authored and committed as the owner after it ([the commands](domains/ai.md#check-the-daemon-acceptance-criteria)).
- [ ] No container is left after the run: `docker ps -a --filter label=smith.run=1` prints nothing, and `/var/lib/smith-daemon/runs/` holds no clone.
- [ ] The first time a quota runs out, the journal shows `quota exhausted ... paused until`; if it shows a failed run instead, add the message Claude Code printed to `QUOTA_PATTERNS` in [`rules.py`](../ai/smith/daemon/src/smith_daemon/rules.py).

### smith notifies on Telegram and logs to Loki ([#154](https://github.com/JSisques/homelab/issues/154))

Before merging the pull request: the owner's `.env`, and its copy in the control LXC, set `SMITH_TELEGRAM_CHAT_ID`, the owner's chat with `@JSisquesSmithBot`, checked with a `sendMessage` that arrives ([Other credentials](domains/ai.md#other-credentials)). An empty declared key stops the deploy of the `smith` LXC, and the daemon does not start without it.

After the deploy, once the `smith work container image` workflow has published the image of the deployed commit:

- [ ] CT `207` holds six `SMITH_` keys, the same command as [#150](#smith-credentials-150): `207 6`.
- [ ] A test issue that ends in a pull request sends one Telegram message with its link; a message sent to the bot changes nothing ([the commands](domains/ai.md#check-the-daemon-acceptance-criteria)).
- [ ] In Grafana's **Explore**, `{unit="smith-daemon.service"} | json | issue="JSisques/skills#<number>"` shows the GitHub requests of that issue and one `usage` line whose `total` is above 0. A `usage_unknown` line instead means the image's `opencode stats` did not answer: read the run's last lines in the journal.
- [ ] Squid's access log shows the daemon's `CONNECT api.telegram.org:443` from `192.168.0.207`.

### gentle-ai in the smith work container ([#157](https://github.com/JSisques/homelab/issues/157))

CI checks the agents and their models, native review, the MCP servers and the CodeGraph index of every run before merge. After the merge publishes the image, with the commands of [domains/ai.md](domains/ai.md#check-the-work-container-acceptance-criteria):

- [ ] `opencode run --agent gentle-orchestrator 'Reply with OK'` answers: OpenCode's `claude-agent` provider signs Claude Code in with `SMITH_CLAUDE_CODE_OAUTH_TOKEN` alone, with no `claude auth login`.
- [ ] A memory the orchestrator saves in that run reaches `skills`, attributed to smith, with a `smith/` `topic_key`.
- [ ] Squid's access log shows no request to `opencode.ai` from those runs. Then remove it from the permanent allowlist ([network.md](domains/network.md#allowlists)).
- [ ] Native review without a terminal: on a run whose change is high risk, gentle-ai reviews it and says so instead of asking. Checked in the first smith run of [#153](https://github.com/JSisques/homelab/issues/153).

### smith daemon ([#152](https://github.com/JSisques/homelab/issues/152))

After the deploy, with the labels `smith`, `smith:working` and `smith:blocked` in `skills`:

- [ ] `smith-daemon.service` is active on CT `207`, as a user other than root:

  ```bash
  ssh root@192.168.0.200 'pct exec 207 -- systemctl show -p ActiveState,User smith-daemon.service'
  # ActiveState=active, User=smith-daemon
  ```

- [ ] An issue with the three sections, labelled `smith` by the owner, gets `smith:working` within 5 minutes, and the journal shows the attempt and `taken`.
- [ ] The same request is in Loki, under `unit="smith-daemon.service"`.

Details, with the commands: [domains/ai.md](domains/ai.md#check-the-daemon-acceptance-criteria).

### smith's GHCR egress only for its Docker daemon ([#181](https://github.com/JSisques/homelab/issues/181))

After the deploy that brings the registry port to the egress proxy and to the `smith` LXC, with the commands of [domains/ai.md](domains/ai.md#check-the-ghcr-egress-acceptance-criteria):

- [ ] Docker on CT `207` uses `http://egress-proxy.homelab.jsisques.net:3129`, and `DOCKER-USER` holds the rule that rejects `192.168.0.206:3129`.
- [ ] From the `smith` LXC, `docker pull ghcr.io/jsisques/smith-work-container:<tag>` works.
- [ ] From the work container, a `CONNECT` to `ghcr.io` and to `pkg-containers.githubusercontent.com` on `3128` is answered `403`, and a connection to `3129` is refused.
- [ ] After a reboot of CT `207`, the rule is back before `smith-daemon.service` runs a container: `iptables -S DOCKER-USER` shows it.
- [ ] `192.168.0.206:3129` has `probe_success` `1` in Prometheus.

## Monitoring

### Probes of Engram, AdGuard Home, the egress proxy and smith ([#155](https://github.com/JSisques/homelab/issues/155))

After the deploy, with the commands of [domains/monitoring.md](domains/monitoring.md#check-the-release-3-probes-acceptance-criteria):

- [ ] Every check is up: `https://engram.homelab.jsisques.net/health`, `192.168.0.203:53`, `192.168.0.204:53` and `192.168.0.206:3128` have `probe_success` `1`, and so do the three earlier checks.
- [ ] The blackbox exporter container uses `192.168.0.203` and `192.168.0.204` as its DNS servers.
- [ ] Engram's certificate has more than 14 days left, and `CertificateExpiringSoon` and `SmithHeartbeatStale` are `ok inactive`.
- [ ] `smith.prom` is published: `time() - smith_heartbeat_timestamp_seconds` for `smith` is below 360 seconds, and `smith-heartbeat.timer` is active on CT `207`:

  ```bash
  ssh root@192.168.0.200 'pct exec 207 -- systemctl is-active smith-heartbeat.timer'
  # active
  ```

- [ ] During a run longer than 15 minutes, `SmithHeartbeatStale` stays inactive.
- [ ] Stopping `smith-daemon.service` while idle fires `SmithHeartbeatStale` on Telegram 10 to 16 minutes later, and starting it again resolves it.
