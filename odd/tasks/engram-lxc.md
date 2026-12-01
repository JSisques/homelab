Objective: issue #147, the engram LXC with Engram Cloud, Postgres and its own Traefik for TLS.
Branch: feat/engram-lxc, worktree ../homelab-worktrees/engram-lxc. Delivery: single-pr (one behaviour; size exception explained if over 400 lines).
Test runner: CI job "Engram config" (Docker), tofu test, ansible-lint, lychee.

## Specs

- S1: "`engram` LXC with Compose: Engram Cloud (pinned version), Postgres, and a Traefik dedicated to Engram". Assumption: CT 205, 192.168.0.205 (reserved by ADR-0060), domain `ai`; 2 cores, 1024 MiB, 16 GB. Engram image `ghcr.io/gentleman-programming/engram:v3.7.2` (latest release, 2026-11-14).
- S2: "Only Traefik publishes a port (`443`). Engram and Postgres are reachable only on the Compose network"
- S3: "Certificate for `engram.homelab.jsisques.net` through DNS-01 on Cloudflare (#140)"
- S4: "Keys in the `.env`, declared only by the `engram` inventory: `ENGRAM_CLOUD_TOKEN`, `ENGRAM_JWT_SECRET`, `ENGRAM_CLOUD_TOKEN_PEPPER`, the Postgres password, the Cloudflare token"
- S5: "`ENGRAM_CLOUD_ALLOWED_PROJECTS` with the owner's projects". Decided (L2): `homelab,skills,portfolio,agent-radar`.
- S6: "A managed admin, and a managed user `smith` with one `--grant-project` per pilot repository and its own `--issue-token`". Decided (L2): documented one-time runbook. Engram v3.7.2 only has `--grant-project`/`--issue-token` on `cloud bootstrap admin`; smith is created with the admin API (`POST /admin/users`, `/grants`, `/tokens`).
- S7: "Proxmox firewall: `443` only from the LAN and the smith LXC". Decided (L2): deferred to the smith issue, recorded in the ADR and docs.
- AC1: "From the LAN, `curl -v https://engram.homelab.jsisques.net` shows a valid Let's Encrypt certificate"
- AC2: "Ports `8080` and `5432` cannot be reached from outside the LXC"
- AC3: "The owner's PC pushes and pulls a memory"
- AC4: "The smith token reads a granted project and gets `403` on any other"
- AC5: "Every service restarts unless stopped (ADR-0052)"
- DoD1: "Documentation updated in the same PR, as the documentation policy requires"
- DoD2: "Any new check is added in the same PR as the first code it checks (ADR-0023)"

## Tasks

- T1 [S1-S5, AC2, AC5] inline: ai/lxc.yaml, ai/engram/compose.yaml + traefik config, .env.example, tftest pin. Status: done, 0852dca. RED: engram_lxc fails without ai/lxc.yaml; GREEN: tofu test 17/17 (Linux container)
- T2 [AC2, AC4, AC5, DoD2] inline: CI job "Engram config" (stack up with Traefik's default cert, ports, managed users 200/403). Status: done, 0852dca. RED: 8080 published + catch-all router fails step 2; ALLOWED_PROJECTS=* fails step 3; traefik restart:no fails "Compose restart policy". GREEN: 3/3 in docker:dind
- T3 [S6, S7, DoD1, AC1, AC3] inline: ADR-0063, docs/domains/ai.md, decisions README, domains.md, repository.md, post-release-checks. Status: done, 0852dca. lychee --offline 0 errors
- Verification: Risk item 2 (credentials + LAN-exposed authenticated port). RDD assess: high, review_due=true. Independent verifier: blocker B1 (router `tls: {}` overrode the entry point's certResolver: no Let's Encrypt request, AC1 broken), fixed in 549f99b; advisories A1 (secrets wording) and A2 (recover-token only before first use) fixed in docs. Recheck of B1: resolved (verifier re-ran offline Traefik: request after 1 s; with `tls: {}` none in 30 s). Native review: unavailable (immutable_review_transport_unsupported, OpenCode 2.4.1); user chose to continue without reporting

## Log

- L1 (2026-12-01, user): "En un worktree nuevo tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/147"
- L2 (2026-12-01, user answers): firewall "Defer to the smith issue (Recommended)"; managed users "Documented one-time runbook (Recommended)"; allowed projects "homelab,skills,portfolio,agent-radar".
- L3 (evidence): no Proxmox firewall code exists (platform/lxc/main.tf, host.yaml); the token role lacks firewall privileges. Engram v3.7.2 publishes ghcr.io/gentleman-programming/engram:v3.7.2 (runs as uid 10001, alpine, ENTRYPOINT engram). `engram cloud serve` needs ENGRAM_DATABASE_URL, ENGRAM_CLOUD_TOKEN, ENGRAM_JWT_SECRET, ENGRAM_CLOUD_ALLOWED_PROJECTS, ENGRAM_CLOUD_HOST=0.0.0.0; health at GET /health. Backup (ADR-0057) is out of the issue's scope.
- L4 (evidence): Engram listens on ENGRAM_PORT=8080 (image EXPOSE 18080 is unused). Postgres 18 image mounts /var/lib/postgresql. Cloudflare key named CLOUDFLARE_DNS_API_TOKEN (shared name for future cert LXCs, ADR-0056); Traefik gets it as CF_DNS_API_TOKEN. Each service unsets the secrets it does not use. CI secrets generated with openssl at runtime (fixed strings tripped gitleaks generic-api-key). Firewall deferred to #149, backup is #148.
- L5: checks passed: tofu fmt/validate/test 17/17 (Linux; Windows Application Control blocks the bpg provider binary locally), ansible-lint 26.11.1 production, actionlint 1.7.12, gitleaks, lychee --offline, git diff --check, engram job 3/3 + compose-restart in docker:dind. Size 561 lines: one behaviour (LXC + its check + docs), size exception like #167/#170.
- L6 (2026-12-01): verifier B1: Traefik v3 copies entry point TLS to a router only when router tls is nil; `tls: {}` disables the resolver. RED: new step "Check Traefik requests the certificate" fails with `tls: {}`; GREEN: engram job 4/4 in docker:dind after removing it. A2 checked on the image: `--revoke-existing replaces exactly one unused active bootstrap token`. Checks re-run: ansible-lint, actionlint, gitleaks, lychee, diff --check. Commit 549f99b. Total vs origin/main: 586 insertions, 1 deletion.
- L9 (2026-12-01): #173 merged as 8fc2d72; main CI green; `Engram config` added to branch protection (18 checks, strict true, verified via API); docs PR #174 opened (branch docs/engram-config-required-check). Worktree engram-lxc removed. Remaining: merge #174, release deploy, post-release checks, managed-users runbook.
- L8 (2026-12-01): PR #173 opened. The 5 keys were written to the owner's .env and CT 201 (/etc/deploy-agent/.env, backup .env.bak-engram), hashes match; the Cloudflare token sees only jsisques.net with dns_records:edit. Post-release step to delete the backup added (d3197b1). CI on d3197b1: every check passes (an earlier Squid config failure was a flaky live tunnel; main passes on the same base).
- L7 (2026-12-01, user): native review refused at preflight; answer "Continue without reporting". Next: push and PR are the user's decision; after the first CI run on main, add `Engram config` to required checks; post-release checks after deploy, then the managed-users runbook.
