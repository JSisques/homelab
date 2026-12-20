---
title: "ADR-0060: The primary AdGuard Home reads its configuration from Git on every start, and adguard-home-sync copies it to the replica"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0060: The primary AdGuard Home reads its configuration from Git on every start, and adguard-home-sync copies it to the replica

- **Status:** Accepted
- **Date:** 2026-11-30

## Decision

| Topic | Decision |
|-------|----------|
| LXC containers | `adguard-home-1`, the primary: CT `203`, `192.168.0.203`. `adguard-home-2`, the replica, with `adguard-home-sync`: CT `204`, `192.168.0.204`. 1 core, 512 MiB and 8 GB of disk each ([ADR-0022](0022-ip-addressing-plan.md)) |
| `engram` | CT `205`, `192.168.0.205` is reserved for the `engram` LXC, so its name can be resolved before it exists |
| Primary configuration | `network/adguard-home-1/adguard-home/AdGuardHome.yaml.j2`, rendered by the deploy, replaces the configuration of the primary on every start of its container. A change made in its web interface lasts only until the next restart |
| Replica configuration | `network/adguard-home-2/adguard-home/AdGuardHome.yaml` holds only the user and the listening addresses, and is copied only when the replica has no configuration yet. From then on, `adguard-home-sync` copies the primary's settings, upstreams, filters and rewrites to it at start and every 5 minutes |
| Admin user | `admin` on both, with the password in two `.env` keys: `ADGUARD_ADMIN_PASSWORD`, which `adguard-home-sync` logs in with, and `ADGUARD_ADMIN_PASSWORD_HASH`, its bcrypt hash, which is what AdGuard Home reads ([ADR-0034](0034-per-lxc-secrets.md)) |
| Network | Both containers use the network of their LXC, so DNS answers on port `53` of the LXC's address, and the query log shows the address of each client |
| Upstreams | Quad9 (`https://dns10.quad9.net/dns-query`) and Cloudflare (`https://cloudflare-dns.com/dns-query`) over DNS-over-HTTPS, asked at once (`parallel`), the first answer used |
| Filters | Only the AdGuard DNS filter |

## Context

The catalog puts the two AdGuard Home replicas in separate LXC containers ([ADR-0002](0002-lxc-grouping-rule.md)), and names under `homelab.jsisques.net` exist only in AdGuard ([ADR-0056](0056-internal-domain-and-tls.md)). Release 3 needs them before `engram`, whose name is the first one ([ADR-0059](0059-release-3-builds-only-the-network-pieces-ai-needs.md)).

**AdGuard Home rewrites its own configuration file**, on every start and on every change made in its web interface or API. A file deployed by [`platform/services.yaml`](../../platform/services.yaml) as AdGuard Home reads it would differ from Git after every start, so every deploy would copy it again and recreate the container, and a second run would never report no changes ([ADR-0050](0050-services-recreated-by-folder-compose-every-run-removed-files-deleted.md)). The file from Git is therefore mounted read-only, and copied to the writable configuration by the container's entrypoint.

**AdGuard Home accepts only a bcrypt hash of the password**, and its image has no tool to compute one. `adguard-home-sync` logs in to both replicas with the password itself, and reads it only from an environment variable or a file: its image has no shell. The replica's container writes the password to a volume shared with `adguard-home-sync` on every start.

**`adguard-home-sync` writes the whole configuration of the replica.** If the replica also read a full configuration from Git on every start, the two would compete, and the replica would lose what sync copied each time it restarted.

The configuration file of AdGuard Home v1.0 has schema version `35`, the same as v0.107. AdGuard Home fills in its defaults for every setting the file leaves out, and `adguard-home-sync` v0.10.1 supports v1.0. Checked on 2026-11-30 with the images pinned in the Compose files.

The `engram` LXC is created later ([#147](https://github.com/JSisques/homelab/issues/147)), and depends on these replicas. Its address is reserved here, in the order the LXC containers of release 3 are added.

## Consequences

- Git is the configuration of DNS: a restart of the primary undoes any change made by hand. A domain allowed in the web interface in a hurry is blocked again after the next restart, unless it is also committed.
- A change made in Git reaches the primary with the deploy, and the replica within 5 minutes.
- Either replica answers alone. While the primary is down, sync fails and logs it, and the replica keeps answering with its last copy.
- Until its first sync, a new replica uses the default upstream of AdGuard Home and resolves no name under `homelab.jsisques.net`.
- A change to the replica's own file reaches a replica that already has a configuration only after that configuration is deleted by hand. So does a new password.
- The two `.env` keys of the password must match. If they do not, sync cannot log in, and the replica stops following the primary.
- The password crosses the LAN in plain HTTP, from `adguard-home-sync` to both web interfaces, which are reachable only from the LAN and the VPN ([ADR-0010](0010-vpn-only-access.md)).
- The `engram` LXC must use CT `205` and `192.168.0.205`, or the rewrite changes with it.
- Both replicas still live on one host: the open question on DNS during host reboots is not answered here ([open questions](../open-questions.md)).

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Configure both replicas only in the web interface | The configuration would live in a volume, not in Git, the drift [ADR-0047](0047-monitoring-stack.md) removed Portainer and uptime-kuma for |
| Copy the primary's file only when it has no configuration | Changes made in the web interface would stay forever and drift from Git |
| The full configuration from Git on both replicas, without sync | Every change would need a deploy to both, and nothing would copy what is changed in the web interface of the primary, which the issue requires |
| One key in the `.env`, the password, hashed at deploy time | Ansible's bcrypt hash uses a random salt, so the configuration would change, and the container be recreated, on every deploy |
| Publish ports `53` and `80` from a Compose network | AdGuard Home would see the address of the Docker bridge as the client of every query |
| Cloudflare alone, the default of AdGuard Home v1.0 | One provider: if it fails, so does every name on the internet. Asking both at once also answers with the fastest |
