# Faster CI checks

Objective: cut the time pull requests wait on `CI`, led by `smith work container` (~10 min on #245). Branch `perf/faster-ci-checks` from `origin/main` b4af81d; delivery `single-pr`, T1-T2 in one commit (same job, same file), T3 in its own; runner: the job's steps run locally against Docker Desktop (docker:29-cli harness) plus actionlint 1.7.12.

## Specs

- S1 (user, L1-L2, proposal 1). One `opencode run` that fails fast: the gentle-ai step and the usage-line step share one run, and Claude Code does not retry the unreachable API.
- S2 (user, L2, proposal 2). Docker layer cache for the smith work container image: `docker/build-push-action` with `cache-from/cache-to: type=gha`.
- S3 (user, L2-L3, proposal 3, scope A). Skip the heavy work when a pull request does not touch it, without breaking ADR-0023: a `changes` job and a job-level `if:` that fails safe, only on `smith work container`, `Squid config` and `Engram config`; everything runs on push to `main` and when the workflow changes; a new ADR replaces rule 2 of ADR-0023.
- S4 (assumption). Every check keeps checking what it checked; only when it runs changes.

## Tasks

- T1. S1, S4: merged run in "Check the model and the usage line of a run", `CLAUDE_CODE_MAX_RETRIES=0`. Route: inline. Risk: item 5 (CI). Status: done. Evidence: `opencode run` with no network took 3m42s, 40s with `CLAUDE_CODE_MAX_RETRIES=0`; the new step passes locally in 43s (opus line and `smith-usage:` line), the gentle-ai step in 11s (was 3m43s on #245).
- T2. S2, S4: build-push-action v7.4.0, cache written only on push to `main`, read by the smith and Engram jobs. Route: inline. Risk: item 5 (CI). Status: written, actionlint clean; the gain is only measurable on GitHub (needs a run on `main` to fill the cache).
- T3. S3, S4: `changes` job, path map, `if:` on three jobs, ADR-0089, repository.md. Route: inline, path map from one read-only explorer (mapping trigger: ~850 lines of jobs plus Ansible roles). Risk: items 5 and 6 (a missed path skips a check). Status: done. Path map: explorer map corrected by the parent (Squid reads `ai/smith/work-container/Dockerfile`, ci.yml:694, and applies every role the inventory lists, so all of `platform/`; `docs/domains/ai.md` is only an annotation target, not an input). Checks: the `changes` step run on 15 scratch merge commits (each area, `.github/`, push, non-merge): 15/15; actionlint 1.7.12 and lychee --offline clean. Verifier: S1, S2, S4 met; S3 blocker, a file moved out of a checked folder listed only its new path (rename detection). Fixed with `--no-renames` (commit after a60796f); RED on the old step (2 move cases fail), GREEN 17/17. A CI step testing git's flag was not added: it would test git, not the job. Verifier's docker-driver cache risk dismissed: the #245 build log shows `exporting manifest list`, attestation manifest and `unpacking to`, the containerd image store, which supports `type=gha` on the docker driver. Native review (lineage review-00e9edd284d94c0b, lenses risk, resilience, reliability) approved b4af81d..b7a7579 and was acknowledged; advisory fixes in the next commit: no pipe on `git diff` (GitHub's `bash -e` has no pipefail, so a failed diff skipped every check in green), `core.quotePath=false` (a non-ASCII name was quoted and matched no pattern), `ignore-error=true` on `cache-to`. RED on b7a7579: 2 of 20 cases fail; GREEN 20/20 with the harness on `bash -e`. Open advisory R3-003: the path-selection cases are a scratch harness, not a committed test.

## Log

- L1 (2026-12-04, user): "Podemos hacer algo para que este tipo de checks no tarden tanto? https://github.com/JSisques/homelab/actions/runs/47339683278/job/145063995552?pr=245 que propones?"
- L2 (2026-12-04, user): "Me gustan las 3 definamos la ultima"
- L3 (2026-12-04, user): "DE momento solo el A" (gate only `smith work container`, `Squid config`, `Engram config`).
- L5: native review of 8a05c23 (lineage review-183ae77effeb908f, resilience and reliability) approved and acknowledged. Open advisories, left to the user: no committed test of the path selection (the 20 cases live in a scratch harness); `core.quotePath=false` still leaves names with `"`, `\` or control characters C-quoted, so the comment "match any name" overstates it (`-z` would close it). Not pushed: push and PR are the user's decision.
- L4: cause of the wait: the entrypoint waits ~30 s for Claude Code's probe, then Claude Code retries the unreachable API for ~3 min; the run happened twice per job.
