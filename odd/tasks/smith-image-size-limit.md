# Fail CI when the smith work container image grows past a size limit (#222)

Objective: the `smith work container` CI job fails, naming the size and the limit, when the image is larger than a limit set in one place (ADR-0077, amended by ADR-0091). Branch: `feat/smith-image-size-limit` (from `origin/main` 2317f50). Delivery: `ask-on-risk`. Checks: actionlint and shellcheck (Docker), a local run of the new step's script against a built image.

## Specs

Quoted verbatim from issue #222 "Fail CI when the smith work container image grows past a size limit".

- S1 (goal): "CI stops a change that makes the smith work container image much larger, so its size does not grow back unnoticed."
- S2: "Once the issues below are done, measure the image and set a limit with some room above it"
- S3: "Add the check to the `smith work container` CI job, with the limit in one place, and a message that gives the size and the limit"
- S4: "Document the limit and how to raise it in `docs/repository.md`"
- S5 (acceptance): "The `smith work container` CI check fails, naming the size and the limit, when the image is larger than the limit"
- S6 (acceptance): "The image of `main` is below 1.5 GB uncompressed"
- S7 (definition of done): "Documentation updated in the same PR, as the [documentation policy](https://github.com/JSisques/homelab/blob/main/docs/README.md#documentation-policy) requires" and "Any new check is added in the same PR as the first code it checks (ADR-0023)"

Assumptions (not in the issue):
- A1: the limit is 2,000 MB, not 1.5 GB. ADR-0091 (Accepted, amends ADR-0077, docs/decisions/0091-playwright-in-the-smith-work-container.md:25) reads: "ADR-0077's limit rises from 1.5 GB to 2 GB. Measured with `du -sxm /` on 2026-12-11: the image is 1,424 MB before and 1,958 MB after", and :39 "the image leaves only 42 MB below the new limit". Playwright is already in `main`'s Dockerfile, so S6 as written cannot hold; the owner's later decision supersedes it (L2).
- A2: the size is measured the way ADR-0077/0091 measure it: `du -sxm /` in a container of the image, run as root.
- A3: the limit lives once, as a job-level `env` value of the `smith-work-container` job in `.github/workflows/ci.yml`; the step is inline shell like the other checks of the job.

## Tasks

- T1 | S1, S3, S4, S5, S7 | `.github/workflows/ci.yml`, `docs/repository.md` | Risk: item 5 (CI) | done (delegated worker) | 220c1a2

## Log

- L1 (2026-12-13, original input verbatim): "Input: https://github.com/JSisques/homelab/issues/222" (full delegation mode). Issue comment: "The decision this issue implements is ADR-0077, in #230".
- L2: dependencies #217, #218, #219, #220 are closed; #230 is merged. ADR-0091 raised the limit to 2 GB for Playwright, already in `main` (`ai/smith/work-container/Dockerfile:30-34`), so A1 applies.
- L3: explorer map: job `smith-work-container` at `.github/workflows/ci.yml:1621-2018`, image built with `load: true` as tag `smith-work-container` (1636-1643); checks are inline `run:` shell with `::error ...::`; docs: `docs/repository.md:153` (CI table row), `:214-222` (`## smith work container image`).
- L4: T1 gate: diff limited to `ci.yml` (+19) and `docs/repository.md` (+3/-1); actionlint 1.7.12 exit 0 (parent rerun). Worker ran the exact step script against `alpine:3.20`: `SIZE_LIMIT_MB=1` exit 1 with "the smith work container image is 9 MB, above its limit of 1 MB ..."; `SIZE_LIMIT_MB=2000` exit 0. Not measured: the real image (built only in CI); S6 stays open for the PR's CI run.
- L5: final verify over 2317f50..a136ec9: no blockers. S1-S5, S7 met; S6 unmet as written (superseded by ADR-0091, A1), real size only visible in the PR's CI run. Advisory, not applied: at exactly the limit the step prints "below its limit" (`ci.yml:1662`).
