# Architecture docs layout

Migrate `docs/` to the architecture-docs skill layout (`/skill:architecture-docs init`), add front matter so `docs-check` can track staleness, and document four components as features.
Branch `docs/architecture-docs-layout`, from `main` (50c8399).

## Specs

- S1. Command: "init" (`/skill:architecture-docs init`): map the repository, create the structure, the index and every document it can ground in code; ground every statement, never invent numbers or policy, mark inference, Mermaid only, never delete a human-written section.
- S2. Structure answer: "Migrate to the skill's layout" — move `decisions/` to `adr/` and split the domain docs into `architecture/`, `operations/` and `security/`; fix every link that breaks.
- S3. Features answer: "Deploy agent (control/agent)", "smith daemon (ai/smith/daemon)", "hermes-gateway (ai/hermes-gateway)", "approval-bot (network/approval-bot)" each get `docs/features/<name>/` (README, data, states, flows; a file without material is skipped and said so).
- S4. ADR answer: "Renumber the later duplicates" — `0048`, `0090` and `0091` are each used twice; rename the later file of each pair and fix every link to it. The decisions themselves do not change.
- S5. Every document carries the skill's front matter (`title`, `owner`, `sources`, `verified`, `status`); `docs/README.md` is the map; `node scripts/docs-check.mjs` passes at the end.

## Tasks

| ID | Specs | Task | Route | Commit |
|----|-------|------|-------|--------|
| T1 | S2, S4 | Map: section → target file, external references to `docs/` paths, which duplicate ADR is later | explore | — (done, L6) |
| T2 | S4 | Renumber the later duplicate ADRs and fix links (repo-wide, per L5/L6) | inline (worker timed out) | 88abce6 |
| T3 | S2 | Move `docs/decisions/` to `docs/adr/` and fix links | inline | 9d65d81 |
| T4 | S2, S5 | Split `architecture.md`, `domains.md`, `domains/*.md`, `repository.md` into the new tree, with front matter | writers | |
| T5 | S1, S5 | Glossary, C4 context and containers | inline | |
| T6 | S3 | `features/deploy-agent/` | writer | (next commit) |
| T7 | S3 | `features/smith-daemon/` | writer | |
| T8 | S3 | `features/hermes-gateway/` | writer | |
| T9 | S3 | `features/approval-bot/` | writer | |
| T10 | S5 | `docs/README.md` map, docs policy paths, `docs-check` clean, report open questions | inline | |

## Log

- L1. User: "/skill:architecture-docs init". Findings shown: existing docs in English with `docs/decisions/` (96 ADRs), `docs/domains/`, no front matter anywhere, duplicate ADR numbers 0048/0090/0091.
- L2. User answers: structure "Migrate to the skill's layout"; features "Deploy agent (control/agent), smith daemon (ai/smith/daemon), hermes-gateway (ai/hermes-gateway), approval-bot (network/approval-bot)"; ADR numbers "Renumber the later duplicates".
- L4. Feature writers (T6-T9) run in parallel with T1: they link ADRs as `../../adr/NNNN-....md` (target layout); T2/T10 fix links to renumbered ADRs.
- L5. User answer on references outside docs/: "Update everything, deployed files included" (systemd Documentation= URLs, ci.yml messages, changed-areas-test.sh fixture, README/ROADMAP, ADR comments in compose/yaml/Dockerfile/py/tf).
- L6. T1 result: later duplicates confirmed by `git log --diff-filter=A`: 0048-one-playbook (2026-11-30 vs alloy 2026-11-29) -> 0097; 0090-release-5 (2026-12-13 vs smith-checks 2026-12-11) -> 0098; 0091-service-data-backups (2026-12-13 vs playwright 2026-12-12) -> 0099. Textual `ADR-0048` that mean Alloy stay (platform/roles/alloy/**, platform/roles/base/tasks/main.yaml:164, platform/host/host.yaml:170,185,248, platform/host/files/host-reboot-required.service, maintenance-reboot.sh, control/agent/tests/test_maintenance_reboot.py, docs/domains/platform.md:116,163,659, ADR-0046). Textual `ADR-0091` that mean Playwright stay (ai/smith/work-container/Dockerfile, ci.yml:1851,1869,1961, ADR-0077, decisions/README 0077 row). Textual `ADR-0090` meaning smith-checks stay (ADR-0078, decisions/README 0069/0078 rows). `.gitleaksignore` fingerprint `docs/domains/ai.md:...:350` (GitHub App Client ID) needs a new fingerprint line once that text moves. Extra target files proposed: operations/observability.md (monitoring.md + 'Knowing that it works'), operations/backups.md (storage.md), operations/post-release-checks.md + post-release-checks/<version>/, features/engram/ (Engram LXC), keep docs/open-questions.md.
- L3. Branched from `main` (50c8399), not from the unmerged `feat/328-plan-summary-budget`; the hermes-gateway feature docs describe `main`.
- L7. Local subagent model (`llama.cpp/qwen4-35b-a3b`) failed or stalled with 4-5 concurrent agents (2 start failures, 2 timeouts); hypothesis: it serves about 3 at once. T2 done inline (88abce6), T3 inline (9d65d81): 598 replacements of `decisions/` in 18 files, relative-link check of every tracked .md: 0 broken outside in-progress docs/features. Slice boundary: T2+T3 are one ~1,100-line review slice (mostly mechanical renames); T4 starts the next.
- L8. T6 done. Glossary terms for T5: held release (release.py:PENDING_VERSION_FILE, ADR-0008/0040); deploy lock (deploy.py:deploy_lock, ADR-0016/0042); plan guard (deploy.py:destructive_changes, shrunk_disks, ADR-0024/0051); changed container (health.py:_changed, ADR-0043). Findings in features/deploy-agent/states.md: pending-version not cleared on the not-on-origin/main path; record_pending not atomic; metrics not published when run() raises. features/deploy-agent/README.md mentions docs/domains/control.md as prose: re-point after T4. All feature docs carry verified: 50c8399; set to final HEAD in T10.
- L9. T9 done. Glossary terms for T5: temporary allowlist (squid defaults squid_lists_dir, bot.py:Bot._sync_list); approvable denial (squid.conf.j2 acl approvable_*, access_log.py:parse_denial); squid_client_lists (platform/roles/squid/defaults/main.yaml); browse port 3130 (squid.conf.j2). Findings: network.md "Logs" table lacks client= (stale since #290); REQUEST_SECONDS fixed at 24 h regardless of --ttl; no early revoke (ADR-0062 defers it).
