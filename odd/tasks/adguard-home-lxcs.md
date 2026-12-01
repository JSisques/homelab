Objective: issue #144, two AdGuard Home LXCs kept in sync, resolving homelab.jsisques.net names.
Branch: feat/adguard-home-lxcs (worktree homelab-worktrees/adguard-home). Delivery: ask-on-risk. Runner: tofu test, CI jobs, local docker.

## Specs

- S1 (issue scope): "`adguard-home-1` and `adguard-home-2 + adguard-home-sync` as separate LXCs, as the catalog says (replicas for redundancy, ADR-0002), with addresses in `.201`-`.250` (ADR-0022)"
- S2: "Configuration from Git, Compose with `restart: unless-stopped` (ADR-0052)"
- S3: "A rewrite for `engram.homelab.jsisques.net` to the `engram` LXC"
- S4: "The owner points the router's DHCP DNS at both replicas: a manual step, documented"
- S5: "`docs/domains/network.md` created"
- S6 (acceptance, server-side, documented in post-release checks): "`dig @<replica> engram.homelab.jsisques.net` returns the `engram` LXC address on both replicas"; "With one replica stopped, the other still answers"; "A change made on the primary reaches the secondary through sync"
- S7: "Documentation updated in the same PR"; "Any new check is added in the same PR as the first code it checks (ADR-0023)"
- S8 (owner-approved design, 2026-11-30, ADR-0060): adguard-home-1 .203/CT 203, adguard-home-2 .204/CT 204, engram reserved .205/CT 205; 1 core, 512 MiB, 8 GB; primary config from Git on every start; replica seeded once from Git then owned by sync; secrets ADGUARD_ADMIN_PASSWORD and ADGUARD_ADMIN_PASSWORD_HASH; network_mode host; upstreams Quad9 + Cloudflare DoH in parallel; only the default AdGuard DNS filter; CI starts the pinned image with the Git config and digs engram.homelab.jsisques.net -> 192.168.0.205.

## Tasks

- [x] T1 [S8] ADR-0060 + decisions index. inline. commit 2222b2b
- [x] T2 [S1,S2,S3,S8] network/lxc.yaml, compose and AdGuard configs, .env.example, inventory tftest (RED observed with .209). inline. commit 7a4abba
- [x] T3 [S7,S8] CI job "AdGuard Home config", reproduced locally. inline. commit 7a4abba
- [x] T4 [S4,S5,S6] docs/domains/network.md, post-release checks, repository.md, domains.md. inline. commit 7a4abba
- [x] T5 independent verifier (Risk item 5): S1-S8 met, no blockers; its durable probe added (commit c28b6bf, RED observed). Native review: unavailable (immutable_review_transport_unsupported on OpenCode 2.4.1); owner chose to continue without reporting.

## Log

- L1 (2026-11-30, user): "En un worktree nuevo tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/144"
- L2 (2026-11-30, user): "Si, me parece bien" (approves the S8 proposal).
- L3 evidence: local e2e (bridge network) passed all S6 criteria, replica restart keeps synced config, sync survives primary down (0 restarts), primary restart drops UI change. CI job reproduced locally (render + compose overrides + host-gateway): both answer 192.168.0.205. tofu test 15/15, ansible-lint production profile, actionlint, lychee clean. Findings: AdGuard v1.0.0 keeps schema 35; partial config logs an ERROR without a `log:` section; htpasswd $2y$ hashes accepted; sync image is scratch (uses *_PASSWORD_FILE); public wildcard resolves test.homelab.jsisques.net to 104.21.65.49 (Cloudflare zone, outside scope).
- L4: RDD assess (base b70fbd5, committed-only, escalate item 5): review_due true, high_risk. Verifier launched first.
