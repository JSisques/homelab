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
| T4 | S2, S5 | Split `architecture.md`, `domains.md`, `domains/*.md`, `repository.md` into the new tree, with front matter | writer | 5b5d636, e4d4ef2 |
| T5 | S1, S5 | Glossary, C4 context and containers | writer | 7ce0f88 |
| T6 | S3 | `features/deploy-agent/` | writer | 975458a |
| T7 | S3 | `features/smith-daemon/` | writer | 280aae0 |
| T8 | S3 | `features/hermes-gateway/` | writer | 1cd2945 |
| T9 | S3 | `features/approval-bot/` | writer | 927f30c |
| T10 | S5 | `docs/README.md` map, docs policy paths, `docs-check` clean, report open questions | inline | 8d9b828, abc3846 |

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
- L10. T4 map (decided by the parent from L6; content is moved verbatim, never rewritten or dropped). Unit = a `##` section with its subsections, unless a `###` rule below pulls a subsection out.
  - `architecture/c4-context.md`: architecture.md "Overview", "Addressing"; domains.md "Grouping rule", "Removed from the old repository".
  - `architecture/c4-containers.md`: architecture.md "Layers"; domains.md "Catalog" (with "What goes in `platform`"), "Per-domain documents".
  - `architecture/deployment.md`: platform.md "OpenTofu foundation", "LXC base module", "VM base module", "Platform base role", "Grafana Alloy", "Domain services" (exact titles as in the file).
  - `operations/deploy-and-rollback.md`: architecture.md "Life of a change", "Rebuilding from nothing", "Host maintenance"; platform.md "Host reboot window" section.
  - `operations/local-setup.md`: control.md "Control LXC", "Run the checks locally", "Bootstrap"; platform.md host installation and host configuration sections.
  - `operations/observability.md`: architecture.md "Knowing that it works"; all of monitoring.md.
  - `operations/backups.md`: all of storage.md.
  - `operations/repository.md`: all of repository.md.
  - `operations/post-release-checks.md` and `operations/post-release-checks/<version>/check-list.md`: post-release-checks.md and its folder (git mv).
  - `operations/ai.md`, `operations/network.md`, `operations/platform.md`: what is left of domains/ai.md, network.md, platform.md after the rules above and below.
  - `features/deploy-agent/operations.md`: control.md "Deploy agent". `features/smith-daemon/operations.md`: ai.md "smith LXC". `features/hermes-gateway/operations.md`: ai.md "Hermes gateway". `features/approval-bot/operations.md`: network.md "Approval bot" (and its check section).
  - `security/auth.md`: architecture.md "Access"; every `###` "Admin user" subsection. `security/data-classification.md`: every `###`/`####` subsection whose title contains "secret" or "credential" (case-insensitive), under a `##` heading naming its component. `security/threat-model.md`: every `###` "Egress", "Firewall" subsection and network.md "Egress proxy" section.
  - A subsection pulled out leaves one line at its old place: `Moved to [<title>](<relative link>#<anchor>).`
  - `docs/open-questions.md` stays. `docs/README.md` is rewritten in T10 (not T4). Old files architecture.md, domains.md, domains/, repository.md, post-release-checks.md end up deleted once empty.
  - Every new file gets front matter (title, owner: TBD, sources: the code globs its sections describe, verified: <HEAD at the end>, status: current) and a `#` title.
  - Links: relative paths are recomputed for the new depth; `file.md#anchor` and `#anchor` links follow the heading to the file it landed in (GitHub slug); same for references outside docs/ (code comments, ci.yml messages, systemd Documentation= URLs, `.github/scripts/changed-areas-test.sh` fixture path — check the script's classifier still treats a docs/ path the same way), README.md, ROADMAP.md, docs/adr/** links, docs/features/**.
- L11. T7 done. Glossary terms for T5: smith daemon (daemon.py:Daemon); work container (runner.py:Docker.run); review queue (rules.py:pending); CI attempt (rules.py:attempt_number); reset point (rules.py:_reset_point); quota pause (daemon.py:QuotaPause). Findings: worker.py:_failure hardcodes "2-hour limit" though --run-timeout is configurable; rules.py:_ATTEMPT regex hardcodes "of 3" matching worker.py:ATTEMPTS.
- L12. T8 done. Glossary terms for T5: plan (hermes-gateway) (plans.py:Gateway); kind (plans.py:Kind); action log (plans.py:Gateway._step); ALLOWED Gmail allowlist (gmail.py:ALLOWED). Findings: a waiting plan whose Telegram message never sent can expire unseen; finished plan keeps stale buttons if editMessageText fails; NAS plans of ADR-0095 not implemented (only test and gmail_trash kinds).
- L13. Native review (RDD) of the T2 slice 50c8399..88abce6, readability lens, in a temporary worktree: approved and acknowledged (lineage review-85adf1609a1e9020). Advisory R2-001 (non-blocking): the ADR index does not flag that old 0048/0090/0091 links moved to 0097/0098/0099; consider a note in docs/adr/README.md (T10).
- L14. T4 done (5b5d636): 18 new files, conservation 3812/3812 content lines, 975 links/anchors resolve, changed-areas-test 0 failures, 15 Moved-to markers; non-docs files changed only in docs path mentions (189 lines). Judgment calls: "Proxmox host network bridge" -> operations/local-setup.md; post-release-checks.md and repository.md moved whole; duplicate anchors auth.md#admin-user(-1), threat-model.md#egress(-1)/#firewall(-1). gitleaks: e4d4ef2 adds fingerprints for commit 5b5d636 lines 68 and 158 of docs/security/data-classification.md, following the 8f68902 precedent (a branch commit). Rebasing or rewording 5b5d636 changes its hash and needs the fingerprint updated.
- L15. User answer on ADR front matter: "Add metadata-only front matter everywhere" — prepend front matter to the ADRs and check-lists without touching their text, and amend the docs policy to allow front matter on accepted ADRs. ADRs and archived check-lists get `sources: [TBD]` (docs-check skips TBD), `owner: TBD`, `status: current`.
- L16. T5 done (7ce0f88, writer): System context and Containers diagrams, glossary of 33 terms; c4-containers sources gained */vm.yaml; glossary sources lost docs/adr/** (a document is not code). T10: docs/README.md rewritten as the map (policy rules kept, paths updated, front-matter rule added), docs/adr/README.md renumbering note (review advisory R2-001), open-questions "Documentation not written yet" (nfr, config, errors, runbooks), every `verified` set to 7ce0f88. Checks: skill docs-check "144 document(s), all current at 7ce0f88"; relative-link check 0 broken.
- L17. User answer on native review of the rest: "Review the slices that touch code or CI" — T3 (88abce6..9d65d81), T4 plus gitleaks (1cd2945..e4d4ef2); docs-only commits go unreviewed.
- L18. Native review results: T3 slice (88abce6..9d65d81) assessed medium and not due ("under_budget"), so no review started. T4+gitleaks slice (1cd2945..e4d4ef2) stopped at START with `lens_context_budget_exceeded` (no authority created): reviewing it needs smaller commits, which means rewriting 5b5d636 and updating the gitleaks fingerprint — left to the user. Temporary review worktrees removed.
