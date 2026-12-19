# Network

DNS for the LAN, the reverse proxy, the VPNs and the egress proxy. Release 3 builds only the pieces `ai` needs ([ADR-0059](../decisions/0059-release-3-builds-only-the-network-pieces-ai-needs.md)). This document covers what is built so far: the two AdGuard Home replicas, which resolve the names under `homelab.jsisques.net` ([ADR-0056](../decisions/0056-internal-domain-and-tls.md)), the [egress proxy](#egress-proxy), the way smith and hermes reach the internet ([ADR-0032](../decisions/0032-hermes-network-egress.md), [ADR-0094](../decisions/0094-hermes-personal-assistant.md)), the tailnet policy and the split DNS of the Tailscale subnet router ([Tailscale](#tailscale), [ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md)), the admin WireGuard VPN ([WireGuard](#wireguard), [ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md)), and the shared reverse proxy ([Traefik](#traefik), [ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md)).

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

[`network/adguard-home-1/adguard-home/AdGuardHome.yaml.j2`](../../network/adguard-home-1/adguard-home/AdGuardHome.yaml.j2) holds only the settings this repository decides; AdGuard Home fills in its defaults for the rest. The deploy renders it with the inventories, which give it the rewrites of the [routes](#routes) of the shared Traefik, and writes it as `AdGuardHome.yaml`. On every start of the primary, the container copies it to its writable configuration, in the named volume `services_adguard-home-conf`, with the [password hash](#admin-user) in place of `@ADGUARD_ADMIN_PASSWORD_HASH@`. AdGuard Home then rewrites that copy, never the file from Git.

**Git wins.** A change made in the web interface of the primary reaches the replica through [sync](#replica), and lasts until the primary restarts. To keep it, commit it to that file, or to the [routes](#routes) for a name behind the shared Traefik; the deploy recreates the primary, and the replica follows within 5 minutes.

### Records

Every name under `homelab.jsisques.net` is a rewrite in `filtering.rewrites` of the primary's file, pointing at the address of the LXC that serves it ([ADR-0022](../decisions/0022-ip-addressing-plan.md)). Their A records exist nowhere else ([ADR-0056](../decisions/0056-internal-domain-and-tls.md)).

| Name | Answer | LXC |
|------|--------|-----|
| `engram.homelab.jsisques.net` | `192.168.0.205` | `engram`, reserved by [ADR-0060](../decisions/0060-adguard-home-replicas-configured-from-git.md) and built by [#147](https://github.com/JSisques/homelab/issues/147), behind its own Traefik |
| Every name of the [routes](#routes) of the shared Traefik, except those served by their own Traefik | `192.168.0.210` | `traefik`, rendered from the list ([ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md)) |

A service behind the shared Traefik is [a route](#add-a-route), never a rewrite written here. The bare `homelab.jsisques.net` is the one exception: the deploy renders its rewrite too, for [homepage](#homepage), which is not a route. Only a name served by its own LXC, as Engram's, is written in the file, as an entry of that list:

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

The Proxmox host keeps the router, `192.168.0.1`, as its DNS server ([Proxmox host installation](platform.md#proxmox-host-installation)), and every LXC inherits it, so they do not resolve names under `homelab.jsisques.net`. Both replicas live on the same host: planned reboots leave the LAN without DNS for a few minutes, and an unplanned host failure has the manual [fallback](#dns-while-the-host-is-down) ([ADR-0085](../decisions/0085-dns-while-the-host-is-down.md)).

### DNS while the host is down

What to do when the host does not come back: the [dead man's switch](../decisions/0005-deploy-observability.md) alerts, and the household has no DNS, though the connection itself works. The decision is [ADR-0085](../decisions/0085-dns-while-the-host-is-down.md). A manual step on the router, outside the repository, like [pointing the LAN at the replicas](#point-the-lan-at-the-replicas).

| Device | Setting |
|--------|---------|
| Router | DHCP hands out the router itself, `192.168.0.1`, as the DNS server, instead of the AdGuard replicas. Where it has a single DNS field, put `192.168.0.1` in it |

Clients pick the change up when they renew their lease; reconnecting a client to the network renews it at once, or renew it by hand:

```bash
ipconfig /release && ipconfig /renew                              # Windows
nmcli connection down <name> && nmcli connection up <name>        # Linux with NetworkManager
sudo dhclient -r && sudo dhclient                                 # Linux without NetworkManager
```

Then a name resolves, on that client:

```bash
dig +short example.com      # an address
nslookup example.com        # the same check on Windows
```

A device at home with Tailscale on reaches the router directly, so the fallback works on it too: the subnet router, down with the host, carries none of its LAN traffic ([Tailscale on a home device](#tailscale-on-a-home-device)). If a name does not resolve on such a device, check that `192.168.0.1` goes through the LAN interface; a Linux device with `--accept-routes` on needs it off.

While the fallback is in place, the household browses without ad blocking, and names under `homelab.jsisques.net` do not resolve; those services are down with the host anyway.

Once the host is back, undo it: DHCP hands out `192.168.0.203` and `192.168.0.204` again (`192.168.0.203` alone where the router has a single DNS field), renew a client's lease as above, and check the internal names resolve again:

```bash
dig +short engram.homelab.jsisques.net   # 192.168.0.205
```

Do not leave the fallback in place: the LAN would keep browsing without AdGuard.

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

## Tailscale

The second access path to the homelab: its subnet router runs in its own LXC, `tailscale` ([ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md); [#206](https://github.com/JSisques/homelab/issues/206)). The LXC is defined in [`network/lxc.yaml`](../../network/lxc.yaml). This section covers the LXC, the [tailnet join](#join-the-tailnet-once), the advertised routes and the [connection metrics](#connection-metrics), and the two things the tailnet takes from this repository: the policy file and the split DNS, both managed by OpenTofu from Git, never from the admin console.

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.208`, CT `208` | [ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md) |
| CPU, memory, disk | 1 core, 512 MiB, 8 GB | [ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md) |
| Tags | `lxc`, `network` | [container settings](platform.md#container-settings) |
| Software | The `tailscale` package from Tailscale's official Debian 13 repository, as a systemd service, upgraded by the [base role](platform.md#platform-base-role) with every other package. Docker and Alloy are installed as on every LXC; no Compose project runs | [ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md), [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| Secrets | `TAILSCALE_AUTH_KEY`, which the role reads from the deploy environment ([Join the tailnet once](#join-the-tailnet-once)) | [ADR-0034](../decisions/0034-per-lxc-secrets.md), [ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md) |

The [`tailscale` role](../../platform/roles/tailscale/tasks/main.yaml) installs the package from Tailscale's official repository (`https://pkgs.tailscale.com/stable/debian`, `trixie`, its key checked against a pinned SHA-256) and runs `tailscaled` as a systemd service, in userspace networking (`--tun=userspace-networking`, in `/etc/default/tailscaled`): kernel mode needs `/dev/net/tun` passed through, and Proxmox allows device passthrough only for `root@pam` ([ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md)). The base role's package updates upgrade it from that repository like every other package.

The `tailscale_lxc` run of the `OpenTofu` CI check fails if `network/lxc.yaml` stops defining it at that address and VMID, with 1 core, 512 MiB and 8 GB, if any other LXC takes CT `208` or `192.168.0.208`, or if the `secrets` of the inventories do not give `TAILSCALE_AUTH_KEY` to `tailscale` alone ([ADR-0023](../decisions/0023-ci-checks.md), [ADR-0034](../decisions/0034-per-lxc-secrets.md)).

### Join the tailnet once

The role joins the node to the tailnet once, with `TAILSCALE_AUTH_KEY` ([ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md)), and a later deploy does not join again while the node is logged in: it reads the state with `tailscale status --json`, and `Running`, `Stopped` and `Starting` mean logged in. A node that has just started can read `NoState` for a moment although it is logged in, and `HaveNodeKey` tells the two apart, so a deploy never hands the spent key to `tailscale up` again — an expired or spent key given to an authenticated node fails it ([tailscale/tailscale#16987](https://github.com/tailscale/tailscale/issues/16987)). A node that never joined, or that logged out, reads `NeedsLogin` or `NoState` without a node key, and joins.

The role reads the key from the deploy environment, as [the base playbook reads `PROXMOX_ROOT_PASSWORD`](platform.md#platform-base-role): `platform/base.yaml` runs the role before `platform/services.yaml` writes `/opt/services/.secrets`, so on the first deploy the key is not in that file yet. It goes to a file of its own, mode `0600` on the tmpfs of `/run`, and `tailscale up` reads it with `--auth-key=file:`, so it never appears in the process arguments; the file is removed in the same play, also when the join fails. Only the `tailscale` LXC declares the key ([ADR-0034](../decisions/0034-per-lxc-secrets.md)). When the node must join and the key is empty, the role fails with a clear message instead of joining.

Every deploy, logged in or not, the role makes the node advertise exactly `192.168.0.0/23` and no exit node, with `tailscale set`, without a re-login; a second run reports no changes. The route is approved by the `autoApprovers` of the policy file of #205, without approval in the admin console ([the policy check](#check-the-tailnet-acceptance-criteria)). A redeploy with no change leaves the node logged in, with the same Tailscale IP ([the checks](#check-the-subnet-router-acceptance-criteria)).

### Tailscale on a home device

The route is `192.168.0.0/23`, not the LAN's `/24`, so a device at home with Tailscale on reaches the LAN directly, not through this LXC ([ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md), [#300](https://github.com/JSisques/homelab/issues/300)). Windows and macOS accept subnet routes by default and pick the longest prefix first: on the home Wi-Fi the device's own `192.168.0.0/24` wins, and away from home the `/23` takes the LAN through the tailnet. The `/23` also covers `192.168.1.0/24`, which the policy does not let anyone reach. No setting is needed on the device; "Use Tailscale subnets" stays on.

On a home device with Tailscale on, the LAN goes through the LAN interface, not `Tailscale`:

```powershell
Find-NetRoute -RemoteIPAddress 192.168.0.200 | Select-Object InterfaceAlias, DestinationPrefix   # Wi-Fi or Ethernet, 192.168.0.0/24
```

```bash
route -n get 192.168.0.200 | grep interface   # macOS: en0 or another LAN interface, not a utun
```

A Linux device is different: with `--accept-routes`, Tailscale's routing table comes before the LAN's whatever the prefix, so a Linux device that stays at home keeps `--accept-routes` off, the Linux default (`tailscale set --accept-routes=false`). A Linux laptop that roams can keep it on and, on the home network, add a rule that comes before Tailscale's rules ([LAN traffic with overlapping subnet routes](https://tailscale.com/docs/reference/troubleshooting/network-configuration/lan-traffic-overlapping-subnets)):

```bash
sudo ip rule add to 192.168.0.0/24 priority 2500 lookup main   # not persistent: lost on reboot
ip route get 192.168.0.200                                     # dev wlan0 or eth0, not tailscale0
```

Away from home on a network that is itself `192.168.0.0/24`, that network wins and the homelab is not reachable through Tailscale; use the [WireGuard VPN](#wireguard) there.

### Connection metrics

The role installs a collector, `/usr/local/sbin/tailscale-metrics`, and a systemd timer, `tailscale-metrics.timer`, that runs it every minute as `root`; the role runs the collector once and fails if it does. The collector writes two metrics to `tailscale.prom` in the [textfile directory](platform.md#grafana-alloy) of the LXC's Alloy, which serves them with the rest of the LXC's metrics:

| Metric | Value |
|--------|-------|
| `tailscale_backend_running` | `1` when `tailscale status --json` reports `BackendState` `Running`, else `0` |
| `tailscale_control_last_contact_timestamp_seconds` | the epoch of the last run that saw the node `Running` with `Self.Online` true, kept otherwise, `0` = never |

`tailscale status --json` has no last-contact time for the node itself, so that timestamp is the time of the last run that saw the node connected to the control plane, not of an actual contact. The alert `TailscaleNotConnected` of [monitoring.md](monitoring.md) fires when the node is not `Running`, or has not reached the control plane for 15 minutes.

### Create the auth key

Once, before the first deploy ([ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md)):

1. In the Tailscale admin console, open Settings, Keys, and select **Generate auth key**: leave it **not reusable** (a one-off key), leave **Ephemeral** off, turn **Pre-approved** on, and set **Tags** to `tag:subnet-router` ([auth keys](https://tailscale.com/kb/1085/auth-keys)).
2. Save the key as `TAILSCALE_AUTH_KEY` in the `.env` of the control LXC.

The key is only needed for the first join: it is spent once the node has joined, and Tailscale revokes it afterwards. A later deploy skips the join while the node is logged in. Do not empty the spent key from the `.env`: an LXC that declares a secret must not leave it empty, or `platform/services.yaml` fails the deploy ([Secrets of an LXC](platform.md#secrets-of-an-lxc)). If the node logs out or is removed from the tailnet, generate a new key and replace it in the `.env` before the next deploy. As a declared secret, the spent key is also in `/opt/services/.secrets` of the `tailscale` LXC, mode `0600`, like every secret an LXC declares.

### Policy file and split DNS

| Setting | Value | Decided by |
|---------|-------|------------|
| Policy file | [`network/tailscale/policy.json`](../../network/tailscale/policy.json), read by the `tailscale_acl` resource of the root module ([`tailscale.tf`](../../tailscale.tf)): only the owner (`autogroup:owner`) reaches `192.168.0.0/24`, the LAN, on every port — the same access as the admin WireGuard VPN; `tag:subnet-router` is owned only by the owner, and approves `192.168.0.0/23`, the route the subnet router advertises ([Tailscale on a home device](#tailscale-on-a-home-device)), and `192.168.0.0/24`, without approval in the console | [ADR-0010](../decisions/0010-vpn-only-access.md), [ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md) |
| Split DNS | `homelab.jsisques.net` is resolved by `192.168.0.203` and `192.168.0.204`, the [AdGuard Home replicas](#adguard-home), with `tailscale_dns_split_nameservers` | [ADR-0056](../decisions/0056-internal-domain-and-tls.md), [ADR-0060](../decisions/0060-adguard-home-replicas-configured-from-git.md), [ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md) |
| Provider | `tailscale/tailscale`, exactly `0.30.0`, pinned like `bpg/proxmox`, in the one root module ([ADR-0026](../decisions/0026-single-opentofu-state.md)) | [ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md), [ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md) |
| Authentication | A Tailscale OAuth client with the `policy_file` and `dns` scopes. Its ID and secret are `TAILSCALE_OAUTH_CLIENT_ID` and `TAILSCALE_OAUTH_CLIENT_SECRET` in the `.env` of the control LXC, read by `tofu` like `PROXMOX_VE_API_TOKEN`; the tailnet is the one the client belongs to | [ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md) |

### Git wins

The `tailscale_acl` resource owns the whole policy file, and the split DNS resource owns the nameservers of the domain. Every deploy reads them from the tailnet, so a change made in the admin console shows as a difference in the next `tofu plan`, and the apply reverts it to the files in Git. To keep a change, commit it to [`network/tailscale/policy.json`](../../network/tailscale/policy.json) or to [`tailscale.tf`](../../tailscale.tf).

The `Python` CI check runs [`policy_check.py`](../../network/tailscale/policy_check.py) on the policy file, with a test per rule: it fails when a `grants` or `acls` rule that can reach `192.168.0.0/24` has a source other than exactly `["autogroup:owner"]` - an IPv6 destination that can map to it included: `::/0` or any network covering a whole IPv4-mapped or 4via6 `/96`, an IPv4-mapped prefix such as `::ffff:192.168.0.0/120`, or a 4via6 prefix of `fd7a:115c:a1e0:b1a::/64` mapping into it, whatever its site ID - when it cannot resolve a destination or a `hosts`/`ipsets` alias — it fails closed — when `autogroup:danger-all` appears anywhere, when `tagOwners["tag:subnet-router"]` or `autoApprovers.routes["192.168.0.0/24"]` are not exactly the owner-only values, when any other `autoApprovers.routes` key overlapping `192.168.0.0/24` — a subnet such as `192.168.0.0/25`, a supernet, or an IPv6 key that can map to it as for a destination: `::/0`, `::ffff:0:0/95`, an IPv4-mapped key such as `::ffff:192.168.0.0/120`, or a 4via6 prefix of the LAN - is approved for anything other than exactly `["tag:subnet-router"]`, a key that is not a valid route at all failing closed, or when `autoApprovers.exitNode` holds anything other than absent or `[]`, since ADR-0082 allows no exit node ([ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md), [ADR-0023](../decisions/0023-ci-checks.md)). A key spelled in another case — the legacy `ACLs`/`Users`/`Ports` form — fails closed too: Tailscale decodes policy keys case-insensitively, so a differently cased key, or one duplicated in another case, is ambiguous. A key written twice in the same object, at any level of the file, fails closed as well, naming the key and its path: JSON parsing keeps only the last value, and which one Tailscale keeps is not verified. It reads plain JSON only: a HuJSON file (comments, trailing commas) fails with a clear message. Run it locally with `python3 network/tailscale/policy_check.py network/tailscale/policy.json`, or through Docker as [repository.md](../repository.md) lists.

### Create the OAuth client

Once, before the deploy of the release that adds it ([ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md)):

1. In the admin console, create an OAuth client with the `policy_file` and `dns` scopes. Tailscale requires `devices:core:read` and `devices:posture_attributes` alongside `policy_file` ([trust credentials](https://tailscale.com/kb/1623/trust-credentials#scopes)).
2. Save its ID and secret as `TAILSCALE_OAUTH_CLIENT_ID` and `TAILSCALE_OAUTH_CLIENT_SECRET` in the `.env` of the control LXC.
3. Check that the tailnet policy is still the default one: in the admin console, open **Access controls**. `tailscale_acl` creates the policy only if the tailnet policy is still the default one (the provider sends the ETag `ts-default`); if it is not, the first apply fails with a 412: `Overwrite Protected`, `You are trying to overwrite a non-default policy. Please import the ACL first or set overwrite_existing_content = true.`

   If it is not the default one, either reset it in the admin console (delete the policy file contents and select **Reset to default**), or import it into the state from the control LXC, with the `.env` loaded (`TF_ENCRYPTION`, required for any tofu command that touches state):

   ```bash
   set -a; . ./.env; set +a
   tofu import tailscale_acl.policy acl
   ```

   The provider ignores the ID; `tailscale_acl.policy` is the address in [`tailscale.tf`](../../tailscale.tf). Either way the deploy then writes `network/tailscale/policy.json`, as [Git wins](#git-wins) describes. `overwrite_existing_content` stays unset in `tailscale.tf` on purpose: failing is the safe default.

### Check the tailnet acceptance criteria

After the deploy of the release that adds it, in the admin console. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

- In Access controls, the policy file is the one in Git: one grant, the owner to `192.168.0.0/24` on every port; `tag:subnet-router` owned only by the owner; the routes `192.168.0.0/23` and `192.168.0.0/24` approved by that tag.
- In DNS, `homelab.jsisques.net` is resolved by `192.168.0.203` and `192.168.0.204`.
- A change made in the console is reverted by the next deploy: allow a second user in the console, deploy any release, and the console shows the policy of Git again — the plan of that deploy showed the change as a difference.

### Check the subnet router acceptance criteria

After the release that adds them. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

- After the release, from a phone outside the LAN with only Tailscale on: SSH to `192.168.0.200`, `http://192.168.0.203/` opens, and `engram.homelab.jsisques.net` resolves to `192.168.0.205`. The same three, as commands from any machine outside the LAN with Tailscale on:

  ```bash
  ssh root@192.168.0.200                      # the Proxmox host, through the tailnet
  curl -sI http://192.168.0.203/ | head -n 1  # HTTP/1.1 200: the AdGuard primary
  dig +short engram.homelab.jsisques.net      # 192.168.0.205, via the split DNS
  ```

- The route `192.168.0.0/23` is approved without touching the admin console: in the admin console, Machines, the tailscale node shows `192.168.0.0/23` among its routes, approved — the `autoApprovers` of the policy file did it, nobody approved it in the console.

- On a home device with Tailscale on, the LAN does not go through the subnet router ([#300](https://github.com/JSisques/homelab/issues/300)): `192.168.0.200` goes through the LAN interface ([Tailscale on a home device](#tailscale-on-a-home-device)), and an SSH session to it stays open while `tailscaled` is stopped in the LXC. From that device:

  ```bash
  ssh root@192.168.0.200                                 # keep this session open
  # in a second terminal:
  ssh root@192.168.0.200 'pct exec 208 -- systemctl stop tailscaled'
  # the first session still answers; then:
  ssh root@192.168.0.200 'pct exec 208 -- systemctl start tailscaled'
  ```

  Away from home, the same device still reaches the LAN through Tailscale: `ssh root@192.168.0.200` works, and `Find-NetRoute -RemoteIPAddress 192.168.0.200` shows `Tailscale` and `192.168.0.0/23`.

- A redeploy with no change leaves the node logged in, with the same Tailscale IP:

  ```bash
  ssh root@192.168.0.200 'pct exec 208 -- tailscale ip -4'   # before the deploy
  # deploy any release, then:
  ssh root@192.168.0.200 'pct exec 208 -- tailscale ip -4'   # the same address
  ssh root@192.168.0.200 'pct exec 208 -- tailscale status'  # Running
  ```

  The deploy log of that release shows the join tasks skipped: the node was already logged in.

## WireGuard

The admin VPN, the owner's way into the homelab from outside: kernel WireGuard in its own LXC, `wireguard`, with every peer and every access rule in Git ([ADR-0010](../decisions/0010-vpn-only-access.md), [ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md); [#209](https://github.com/JSisques/homelab/issues/209)). [Tailscale](#tailscale) is its fallback, in another LXC, so the two do not fail together ([ADR-0037](../decisions/0037-tailscale-second-access-path.md)). No web interface: its rules would live outside Git. The LXC is defined in [`network/lxc.yaml`](../../network/lxc.yaml).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.209`, CT `209` | [ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md) |
| CPU, memory, disk | 1 core, 512 MiB, 8 GB | [ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md) |
| Tags | `lxc`, `network` | [container settings](platform.md#container-settings) |
| Software | Kernel WireGuard and the `wireguard-tools` and `nftables` Debian packages, upgraded by the [base role](platform.md#platform-base-role) with every other package. The Proxmox host loads the `wireguard` module at boot, because an LXC cannot load kernel modules ([Proxmox host configuration](platform.md#proxmox-host-configuration)). `wireguard-go` is not an option: it needs `/dev/net/tun`, whose passthrough only `root@pam` may configure ([ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md)) | [ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md) |
| Tunnel | `10.10.0.0/24`, the server at `10.10.0.1`, UDP `51820`. Clients use `192.168.0.203` and `192.168.0.204` as DNS servers, and send only `192.168.0.0/24` through the tunnel | [ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md) |
| Peers | The `peers` of the `wireguard` LXC in `network/lxc.yaml`, each with its name, public key and tunnel address. Client private keys never enter the repository | [ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md) |
| Secrets | `WIREGUARD_PRIVATE_KEY`, the server's private key, which the role reads from the deploy environment, and `CLOUDFLARE_DDNS_API_TOKEN`, the token of the [dynamic DNS](#dynamic-dns). Only this LXC declares them | [ADR-0034](../decisions/0034-per-lxc-secrets.md) |
| Exposure | The router forwards UDP `51820` to `192.168.0.209`, a manual step ([Forward the port on the router](#forward-the-port-on-the-router)) | [ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md) |
| Endpoint | `vpn.jsisques.net:51820`, an `A` record kept at the home's public IP by a timer in the LXC ([Dynamic DNS](#dynamic-dns)) | [ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md) |

The [`wireguard` role](../../platform/roles/wireguard/tasks/main.yaml) installs the packages and writes `/etc/wireguard/wg0.conf`, mode `0600`, from [its template](../../platform/roles/wireguard/templates/wg0.conf.j2): the server's address and key, and one `[Peer]` per entry of `peers`. It runs `wg0` with `wg-quick@wg0`, enabled at boot. A changed configuration reloads the unit, which runs `wg syncconf`: connected peers keep their tunnel, and a peer removed from `network/lxc.yaml` leaves the live interface. The role never restarts `wg0`, and a redeploy with no change reports no changes.

The `wireguard_lxc` run of the `OpenTofu` CI check fails if `network/lxc.yaml` stops defining it at that address and VMID, with 1 core, 512 MiB and 8 GB, if any other LXC takes CT `209` or `192.168.0.209`, or if the `secrets` of the inventories do not give `WIREGUARD_PRIVATE_KEY` and `CLOUDFLARE_DDNS_API_TOKEN` to `wireguard` alone, or give it the certificates' `CLOUDFLARE_DNS_API_TOKEN` ([ADR-0023](../decisions/0023-ci-checks.md)). The `Python` CI check runs [`peers_check.py`](../../network/wireguard/peers_check.py) on the peers: it fails if two peers share a public key or a tunnel address (`10.10.0.2` and `10.10.0.2/32` count as the same), and fails closed on a missing or malformed peer list. It also runs the tests of the [dynamic DNS](#dynamic-dns) updater, against a fake Cloudflare API.

### Firewall

The role enables IPv4 forwarding (`/etc/sysctl.d/99-wireguard-forwarding.conf`) and loads [`wireguard.nft`](../../platform/roles/wireguard/files/wireguard.nft), a table of its own, `inet wireguard`:

| Traffic from a peer | Result |
|---------------------|--------|
| To `192.168.0.0/24`, the LXC's own LAN address included | Accepted, the same access as the [tailnet policy](#policy-file-and-split-dns) of [#205](https://github.com/JSisques/homelab/issues/205) |
| Replies to it | Accepted |
| Anything else: another peer, the internet, `10.10.0.1` | Dropped |

Traffic forwarded to the LAN is masqueraded, so the LAN sees `192.168.0.209` and the router needs no return route to `10.10.0.0/24`. Traffic that does not come from `wg0` is not touched. `wg0` loads the table at every start (`PostUp`), which keeps it across reboots, and the role reloads it when the file changes, in one atomic `nft -f`, without touching `wg0`. To see the table and its counters:

```bash
ssh root@192.168.0.200 'pct exec 209 -- nft list table inet wireguard'
```

### Create the server key

Once, before the first deploy. Any machine with Docker:

```bash
docker run --rm debian:trixie bash -c 'apt-get update -qq && apt-get install -y -qq wireguard-tools >/dev/null && key=$(wg genkey) && echo "WIREGUARD_PRIVATE_KEY=$key" && echo "server public key: $(echo "$key" | wg pubkey)"'
```

1. Save the first line in the `.env` of the control LXC.
2. Keep the server public key: every client configuration needs it. It is not secret. To read it again later: `ssh root@192.168.0.200 'pct exec 209 -- wg show wg0 public-key'`.

A deploy with an empty `WIREGUARD_PRIVATE_KEY` fails with a message before writing `wg0.conf`.

### Add a device

[`new_client.py`](../../network/wireguard/new_client.py) generates the device's key pair and prints its configuration, the same configuration as a QR code, and the entry to add to `network/lxc.yaml`, with the public key only. Run it on a trusted machine: it prints the device's private key. Give it the device's name, a free tunnel address from `10.10.0.2` to `10.10.0.254`, and the server public key:

```bash
docker run --rm -v "$PWD:/repo:ro" debian:trixie bash -c 'apt-get update -qq && apt-get install -y -qq wireguard-tools qrencode python3 >/dev/null && python3 /repo/network/wireguard/new_client.py phone 10.10.0.2 --server-public-key <server public key>'
```

1. Scan the QR code with the WireGuard app, or import the configuration into the device. Do not save it anywhere else.
2. Add the printed entry under `peers` of the `wireguard` LXC in `network/lxc.yaml` (replace `peers: []` with `peers:` for the first device), commit it, and deploy. The device connects once the deploy has run.

The endpoint is `vpn.jsisques.net:51820` ([ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md)), which the [dynamic DNS](#dynamic-dns) keeps at the home's public IP, so a device keeps connecting when that IP changes. `--endpoint` sets another one.

To remove a device, delete its entry from `network/lxc.yaml` and deploy: the reload removes it from `wg0`, and it can no longer connect.

### Forward the port on the router

Once, by hand, in the router's administration page: forward UDP `51820` from the internet to `192.168.0.209`, port `51820`. It is the only port the homelab opens to the internet ([ADR-0010](../decisions/0010-vpn-only-access.md)). To check it, from outside the LAN, a device with WireGuard on shows a recent handshake in its app, and on the server:

```bash
ssh root@192.168.0.200 'pct exec 209 -- wg show wg0 latest-handshakes'   # a recent epoch per connected device
```

### Dynamic DNS

The home's public IP changes; `vpn.jsisques.net`, the endpoint of every client, follows it ([ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md); [#210](https://github.com/JSisques/homelab/issues/210)). The `wireguard` role installs [`ddns.py`](../../network/wireguard/ddns.py) as `/usr/local/sbin/wireguard-ddns`, and `wireguard-ddns.timer` runs it every 5 minutes as `wireguard-ddns.service`:

| Setting | Value |
|---------|-------|
| Record | `vpn.jsisques.net`, type `A`, in the `jsisques.net` zone of Cloudflare. Not proxied: WireGuard is UDP, which Cloudflare's proxy does not carry. TTL 60 seconds, so a new IP reaches the clients within about 6 minutes |
| Public IP | The `ip=` line of `https://api.cloudflare.com/cdn-cgi/trace`, read over IPv4 only, the same host as the API. Not `https://1.1.1.1`: some routers answer that address themselves. An address that is not a public IPv4 address fails the run |
| Writes | Only when the record differs from the public IP, not proxied, TTL 60: a record changed by hand is restored by the next run, and a missing one is created. A run with nothing to change makes no write and logs nothing |
| Token | `CLOUDFLARE_DDNS_API_TOKEN`, read from `/opt/services/.secrets`, and no other key of that file. Its own token, not the certificates' `CLOUDFLARE_DNS_API_TOKEN` ([ADR-0056](../decisions/0056-internal-domain-and-tls.md)), so a leak of one does not grant the other's use ([Create the dynamic DNS token](#create-the-dynamic-dns-token)) |
| Log | Every write and every failure, in the journal of `wireguard-ddns.service`, in Loki as `{instance="wireguard", unit="wireguard-ddns.service"}`. The token never reaches the log |
| Metric | `wireguard_ddns_last_success_timestamp_seconds`, in `wireguard-ddns.prom` of the [textfile directory](platform.md#grafana-alloy), written after every successful run: one that wrote nothing, or whose write succeeded. A failed run keeps the previous value, and a run that cannot write the metric fails ([#211](https://github.com/JSisques/homelab/issues/211)) |
| Alert | [`WireGuardDdnsStale`](monitoring.md#wireguard-alert) fires when that metric is over 30 minutes old, 6 failed runs in a row, or missing. A failing run leaves the record as it was, so until the public IP changes nothing else shows it |

`platform/services.yaml` writes the token after the role, so on the first deploy the runs before it fail with `CLOUDFLARE_DDNS_API_TOKEN is missing or empty`; the first run after the deploy sets the record and publishes the metric. Until then the metric is missing, and `WireGuardDdnsStale` fires if that lasts over 5 minutes. To run it now, and to see its recent log:

```bash
ssh root@192.168.0.200 'pct exec 209 -- systemctl start wireguard-ddns.service'
ssh root@192.168.0.200 'pct exec 209 -- journalctl -u wireguard-ddns.service -n 20 -o cat'
```

In Grafana, Explore, Loki, every write and every failure, each a line that starts with `wireguard-ddns: `:

```logql
{instance="wireguard", unit="wireguard-ddns.service"} |= "wireguard-ddns: "
```

To stop the updater, for example to keep a record set by hand, disable its timer; the next deploy starts it again:

```bash
ssh root@192.168.0.200 'pct exec 209 -- systemctl disable --now wireguard-ddns.timer'
```

#### Create the dynamic DNS token

Once, before the deploy that adds the timer:

1. In the Cloudflare dashboard, **My Profile**, **API Tokens**, **Create Token**, the **Edit zone DNS** template.
2. Permissions: **Zone / DNS / Edit**, nothing else. Zone resources: **Include / Specific zone / `jsisques.net`**. Name it `homelab-wireguard-ddns`, so it is not mistaken for the certificates' token.
3. Create it, and save it in the `.env` of the control LXC as `CLOUDFLARE_DDNS_API_TOKEN=<token>`. Cloudflare shows it only once.
4. Check it before the deploy:

   ```bash
   curl -s https://api.cloudflare.com/client/v4/user/tokens/verify -H "Authorization: Bearer <token>" | jq -r '.result.status'   # active
   ```

To replace it, roll or create a token the same way, save it in the `.env` and deploy, then delete the old one in the dashboard.

### Check the WireGuard acceptance criteria

After the release that adds it, with a device added. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

- From a phone outside the LAN with only WireGuard on: SSH to `192.168.0.200`, `http://192.168.0.203/` opens, and `engram.homelab.jsisques.net` resolves to `192.168.0.205`. The same three, as commands from any machine outside the LAN with WireGuard on:

  ```bash
  ssh root@192.168.0.200                      # the Proxmox host, through the tunnel
  curl -sI http://192.168.0.203/ | head -n 1  # HTTP/1.1 200: the AdGuard primary
  dig +short engram.homelab.jsisques.net      # 192.168.0.205, from the AdGuard replicas
  ```

- A peer removed from `network/lxc.yaml` can no longer connect after the deploy: its public key is no longer listed, and the device gets no handshake.

  ```bash
  ssh root@192.168.0.200 'pct exec 209 -- wg show wg0 peers'   # the removed key is gone
  ```

- A redeploy with no change does not drop the tunnel of a connected peer:

  ```bash
  ssh root@192.168.0.200 'pct exec 209 -- systemctl show -p ExecMainStartTimestamp wg-quick@wg0'   # before the deploy
  # deploy any release with the phone connected, then:
  ssh root@192.168.0.200 'pct exec 209 -- systemctl show -p ExecMainStartTimestamp wg-quick@wg0'   # the same time
  ```

  The phone's SSH session stays open through the deploy.

### Check the dynamic DNS acceptance criteria

After the release that adds it ([#210](https://github.com/JSisques/homelab/issues/210)). They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

- `vpn.jsisques.net` resolves to the home's public IP. From any machine of the LAN, both lines print the same address:

  ```bash
  dig +short vpn.jsisques.net
  curl -4s https://api.cloudflare.com/cdn-cgi/trace | sed -n 's/^ip=//p'
  ```

- With the record set by hand to another address, the next run restores it, and the update is in Loki. In the Cloudflare dashboard, edit the `vpn.jsisques.net` record to `192.0.2.1`. Within 5 minutes (or at once with `systemctl start wireguard-ddns.service`, above), `dig +short vpn.jsisques.net` prints the home's IP again, and Grafana, Explore, Loki shows `updated vpn.jsisques.net from 192.0.2.1 to <home IP>` for `{instance="wireguard", unit="wireguard-ddns.service"} |= "updated"`.
- A run with an unchanged IP makes no write to Cloudflare. With the record right, run it and read its log: the run prints no `created` or `updated` line, which it prints for every write.

  ```bash
  ssh root@192.168.0.200 'pct exec 209 -- systemctl start wireguard-ddns.service'
  ssh root@192.168.0.200 'pct exec 209 -- journalctl -u wireguard-ddns.service -n 5 -o cat'   # "Finished ...", no created or updated line
  ```

  The account's **Audit Log** in the Cloudflare dashboard shows no DNS record change at that time.

- The metric of the last successful run reaches Prometheus, and `WireGuardDdnsStale` is inactive ([#211](https://github.com/JSisques/homelab/issues/211)):

  ```bash
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=time() - wireguard_ddns_last_success_timestamp_seconds{job="alloy", instance="wireguard"}' | jq -r '.data.result[].value[1]'   # seconds, under 360
  curl -fs http://192.168.0.202:9090/api/v1/rules | jq -r '.data.groups[].rules[] | select(.name == "WireGuardDdnsStale") | "\(.name) \(.health) \(.state)"'
  # WireGuardDdnsStale ok inactive
  ```

- A token that no longer works fires `WireGuardDdnsStale` on Telegram, and the right one resolves it. In the LXC, prefix the token with `invalid`, which breaks it without copying the secrets anywhere, and wait about 35 minutes for the alert; then remove the prefix and start a run:

  ```bash
  ssh root@192.168.0.200 'pct exec 209 -- sed -i "s/^CLOUDFLARE_DDNS_API_TOKEN=/CLOUDFLARE_DDNS_API_TOKEN=invalid/" /opt/services/.secrets'
  # Telegram: WireGuardDdnsStale, about 35 minutes after the last success
  ssh root@192.168.0.200 'pct exec 209 -- sed -i "s/^CLOUDFLARE_DDNS_API_TOKEN=invalid/CLOUDFLARE_DDNS_API_TOKEN=/" /opt/services/.secrets'
  ssh root@192.168.0.200 'pct exec 209 -- systemctl start wireguard-ddns.service'
  # Telegram: the resolution, within 5 minutes
  ```

## Traefik

The shared reverse proxy: one place that terminates TLS for the services under `homelab.jsisques.net`, so they are reached by name, never by IP and port ([ADR-0022](../decisions/0022-ip-addressing-plan.md), [ADR-0056](../decisions/0056-internal-domain-and-tls.md), [ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md); [#212](https://github.com/JSisques/homelab/issues/212)). It runs in its own LXC, `traefik`, defined in [`network/lxc.yaml`](../../network/lxc.yaml), whose Compose project, [`network/traefik/compose.yaml`](../../network/traefik/compose.yaml), the deploy agent deploys like every domain's services ([Domain services](platform.md#domain-services)). Its second service is [homepage](#homepage), the dashboard of the homelab at `https://homelab.jsisques.net` ([#214](https://github.com/JSisques/homelab/issues/214)). Engram is never routed here: it stays behind [its own Traefik](ai.md#traefik) ([ADR-0057](../decisions/0057-engram-cloud-lxc-tls-and-backup.md)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.210`, CT `210` | [ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md) |
| CPU, memory, disk | 1 core, 1 GiB, 8 GB. Traefik is limited to 0.5 cores and 256 MiB, and [homepage](#homepage) to 0.5 cores and 384 MiB | [ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md), [ADR-0002](../decisions/0002-lxc-grouping-rule.md) |
| Tags | `lxc`, `network` | [container settings](platform.md#container-settings) |
| Image | `traefik` and `ghcr.io/gethomepage/homepage`, both pinned in `compose.yaml`, where Renovate updates it | [ADR-0048](../decisions/0048-one-playbook-deploys-every-domain-compose-project.md) |
| Restart | `unless-stopped` | [ADR-0052](../decisions/0052-every-compose-service-restarts-unless-stopped.md) |
| Entry points | `443` with TLS. `80` only redirects to `https://` with the same name and path. No dashboard and no API | [ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md) |
| Certificate | One wildcard from Let's Encrypt, `*.homelab.jsisques.net` with `homelab.jsisques.net`, which the wildcard does not cover, for homepage. DNS-01 challenge on Cloudflare, as [Engram's Traefik](ai.md#traefik) does, without the local propagation check ([ADR-0075](../decisions/0075-dns-01-without-a-local-propagation-check.md)). Certificate Transparency publishes only these two names. It is also the default certificate: a request without a name, such as `https://192.168.0.210/`, or for a name with no route, gets it too, never Traefik's self-signed one. Kept in the named volume `services_traefik-acme`, so a restart does not request a new one | [ADR-0056](../decisions/0056-internal-domain-and-tls.md), [ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md) |
| Secrets | `CLOUDFLARE_DNS_API_TOKEN`, the same token and key as the `engram` LXC's ([Secrets](ai.md#secrets)), which Traefik reads as `CF_DNS_API_TOKEN` | [ADR-0034](../decisions/0034-per-lxc-secrets.md), [ADR-0063](../decisions/0063-engram-lxc-compose-and-managed-users.md) |
| Configuration | The file provider, from Git: [`traefik.yaml`](../../network/traefik/traefik/traefik.yaml), the entry points and the certificate resolver, and [`dynamic.yaml.j2`](../../network/traefik/traefik/dynamic.yaml.j2), the default certificate, one router and service per [route](#routes), and the static router and service of [homepage](#homepage), rendered by the deploy. No Docker labels and no Docker socket: the backends live in other LXC containers. A name with no route gets a `404` over TLS | [ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md) |
| Exposure | No port forward on the router. The Proxmox firewall of the LXC accepts only `80` and `443` from `192.168.0.0/24`, where both VPNs arrive masqueraded, as `192.168.0.208` and `192.168.0.209`, and `8080` from Prometheus (`192.168.0.202`) alone, for Traefik's metrics ([#215](https://github.com/JSisques/homelab/issues/215)), besides Alloy's `12345` from Prometheus, which the [LXC base module](platform.md#lxc-base-module) adds. Its outbound stays open, for Let's Encrypt and the backends | [ADR-0010](../decisions/0010-vpn-only-access.md), [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md) |
| Metrics | Prometheus metrics on the entry point `metrics`, port `8080`, scraped by [Prometheus](monitoring.md) ([#215](https://github.com/JSisques/homelab/issues/215)) | [ADR-0005](../decisions/0005-deploy-observability.md), [ADR-0047](../decisions/0047-monitoring-stack.md) |
| Health | `healthy` once Traefik answers its ping, on `127.0.0.1:8082` inside the container, so the [health check](control.md#health-check) of a deploy waits for it | |

The `traefik_lxc` run of the `OpenTofu` CI check fails if `network/lxc.yaml` stops defining it at that address and VMID, with 1 core, 1024 MiB and 8 GB, if any other LXC takes CT `210` or `192.168.0.210`, if its secrets are not `CLOUDFLARE_DNS_API_TOKEN` alone, or if its firewall accepts anything but `80` and `443` from the LAN and `8080` from Prometheus ([ADR-0023](../decisions/0023-ci-checks.md)).

The `Traefik config` CI check renders `dynamic.yaml.j2` as the deploy does, and runs the [route check](#routes) on the list and the rendered files. It fails if a service of the Compose project has Docker labels or mounts the Docker socket, if [homepage](#homepage) does not mount its configuration read-only or publishes ports of its own, if Traefik has any provider but `file`, if a backend of `dynamic.yaml` is Engram, or if the routes of `websecure` would not take the wildcard, because the entry point lacks it or a router sets a `tls` of its own, which would publish its name in Certificate Transparency. It then runs Traefik with its configuration from Git and no network, and fails if Traefik does not ask its resolver for `*.homelab.jsisques.net` and `homelab.jsisques.net`. Last, it starts the Compose project as it is deployed, with a self-signed wildcard in place of Let's Encrypt's, every route's backend pointed at a closed port and homepage reachable, and fails if it publishes any port but `80`, `443` and `8080`, if `8080` does not serve Traefik's Prometheus metrics or serves anything else, if `http://` does not redirect permanently to `https://` with the same name and path, if a name with no route does not get a `404` over TLS, if a route does not get the `502` of its unreachable backend, which proves it has a router, if a name served by its own Traefik gets anything but `404`, if `https://homelab.jsisques.net/` does not answer `200` from homepage, if the list homepage serves is not exactly the routes of `network/lxc.yaml` with `homepage: true`, each under its title in the group of its category, or if its Dashboards group does not link exactly the dashboards of `monitoring/monitoring/grafana/dashboards/`.

### Routes

One list in Git holds every name behind the shared Traefik ([ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md); [#213](https://github.com/JSisques/homelab/issues/213)): `routes` of the `traefik` LXC in [`network/lxc.yaml`](../../network/lxc.yaml). The deploy renders from it the router and service of each route in [`dynamic.yaml.j2`](../../network/traefik/traefik/dynamic.yaml.j2), named after the first label of the name, and the rewrite of each name to `192.168.0.210` in the [primary's AdGuard Home file](#configuration), which [sync](#replica) copies to the replica. homepage ([#214](https://github.com/JSisques/homelab/issues/214)) and the blackbox probes ([#215](https://github.com/JSisques/homelab/issues/215)) read the same list, as `hostvars['traefik'].routes` in [`services.yaml.j2`](../../network/traefik/homepage/services.yaml.j2) and [`prometheus.yaml.j2`](../../monitoring/monitoring/prometheus/prometheus.yaml.j2).

| Key | Meaning |
|-----|---------|
| `name` | One label under `homelab.jsisques.net`, such as `grafana.homelab.jsisques.net`: the wildcard certificate covers that level only, so a deeper name would get a certificate warning |
| `title` | The readable name of the route's availability check and of its entry on [homepage](#homepage), unique among the routes' titles: the blackbox probe of the route is named after it ([monitoring](monitoring.md#checks)). Required unless the route has its own Traefik and is not shown on homepage |
| `backend` | `{scheme, address, port}`: `http` or `https`, the address of the LXC or host, and its port |
| `backend.insecure_skip_verify` | `true` for an `https` backend whose certificate is not verified, for that backend only: a servers transport of its own. Absent means verified |
| `homepage` | `true` to show the route on homepage. Absent means it is not shown |
| `category` | The group of homepage the route is shown in, such as `Monitoring`. Required with `homepage: true`, absent without it ([#305](https://github.com/JSisques/homelab/issues/305)) |
| `icon` | The icon of its tool on homepage: a name of homepage's built-in [dashboard-icons](https://github.com/homarr-labs/dashboard-icons), such as `grafana.png`, or an `mdi-` one for a tool with none there. Required with `homepage: true`, absent without it |
| `description` | One line on homepage saying what the service is for. Required with `homepage: true`, absent without it |
| `own_traefik` | `true` for a name served by its own Traefik, with no `backend`: no router and no rewrite is rendered for it, only `title` and the homepage keys are read. Engram's ([ADR-0057](../decisions/0057-engram-cloud-lxc-tls-and-backup.md)) |

| Name | Backend |
|------|---------|
| `grafana.homelab.jsisques.net` | `http://192.168.0.202:3000`, Grafana in the `monitoring` LXC |
| `prometheus.homelab.jsisques.net` | `http://192.168.0.202:9090`, Prometheus |
| `alertmanager.homelab.jsisques.net` | `http://192.168.0.202:9093`, Alertmanager |
| `adguard-home-1.homelab.jsisques.net` | `http://192.168.0.203:80`, the web interface of the primary |
| `adguard-home-2.homelab.jsisques.net` | `http://192.168.0.204:80`, the web interface of the replica |
| `proxmox.homelab.jsisques.net` | `https://192.168.0.200:8006`, the Proxmox web interface, whose self-signed certificate is not verified |
| `engram.homelab.jsisques.net` | Its own Traefik, at `192.168.0.205` |

The `Python` CI check runs the tests of [`routes_check.py`](../../network/routes/routes_check.py), and the `Traefik config` check runs it on the list and the files the deploy renders from it: it fails if two routes share a name, compared without case, if two routes share a title, compared without case, if a name is not one label under `homelab.jsisques.net`, or if a backend skips TLS verification without `insecure_skip_verify: true` on its route, whether an HTTP or TCP service of `dynamic.yaml` or `traefik.yaml` for every backend. It fails closed on a missing list, an unknown key, a missing name, backend or title, a route with `homepage: true` without its `title`, `category`, `icon` or `description`, one of the last three on a route not shown, or a value of the wrong type. The `AdGuard Home config` check fails if a route does not resolve to `192.168.0.210` on both replicas.

#### Add a route

1. Add an entry to `routes` in [`network/lxc.yaml`](../../network/lxc.yaml):

   ```yaml
           - name: <service>.homelab.jsisques.net
             title: <Readable name of its check>
             backend: {scheme: http, address: 192.168.0.2NN, port: NNNN}
   ```

   To show it on homepage, add `homepage: true` with its `category`, `icon` and `description`:

   ```yaml
             homepage: true
             category: Monitoring
             icon: <tool>.png
             description: <What it is for, in one line>
   ```

   For an `https` backend with a self-signed certificate, add `insecure_skip_verify: true` to its `backend`.
2. Merge and deploy. The one deploy re-renders `dynamic.yaml` and the primary's file, and recreates Traefik and `adguard-home-1`, whose folders changed; the replica gets the rewrite within 5 minutes. Nothing else is edited.

The backend must accept connections from `192.168.0.210`: an LXC with a Proxmox firewall needs an inbound rule for it.

### Homepage

The dashboard of the homelab, served by Traefik at `https://homelab.jsisques.net`, the bare name of the LXC ([#214](https://github.com/JSisques/homelab/issues/214), [ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md)). It is the second service of the Compose project, and Traefik its only entry point: it publishes no port, and Traefik reaches it as `http://homepage:3000` on the project network. The bare name is not a [route](#routes), so it gets its own AdGuard rewrite to `192.168.0.210`, rendered with the routes and [synced](#replica) like theirs.

It is the start page of the homelab ([#305](https://github.com/JSisques/homelab/issues/305)). It shows one entry per route with `homepage: true`, under its `title`, with its `icon` and `description`, in the group of its `category`, linking to its name and watching it with its `siteMonitor`, the same name over HTTPS: a green dot when the service answers, red when it does not. The status travels through the Traefik that serves the route, so the certificate is valid for every backend, Proxmox included, and Engram needs no backend of its own. Its DNS servers are the two AdGuard replicas, `192.168.0.203` and `192.168.0.204`, set in [`compose.yaml`](../../network/traefik/compose.yaml): the LXC resolves through the router, which does not know names under `homelab.jsisques.net`, and only the replicas hold their records, so without them the `siteMonitor` would stay red; the `Traefik config` check keeps the two in sync with `network/lxc.yaml`. All seven routes carry the flag today, in four groups: Monitoring (Grafana, Prometheus, Alertmanager), Network (the two AdGuard replicas), Platform (Proxmox) and AI (Engram), in the order the list first names each category.

After them, the Dashboards group links to every dashboard of [`monitoring/monitoring/grafana/dashboards/`](../../monitoring/monitoring/grafana/dashboards/) at `https://grafana.homelab.jsisques.net/d/<uid>`, under its title, with the first sentence of its description. The deploy reads the folder when it renders `services.yaml`, so a dashboard added there appears with the next deploy, with nothing else edited.

| Widget | Shows | Reads |
|--------|-------|-------|
| Resources, at the top | CPU, memory and disk of the homepage container in the `traefik` LXC | The container itself |
| Date and time, at the top | Today's date and the time | The browser |
| Prometheus | Targets up, down and in total | `https://prometheus.homelab.jsisques.net` |
| Alertmanager | Alerts firing and pending, from the `ALERTS` series | Prometheus |
| Proxmox | CPU, memory and root disk use of the Proxmox host, and its uptime, from the `alloy` job with `instance="host"` | Prometheus |

No widget needs a secret, so the `traefik` LXC declares none for homepage ([ADR-0034](../decisions/0034-per-lxc-secrets.md)). Prometheus answers its API with no credential and already holds what the page shows, so a read-only Grafana token or Proxmox API token would add a secret for the same numbers. AdGuard Home has no statistics widget: its API has no read-only user, only the admin one, whose password the `traefik` LXC should not hold. No search bar either: it would send what is typed outside the LAN.

The look is set in [`settings.yaml.j2`](../../network/traefik/homepage/settings.yaml.j2), rendered from the same routes so a new category gets it with no edit there: the dark theme, boxed header, every group a row of up to three cards of equal height under its header, the status as a dot, and no version or update check. No background image: it would be fetched from outside the LAN or need a mount of its own. The icons come from homepage's dashboard-icons, which the browser fetches from their CDN.

| Setting | Value | Decided by |
|---------|-------|------------|
| Image | `ghcr.io/gethomepage/homepage`, pinned in [`compose.yaml`](../../network/traefik/compose.yaml), where Renovate updates it | [ADR-0048](../decisions/0048-one-playbook-deploys-every-domain-compose-project.md) |
| CPU, memory | Up to 0.5 cores and 384 MiB, out of the 1 GiB of the LXC, next to Traefik's 256 MiB | [ADR-0002](../decisions/0002-lxc-grouping-rule.md) |
| Restart | `unless-stopped` | [ADR-0052](../decisions/0052-every-compose-service-restarts-unless-stopped.md) |
| Configuration | [`network/traefik/homepage/`](../../network/traefik/homepage/), mounted read-only at `/app/config`. The deploy renders `services.yaml` from the [routes](#routes) and the Grafana dashboards, and `settings.yaml` from the routes; the rest is committed as it is | [ADR-0084](../decisions/0084-shared-traefik-and-homepage-from-one-list-of-routes.md) |
| Logs | To stdout only, `LOG_TARGETS=stdout`, in the journal like every container | |
| Allowed host | Answers only to `homelab.jsisques.net`, `HOMEPAGE_ALLOWED_HOSTS` in `compose.yaml` | |
| Health | `healthy` once it answers, by the check the image ships, so the [health check](control.md#health-check) of a deploy waits for it | |

**Git wins.** The mount is read-only and the container has no Docker socket, so nothing done in its UI survives a recreate: the next deploy restores the files from Git. To change the page, change the [routes](#routes) or the files of that folder, and deploy.

Showing a service on the page is opt-in: add `homepage: true`, with its `category`, `icon` and `description`, to its [route](#add-a-route) and deploy. The one deploy re-renders `services.yaml` and recreates homepage, and the entry appears; removing the flag removes it. A service with no web interface worth opening, such as smith, never gets the flag, and never appears.

### Check the routes acceptance criteria

After the release that adds them. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked. From any machine on the LAN, then on each VPN:

- Each name resolves to `192.168.0.210` on both replicas:

  ```bash
  for name in grafana prometheus alertmanager adguard-home-1 adguard-home-2 proxmox; do
    for dns in 192.168.0.203 192.168.0.204; do echo "$name @$dns $(dig @"$dns" +short "$name.homelab.jsisques.net")"; done
  done
  # every line ends in 192.168.0.210
  ```

- Every route opens by name over HTTPS with no certificate warning. curl verifies the certificate, so no `-k`:

  ```bash
  for name in grafana prometheus alertmanager adguard-home-1 adguard-home-2 proxmox; do
    curl -s -o /dev/null -w "$name %{http_code} %{ssl_verify_result}\n" "https://$name.homelab.jsisques.net/"
  done
  # each a 2xx or 3xx of its service, and 0: the certificate verified
  ```

  Then open each one in a browser: no certificate warning, and the service's own page.

### Check the homepage acceptance criteria

After the release that adds it. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked. From any machine on the LAN, then on each VPN:

- `https://homelab.jsisques.net` opens with a valid certificate and lists exactly the routes with `homepage: true`. curl verifies the certificate, so no `-k`:

  ```bash
  curl -s -o /dev/null -w '%{http_code} %{ssl_verify_result}\n' https://homelab.jsisques.net/
  # 200 0: homepage answers, the certificate verified
  curl -s https://homelab.jsisques.net/api/services | jq -r '.[] | select(.name != "Dashboards") | .name as $g | .services[] | "\($g) / \(.name)"'
  # Monitoring / Grafana via Traefik, Monitoring / Prometheus via Traefik, Monitoring / Alertmanager via Traefik,
  # Network / AdGuard primary web, Network / AdGuard replica web, Platform / Proxmox via Traefik, AI / Engram via Traefik:
  # the seven flagged routes in their categories, and nothing else
  ```

  Then open it in a browser: the seven titles in their four groups, each with its icon, its description and a green dot.

- A stopped service shows red, and started again shows green. The page watches every entry every 30 seconds: stop the Grafana service, watch its entry, and start it again:

  ```bash
  ssh root@192.168.0.200 'pct exec 202 -- docker stop services-grafana-1'
  # the grafana entry turns red within about a minute: Traefik answers it 504 once its 30-second dial timeout runs out
  ssh root@192.168.0.200 'pct exec 202 -- docker start services-grafana-1'
  # green again within 30 seconds
  ```

- Setting `homepage: true` on a route adds it to the page with one deploy, and removing it removes it. Remove the flag of one route in `network/lxc.yaml`, deploy, and its entry is gone from the page; add it back, deploy, and it is there again. Each deploy re-renders `services.yaml` and recreates homepage, and nothing else is edited:

  ```bash
  curl -s https://homelab.jsisques.net/api/services | jq -r '.[] | select(.name != "Dashboards") | .services[].name' | sort
  # after each deploy: the list without, then with, that title
  ```

- Each Grafana dashboard has a link in the Dashboards group that opens it, and a dashboard added to `monitoring/monitoring/grafana/dashboards/` appears after one deploy with nothing else edited ([#305](https://github.com/JSisques/homelab/issues/305)):

  ```bash
  curl -s https://homelab.jsisques.net/api/services | jq -r '.[] | select(.name == "Dashboards") | .services[] | "\(.name) -> \(.href)"'
  # Availability -> https://grafana.homelab.jsisques.net/d/availability, Deploy agent -> .../d/deploy-agent,
  # LXC overview -> .../d/lxc-overview: one per file of the folder
  ```

  Then click each one in a browser: Grafana opens that dashboard.

- The widgets show live data: the Prometheus targets, the firing and pending alerts on Alertmanager, and the CPU, memory, disk and uptime of the Proxmox host, close to what the [LXC overview](monitoring.md#lxc-overview-dashboard) dashboard shows for `host`, plus the resources of the container and the date at the top. No widget shows an error, and the `traefik` LXC declares no secret for them:

  ```bash
  yq '.all.hosts.traefik.secrets' network/lxc.yaml
  # CLOUDFLARE_DNS_API_TOKEN only, Traefik's
  ```

- With the page open in a browser for 5 minutes, homepage does not restart ([#301](https://github.com/JSisques/homelab/issues/301)):

  ```bash
  ssh root@192.168.0.200 'pct exec 210 -- docker inspect -f "{{.RestartCount}} {{.State.StartedAt}}" services-homepage-1'
  # the same restart count and start time before and after the 5 minutes
  ```

### Check the Traefik acceptance criteria

After the release that adds it. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked. From any machine on the LAN or the VPN:

- `https://192.168.0.210/` with `Host: anything.homelab.jsisques.net` presents a valid Let's Encrypt certificate for `*.homelab.jsisques.net`. curl verifies it, so no `-k`, and the `404` is Traefik's: no route has that name.

  ```bash
  curl -sv --resolve anything.homelab.jsisques.net:443:192.168.0.210 https://anything.homelab.jsisques.net/ -o /dev/null 2>&1 \
    | grep -E 'subject:|issuer:|SSL certificate verify|< HTTP'
  # subject: CN=*.homelab.jsisques.net, issuer: C=US; O=Let's Encrypt; ..., SSL certificate verify ok, < HTTP/2 404
  echo | openssl s_client -connect 192.168.0.210:443 2>/dev/null | openssl x509 -noout -issuer -ext subjectAltName
  # without a name too: issuer=C=US, O=Let's Encrypt, ..., DNS:*.homelab.jsisques.net, DNS:homelab.jsisques.net
  ```

- `http://` is redirected to `https://`:

  ```bash
  curl -sI -H 'Host: anything.homelab.jsisques.net' http://192.168.0.210/path | grep -iE '^(HTTP|location)'
  # HTTP/1.1 308 Permanent Redirect, Location: https://anything.homelab.jsisques.net/path
  ```

- Ports other than `80` and `443` of `192.168.0.210` are closed. From a machine of the LAN other than Prometheus (`192.168.0.202`), which alone reaches Alloy's `12345`:

  ```bash
  nmap -Pn -p- 192.168.0.210 | grep -E '^[0-9]+/'
  # 80/tcp open http, 443/tcp open https, nothing else
  ```

### Check the probes acceptance criteria

After the release that adds them ([#215](https://github.com/JSisques/homelab/issues/215)). They are also listed in [post-release-checks.md](../post-release-checks.md) until checked. From any machine on the LAN or the VPN, other than Prometheus (`192.168.0.202`) for the last one:

- Every probe is up: one per [route](#routes) of the list without `own_traefik`, and one for the homepage. Each answers `1`:

  ```bash
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=probe_success{job="blackbox", instance=~"https://([a-z0-9-]+\\.)?homelab\\.jsisques\\.net/"}' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
  # https://adguard-home-1.homelab.jsisques.net/ 1, https://adguard-home-2.homelab.jsisques.net/ 1,
  # https://alertmanager.homelab.jsisques.net/ 1, https://grafana.homelab.jsisques.net/ 1,
  # https://homelab.jsisques.net/ 1, https://prometheus.homelab.jsisques.net/ 1,
  # https://proxmox.homelab.jsisques.net/ 1: the six routes without own_traefik and the homepage
  ```

- The Traefik metrics are in Prometheus, scraped from the `metrics` entry point of `8080`:

  ```bash
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=up{job="traefik"}' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
  # traefik 1
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=traefik_config_reloads_total{job="traefik"}' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
  # traefik <a number>: Traefik answers its metrics
  ```

- The certificate of those probes has more than 14 days left, so `CertificateExpiringSoon` stays inactive:

  ```bash
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=(probe_ssl_earliest_cert_expiry{instance=~"https://([a-z0-9-]+\\.)?homelab\\.jsisques\\.net/"} - time()) / 86400' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
  # one line per probe of the first check, each a number of days above 14
  ```

- A route added to the list is probed after one deploy, and nothing else is edited ([Add a route](#add-a-route)):

  ```bash
  # Add an entry to routes in network/lxc.yaml, merge and deploy
  curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=probe_success{instance="https://<new>.homelab.jsisques.net/"}' | jq -r '.data.result[] | "\(.metric.instance) \(.value[1])"'
  # https://<new>.homelab.jsisques.net/ 1: the probe the deploy generated from the list
  ```

- `8080` of `192.168.0.210` is closed from any machine but Prometheus, which scrapes it in the second check:

  ```bash
  curl -m 5 http://192.168.0.210:8080/metrics
  # times out: the firewall of the LXC opens 8080 to Prometheus (192.168.0.202) alone
  ```

## Egress proxy

Squid, the way smith and hermes reach the internet ([ADR-0032](../decisions/0032-hermes-network-egress.md), [ADR-0094](../decisions/0094-hermes-personal-assistant.md)). It tunnels HTTPS to the domains of each client's own allowlist and refuses everything else, without decrypting TLS. It runs in the `egress-proxy` LXC, installed from the Debian 13 packages by the [`squid` role](../../platform/roles/squid/tasks/main.yaml), not in Docker Compose ([ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md)). Next to it runs the [approval bot](#approval-bot).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.206`, CT `206` | [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| CPU, memory, disk | 1 core, 512 MiB, 8 GB | [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| Tags | `lxc`, `network` | [container settings](platform.md#container-settings) |
| Software | The `squid` package of Debian 13, upgraded by the [base role](platform.md#platform-base-role) with every other package. Docker and Alloy are installed as on every LXC; no Compose project runs | [ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md), [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| Ports | `3128`, on every address of the LXC, for the allowlists below. `3129`, the registry port, only for the [registry lists](#allowlists), used by the Docker daemons of smith and hermes alone. `3130`, the browse port, only for the [browse list](#allowlists) and the temporary list of hermes, used by [Hermes's browser](ai.md#hermes-code-and-browser) alone | [ADR-0073](../decisions/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md), [ADR-0094](../decisions/0094-hermes-personal-assistant.md) |
| Clients | `192.168.0.207` (`smith`), `192.168.0.212` (`hermes`) and `192.168.0.213` (`hermes-gateway`), each with its own allowlists. Any other client, the LXC itself included, gets `403 Forbidden` | [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md), [ADR-0094](../decisions/0094-hermes-personal-assistant.md), [ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| What it tunnels | `CONNECT <host>:443` when `<host>` is written exactly as an entry of that client's own list. A host in one client's list is never allowed to another. Plain HTTP, other ports, subdomains of an entry and IP addresses are denied | [ADR-0032](../decisions/0032-hermes-network-egress.md), [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md), [ADR-0094](../decisions/0094-hermes-personal-assistant.md) |
| DNS | Squid resolves the names each client requests, with the LXC's DNS server | [ADR-0032](../decisions/0032-hermes-network-egress.md) |
| Cache | None | |

The `egress_proxy_lxc` run of the `OpenTofu` CI check fails if `network/lxc.yaml` stops defining it at that address and VMID, with 1 core, 512 MiB and 8 GB, or if any LXC other than `smith` takes CT `207` or `192.168.0.207`.

### Allowlists

| List | File in the LXC | Written by |
|------|-----------------|------------|
| Permanent | `permanent-<client>.txt`, one per client in `/etc/squid/allowlist/` | Every deploy, from `squid_client_lists` in [`network/lxc.yaml`](../../network/lxc.yaml) |
| Browse | `browse-<client>.txt`, for each client with `browse_allowlist`: hermes alone | Every deploy, from `browse_allowlist` in [`network/lxc.yaml`](../../network/lxc.yaml) |
| Temporary | `temporary-<client>.txt`, for each client with `temporary: true`: smith and hermes | The [approval bot](#approval-bot), for 24 hours per domain. A deploy only creates it, empty, when it is missing ([#290](https://github.com/JSisques/homelab/issues/290)) |

A host in one client's list is never allowed to another ([ADR-0094](../decisions/0094-hermes-personal-assistant.md)). The permanent list of `smith`:

| Domain | For |
|--------|-----|
| `github.com`, `api.github.com`, `codeload.github.com`, `objects.githubusercontent.com` | Clones, the API, archives and release assets |
| `api.anthropic.com` | Claude Code ([ADR-0035](../decisions/0035-hermes-credentials.md)) |
| `opencode.ai` | OpenCode's own service. Added for the OpenCode Go endpoint ([#139](https://github.com/JSisques/homelab/issues/139)), which smith no longer uses ([ADR-0069](../decisions/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)). Removed once the [access log](#access-log) shows OpenCode 2 never reaches it |
| `registry.npmjs.org` | npm packages, including those OpenCode downloads for its providers |
| `api.telegram.org` | The [notifications](ai.md#notifications) smith's daemon sends the owner. The work container can reach it too, with no token of its own ([ADR-0071](../decisions/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)) |
| `deb.debian.org`, `download.docker.com`, `apt.grafana.com` | The packages of the `smith` LXC itself, over HTTPS: Debian, Docker and Grafana Alloy, as the platform base role installs them ([Egress](ai.md#egress), [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md)) |

The permanent list of `hermes`:

| Domain | For |
|--------|-----|
| `api.openai.com`, `api.telegram.org` | The way Hermes Agent reaches its model and answers the owner ([ADR-0094](../decisions/0094-hermes-personal-assistant.md)) |
| `deb.debian.org`, `download.docker.com`, `apt.grafana.com` | The packages of the `hermes` LXC itself, over HTTPS: Debian, Docker and Grafana Alloy, as the platform base role installs them |
| `download.proxmox.com`, `enterprise.proxmox.com` | The Proxmox Backup client repository and its key, which the `service_backup` role installs for hermes's daily backups ([ADR-0091](../decisions/0091-service-data-backups.md)) |
| `jsisques-homelab-service-backup.s3.eu-south-2.amazonaws.com` | The S3 copy of the service backups ([ADR-0091](../decisions/0091-service-data-backups.md)) |

The permanent list of `hermes-gateway`, which has no temporary list: nothing is approved for it from Telegram, and a host it needs is added in Git ([ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md), [#291](https://github.com/JSisques/homelab/issues/291)):

| Domain | For |
|--------|-----|
| `api.telegram.org` | The gateway's own bot, which sends the owner the plans to approve ([Hermes gateway](ai.md#hermes-gateway)) |
| `gmail.googleapis.com`, `oauth2.googleapis.com` | The owner's Gmail and the token refresh ([#292](https://github.com/JSisques/homelab/issues/292)). Sending goes to the same host as reading, so only the gateway's code keeps it from sending ([ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md)) |
| `deb.debian.org`, `download.docker.com`, `apt.grafana.com` | The packages of the `hermes-gateway` LXC itself, as for `hermes` |
| `download.proxmox.com`, `enterprise.proxmox.com`, `jsisques-homelab-service-backup.s3.eu-south-2.amazonaws.com` | Its daily service backups, as for `hermes` ([ADR-0091](../decisions/0091-service-data-backups.md)) |

The registry lists, the `registry_allowlist` of each `squid_client_lists` entry, are written into `squid.conf` and tunneled only on the registry port, `3129`. Only the Docker daemon of each LXC uses that port; a rule of the LXC resets its containers' connections to it ([Egress](ai.md#egress)). Port `3128` denies these hosts, even when the approval bot adds them to a temporary list ([ADR-0073](../decisions/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md)):

| Client | Domain | For |
|--------|--------|-----|
| `smith` | `ghcr.io`, `pkg-containers.githubusercontent.com` | The [smith work container image](ai.md#work-container-image): the registry, and the host it redirects layer downloads to ([ADR-0067](../decisions/0067-smith-work-container-image-built-by-ci-on-ghcr.md)) |
| `hermes` | `ghcr.io`, `pkg-containers.githubusercontent.com` | The [Hermes image](ai.md#hermes-image), with its Hindsight memory baked in ([ADR-0094](../decisions/0094-hermes-personal-assistant.md), [#289](https://github.com/JSisques/homelab/issues/289)): the registry, and the host it redirects layer downloads to. Docker Hub, which served `nousresearch/hermes-agent` before, is no longer on it |

The browse list of hermes, `browse_allowlist`, is tunneled only on the browse port, `3130`, which only [Hermes's browser](ai.md#hermes-code-and-browser) reaches, through its relay. There, hermes gets its browse list and its temporary list, and nothing else: not its permanent list, so a page never reaches the OpenAI API or Telegram that Hermes itself reaches. Its temporary list applies only there, never on `3128`. The browse list is empty for now: every site is approved for 24 hours at first, and a site worth keeping is added to `browse_allowlist` ([ADR-0094](../decisions/0094-hermes-personal-assistant.md), [#290](https://github.com/JSisques/homelab/issues/290)).

Claude Code's telemetry host, `http-intake.logs.us5.datadoghq.com`, is left out on purpose: smith turns telemetry off with `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` ([ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md)).

To allow a domain permanently, add it to the `allowlist` of that client's `squid_client_lists` entry and merge. The deploy writes the file, checks the configuration with `squid -k parse` and runs `squid -k reconfigure`, which loads it without closing open connections. Until the reconfigure succeeds, `/etc/squid/reconfigure.pending` exists, and the next deploy runs it even if nothing else changed. To allow one only for a while, the owner approves it from Telegram, through the [approval bot](#approval-bot).

### Access log

Requests are logged in Squid's native format in two places:

| Where | What | Read by |
|-------|------|---------|
| `/var/log/squid/access.log`, rotated by Debian's logrotate | Only the requests whose denial the owner may approve: smith's on `3128`, and hermes's on the browse port ([#290](https://github.com/JSisques/homelab/issues/290)) | The [approval bot](#approval-bot) |
| The systemd journal of `squid.service` | Every request, allowed or denied | Alloy, which ships it to Loki like every journal entry ([Grafana Alloy](platform.md#grafana-alloy)) |

In Grafana, Explore, Loki, the denials and their domains:

```logql
{instance="egress-proxy", unit="squid.service"} |= "TCP_DENIED"
```

A denied line reads `... 192.168.0.207 TCP_DENIED/403 ... CONNECT example.com:443 - HIER_NONE/- text/html`.

### Approval bot

Lets the owner allow, from Telegram, a domain the proxy denied smith or Hermes's browser, for 24 hours, to that client alone ([ADR-0032](../decisions/0032-hermes-network-egress.md), [ADR-0062](../decisions/0062-approval-bot-systemd-service-with-buttons.md)). It is Python with no dependency, in [`network/approval-bot/`](../../network/approval-bot/), installed in the `egress-proxy` LXC by the [`approval_bot` role](../../platform/roles/approval_bot/tasks/main.yaml) as the systemd service `approval-bot.service`.

1. It reads `/var/log/squid/access.log`. For a `TCP_DENIED` `CONNECT <host>:443` from a client with `temporary: true` in `squid_client_lists`, where `<host>` is a plain host name, it sends the owner a message naming the domain and the client, "The egress proxy denied example.com to hermes", with two buttons, **Allow for 24 hours** and **Deny**. It asks about each domain of each client once while the question is open, and drops an unanswered question after 24 hours. Squid writes to that file only the requests the owner may approve, so a denial of Hermes itself, on `3128`, is never asked about ([#290](https://github.com/JSisques/homelab/issues/290)).
2. **Allow** writes the domain to that client's temporary list, `temporary-<client>.txt`, and runs `squid -k reconfigure`: the domain is allowed at once, to that client alone, and for hermes only on the browse port. 24 hours later the bot removes it and reloads Squid again. Ending it earlier, when the issue ends, needs a signal from smith and is left to a follow-up issue.
3. A button pressed in any chat other than the owner's changes nothing, and is logged.

| Setting | Value |
|---------|-------|
| Secrets | `EGRESS_APPROVAL_TELEGRAM_BOT_TOKEN`, the token of a bot of its own, and `EGRESS_APPROVAL_TELEGRAM_CHAT_ID`, the owner's chat. Only `egress-proxy` declares them ([ADR-0034](../decisions/0034-per-lxc-secrets.md), [ADR-0035](../decisions/0035-hermes-credentials.md)) |
| Start | `approval-bot.path` starts the service once `platform/services.yaml` has written `/opt/services/.secrets`. It restarts 10 seconds after any failure |
| State | `/var/lib/approval-bot/state.json`, the approved domains of each client with their expiry, the open questions and the Telegram offset. Each `temporary-<client>.txt` is rewritten from it, so a domain added to the file by hand is removed. A state written before [#290](https://github.com/JSisques/homelab/issues/290), with one list for all, is read as smith's |
| Telegram | Long polling of `api.telegram.org` from the LXC itself, not through Squid. Nothing listens on the LXC |

#### Create the bot

Once, before the deploy of the release that adds it:

1. In Telegram, send `/newbot` to [@BotFather](https://t.me/BotFather), and save the token it answers as `EGRESS_APPROVAL_TELEGRAM_BOT_TOKEN` in the `.env` of the control LXC.
2. Send any message to the new bot, then read the owner's chat ID from it, and save it as `EGRESS_APPROVAL_TELEGRAM_CHAT_ID`:

   ```bash
   curl -s "https://api.telegram.org/bot<token>/getUpdates" | jq '.result[].message.chat.id'   # such as 123456789
   ```

3. Give the bot its picture, [`network/approval-bot/avatar.svg`](../../network/approval-bot/avatar.svg): render it as a PNG, then send `/setuserpic` to @BotFather, choose the bot and send the PNG as a photo:

   ```bash
   docker run --rm -v "$PWD/network/approval-bot:/in:ro" -v "$PWD:/out" alpine:3.22 sh -c 'apk add -q rsvg-convert && rsvg-convert -w 512 -h 512 /in/avatar.svg -o /out/approval-bot.png'
   ```

After changing the token, the bot needs a restart to read it:

```bash
ssh root@192.168.0.200 'pct exec 206 -- systemctl restart approval-bot'
```

#### Logs

Every line of the bot is in the journal of `approval-bot.service`, which Alloy ships to Loki. In Grafana, Explore, Loki, the approvals and expiries:

```logql
{instance="egress-proxy", unit="approval-bot.service"} |~ "approved|expired"
```

| Line | When |
|------|------|
| `asked domain=example.com` | The owner was sent the question |
| `approved domain=example.com expires=2026-12-02T10:00:00Z` | The owner allowed it |
| `refused domain=example.com` | The owner denied it |
| `expired domain=example.com` | Its 24 hours ended, and it was removed |
| `ignored update from chat=<id>` | A message or button from any chat other than the owner's |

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

A release that changes `squid_client_lists` reloads Squid without restarting it: the main process and its start time are the same before and after the deploy, and the journal shows the reconfigure:

```bash
ssh root@192.168.0.200 'pct exec 206 -- systemctl show -p MainPID -p ActiveEnterTimestamp squid'   # the same values before and after
ssh root@192.168.0.200 'pct exec 206 -- journalctl -u squid.service --since -1h -o cat' | grep 'Reconfiguring Squid Cache'
```

### Check the approval bot

After the deploy of the release that adds it, with the [bot created](#create-the-bot). The `Squid config` CI check already runs the same steps against a fake Telegram API, with approvals of 40 seconds ([repository.md](../repository.md#ci-checks)).

```bash
ssh root@192.168.0.200 'pct exec 206 -- systemctl is-active approval-bot'   # active
```

A denial reaches the owner, and an approval allows the domain within a minute. With smith's address borrowed by the host as above, request `example.com`, press **Allow for 24 hours** on the message the bot sends, and request it again:

```bash
connect() {
  ssh root@192.168.0.200 'ip addr add 192.168.0.207/32 dev vmbr0
    curl -s -o /dev/null -w "%{http_connect}\n" --interface 192.168.0.207 -x http://192.168.0.206:3128 https://example.com
    ip addr del 192.168.0.207/32 dev vmbr0'
}
connect   # 403, and a Telegram message: The egress proxy denied example.com to smith
connect   # 200, after pressing Allow
ssh root@192.168.0.200 'pct exec 206 -- cat /etc/squid/allowlist/temporary-smith.txt'   # example.com
```

A message from any other Telegram account changes nothing: send the bot any text from it, then:

```bash
ssh root@192.168.0.200 'pct exec 206 -- journalctl -u approval-bot.service --since -10min -o cat' | grep 'ignored update'   # ignored update from chat=<its ID>
```

The approval and, 24 hours later, its expiry are in Loki, and the domain is denied again:

```bash
curl -sG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="egress-proxy", unit="approval-bot.service"} |~ "domain=example.com"' --data-urlencode 'start='$(date -d '-25 hours' +%s)'000000000' | jq -r '.data.result[].values[][1]'
# INFO expired client=smith domain=example.com, then INFO approved client=smith domain=example.com expires=...
connect   # 403
```

Each client has its own temporary list ([#290](https://github.com/JSisques/homelab/issues/290)): `example.com`, approved for smith, is still refused to hermes, on either port, and Hermes's browser is asked about on its own. The `Squid config` CI check runs both:

```bash
ssh root@192.168.0.200 'pct exec 206 -- cat /etc/squid/allowlist/temporary-hermes.txt'   # empty, while smith's holds example.com
```

How Hermes's browser is asked about, and what it reaches once approved, is checked from Telegram in [Check the Hermes code and browser acceptance criteria](ai.md#check-the-hermes-code-and-browser-acceptance-criteria).