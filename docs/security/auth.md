---
title: Access and admin users
owner: TBD
sources:
  - network/**
  - monitoring/**
verified: b3b6b1b
status: current
---

# Access and admin users

## Access

Everything is reached through VPN. Nothing is published to the internet today ([ADR-0010](../adr/0010-vpn-only-access.md)). Tailscale is a second path that keeps the homelab reachable when WireGuard fails ([ADR-0037](../adr/0037-tailscale-second-access-path.md)).

```mermaid
flowchart LR
  OWNER["Owner"] -- "admin VPN" --> WG["wireguard<br/>network domain<br/>kernel WireGuard, CT 209"]
  WG --> ALL["Every domain"]
  OWNER -- "fallback" --> TS["tailscale<br/>network domain<br/>subnet router, CT 208"]
  TS --> ALL
  FRIENDS["Friends"] -- "friends VPN<br/>proposed" --> WGF["wireguard-friends<br/>games domain"]
  WGF -- "server-side firewall" --> GAMES["games LXCs only"]
```

## Grafana admin user

`GRAFANA_ADMIN_USER`, the name of the admin user (the owner's, `jsisques`), and `GRAFANA_ADMIN_PASSWORD`, its password, are secrets of the `monitoring` LXC ([ADR-0034](../adr/0034-per-lxc-secrets.md)), declared in [`monitoring/lxc.yaml`](../../monitoring/lxc.yaml). Compose passes them to the container with `env_file`, and `GF_SECURITY_ADMIN_USER` and `GF_SECURITY_ADMIN_PASSWORD` read them with `$__env{GRAFANA_ADMIN_USER}` and `$__env{GRAFANA_ADMIN_PASSWORD}`, so each value is used as it is, `$`, `#` and quotes included. Like every service that reads `/opt/services/.secrets`, the container also receives the other secrets of the LXC.

Both must be in the `.env` of the control LXC, `/etc/deploy-agent/.env`, before the deploy of the release that adds Grafana: a missing one fails the deploy ([Secrets of an LXC](data-classification.md#secrets-of-an-lxc)). Add them to your `.env`, to its backup ([ADR-0006](../adr/0006-secrets-management.md)) and to the copy in the LXC, as for the [Telegram keys](../operations/observability.md#telegram).

`GF_SECURITY_ADMIN_USER` renames the admin user Grafana creates on its first start, with an empty `services_grafana-data`, from `admin` to `GRAFANA_ADMIN_USER`: `admin` never exists, so there is no default user to disable. Grafana reads both keys only then: changing `GRAFANA_ADMIN_PASSWORD` later does not change the password, and changing `GRAFANA_ADMIN_USER` later neither renames the user nor creates one. Rename it in the web interface (Administration, Users) and set the new name in the `.env`. To change the password, set the new value in the `.env`, then:

```bash
ssh root@192.168.0.200 "pct exec 202 -- docker exec services-grafana-1 grafana cli admin reset-admin-password '<new password>'"
```

## AdGuard Home admin user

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

To change the password, change both keys, deploy, then [reset the replica](../operations/network.md#replica), whose user is not synced.
