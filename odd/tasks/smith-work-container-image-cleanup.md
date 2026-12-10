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

## Tasks

| ID | Specs | Files | Risk | Route | Status | Commit |
|----|-------|-------|------|-------|--------|--------|
| T1 | S1-S6, S8 | `ai/smith/daemon/src/smith_daemon/runner.py`, `ai/smith/daemon/tests/test_runner_workspace.py`, `docs/domains/ai.md` | item 1 (deletes stored images; rebuilt by a pull) | delegated (full delegation mode) | done | cdd06dc |
| T2 | S7, S9 | `.github/workflows/ci.yml` | item 5 (CI) | delegated (full delegation mode) | done | 79afe15 |

## Log

- L1 (2026-12-10): Input: https://github.com/JSisques/homelab/issues/221 (full delegation mode). Issue body: Goal "The `smith` LXC keeps only the work container image its daemon runs." ... Scope and acceptance criteria quoted in S1-S9. Comment: "The decision this issue implements is ADR-0077, in #230".
- L2: Explorer: no `docker pull` in the daemon; `docker run` pulls the new tag on the first run after a restart (`runner.py:170-225`). Runs carry label `smith.run=1`; `remove_leftovers()` at start (`runner.py:163`, `__main__.py:99`). CI job `smith-daemon` (`ci.yml:1669`) uses a fake docker that records argv to `/var/lib/smith-daemon/fake-docker.argv` (`ci.yml:1871-1889`), asserted at `ci.yml:1962-1990`.
- L3: Decision (S2): remove after each run, not at start or on a timer: the run has just pulled the current tag, no run is in progress then, and the existing pytest fakes and CI fake docker reach it.
- L4: No local Python on the host; the user chose "Use local Docker": checks run in `python:3.13-slim` with `ai/smith/daemon` bind-mounted.
- L5: T1 RED: 6 new tests failed (193 passed); GREEN: 199 passed, ruff check and format clean (re-run by the parent at the gate). Commit cdd06dc.
- L6: T2: the fake docker answers `image ls`; two new assertions (removal right after `rm --force smith-run-skills-1`; exactly the old tag and `<none>` removed). Local proof is structural only (YAML parse, `bash -n`, a harness with right and wrong argv); the job itself runs only on GitHub CI. Commit 79afe15.
- L7: Final verify (one pass over 2a123e4..HEAD): no blockers; S1-S6, S8, S9 met; S7 met by reading only (the job runs only on GitHub). Real Docker probe: `image ls` gives short IDs; `image rm` without `--force` refuses an image a container uses. Advisories, not fixed: a first run whose pull fails still removes the old tag; images left untagged by a moved tag are not listed under the repository; `image rm` calls do not beat the heartbeat. The verifier's two probes were added as tests (alias kept, stray line); 201 passed.
