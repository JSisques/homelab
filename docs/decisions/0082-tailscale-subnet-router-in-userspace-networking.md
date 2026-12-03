# ADR-0082: Tailscale is a subnet router in its own LXC, in userspace networking, with its policy managed by OpenTofu

- **Status:** Accepted. Amends [ADR-0037](0037-tailscale-second-access-path.md): accepts its proposed placement
- **Date:** 2026-12-03

## Decision

| What | Decision | Issue |
|------|----------|-------|
| Placement | Its own LXC `tailscale` in `network`: CT `208`, `192.168.0.208`, 1 core, 512 MiB, 8 GB. Not in the `wireguard` LXC, so the two ways in do not fail together | [#206](https://github.com/JSisques/homelab/issues/206) |
| Software | The Debian package from Tailscale's official repository, installed by a `tailscale` role as a systemd service, like Squid ([ADR-0061](0061-egress-proxy-squid-from-debian-packages.md)). No Compose project | [#206](https://github.com/JSisques/homelab/issues/206) |
| Networking | `tailscaled --tun=userspace-networking`: no `/dev/net/tun` in the LXC | [#206](https://github.com/JSisques/homelab/issues/206) |
| Routes | Advertises `192.168.0.0/24`, approved by `autoApprovers`. No exit node | [#205](https://github.com/JSisques/homelab/issues/205), [#206](https://github.com/JSisques/homelab/issues/206) |
| Access | Only the owner reaches `192.168.0.0/24`, every port: the same access as the admin WireGuard VPN ([ADR-0083](0083-admin-wireguard-vpn-configured-from-git.md)) | [#205](https://github.com/JSisques/homelab/issues/205) |
| DNS | Split DNS: `homelab.jsisques.net` is resolved by `192.168.0.203` and `192.168.0.204` | [#205](https://github.com/JSisques/homelab/issues/205) |
| Policy | The tailnet policy file, `tagOwners` of `tag:subnet-router` and the split DNS are managed by the `tailscale/tailscale` OpenTofu provider, in the one root module ([ADR-0026](0026-single-opentofu-state.md)), so they go through the plan and the plan guard ([ADR-0024](0024-plan-guard-before-apply.md)). It authenticates with a Tailscale OAuth client whose ID and secret are keys of the `.env` of the control LXC | [#205](https://github.com/JSisques/homelab/issues/205) |
| Join | `TAILSCALE_AUTH_KEY`, a pre-authorized, single-use key with `tag:subnet-router`, created by the owner and declared only by the `tailscale` LXC ([ADR-0034](0034-per-lxc-secrets.md)). Tagged nodes do not expire | [#206](https://github.com/JSisques/homelab/issues/206) |
| Monitoring | A textfile metric of whether the node is `Running` and when it last reached the control plane, and an alert | [#207](https://github.com/JSisques/homelab/issues/207) |

## Context

ADR-0037 proposed Tailscale in its own LXC as a subnet router. Tailscale in kernel mode needs `/dev/net/tun` inside the LXC. `bpg/proxmox` can pass it through (`device_passthrough`), but Proxmox refuses it to anyone but `root@pam`: `pve-container` raises `configuring device passthrough is only allowed for root@pam` (`PVE/LXC.pm`, `check_ct_modify_config_perm`, checked on 2026-12-03). The deploy authenticates as `opentofu@pve!homelab`, so an apply that passes the device through fails, as feature flags other than `nesting` already do ([platform.md](../domains/platform.md)).

In userspace networking, Tailscale needs no device and still routes TCP, UDP and ping to the LAN as a subnet router. It is slower than kernel mode, which does not matter for a fallback way in used for SSH and web interfaces.

ADR-0037 requires the policy file to live in Git and be pushed from it. OpenTofu already holds the one state and runs on every deploy; the alternative, Tailscale's GitOps GitHub Action, would push it outside the deploy.

## Consequences

- No manual step as `root` on the host, and no exception to "everything through the API with the token".
- On the LAN, traffic from Tailscale comes from `192.168.0.208`, so a LAN firewall can tell it apart.
- Tailscale's throughput is lower than in kernel mode.
- The OAuth client can change the tailnet policy, so it is a secret of the control LXC only. The auth key is needed only for the first join.
- The owner creates the OAuth client and the auth key by hand, once, before the deploy.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Kernel mode with `/dev/net/tun` passed through by OpenTofu | Proxmox allows device passthrough only for `root@pam` |
| Kernel mode with the device added by a step as `root` on the host | One more exception to managing the host through the API, and `bpg/proxmox` would see drift on every plan |
| Tailscale's GitOps GitHub Action for the policy | Pushes the policy outside the deploy and its plan guard |
| An exit node | Not needed to reach the homelab (YAGNI) |
