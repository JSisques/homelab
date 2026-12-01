Objective: issue #151, the smith work container image: Node 24, pnpm, OpenCode, Claude Code and Engram's MCP server, with no GitHub credential (ADR-0058).
Branch: feat/smith-work-container, worktree ../homelab-worktrees/smith-work-container. Delivery: single-pr (one behaviour; size exception explained if over 400 lines).
Test runner: hadolint, docker build + the CI job "smith work container" steps run locally (Docker Desktop, Git Bash), CI job "Engram config", actionlint, lychee --offline, Renovate local extract.

## Specs

- S1: "A Dockerfile in this repository: Node 24 with pnpm, OpenCode and Claude Code. gentle-ai is installed on top of it in #157"
- S2: "Engram as an MCP server, pointing at `https://engram.homelab.jsisques.net` with the smith managed token, syncing only through `POST /sync/mutations/push` (ADR-0031)". Evidence (L3): Engram v3.7.2 autosync, started by `engram mcp` with `ENGRAM_CLOUD_AUTOSYNC=1`, uses the mutation endpoints; `engram sync --cloud` uses `POST /sync/push`, so the container never runs it. Autosync replicates only enrolled projects: the entrypoint enrolls `ENGRAM_PROJECT`.
- S3: "Versions pinned and updated by Renovate"
- S4: "Credentials passed at run time as environment variables, never in the image. No GitHub credential at all". Assumption: inside the container the tools' own names (`OPENCODE_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, `ENGRAM_CLOUD_TOKEN`); the daemon (#153) maps the `SMITH_*` keys to them.
- S5: "Where the image is built (CI to a registry, or on the LXC through the proxy) is decided in this issue". Decided (L2): CI builds it on every pull request and pushes it to GHCR from main; the LXC pulls it through the proxy.
- AC1: "With test credentials, `opencode run` inside the container answers with an OpenCode Go model, and `claude -p` answers with the Claude Code token". Needs real credentials (owner) and #139 (no OpenCode Go account yet): post-release check.
- AC2: "Neither the environment nor the image layers contain a GitHub credential"
- AC3: "A memory saved from the container has a `smith/` `topic_key` and lands in a granted project"
- AC4: "Renovate detects the pinned versions"
- DoD1: "Documentation updated in the same PR, as the documentation policy requires"
- DoD2: "Any new check is added in the same PR as the first code it checks (ADR-0023)"

## Tasks

- T1 [S1-S4] inline: `ai/smith/work-container/` Dockerfile, OpenCode and Claude Code config with Engram MCP, instructions with the `smith/` prefix, entrypoint that enrolls the project and drains autosync after the command; Renovate `customManagers:dockerfileVersions`. Status: done (commit below). hadolint 2.15.1 clean; image builds; renovate-config-validator --strict ok; Renovate 43 local extract finds node, engram, pnpm, opencode-ai, @anthropic-ai/claude-code (AC4)
- T2 [AC2, DoD2] inline: CI job "smith work container": hadolint, build, pinned versions, no GitHub credential in env, history or layers. Status: done. RED: image with GH_TOKEN and a deleted .git-credentials layer fails 3 ways; image with pnpm 12.25.0 fails the pin; GREEN on the real image
- T3 [S2, AC3, DoD2] inline: step in "Engram config": a memory saved through engram mcp, 2 s before the container ends, is in cloud_mutations of skills, attributed to smith; homelab is refused and the entrypoint says so. Status: done. RED: entrypoint without enrollment, then without drain, both fail; GREEN 69 s locally
- T4 [S5] inline: publish workflow to GHCR from main, tag = Git tree of the folder, never re-pushed; `ghcr.io` and `pkg-containers.githubusercontent.com` in the allowlist. Status: done. actionlint clean; GHCR 307 to pkg-containers verified. The push itself only runs on main (post-merge)
- T5 [DoD1, AC1, AC4] inline: ADR-0067, ai.md, network.md, repository.md, decisions README, post-release checks. Status: done. lychee --offline 0 errors; gitleaks no leaks; git diff --check clean
- Verification: Risk items 2 (credential isolation of the container) and 5 (new publish workflow, CI). RDD assess (escalated item 5): high, review_due=true. Independent verifier on 98fa67a: no blockers; S1-S5, AC2-AC4, DoD1-2 met; AC1 unverified (needs real credentials and #139). Advisories fixed in the next commit: scan greps read the whole stream (pipefail-safe), no-blobs guard, drain retries transient failures, skip-if-exists only on "not found", two doc nits. Left: tokens inside compressed files within a layer are not scanned; the hadolint image in ci.yml is not tracked by Renovate (like the other `docker run` images there).

## Log

- L1 (2026-12-01, user): "En un worktree nuevo tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/151"
- L2 (2026-12-01, user answer): build location "CI to GHCR (Recommended)".
- L3 (evidence): Engram DOCS.md v3.7.2: autosync needs `ENGRAM_CLOUD_AUTOSYNC=1`, `ENGRAM_CLOUD_TOKEN`, `ENGRAM_CLOUD_SERVER`, runs inside `engram mcp`/`engram serve`, and pushes through `/sync/mutations/push`; projects must be enrolled. `ghcr.io/gentleman-programming/engram:v3.7.2` ships a static `/usr/local/bin/engram`. Versions on 2026-12-01: node 24.23.0 (trixie-slim), pnpm 12.25.1, opencode-ai 1.19.6, @anthropic-ai/claude-code 2.1.333, hadolint 2.15.1. Repository is public, so the package can be public.
- L4 (evidence, local harness of "Engram config"): mem_save through engram mcp with ENGRAM_PROJECT=skills lands in cloud_mutations (topic smith/...) and materializes a chunk created_by=smith; homelab: server logs `project authorization denied ... reason=project_forbidden`, local /sync/status phase `degraded` reason `policy_forbidden`. Autosync has no flush on stop and no cycle on start (poll 30 s, manager.go): a save 15 s before exit is lost, hence the drain in the entrypoint. `engram sync --cloud` also pushes a chunk via /sync/push with created_by = instance ID (forgeable), so it is never used.
- L5 (checks): hadolint, actionlint 1.7.12, shellcheck 0.11.0, renovate-config-validator, lychee, gitleaks clean. Size 518 insertions / 8 deletions: one behaviour (image + its checks + publish + docs), size exception like #176. Commit 98fa67a.
- L7 (2026-12-01, native review): user chose "Review this change"; lenses risk, resilience, reliability on fd0b38a (lineage review-ba88d38409c7ce50): approved, acknowledged, authority burned. Non-blocking follow-ups: ghcr.io in the permanent allowlist also lets the work container pull any public GHCR package (R1, WARNING); CI does not cover the entrypoint's timeout, auth_required and exit-status branches (R3); the credential scan is best-effort for compressed files inside layers (R3); the publish skip logic runs only after merge (R3); SQL built by interpolation in the CI harness, values are internal (R1). Next: push and PR are the user's decision; after merge, make the GHCR package public if needed, add `smith work container` to branch protection, then the post-release checks of #151.
- L6 (verifier fixes): RED/GREEN: image with a token in a deleted file next to 3000 others now fails under `bash -eo pipefail` too; leak image still fails, real image passes; Engram step GREEN 67 s; shellcheck and actionlint clean.
- L8 (2026-12-01, user): "Crea la PR"; draft approved ("si"). PR #180 opened from feat/smith-work-container (single PR, size exception).
