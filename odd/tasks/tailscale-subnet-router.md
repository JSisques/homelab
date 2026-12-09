Objective: issue #206, Tailscale as a subnet router in its own LXC, joined once, advertising the LAN, no router port forward (ADR-0037, ADR-0082).
Branch: feat/tailscale-subnet-router (from main fd4bd1e, #205 merged). Delivery: ask-on-risk. Runner: `tofu test -test-directory=platform/lxc/tests`, `tofu fmt -check -recursive`, ansible-lint (production profile), lychee --offline.

## Specs

- S1: "The LXC `tailscale` in `network/lxc.yaml`: CT `208`, `192.168.0.208`, 1 core, 512 MiB, 8 GB, tags `lxc`, `network` (ADR-0022, ADR-0025)"
- S2: "A `tailscale` role, in `lxc_roles` like `squid` (ADR-0061): the Debian package from Tailscale's official repository, as a systemd service, upgraded by the platform base role with every other package. No Compose project"
- S3: "`tailscaled` in userspace networking (`--tun=userspace-networking`): no `/dev/net/tun`, so no device passthrough, which only `root@pam` may configure (ADR-0082)"
- S4: "Joins the tailnet once with `TAILSCALE_AUTH_KEY`, a pre-authorized, single-use key with `tag:subnet-router`, declared only by this LXC (ADR-0034). A later deploy does not join again while the node is logged in". Assumption (L2): platform/base.yaml runs the role before platform/services.yaml writes /opt/services/.secrets, so on the first deploy the role reads the key from the deploy environment (.env of the control LXC), as base.yaml reads PROXMOX_ROOT_PASSWORD; the key stays declared in the LXC's `secrets` and in .env.example.
- S5: "Advertises `192.168.0.0/24`, approved by the `autoApprovers` of #205. No exit node"
- S6: "A run of the `OpenTofu` CI check, like `egress_proxy_lxc`, that fails if `network/lxc.yaml` stops defining it at that address and VMID with that size, or if another LXC takes CT `208` or `192.168.0.208`"
- S7: "`docs/domains/network.md`: the LXC, the role, how to create the auth key, and the checks below; the checks also in `docs/post-release-checks.md`"
- AC1: "After the release, from a phone outside the LAN with only Tailscale on: SSH to `192.168.0.200`, `http://192.168.0.203/` opens, and `engram.homelab.jsisques.net` resolves to `192.168.0.205`" (post-release, manual)
- AC2: "The route `192.168.0.0/24` is approved without touching the admin console" (post-release, manual)
- AC3: "A redeploy with no change leaves the node logged in, with the same Tailscale IP" (post-release, manual)
- DoD1: "Documentation updated in the same PR, as the documentation policy requires"
- DoD2: "Any new check is added in the same PR as the first code it checks (ADR-0023)"

## Tasks

- T1 [S1, S6, DoD2, S7 (LXC part)] delegated worker (user asked for agents): `tailscale` host in network/lxc.yaml, `run "tailscale_lxc"` in platform/lxc/tests/inventory.tftest.hcl, network.md LXC table. Status: done, 2f702d0. RED: tailscale_lxc fails (no host); GREEN: tofu test 26 passed. Tags not assertable (output.hosts has no tags)
- T2 [S2, S3, S7 (role part)] delegated worker: `platform/roles/tailscale` repo + package + userspace flags + service; `lxc_roles: [tailscale]`; network.md role part. Status: done, bbeffa3. RED exception (install role); Debian 13 container run1 changed=6, run2 changed=0; ansible-lint pass
- T3 [S4, S5, S7 (auth key + checks), AC1-AC3 as post-release checks] delegated worker: join once, advertise routes, no exit node; `TAILSCALE_AUTH_KEY` in `secrets` and .env.example, tftest that only `tailscale` declares it; network.md auth key + checks; post-release-checks.md. Status: done, 46c4717 (+ 9f96714 architecture.md). RED: secrets assert fails; GREEN 26 passed; container: empty key fails clearly, fake key join attempted, key not leaked
- Verification: Risk item 2 (a new way into the LAN, auth key) + item 5 (role runs from base.yaml). Independent verifier: no blockers, all S#/DoD# met, AC1-AC3 post-release. Advisories 1, 2, 4, 5, 6 fixed in feca771; 3 (Stopped node not brought up) and 7 (file: trims newline) left open.

## Log

- L1 (2026-12-09, user): "Usando agentes (solo explore y worker secuencial el resto puedes paralelo) y atomizando al máxzimo las tareas que hay que hacer tenemos que hacer esta https://github.com/JSisques/homelab/issues/206"
- L2 (evidence): explorer map. base.yaml (role hook :32-37) runs before services.yaml, which writes /opt/services/.secrets (services.yaml:16-18); apt repo precedent platform/roles/alloy/tasks/main.yaml:7-32; tftest precedent inventory.tftest.hcl:152-182; secret uniqueness precedent :274-277; policy tag `tag:subnet-router` (network/tailscale/policy.json:3-9). No CI deploy workflow; secrets never cross CI.
- L3 (2026-12-09): checks on feca771: tofu test 26/26, tofu fmt clean, ansible-lint production 0 failures (exit 0), lychee 0 errors, verifier stub probe 11 cases (no re-join when logged in, key never in output, key file always removed, check mode skips the join). Open: advisory 3 (a Stopped node stays down), advisory 7 (newline trim, needs a real key), real join and AC1-AC3 after release. Next: push and PR are the user's decision.
- L4 (2026-12-09): user filled TAILSCALE_OAUTH_CLIENT_ID/SECRET and TAILSCALE_AUTH_KEY in the local .env; copied to /etc/deploy-agent/.env of CT 201 via the Proxmox host (stdin only; backup /etc/deploy-agent/.env.bak-20261209232522). PR #258 opened.
