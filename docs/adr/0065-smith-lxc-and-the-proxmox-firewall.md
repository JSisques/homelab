---
title: "ADR-0065: An LXC declares its Proxmox firewall in its inventory, and smith reaches only the egress proxy and Engram Cloud"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0065: An LXC declares its Proxmox firewall in its inventory, and smith reaches only the egress proxy and Engram Cloud

- **Status:** Accepted. Amended by [ADR-0073](0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md): smith also reaches the egress proxy's registry port, `3129`, for its Docker daemon only
- **Date:** 2026-12-01
- **Builds:** [ADR-0032](0032-hermes-network-egress.md), the firewall of the `smith` LXC, and the `443` limit of the `engram` LXC that [ADR-0063](0063-engram-lxc-compose-and-managed-users.md) deferred

## Decision

**The `smith` LXC:** CT `207`, `192.168.0.207` ([ADR-0061](0061-egress-proxy-squid-from-debian-packages.md)), in the `ai` domain, with 2 cores, 4096 MiB and 32 GB. Docker comes from the platform base role, like every LXC.

**An LXC declares its firewall as `firewall` in its `<domain>/lxc.yaml`** ([ADR-0025](0025-lxc-definitions-in-domain-inventories.md)). OpenTofu writes it with the LXC base module:

| Key | Effect |
|-----|--------|
| `firewall` unset | No Proxmox firewall, as before |
| `firewall.inbound` | TCP rules `{source, port, comment}`. Everything else inbound is dropped |
| `firewall.outbound` unset | Everything outbound is accepted |
| `firewall.outbound` set | TCP rules `{dest, port, comment}`. Everything else outbound is dropped, DNS included |

Every LXC with a firewall also accepts the monitoring paths, without declaring them: Prometheus, from `192.168.0.202`, scraping Alloy on `12345`, and, when outbound is limited, Alloy pushing the journal to Loki on `192.168.0.202:3100`. Replies to an accepted connection are always let through. The firewall also turns on the IP and MAC filters, so root in the container cannot take another address, and turns off DHCP, router advertisements and IPv6 neighbour discovery.

| LXC | Inbound | Outbound |
|-----|---------|----------|
| `smith` | Nothing | The egress proxy, `192.168.0.206:3128`, and Engram Cloud, `192.168.0.205:443` |
| `engram` | `443` from `192.168.0.0/24` | Everything, for Let's Encrypt, the backup bucket and its images |

**The datacenter firewall is turned on by [`platform/host/host.yaml`](../../platform/host/host.yaml), as root**, with the datacenter's inbound and outbound policies set to `ACCEPT` and the host's own firewall turned off. Only an LXC that declares a firewall is filtered.

**smith has no DNS.** The base role, for an LXC whose inventory sets `egress_proxy`, before it installs anything:

- Writes the proxy and every `static_hosts` name to `/etc/hosts`: `egress-proxy.homelab.jsisques.net` and `engram.homelab.jsisques.net`.
- Sends apt through the proxy, and reads Debian from `https://deb.debian.org`, since Squid tunnels only HTTPS.
- Gives the Docker daemon `HTTP_PROXY`, `HTTPS_PROXY` and `NO_PROXY` with a systemd drop-in, and restarts it while `docker info` reports another proxy.
- Gives every container started by root's Docker CLI the same variables, with the proxy's address instead of its name.
- Gives every task of [`platform/base.yaml`](../../platform/base.yaml) the proxy in its environment, for the repository keys downloaded with `get_url`.

`deb.debian.org`, `download.docker.com` and `apt.grafana.com` join the permanent allowlist, so the base role installs and upgrades the same packages it does everywhere.

## Context

- **The firewall must live outside the container** ([ADR-0032](0032-hermes-network-egress.md)). Proxmox applies a container's rules on the host, where root in the container cannot change them.
- **The `HomelabOpenTofu` token already has `VM.Config.Network`**, which is all a container's firewall rules and options need. Turning on the datacenter firewall needs `Sys.Modify` on `/`, which also allows changing the host's network and certificates. `root` already runs `host.yaml`, and the deploy agent runs it after `tofu apply` and before `platform/base.yaml` ([ADR-0024](0024-plan-guard-before-apply.md)), so a new container's firewall is on before Ansible configures it.
- **A container's firewall does nothing while the datacenter firewall is off.** Turning it on with a `DROP` inbound policy, the Proxmox default, would also filter the host: its Alloy endpoint, scraped by Prometheus, would be dropped.
- **Checked on 2026-12-01**, on the template `debian-13-standard_13.6-1_amd64.tar.zst`: it ships `python3` and `ca-certificates`, and reads Debian over `http://`. `deb.debian.org`, its `debian-security` path, `download.docker.com` and `apt.grafana.com` answer over HTTPS with no redirect, package files included.
- **A Docker container gets neither the LXC's `/etc/hosts` nor its DNS.** It cannot resolve the proxy's name, so it gets the address. smith's daemon must give a work container Engram Cloud's name with `--add-host` ([#153](https://github.com/JSisques/homelab/issues/153)).

## Consequences

- smith cannot reach the Proxmox host, the deploy agent, the NAS, a DNS server or the internet, except through the proxy and to Engram Cloud. Neither can a container it runs: its traffic leaves through the LXC's interface.
- Only the LAN reaches Engram Cloud. The deploy agent still configures both LXC containers with `pct exec`, which does not use the network ([ADR-0038](0038-ansible-reaches-lxc-through-the-host.md)).
- A firewall for another LXC is a change to its `lxc.yaml`, reviewed like any other. A rule that names a host instead of an address fails the plan.
- Turning a firewall on or off for an existing LXC changes its interface, and `bpg/proxmox` reboots a container after any interface change: `engram` reboots once, on the deploy of this change. It sends no feature flags then, so the `root@pam` limit on them does not apply.
- Every package or image smith fetches comes from a domain on the allowlist. Another repository or image registry, such as the one for the work container image ([#151](https://github.com/JSisques/homelab/issues/151)), needs its domain added first.
- The `Squid config` CI check proves a container at smith's address with no DNS installs the base role's packages through the proxy. The firewall itself cannot run in CI: it is checked after deploy ([post-release checks](../operations/post-release-checks.md)).
- Drops are not logged. A connection the firewall refuses times out with no record outside the container.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| The datacenter firewall in OpenTofu, with `Sys.Modify` for the token | One switch would give the token power over the host's network and certificates |
| The datacenter firewall turned on by hand, once | A change outside Git, lost if the host is reinstalled ([ADR-0001](0001-single-deployment-path.md)) |
| Datacenter inbound policy `DROP` | Filters the host and every LXC at once, without a rule for each |
| The firewall rules written only for smith in the root module | Every other LXC that needs one would add another special case |
| Opening direct egress while Ansible configures smith | smith could bypass the proxy for the length of every deploy ([ADR-0032](0032-hermes-network-egress.md)) |
| A DNS server for smith | Data can leave encoded in queries ([ADR-0032](0032-hermes-network-egress.md)) |
| Squid tunnelling plain HTTP for apt | A second filter in Squid, for something HTTPS already serves |
| The proxy in `daemon.json` | The base role owns that file for every LXC; a drop-in changes only the LXC behind the proxy |
