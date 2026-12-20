---
title: Threat model
owner: TBD
sources:
  - platform/roles/squid/**
  - platform/roles/wireguard/**
  - platform/roles/base/**
  - platform/lxc/**
  - network/lxc.yaml
  - ai/lxc.yaml
verified: 36a6566
status: current
---

# Threat model

## smith egress

Everything smith fetches goes through the [egress proxy](threat-model.md#egress-proxy), so only domains on its allowlists are reached. The base role sets it up from `egress_proxy` and `static_hosts` in `ai/lxc.yaml`, before it installs any package:

| What | How | Proxy |
|------|-----|-------|
| apt | `/etc/apt/apt.conf.d/80egress-proxy`, and Debian from `https://deb.debian.org` in `/etc/apt/sources.list.d/debian.sources` | `http://egress-proxy.homelab.jsisques.net:3128` |
| Docker daemon, for image pulls | `HTTP_PROXY`, `HTTPS_PROXY` and `NO_PROXY` in `/etc/systemd/system/docker.service.d/egress-proxy.conf`, whose `ExecStartPost` adds the `DOCKER-USER` rule below. The run restarts Docker while `docker info` reports another proxy or the rule is missing | `http://egress-proxy.homelab.jsisques.net:3129`, the registry port, the only one that reaches GHCR |
| Containers started by root's Docker CLI | The same variables, from `proxies` in `/root/.docker/config.json` | `http://192.168.0.206:3128`: a container gets neither `/etc/hosts` nor DNS |
| Ansible tasks of `platform/base.yaml` | `http_proxy`, `https_proxy` and `no_proxy` in their environment, for the keys `get_url` downloads | `http://egress-proxy.homelab.jsisques.net:3128` |

`NO_PROXY` holds `localhost`, `127.0.0.1`, and Engram Cloud's name and address: smith reaches Engram Cloud directly ([ADR-0032](../adr/0032-hermes-network-egress.md)). A container that needs it gets its name with `--add-host engram.homelab.jsisques.net:192.168.0.205`.

Only the Docker daemon reaches GHCR, to pull the [work container image](../features/smith-daemon/operations.md#work-container-image); the work container, which runs the model and the tests of pull requests, does not ([ADR-0073](../adr/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md)). Port `3128` of the proxy denies GHCR, and every start of the daemon adds this rule, which resets any connection a container opens to port `3129`:

```text
DOCKER-USER -p tcp -d 192.168.0.206 --dport 3129 -j REJECT --reject-with tcp-reset
```

A daemon that cannot add it fails to start, and `smith-daemon.service` starts after `docker.service`, so its first run finds the rule in place.

The `Squid config` CI check applies the same tasks to a Debian 13 container at smith's address, takes its DNS away, and fails unless apt still fetches Docker, Alloy and Debian's own packages through the proxy, a second run changes nothing, and containers get the proxy by address. It then installs Docker there and fails unless the daemon uses the registry port, has the rule, and pulls a GHCR image, and a container it runs is denied GHCR on `3128` and refused on `3129` ([repository.md](../operations/repository.md)).

## Hermes egress

Its only way to the internet is the [egress proxy](threat-model.md#egress-proxy), set up by the base role as for [smith](threat-model.md#smith-egress), from `egress_proxy` in `ai/lxc.yaml`. The proxy gives hermes an allowlist of its own: the OpenAI API, the Telegram Bot API, the packages of the LXC, the Proxmox Backup client repository and the S3 bucket of the backups, and on the registry port, GHCR, for its image. Its browser has a port of its own, the browse port, with another list ([Code and browser](../operations/ai.md#hermes-code-and-browser)). smith's hosts are not on it, nor hermes's on smith's, so neither can reach the other's services ([ADR-0094](../adr/0094-hermes-personal-assistant.md)). The Hermes container gets the proxy by address in [`compose.yaml.j2`](../../ai/hermes/compose.yaml.j2), and Telegram's fallback addresses, found over DNS-over-HTTPS, are turned off. Its Hindsight memory needs nothing more: its models and database are in the image, and its model calls go to the OpenAI API Hermes already reaches.

## LXC firewall

An LXC that sets `firewall` in its `lxc.yaml` goes through the Proxmox firewall, written by OpenTofu with the LXC base module ([ADR-0065](../adr/0065-smith-lxc-and-the-proxmox-firewall.md)). Its rules are applied on the host, where root in the container cannot change them. Every rule is TCP, and replies to an accepted connection are always let through.

| Key | Rule | When unset |
|-----|------|------------|
| `firewall.inbound` | `{source, port, comment}`: accepted from that address or network | Nothing inbound |
| `firewall.outbound` | `{dest, port, comment}`: accepted to that address or network. Everything else outbound is dropped, DNS included | Everything outbound is accepted |

Without declaring them, every LXC with a firewall accepts the monitoring paths: Prometheus scraping Alloy on `12345` from `192.168.0.202`, and, when `outbound` is set, Alloy pushing to Loki on `192.168.0.202:3100`. The IP and MAC filters are on, so the container cannot use another address; DHCP, router advertisements and IPv6 neighbour discovery are off. Drops are not logged.

| LXC | Inbound | Outbound |
|-----|---------|----------|
| [`engram`](../operations/ai.md#engram-lxc) | `443` from the LAN | Open |
| [`smith`](../features/smith-daemon/operations.md#smith-lxc) | Nothing | The egress proxy and Engram Cloud |
| [`hermes`](../operations/ai.md#hermes-lxc) | Nothing | The egress proxy and Proxmox Backup Server |

A container's firewall works only while the datacenter firewall is on. `root` turns it on in [Configure the host](../operations/local-setup.md#configure-the-host), with every datacenter policy at `ACCEPT` and the host's own firewall off, so the host and every LXC without `firewall` keep their traffic. The OpenTofu token needs only `VM.Config.Network`, already in its role, for the rest.

Turning a firewall on or off for an existing LXC reboots it once: `bpg/proxmox` reboots a container after any change to its interface.

## WireGuard firewall

The role enables IPv4 forwarding (`/etc/sysctl.d/99-wireguard-forwarding.conf`) and loads [`wireguard.nft`](../../platform/roles/wireguard/files/wireguard.nft), a table of its own, `inet wireguard`:

| Traffic from a peer | Result |
|---------------------|--------|
| To `192.168.0.0/24`, the LXC's own LAN address included | Accepted, the same access as the [tailnet policy](../operations/network.md#policy-file-and-split-dns) of [#205](https://github.com/JSisques/homelab/issues/205) |
| Replies to it | Accepted |
| Anything else: another peer, the internet, `10.10.0.1` | Dropped |

Traffic forwarded to the LAN is masqueraded, so the LAN sees `192.168.0.209` and the router needs no return route to `10.10.0.0/24`. Traffic that does not come from `wg0` is not touched. `wg0` loads the table at every start (`PostUp`), which keeps it across reboots, and the role reloads it when the file changes, in one atomic `nft -f`, without touching `wg0`. To see the table and its counters:

```bash
ssh root@192.168.0.200 'pct exec 209 -- nft list table inet wireguard'
```

## Egress proxy

Squid, the way smith and hermes reach the internet ([ADR-0032](../adr/0032-hermes-network-egress.md), [ADR-0094](../adr/0094-hermes-personal-assistant.md)). It tunnels HTTPS to the domains of each client's own allowlist and refuses everything else, without decrypting TLS. It runs in the `egress-proxy` LXC, installed from the Debian 13 packages by the [`squid` role](../../platform/roles/squid/tasks/main.yaml), not in Docker Compose ([ADR-0061](../adr/0061-egress-proxy-squid-from-debian-packages.md)). Next to it runs the [approval bot](../features/approval-bot/operations.md#approval-bot).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.206`, CT `206` | [ADR-0061](../adr/0061-egress-proxy-squid-from-debian-packages.md) |
| CPU, memory, disk | 1 core, 512 MiB, 8 GB | [ADR-0061](../adr/0061-egress-proxy-squid-from-debian-packages.md) |
| Tags | `lxc`, `network` | [container settings](../architecture/deployment.md#container-settings) |
| Software | The `squid` package of Debian 13, upgraded by the [base role](../architecture/deployment.md#platform-base-role) with every other package. Docker and Alloy are installed as on every LXC; no Compose project runs | [ADR-0028](../adr/0028-bpg-provider-and-debian-13.md), [ADR-0061](../adr/0061-egress-proxy-squid-from-debian-packages.md) |
| Ports | `3128`, on every address of the LXC, for the allowlists below. `3129`, the registry port, only for the [registry lists](threat-model.md#allowlists), used by the Docker daemons of smith and hermes alone. `3130`, the browse port, only for the [browse list](threat-model.md#allowlists) and the temporary list of hermes, used by [Hermes's browser](../operations/ai.md#hermes-code-and-browser) alone | [ADR-0073](../adr/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md), [ADR-0094](../adr/0094-hermes-personal-assistant.md) |
| Clients | `192.168.0.207` (`smith`), `192.168.0.212` (`hermes`) and `192.168.0.213` (`hermes-gateway`), each with its own allowlists. Any other client, the LXC itself included, gets `403 Forbidden` | [ADR-0061](../adr/0061-egress-proxy-squid-from-debian-packages.md), [ADR-0094](../adr/0094-hermes-personal-assistant.md), [ADR-0095](../adr/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| What it tunnels | `CONNECT <host>:443` when `<host>` is written exactly as an entry of that client's own list. A host in one client's list is never allowed to another. Plain HTTP, other ports, subdomains of an entry and IP addresses are denied | [ADR-0032](../adr/0032-hermes-network-egress.md), [ADR-0061](../adr/0061-egress-proxy-squid-from-debian-packages.md), [ADR-0094](../adr/0094-hermes-personal-assistant.md) |
| DNS | Squid resolves the names each client requests, with the LXC's DNS server | [ADR-0032](../adr/0032-hermes-network-egress.md) |
| Cache | None | |

The `egress_proxy_lxc` run of the `OpenTofu` CI check fails if `network/lxc.yaml` stops defining it at that address and VMID, with 1 core, 512 MiB and 8 GB, or if any LXC other than `smith` takes CT `207` or `192.168.0.207`.

### Allowlists

| List | File in the LXC | Written by |
|------|-----------------|------------|
| Permanent | `permanent-<client>.txt`, one per client in `/etc/squid/allowlist/` | Every deploy, from `squid_client_lists` in [`network/lxc.yaml`](../../network/lxc.yaml) |
| Browse | `browse-<client>.txt`, for each client with `browse_allowlist`: hermes alone | Every deploy, from `browse_allowlist` in [`network/lxc.yaml`](../../network/lxc.yaml) |
| Temporary | `temporary-<client>.txt`, for each client with `temporary: true`: smith and hermes | The [approval bot](../features/approval-bot/operations.md#approval-bot), for 24 hours per domain. A deploy only creates it, empty, when it is missing ([#290](https://github.com/JSisques/homelab/issues/290)) |

A host in one client's list is never allowed to another ([ADR-0094](../adr/0094-hermes-personal-assistant.md)). The permanent list of `smith`:

| Domain | For |
|--------|-----|
| `github.com`, `api.github.com`, `codeload.github.com`, `objects.githubusercontent.com` | Clones, the API, archives and release assets |
| `api.anthropic.com` | Claude Code ([ADR-0035](../adr/0035-hermes-credentials.md)) |
| `opencode.ai` | OpenCode's own service. Added for the OpenCode Go endpoint ([#139](https://github.com/JSisques/homelab/issues/139)), which smith no longer uses ([ADR-0069](../adr/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)). Removed once the [access log](threat-model.md#access-log) shows OpenCode 2 never reaches it |
| `registry.npmjs.org` | npm packages, including those OpenCode downloads for its providers |
| `api.telegram.org` | The [notifications](../features/smith-daemon/operations.md#notifications) smith's daemon sends the owner. The work container can reach it too, with no token of its own ([ADR-0071](../adr/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)) |
| `deb.debian.org`, `download.docker.com`, `apt.grafana.com` | The packages of the `smith` LXC itself, over HTTPS: Debian, Docker and Grafana Alloy, as the platform base role installs them ([smith egress](threat-model.md#smith-egress), [ADR-0065](../adr/0065-smith-lxc-and-the-proxmox-firewall.md)) |

The permanent list of `hermes`:

| Domain | For |
|--------|-----|
| `api.openai.com`, `api.telegram.org` | The way Hermes Agent reaches its model and answers the owner ([ADR-0094](../adr/0094-hermes-personal-assistant.md)) |
| `deb.debian.org`, `download.docker.com`, `apt.grafana.com` | The packages of the `hermes` LXC itself, over HTTPS: Debian, Docker and Grafana Alloy, as the platform base role installs them |
| `download.proxmox.com`, `enterprise.proxmox.com` | The Proxmox Backup client repository and its key, which the `service_backup` role installs for hermes's daily backups ([ADR-0099](../adr/0099-service-data-backups.md)) |
| `jsisques-homelab-service-backup.s3.eu-south-2.amazonaws.com` | The S3 copy of the service backups ([ADR-0099](../adr/0099-service-data-backups.md)) |

The permanent list of `hermes-gateway`, which has no temporary list: nothing is approved for it from Telegram, and a host it needs is added in Git ([ADR-0095](../adr/0095-hermes-gateways-for-gmail-and-the-nas.md), [#291](https://github.com/JSisques/homelab/issues/291)):

| Domain | For |
|--------|-----|
| `api.telegram.org` | The gateway's own bot, which sends the owner the plans to approve ([Hermes gateway](../features/hermes-gateway/operations.md#hermes-gateway)) |
| `gmail.googleapis.com`, `oauth2.googleapis.com` | The owner's Gmail and the token refresh ([#292](https://github.com/JSisques/homelab/issues/292)). Sending goes to the same host as reading, so only the gateway's code keeps it from sending ([ADR-0095](../adr/0095-hermes-gateways-for-gmail-and-the-nas.md)) |
| `deb.debian.org`, `download.docker.com`, `apt.grafana.com` | The packages of the `hermes-gateway` LXC itself, as for `hermes` |
| `download.proxmox.com`, `enterprise.proxmox.com`, `jsisques-homelab-service-backup.s3.eu-south-2.amazonaws.com` | Its daily service backups, as for `hermes` ([ADR-0099](../adr/0099-service-data-backups.md)) |

The registry lists, the `registry_allowlist` of each `squid_client_lists` entry, are written into `squid.conf` and tunneled only on the registry port, `3129`. Only the Docker daemon of each LXC uses that port; a rule of the LXC resets its containers' connections to it ([smith egress](threat-model.md#smith-egress)). Port `3128` denies these hosts, even when the approval bot adds them to a temporary list ([ADR-0073](../adr/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md)):

| Client | Domain | For |
|--------|--------|-----|
| `smith` | `ghcr.io`, `pkg-containers.githubusercontent.com` | The [smith work container image](../features/smith-daemon/operations.md#work-container-image): the registry, and the host it redirects layer downloads to ([ADR-0067](../adr/0067-smith-work-container-image-built-by-ci-on-ghcr.md)) |
| `hermes` | `ghcr.io`, `pkg-containers.githubusercontent.com` | The [Hermes image](../operations/ai.md#hermes-image), with its Hindsight memory baked in ([ADR-0094](../adr/0094-hermes-personal-assistant.md), [#289](https://github.com/JSisques/homelab/issues/289)): the registry, and the host it redirects layer downloads to. Docker Hub, which served `nousresearch/hermes-agent` before, is no longer on it |

The browse list of hermes, `browse_allowlist`, is tunneled only on the browse port, `3130`, which only [Hermes's browser](../operations/ai.md#hermes-code-and-browser) reaches, through its relay. There, hermes gets its browse list and its temporary list, and nothing else: not its permanent list, so a page never reaches the OpenAI API or Telegram that Hermes itself reaches. Its temporary list applies only there, never on `3128`. The browse list is empty for now: every site is approved for 24 hours at first, and a site worth keeping is added to `browse_allowlist` ([ADR-0094](../adr/0094-hermes-personal-assistant.md), [#290](https://github.com/JSisques/homelab/issues/290)).

Claude Code's telemetry host, `http-intake.logs.us5.datadoghq.com`, is left out on purpose: smith turns telemetry off with `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` ([ADR-0061](../adr/0061-egress-proxy-squid-from-debian-packages.md)).

To allow a domain permanently, add it to the `allowlist` of that client's `squid_client_lists` entry and merge. The deploy writes the file, checks the configuration with `squid -k parse` and runs `squid -k reconfigure`, which loads it without closing open connections. Until the reconfigure succeeds, `/etc/squid/reconfigure.pending` exists, and the next deploy runs it even if nothing else changed. To allow one only for a while, the owner approves it from Telegram, through the [approval bot](../features/approval-bot/operations.md#approval-bot).

### Access log

Requests are logged in Squid's native format in two places:

| Where | What | Read by |
|-------|------|---------|
| `/var/log/squid/access.log`, rotated by Debian's logrotate | Only the requests whose denial the owner may approve: smith's on `3128`, and hermes's on the browse port ([#290](https://github.com/JSisques/homelab/issues/290)) | The [approval bot](../features/approval-bot/operations.md#approval-bot) |
| The systemd journal of `squid.service` | Every request, allowed or denied | Alloy, which ships it to Loki like every journal entry ([Grafana Alloy](../architecture/deployment.md#grafana-alloy)) |

In Grafana, Explore, Loki, the denials and their domains:

```logql
{instance="egress-proxy", unit="squid.service"} |= "TCP_DENIED"
```

A denied line reads `... 192.168.0.207 TCP_DENIED/403 ... CONNECT example.com:443 - HIER_NONE/- text/html`.


Moved to [Approval bot](../features/approval-bot/operations.md#approval-bot).
### Check the egress acceptance criteria

After the deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](../operations/post-release-checks.md) until checked. The `Squid config` CI check already runs them against the role in a Debian 13 container ([repository.md](../operations/repository.md#ci-checks)).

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

A release that changes `squid_client_lists` reloads Squid without restarting it: the main process and its start time are the same before and after the deploy, and the journal shows the reconfigure:

```bash
ssh root@192.168.0.200 'pct exec 206 -- systemctl show -p MainPID -p ActiveEnterTimestamp squid'   # the same values before and after
ssh root@192.168.0.200 'pct exec 206 -- journalctl -u squid.service --since -1h -o cat' | grep 'Reconfiguring Squid Cache'
```


Moved to [Check the approval bot](../features/approval-bot/operations.md#check-the-approval-bot).
