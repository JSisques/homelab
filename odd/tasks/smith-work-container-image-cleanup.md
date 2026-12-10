# smith work container image cleanup (#221)

Objective: the `smith` LXC keeps only the work container image tag its daemon runs (issue #221, ADR-0077). Branch: `feat/smith-work-container-image-cleanup`. Test runner: `pytest` in `ai/smith/daemon` (plus `ruff check`, `ruff format --check`); the `smith daemon` CI job in `.github/workflows/ci.yml` needs Linux and Docker, not runnable locally.

## Specs

- S1: "The `smith` LXC keeps only the work container image its daemon runs."
- S2: "Decide when old images are removed, and record it in the docs of the daemon or an ADR: after a deploy that changes the image tag (the `smith_daemon` role), at the daemon's start, or on a timer"
  - Decision: the daemon removes them after every run, once the run's `docker run` has pulled the current tag. Recorded in `docs/domains/ai.md`; ADR-0077 already commits the rule, so no new ADR.
- S3: "Never remove the image of a run in progress, nor the current tag"
  - How: the current tag is the `--image` the daemon was started with; removal uses `docker image rm` without `--force`, which refuses an image a container uses; the daemon runs one container at a time and removes images only after its run's container is gone.
- S4: "Remove only images of `ghcr.io/jsisques/smith-work-container`"
  - How: only images listed by `docker image ls <repository of --image>`.
- S5: "After a deploy that changes the tag, and once the new image is pulled, the LXC holds only the current tag"
- S6: "A run in progress during that removal finishes"
- S7: "The `smith daemon` CI check, or a new one, covers the removal"
- S8: "Documentation updated in the same PR, as the documentation policy requires"
- S9: "Any new check is added in the same PR as the first code it checks (ADR-0023)"
- S10 (L8): "A first run whose image pull fails still removes the old tag. The server then has no image until a later run pulls one."
  - How: the daemon removes nothing unless the tag it runs is in the listing of its repository.
- S11 (L8): "If a tag were moved to another image, the old image would lose its tag and this cleanup wouldn't see it."
  - How: the image carries a label of its own, set in its Dockerfile; the daemon also removes the dangling images with that label, never forced. Assumption: images built before the label exists are not caught.
- S12 (L8): "Each image rm can take up to 60 seconds, and the heartbeat isn't updated during it."
  - How: the daemon beats the heartbeat after the listing and after each removal.

## Tasks

| ID | Specs | Files | Risk | Route | Status | Commit |
|----|-------|-------|------|-------|--------|--------|
| T1 | S1-S6, S8 | `ai/smith/daemon/src/smith_daemon/runner.py`, `ai/smith/daemon/tests/test_runner_workspace.py`, `docs/domains/ai.md` | item 1 (deletes stored images; rebuilt by a pull) | delegated (full delegation mode) | done | cdd06dc |
| T2 | S7, S9 | `.github/workflows/ci.yml` | item 5 (CI) | delegated (full delegation mode) | done | 79afe15 |
| T3 | S10, S12 | `runner.py`, `test_runner_workspace.py`, `docs/domains/ai.md` | item 1 (deletes stored images) | delegated (full delegation mode) | done | 8067516 |
| T4 | S11 | `ai/smith/work-container/Dockerfile`, `runner.py`, `test_runner_workspace.py`, `.github/workflows/ci.yml`, `docs/domains/ai.md` | items 1 and 5 | delegated (full delegation mode) | done | afaf568 |

## Log

- L1 (2026-12-10): Input: https://github.com/JSisques/homelab/issues/221 (full delegation mode). Issue body: Goal "The `smith` LXC keeps only the work container image its daemon runs." ... Scope and acceptance criteria quoted in S1-S9. Comment: "The decision this issue implements is ADR-0077, in #230".
- L2: Explorer: no `docker pull` in the daemon; `docker run` pulls the new tag on the first run after a restart (`runner.py:170-225`). Runs carry label `smith.run=1`; `remove_leftovers()` at start (`runner.py:163`, `__main__.py:99`). CI job `smith-daemon` (`ci.yml:1669`) uses a fake docker that records argv to `/var/lib/smith-daemon/fake-docker.argv` (`ci.yml:1871-1889`), asserted at `ci.yml:1962-1990`.
- L3: Decision (S2): remove after each run, not at start or on a timer: the run has just pulled the current tag, no run is in progress then, and the existing pytest fakes and CI fake docker reach it.
- L4: No local Python on the host; the user chose "Use local Docker": checks run in `python:3.13-slim` with `ai/smith/daemon` bind-mounted.
- L5: T1 RED: 6 new tests failed (193 passed); GREEN: 199 passed, ruff check and format clean (re-run by the parent at the gate). Commit cdd06dc.
- L6: T2: the fake docker answers `image ls`; two new assertions (removal right after `rm --force smith-run-skills-1`; exactly the old tag and `<none>` removed). Local proof is structural only (YAML parse, `bash -n`, a harness with right and wrong argv); the job itself runs only on GitHub CI. Commit 79afe15.
- L7: Final verify (one pass over 2a123e4..HEAD): no blockers; S1-S6, S8, S9 met; S7 met by reading only (the job runs only on GitHub). Real Docker probe: `image ls` gives short IDs; `image rm` without `--force` refuses an image a container uses. Advisories, not fixed: a first run whose pull fails still removes the old tag; images left untagged by a moved tag are not listed under the repository; `image rm` calls do not beat the heartbeat. The verifier's two probes were added as tests (alias kept, stray line); 201 passed.
- L8 (2026-12-10, user, verbatim): "Hay que hacer esto Gaps the verifier noted, which I didn't fix: - A first run whose image pull fails still removes the old tag. The server then has no image until a later run pulls one. - If a tag were moved to another image, the old image would lose its tag and this cleanup wouldn't see it. Your tags come from the folder's Git tree, so in practice they don't move. - Each image rm can take up to 60 seconds, and the heartbeat isn't updated during it. With several old tags that adds up to a few minutes, which could matter for SmithHeartbeatStale."
- L9: The only label on the image is `org.opencontainers.image.source`, set at build (`smith-work-container.yml:55`) and shared by any image of the repository, so S11 needs a label of the work container's own.
- L10: T3 done: no removal unless the current tag is listed; beats after the listing and each removal. 203 passed, ruff clean. Commit 8067516.
- L11 (2026-12-10, user, verbatim): "Paralo ya continuaremos". T4 worker told to stop; its uncommitted edits stay in the worktree. Next: check `git status`/`git diff` against the T4 card (label `net.jsisques.homelab.smith.work-container="1"` in the final Dockerfile stage; dangling labelled images removed by ID after the tag loop under the same guards; CI fake answers `dangling=true` with `sha256:ddd`; docs), finish or redo T4, gate, commit; then one final verify over 2a123e4..HEAD, then the PR draft (approval pending; the user asked "crea la pr" before L8).
- L12 (2026-12-10, user, verbatim): "Sigue". T4 finished: LABEL in the final Dockerfile stage (hadolint v2.15.1 clean); dangling labelled images removed by ID; CI fake and assertions checked with a harness (passes on the expected argv, fails without the `sha256:ddd` removal or the dangling listing). 208 passed, ruff clean. Commit afaf568.
- L13: Final verify over 2a123e4..HEAD: no blockers; S1-S6 and S8-S12 pass, S7 by reading only. Real Docker probe: the dangling-by-label listing gives the same short IDs; `rm` without `--force` refuses an image a container uses. Advisory: images built FROM the work container inherit its label. The verifier's raising-heartbeat probe added as a test; 209 passed.
