# Admin WireGuard VPN in its own LXC (#209)

Objective: run the admin WireGuard VPN of ADR-0010/ADR-0083 in LXC `wireguard`, configured from Git. Branch: `feat/admin-wireguard-vpn` (from `origin/main` 1e10b7d). Delivery: `ask-on-risk`. Test runners: `tofu test -test-directory=platform/lxc/tests`, pytest (Python CI job), ansible-lint.

## Specs

Quoted verbatim from issue #209 "Run the admin WireGuard VPN in its own LXC".

- S1: "The LXC `wireguard` in `network/lxc.yaml`: CT `209`, `192.168.0.209`, 1 core, 512 MiB, 8 GB, tags `lxc`, `network` (ADR-0022, ADR-0025)"
- S2: "Kernel WireGuard. The Proxmox host loads the `wireguard` module at boot (`modules-load.d`, from the host role, in Git), because an LXC cannot load kernel modules. `wireguard-go` is not an option: it needs `/dev/net/tun`, whose passthrough only `root@pam` may configure (ADR-0082)"
- S3: "A `wireguard` role, in `lxc_roles`: the `wireguard-tools` Debian package, and `wg0` configured from Git. No wg-easy or any web UI: its rules live outside Git (ADR-0010, rule 3)"
- S4: "Tunnel `10.10.0.0/24`, server `10.10.0.1`, UDP `51820`. Clients get `192.168.0.203` and `192.168.0.204` as DNS servers"
- S5: "Peers in Git: each device an entry in `network/lxc.yaml` with its name, public key and tunnel address. The server's private key is `WIREGUARD_PRIVATE_KEY`, declared only by this LXC (ADR-0034). Client private keys never enter the repository"
- S6: "A local script that generates a client key pair and prints the client configuration and its QR code, so only the public key is committed"
- S7: "Forwarding and masquerade from `wg0` to the LAN, so the router needs no return route and the LAN sees `192.168.0.209`. nftables rules in Git: admin peers reach all of `192.168.0.0/24`, the same access as the tailnet policy of #205; anything else is dropped"
- S8: "The router port forward of UDP `51820` to `192.168.0.209`, documented as a manual step"
- S9: "A run of the `OpenTofu` CI check that fails if `network/lxc.yaml` stops defining it at that address and VMID with that size, or if another LXC takes CT `209` or `192.168.0.209`, and a check that fails if two peers share a key or a tunnel address"
- S10: "The decisions are recorded in ADR-0083 (#231): do not write a new ADR; update it only if the implementation changes a decision"
- S11 (acceptance, verified after release, manual): "After the release, from a phone outside the LAN with only WireGuard on: SSH to `192.168.0.200`, `http://192.168.0.203/` opens, and `engram.homelab.jsisques.net` resolves to `192.168.0.205`"
- S12 (acceptance): "A peer removed from `network/lxc.yaml` can no longer connect after the deploy"
- S13 (acceptance): "A redeploy with no change does not drop the tunnel of a connected peer"
- S14 (definition of done): "Documentation updated in the same PR, as the [documentation policy](https://github.com/JSisques/homelab/blob/main/docs/README.md#documentation-policy) requires" and "Any new check is added in the same PR as the first code it checks (ADR-0023)"

Assumptions (not in the issue):
- A1: the repository holds no real device yet: `peers: []` until the owner generates a key pair with the S6 script and commits the public key. The doc explains how.
- A2: the client configuration's endpoint is `vpn.jsisques.net:51820` (ADR-0083, endpoint row). Its DNS record is #210, out of scope; the script accepts another endpoint.
- A3: the S9 peer check is a Python check in `network/wireguard/` run by the Python CI job, following `network/tailscale/policy_check.py`.
- A4: S12/S13 use `wg syncconf` (a reload, never a restart of `wg0`) when the configuration changes.
- Out of scope: DDNS `vpn.jsisques.net` (#210), monitoring (#211).

## Tasks

| ID | S# | Files | Risk | Route | Status | Commit |
|----|----|-------|------|-------|--------|--------|
| T1 | S1, S5 (secret), S9 (LXC pin) | `network/lxc.yaml`, `platform/lxc/tests/inventory.tftest.hcl`, `.env.example` | none | delegated (full delegation mode) | done | 7f4526e |
| T2 | S2 | `platform/host/host.yaml` | item 6 (no automated test for the host playbook) | delegated | done | ecc7fd3 |
| T3 | S3, S4, S5, S12, S13 | `platform/roles/wireguard/**` | none | delegated | done | d7a9ed8 |
| T4 | S7 | `platform/roles/wireguard/**` | item 2 (firewall guard) | delegated, finished inline (L4) | done | 20736f3 |
| T5 | S9 (peer check) | `network/wireguard/**`, `.github/workflows/ci.yml` | item 5 (CI) | inline (L4) | done | 95d4964 |
| T6 | S6 | `network/wireguard/**`, `network/lxc.yaml` (comment) | none | inline (L4) | done | a7a113e |
| T7 | S8, S10, S11, S14 | `docs/**` | none (passive docs) | inline (L4) | done | 880f29b |

## Log

- L1 (2026-12-10) Original input: "Input: https://github.com/JSisques/homelab/issues/209" in full delegation mode; the requirements are the issue body quoted in Specs.
- L2 Exploration: the template is the Tailscale LXC (2175e08, #258). `network/lxc.yaml` is the Ansible inventory, so a `peers` key on the host reaches the role as a host var. OpenTofu ignores unknown keys. The LXC pin check is a `run` in `platform/lxc/tests/inventory.tftest.hcl` (pattern `run "tailscale_lxc"`). The host playbook is `platform/host/host.yaml`, with no tests beyond ansible-lint.
- L3 (2026-12-10) User: "Para el subagente, seguimos luego". The T4 worker stopped mid-refactor (tasks notified two handlers not yet defined).
- L4 (2026-12-10) User: "Sigue tu sin delegar". From T4 on, the parent worked inline; the final verification was done inline instead of by gentle-ai-verify.
- L5 Evidence. T1: tftest RED (wireguard_lxc failed without the host), GREEN 27 passed. T2: ansible-lint only (no runnable test for the host playbook). T3: Debian 13 systemd container: wg0 up with 2 dummy peers, second run changed=0, a removed peer leaves wg0 on reload with ExecMainStartTimestamp unchanged. T4: same container: table loaded, ip_forward=1, second run changed=0, rules-only change keeps wg0's start time; a netns peer reached a LAN-like address through the tunnel while the internet, peer-to-peer and 10.10.0.1 were dropped (counters); boot persistence via PostUp. T5: RED 7 failing, GREEN 11 passed; the CI step with mikefarah/yq returns 0 on the real file and 1 on two duplicate peers. T6: RED 13 failing, GREEN 24 passed (whole project); with real wg and qrencode the printed public key matches the private key and the QR renders.
- L6 Final verification (inline): tofu fmt clean, tofu test 27 passed, actionlint 0, ansible-lint (whole repo) rc=0 with the known ignored warning, lychee offline 0 errors, network/wireguard pytest 24 passed and ruff clean. Self-review found no blocker: the LXC declares no Proxmox firewall, so UDP 51820 reaches it; NAT modules are already used by Docker in every LXC.
- L7 Not covered (post-release, S11-S13 on the real host): the real tunnel from a phone, peer removal and a no-change redeploy on CT 209; kernel WireGuard and nftables NAT inside the unprivileged LXC on the Proxmox kernel.
