# Network

DNS for the LAN, the reverse proxy, the VPNs and the egress proxy. Release 3 builds only the pieces `ai` needs ([ADR-0059](../decisions/0059-release-3-builds-only-the-network-pieces-ai-needs.md)). This document covers what is built so far: the two AdGuard Home replicas, which resolve the names under `homelab.jsisques.net` ([ADR-0056](../decisions/0056-internal-domain-and-tls.md)), and the [egress proxy](#egress-proxy), smith's only way out to the internet ([ADR-0032](../decisions/0032-hermes-network-egress.md)).

## AdGuard Home LXC containers

Defined in [`network/lxc.yaml`](../../network/lxc.yaml) and created, like every LXC, by the [LXC base module](platform.md#lxc-base-module) ([ADR-0025](../decisions/0025-lxc-definitions-in-domain-inventories.md)). The deploy agent creates them with the first release that contains them, and configures them like every LXC: Docker, the `journald` log driver and Alloy ([Release apply](control.md#release-apply)). Each replica has an LXC of its own, so one can fail without the other ([ADR-0002](../decisions/0002-lxc-grouping-rule.md)).

| Setting | `adguard-home-1` | `adguard-home-2` | Decided by |
|---------|------------------|------------------|------------|
| Role | The primary: its configuration comes from Git | The replica, kept a copy of the primary by `adguard-home-sync` | [ADR-0060](../decisions/0060-adguard-home-replicas-configured-from-git.md) |
| Address, VMID | `192.168.0.203`, CT `203` | `192.168.0.204`, CT `204` | [ADR-0060](../decisions/0060-adguard-home-replicas-configured-from-git.md) |
| CPU, memory, disk | 1 core, 512 MiB, 8 GB | 1 core, 512 MiB, 8 GB | [ADR-0060](../decisions/0060-adguard-home-replicas-configured-from-git.md) |
| Tags | `lxc`, `network` | `lxc`, `network` | [container settings](platform.md#container-settings) |
| Secrets | `ADGUARD_ADMIN_PASSWORD_HASH` | `ADGUARD_ADMIN_PASSWORD`, `ADGUARD_ADMIN_PASSWORD_HASH` | [Admin user](#admin-user), [ADR-0034](../decisions/0034-per-lxc-secrets.md) |
| Services | `adguard-home` | `adguard-home`, `adguard-home-sync` | |

The `adguard_home_lxcs` run of the `OpenTofu` CI check fails if `network/lxc.yaml` stops defining both at those addresses and VMIDs, with 1 core, 512 MiB and 8 GB each.

### Check the acceptance criteria

After a deploy of the release that adds them, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

```bash
for ct in 203 204; do ssh root@192.168.0.200 "pct config $ct" | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'; done
# hostname: adguard-home-1 (then -2), cores: 1, memory: 512, rootfs: ...,size=8G, net0: ...ip=192.168.0.203/24 (then .204)..., tags: lxc;network
```

## AdGuard Home

Answers DNS for the LAN: names under `homelab.jsisques.net` from its own records, the rest from the upstreams, with ads and trackers blocked. It runs in the Compose project of each LXC, [`network/adguard-home-1/compose.yaml`](../../network/adguard-home-1/compose.yaml) and [`network/adguard-home-2/compose.yaml.j2`](../../network/adguard-home-2/compose.yaml.j2), which the deploy agent deploys like every domain's services ([Domain services](platform.md#domain-services)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Image | `adguard/adguardhome`, the same version in both Compose files, where Renovate updates it | [ADR-0048](../decisions/0048-one-playbook-deploys-every-domain-compose-project.md) |
| CPU, memory | Up to 1 core on `adguard-home-1`, 0.75 on `adguard-home-2`, and 256 MiB on both, out of the 512 MiB of the LXC | [ADR-0002](../decisions/0002-lxc-grouping-rule.md) |
| Restart | `unless-stopped` | [ADR-0052](../decisions/0052-every-compose-service-restarts-unless-stopped.md) |
| Network | The LXC's own (`network_mode: host`): DNS on port `53`, TCP and UDP, of `192.168.0.203` and `192.168.0.204`, open to every client of the LAN and the VPN | [ADR-0060](../decisions/0060-adguard-home-replicas-configured-from-git.md) |
| Web interface and API | `http://192.168.0.203/` and `http://192.168.0.204/`, as `admin`. Reachable only from the LAN and the VPN | [ADR-0010](../decisions/0010-vpn-only-access.md) |
| Upstreams | `https://dns10.quad9.net/dns-query` and `https://cloudflare-dns.com/dns-query`, both asked at once, the first answer used. Their names are resolved with `9.9.9.10`, `149.112.112.10`, `1.1.1.1` and `1.0.0.1` | [ADR-0060](../decisions/0060-adguard-home-replicas-configured-from-git.md) |
| Filters | The AdGuard DNS filter only, updated every 24 hours | [ADR-0060](../decisions/0060-adguard-home-replicas-configured-from-git.md) |
| Data | The query log (90 days) and statistics (1 day), in the named volume `services_adguard-home-work`. No backup | |
| Health | `healthy` once the web interface answers, so the [health check](control.md#health-check) of a deploy waits for it | |

### Configuration

[`network/adguard-home-1/adguard-home/AdGuardHome.yaml`](../../network/adguard-home-1/adguard-home/AdGuardHome.yaml) holds only the settings this repository decides; AdGuard Home fills in its defaults for the rest. On every start of the primary, the container copies it to its writable configuration, in the named volume `services_adguard-home-conf`, with the [password hash](#admin-user) in place of `@ADGUARD_ADMIN_PASSWORD_HASH@`. AdGuard Home then rewrites that copy, never the file from Git.

**Git wins.** A change made in the web interface of the primary reaches the replica through [sync](#replica), and lasts until the primary restarts. To keep it, commit it to that file; the deploy recreates the primary, and the replica follows within 5 minutes.

### Records

Every name under `homelab.jsisques.net` is a rewrite in `filtering.rewrites` of the primary's file, pointing at the address of the LXC that serves it ([ADR-0022](../decisions/0022-ip-addressing-plan.md)). Their A records exist nowhere else ([ADR-0056](../decisions/0056-internal-domain-and-tls.md)).

| Name | Answer | LXC |
|------|--------|-----|
| `engram.homelab.jsisques.net` | `192.168.0.205` | `engram`, reserved by [ADR-0060](../decisions/0060-adguard-home-replicas-configured-from-git.md) and built by [#147](https://github.com/JSisques/homelab/issues/147) |

To add one, add an entry to that list:

```yaml
    - domain: <service>.homelab.jsisques.net
      answer: 192.168.0.2NN
      enabled: true
```

### Replica

`adguard-home-2` starts from [`network/adguard-home-2/adguard-home/AdGuardHome.yaml`](../../network/adguard-home-2/adguard-home/AdGuardHome.yaml), which holds only the user and the listening addresses, copied only when the replica has no configuration yet. `adguard-home-sync` owns the rest.

| Setting | Value |
|---------|-------|
| Image | `ghcr.io/bakito/adguardhome-sync`, pinned in `compose.yaml.j2`, where Renovate updates it |
| From, to | `http://192.168.0.203` to `http://192.168.0.204`, read from `network/lxc.yaml` when the template is rendered |
| When | At start, then every 5 minutes. It starts only once the replica is healthy |
| What | Everything but DHCP, which is off on both: the router serves it. The user is not copied |
| CPU, memory | 0.25 cores and 64 MiB |
| API, web interface | None (`API_PORT=0`) |
| Logs | Each sync, and each failure, such as the primary being unreachable, in Loki as `{instance="adguard-home-2", container="services-adguard-home-sync-1"}` |

While the primary is down, every sync fails and the replica keeps answering with its last copy.

A change to the replica's own file, or a new password, reaches a replica that already has a configuration only after deleting it. The container then starts from the file again, and the next sync fills in the rest:

```bash
ssh root@192.168.0.200 'pct exec 204 -- sh -c "cd /opt/services && docker compose stop adguard-home-sync adguard-home && docker run --rm -v services_adguard-home-conf:/conf alpine rm /conf/AdGuardHome.yaml && docker compose up -d"'
```

### Admin user

`admin` on both replicas. AdGuard Home reads only a bcrypt hash of its password; `adguard-home-sync` logs in with the password itself. Both are keys of the `.env`, and must match:

| Key | Read by |
|-----|---------|
| `ADGUARD_ADMIN_PASSWORD` | `adguard-home-sync`, from a file the replica's container writes for it on every start, in the volume `services_sync-password` |
| `ADGUARD_ADMIN_PASSWORD_HASH` | AdGuard Home on both replicas |

Write the hash from the password, and put it in the `.env` in single quotes, so that `set -a; . ./.env` does not expand its `$` signs:

```bash
docker run --rm httpd:2.4-alpine htpasswd -B -n -b admin '<password>' | head -n 1 | cut -d: -f2-
# $2y$05$..., saved as ADGUARD_ADMIN_PASSWORD_HASH='$2y$05$...'
```

To change the password, change both keys, deploy, then [reset the replica](#replica), whose user is not synced.

### Point the LAN at the replicas

A manual step on the router, outside the repository. Redo it if the router is replaced.

| Device | Setting |
|--------|---------|
| Router | DHCP hands out `192.168.0.203` as the first DNS server and `192.168.0.204` as the second, instead of its own address |

Clients pick the new servers up when they renew their lease; reconnecting to the network renews it at once. Then, on a client:

```bash
resolvectl status | grep 'DNS Servers'   # Linux: 192.168.0.203 192.168.0.204
ipconfig /all | findstr /C:"DNS"         # Windows: 192.168.0.203 and 192.168.0.204
```

The Proxmox host keeps the router, `192.168.0.1`, as its DNS server ([Proxmox host installation](platform.md#proxmox-host-installation)), and every LXC inherits it, so they do not resolve names under `homelab.jsisques.net`. Both replicas live on the same host: while it reboots, the LAN has no DNS ([open questions](../open-questions.md)).

### Check the DNS acceptance criteria

After the deploy and the router change, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

```bash
for r in 192.168.0.203 192.168.0.204; do dig @$r +short engram.homelab.jsisques.net; done   # 192.168.0.205, twice
for r in 192.168.0.203 192.168.0.204; do dig @$r +short example.com | head -n 1; done        # an address, twice
dig @192.168.0.203 +short doubleclick.net                                                    # 0.0.0.0: blocked
```

With one replica stopped, the other still answers:

```bash
ssh root@192.168.0.200 'pct exec 203 -- docker stop services-adguard-home-1'
dig @192.168.0.204 +short engram.homelab.jsisques.net   # 192.168.0.205
ssh root@192.168.0.200 'pct exec 203 -- docker start services-adguard-home-1'
```

A change made on the primary reaches the replica through sync: add a rewrite in the web interface of `http://192.168.0.203/` (Filters, DNS rewrites), `check.homelab.jsisques.net` to `192.168.0.250`, then wait up to 5 minutes:

```bash
dig @192.168.0.204 +short check.homelab.jsisques.net   # 192.168.0.250
ssh root@192.168.0.200 'pct exec 203 -- docker restart services-adguard-home-1'
dig @192.168.0.203 +short check.homelab.jsisques.net   # no 192.168.0.250: Git wins on restart
```

The next sync removes it from the replica too. Every container restarts unless stopped:

```bash
ssh root@192.168.0.200 "pct exec 203 -- docker inspect services-adguard-home-1 --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
# 1000000000 268435456 unless-stopped
ssh root@192.168.0.200 "pct exec 204 -- docker inspect services-adguard-home-1 services-adguard-home-sync-1 --format '{{.Name}} {{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.RestartPolicy.Name}}'"
# /services-adguard-home-1 750000000 268435456 unless-stopped
# /services-adguard-home-sync-1 250000000 67108864 unless-stopped
```

## Egress proxy

Squid, the only way smith reaches the internet ([ADR-0032](../decisions/0032-hermes-network-egress.md)). It tunnels HTTPS to the domains of two allowlists and refuses everything else, without decrypting TLS. It runs in the `egress-proxy` LXC, installed from the Debian 13 packages by the [`squid` role](../../platform/roles/squid/tasks/main.yaml), not in Docker Compose ([ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.206`, CT `206` | [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| CPU, memory, disk | 1 core, 512 MiB, 8 GB | [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| Tags | `lxc`, `network` | [container settings](platform.md#container-settings) |
| Software | The `squid` package of Debian 13, upgraded by the [base role](platform.md#platform-base-role) with every other package. Docker and Alloy are installed as on every LXC; no Compose project runs | [ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md), [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| Port | `3128`, on every address of the LXC | |
| Clients | `192.168.0.207` only, the address reserved for the `smith` LXC. Any other client, the LXC itself included, gets `403 Forbidden` | [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| What it tunnels | `CONNECT <host>:443` when `<host>` is written exactly as an entry of either list. Plain HTTP, other ports, subdomains of an entry and IP addresses are denied | [ADR-0032](../decisions/0032-hermes-network-egress.md), [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| DNS | Squid resolves the names smith requests, with the LXC's DNS server | [ADR-0032](../decisions/0032-hermes-network-egress.md) |
| Cache | None | |

The `egress_proxy_lxc` run of the `OpenTofu` CI check fails if `network/lxc.yaml` stops defining it at that address and VMID, with 1 core, 512 MiB and 8 GB, or if any LXC other than `smith` takes CT `207` or `192.168.0.207`.

### Allowlists

| List | File in the LXC | Written by |
|------|-----------------|------------|
| Permanent | `/etc/squid/allowlist/permanent.txt` | Every deploy, from `squid_allowlist` in [`network/lxc.yaml`](../../network/lxc.yaml) |
| Temporary | `/etc/squid/allowlist/temporary.txt` | The approval bot ([#146](https://github.com/JSisques/homelab/issues/146)). A deploy only creates it, empty, when it is missing |

The permanent list:

| Domain | For |
|--------|-----|
| `github.com`, `api.github.com`, `codeload.github.com`, `objects.githubusercontent.com` | Clones, the API, archives and release assets |
| `api.anthropic.com` | Claude Code ([ADR-0035](../decisions/0035-hermes-credentials.md)) |
| `opencode.ai` | The OpenCode Go endpoint ([#139](https://github.com/JSisques/homelab/issues/139)) |
| `registry.npmjs.org` | npm packages, including those OpenCode downloads for its providers |

Claude Code's telemetry host, `http-intake.logs.us5.datadoghq.com`, is left out on purpose: smith turns telemetry off with `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` ([ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md)).

To allow a domain permanently, add it to `squid_allowlist` and merge. The deploy writes the file, checks the configuration with `squid -k parse` and runs `squid -k reconfigure`, which loads it without closing open connections. Until the reconfigure succeeds, `/etc/squid/reconfigure.pending` exists, and the next deploy runs it even if nothing else changed. To allow one only for a while, the owner approves it from Telegram (#146).

### Access log

Every request, allowed or denied, is logged twice in Squid's native format:

| Where | Read by |
|-------|---------|
| `/var/log/squid/access.log`, rotated by Debian's logrotate | The approval bot (#146) |
| The systemd journal of `squid.service` | Alloy, which ships it to Loki like every journal entry ([Grafana Alloy](platform.md#grafana-alloy)) |

In Grafana, Explore, Loki, the denials and their domains:

```logql
{instance="egress-proxy", unit="squid.service"} |= "TCP_DENIED"
```

A denied line reads `... 192.168.0.207 TCP_DENIED/403 ... CONNECT example.com:443 - HIER_NONE/- text/html`.

### Check the egress acceptance criteria

After the deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked. The `Squid config` CI check already runs them against the role in a Debian 13 container ([repository.md](../repository.md#ci-checks)).

```bash
ssh root@192.168.0.200 'pct config 206' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
# hostname: egress-proxy, cores: 1, memory: 512, rootfs: ...,size=8G, net0: ...ip=192.168.0.206/24..., tags: lxc;network
ssh root@192.168.0.200 'pct exec 206 -- squid -k check && echo running'   # running
```

Until the `smith` LXC exists, the Proxmox host borrows its address to act as smith, and gives it back:

```bash
ssh root@192.168.0.200 'ip addr add 192.168.0.207/32 dev vmbr0
  for d in api.github.com example.com; do
    curl -s -o /dev/null -w "$d %{http_connect}\n" --interface 192.168.0.207 -x http://192.168.0.206:3128 https://$d
  done
  ip addr del 192.168.0.207/32 dev vmbr0'
# api.github.com 200, example.com 403: Squid's answer to each CONNECT
curl -s -o /dev/null -w '%{http_connect}\n' -x http://192.168.0.206:3128 https://api.github.com   # 403: any other LAN client is refused
```

The denial of `example.com` is in Loki with its domain:

```bash
curl -sG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="egress-proxy", unit="squid.service"} |= "CONNECT example.com:443"' | jq -r '.data.result[].values[][1]'
# ... 192.168.0.207 TCP_DENIED/403 ... CONNECT example.com:443 ...
```

A release that changes `squid_allowlist` reloads Squid without restarting it: the main process and its start time are the same before and after the deploy, and the journal shows the reconfigure:

```bash
ssh root@192.168.0.200 'pct exec 206 -- systemctl show -p MainPID -p ActiveEnterTimestamp squid'   # the same values before and after
ssh root@192.168.0.200 'pct exec 206 -- journalctl -u squid.service --since -1h -o cat' | grep 'Reconfiguring Squid Cache'
```
