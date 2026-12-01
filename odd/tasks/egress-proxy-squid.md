Objective: issue #145, the egress-proxy LXC with Squid and the base allowlist.
Branch: feat/egress-proxy-squid, worktree ../homelab-worktrees/egress-proxy. Delivery: single-pr (one behaviour; size exception explained if over 400 lines).
Test runner: CI job "Squid config" (Docker, Debian 13), tofu test, ansible-lint.

## Specs

- S1: "`egress-proxy` LXC with Squid from the Debian 13 packages (ADR-0028)". Decided (L2): apt in the LXC, applied by platform/base.yaml through an inventory-listed role (`lxc_roles: [squid]`), not Compose. CT 206, 192.168.0.206; 1 core, 512 MiB, 8 GB (assumption: same size as AdGuard).
- S2: "HTTPS filtered by the host of the `CONNECT` request (`dstdomain`), without decrypting TLS"
- S3: "Permanent allowlist file from Git: GitHub (`github.com`, `api.github.com`, `codeload.github.com`, `objects.githubusercontent.com`), `api.anthropic.com` and the Claude Code domains found in #138, the OpenCode Go endpoint found in #139, `registry.npmjs.org`". Decided (L2): `http-intake.logs.us5.datadoghq.com` excluded, smith must disable Claude Code telemetry; `opencode.ai` included now.
- S4: "A temporary allowlist file, empty, written by the approval bot (#146)"
- S5: "Only the smith LXC address may use the proxy". Decided (L2): smith reserved at CT 207, 192.168.0.207.
- S6: "Access log to Loki through Grafana Alloy"
- S7: "`squid -k reconfigure` after either list changes"
- AC1: "From the smith address, a `CONNECT` to an allowed domain succeeds, and one to `example.com` is denied"
- AC2: "A denied request appears in Loki with its domain"
- AC3: "A change to the permanent list applies after the deploy without dropping open connections"
- AC4: "A client from any other LAN address is refused"
- DoD1: "Documentation updated in the same PR, as the documentation policy requires"
- DoD2: "Any new check is added in the same PR as the first code it checks (ADR-0023)"

## Tasks

- T1 [S1-S7] inline: ADR-0061, squid role, base.yaml hook, network/lxc.yaml, tftest pins. Status: done, dd5db6d. RED: egress_proxy_lxc fails with the proxy moved to .207; GREEN: tofu test 16 passed
- T2 [AC1, AC3, AC4, DoD2] inline: CI job "Squid config". Status: done, dd5db6d. RED: removing `deny !clients` fails step 2; `systemctl restart` instead of reconfigure fails step 3 (tunnel + MainPID); GREEN: all 3 steps pass locally
- T3 [DoD1, AC2] inline: docs (ADR-0061, decisions README, network.md, platform.md, control.md, post-release-checks, repository.md). Status: done, dd5db6d. lychee --offline 0 errors
- Verification: Risk item 2 (egress security boundary) + item 5 (base.yaml on every LXC). RDD assess: review_due=true (high_risk). Independent verifier: no blockers; advisories fixed in 42deaa8 (pending reconfigure marker, CI idempotence/systemd wait, more probes). Native review: unavailable (immutable_review_transport_unsupported, OpenCode 2.4.1); user chose to continue without reporting

## Log

- L1 (2026-11-30, user): "En un worktree nuevo tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/145"
- L2 (2026-11-30, user answers): Squid "apt en el LXC"; Datadog telemetry "No, desactivar telemetría"; addresses "206 proxy, 207 smith"; OpenCode Go "Incluir opencode.ai".
- L3: explorer subagents were cancelled twice; user asked to map inline after `gentle-ai codegraph init` (done).
- L4 (evidence): Squid 6.13 `squid -k reconfigure` keeps a busy tunnel open with the same MainPID. An idle tunnel to api.github.com dies after ~5 s with or without reconfigure: GitHub's idle timeout. CI keeps the tunnel busy. example.com does not resolve on the owner's local Docker DNS, so the "added domain" test uses example.org.
- L5: checks passed: tofu test 16/16, tofu fmt, ansible-lint 26.11.1 production, actionlint 1.7.12, lychee --offline, git diff --check, squid job locally (3/3), base.yaml loop skipped on control/monitoring. Size 556 lines: one behaviour (LXC + role + its check + docs), size exception like #167.
- L6 (2026-12-01): verifier advisory #2 (handlers dropped on a failed run leave old lists loaded) fixed with /etc/squid/reconfigure.pending; RED: reconfigure gated on "changed this run" fails the new CI pending check; GREEN: squid job 3/3, ansible-lint, actionlint, lychee pass. Commit 42deaa8. Total vs origin/main: 629 insertions, 5 deletions.
- L7: native RDD review refused at preflight (immutable_review_transport_unsupported); user answered "Continuar sin reportar". Next: push and PR are the user's decision; after the first CI run on main, add `Squid config` to required checks.
- L8 (2026-12-01): PR #170 opened, `Squid config` passed on GitHub runners (1m44s), merged as cf69765. Pending: required check, post-release checks after deploy.
- L9 (2026-12-01): main CI on cf69765 all green; `Squid config` added to branch protection (17 checks, strict true, verified via API); docs PR #171 opened (branch docs/squid-config-required-check). Worktree egress-proxy removed. Remaining: merge #171, post-release checks after deploy.
