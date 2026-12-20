---
title: Deploy agent — states
owner: TBD
sources:
  - control/agent/src/deploy_agent/**
  - control/files/deploy-agent.service
verified: dba8480
status: current
---

# States

Three entities have a lifecycle: the release from the agent's point of view, the
deploy lock, and each LXC during a running playbook. The systemd unit itself has no
state field to track; a run is covered in [flows](flows.md).

## Release (from the agent's view)

A GitHub release the agent has read becomes a candidate for deployment; the outcome
is recorded in the state-directory files named in each transition
([data](data.md)).

```mermaid
stateDiagram-v2
    [*] --> candidate: run reads it as the latest release (record_latest)
    candidate --> deployed: applied and healthy (record_deployed)
    candidate --> held: major above DEPLOY_MAX_MAJOR (record_pending)
    held --> candidate: DEPLOY_MAX_MAJOR raised; next run selects it
    candidate --> candidate: not on origin/main, run exits 1, retried next run
    candidate --> failed: plan refused or health check failed (mark_failed)
    failed --> [*]: never retried, no automatic transition back
    deployed --> [*]: superseded by a newer release becoming candidate
```

Guards a candidate must pass before it is applied, all in `__main__.py:run`:
not equal to `deployed-version`, not older than it (`Version.__lt__`), not in
`failed-versions`, tag commit an ancestor of `origin/main` (`release.py:is_on_main`),
major `<= DEPLOY_MAX_MAJOR` (`config.Config.max_major`).

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | candidate | a run reads the latest release | valid `.env`; tag is `vMAJOR.MINOR.PATCH` | `release.py:latest_release`, recorded by `release.py:record_latest` |
| candidate | deployed | the release is applied and every changed container is healthy | all guards above passed | `__main__.py:apply` → `deploy.py:apply_release` → `health.py:wait_healthy`, recorded by `release.py:record_deployed` |
| candidate | held | major above `DEPLOY_MAX_MAJOR` | otherwise the same guards | `__main__.py:run`, recorded by `release.py:record_pending` |
| held | candidate | the owner raises `DEPLOY_MAX_MAJOR` in `/etc/deploy-agent/.env` | next run's guards | `__main__.py:run` |
| held | (removed) | a later run selects another release or finds nothing to do | `record_pending(None)` | `__main__.py:run`, `release.py:record_pending` |
| candidate | failed | the plan destroys/replaces or shrinks a disk, or the health check fails | — | `deploy.py:PlanRefused`, `health.py:Unhealthy`, recorded by `release.py:mark_failed` |
| candidate | candidate | the tag is not on `origin/main` | run exits `1` | `release.py:is_on_main` |

## Deploy lock

`/run/deploy-agent/deploy.lock`, holding the tag being deployed
([ADR-0016](../../adr/0016-host-reboot-maintenance-window.md),
[ADR-0042](../../adr/0042-deploy-lock-and-apply-steps.md)).

```mermaid
stateDiagram-v2
    [*] --> absent
    absent --> held: deploy_lock creates it with O_EXCL, writing the tag
    held --> absent: deploy ends, success or failure (finally unlink)
    held --> absent: SIGTERM, exit_on_sigterm turns it into SystemExit so finally runs
    held --> absent: SIGKILL under systemd, RuntimeDirectory removed by systemd
    absent --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| absent | held | a selected release starts | file must not exist (`FileExistsError` → `DeployError`) | `deploy.py:deploy_lock` |
| held (of the version) | held (adopted) | the agent of the release takes over | lock content must equal the version | `deploy.py:adopt_lock` |
| held | absent | the deploy ends, however it ends | — | `finally` in `deploy.py:deploy_lock` and `adopt_lock` |

## LXC in a running playbook

The state of each LXC published by the Ansible callback
([ADR-0088](../../adr/0088-deploy-progress-per-lxc.md)); `progress.py:HostStates`.

```mermaid
stateDiagram-v2
    [*] --> pending: play starts, LXC added (HostStates.play)
    pending --> running: its first task starts (HostStates.started)
    pending --> failed: unreachable before any task (HostStates.unreachable)
    running --> done: a task tagged deploy_progress_done succeeds (HostStates.done)
    running --> failed: a task fails and is not ignored, or unreachable (failed / unreachable)
    failed --> running: a rescue or always task starts after a failure (HostStates.started)
    pending --> done: the playbook ends with no failure (HostStates.finished)
    running --> done: the playbook ends with no failure (HostStates.finished)
    failed --> done: v2_playbook_on_stats settles it as not failed
    done --> [*]
    failed --> [*]
```

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| — | pending | `v2_playbook_on_play_start` | implicit localhost excluded | `callback_plugins/deploy_progress.py:CallbackModule.v2_playbook_on_play_start` → `progress.py:HostStates.play` |
| pending, running | running | first task on the LXC starts | LXC not already `done` | `progress.py:HostStates.started` |
| running | done | task tagged `deploy_progress_done` succeeds (`progress.DONE_TAG`) | — | `progress.py:HostStates.done` |
| pending, running | failed | task fails and `ignore_errors` is false, or host unreachable | — | `progress.py:HostStates.failed`, `HostStates.unreachable` |
| failed | running | a task starts in a rescue or always section | LXC not `done` | `progress.py:HostStates.started` |
| any | done or failed | end of the playbook, from Ansible's own counts | host was processed | `v2_playbook_on_stats` → `progress.py:HostStates.finished` |

## Findings

1. **`pending-version` is not cleared on the not-on-main path.** `docs/features/deploy-agent/operations.md`
   says "Whenever the latest release is not held, the agent removes `pending-version`",
   but `__main__.py:run` returns on `is_on_main` failure (exit `1`) before any
   `record_pending(args.state_dir, None)` call, and so does the `ReleaseError` handler.
   A previously held version therefore stays recorded in `pending-version` until a run
   reaches one of the branches that clears it. Code and doc disagree; one should change.
2. **`record_pending` writes non-atomically.** `release.py:record_pending` writes
   `pending-version` with a direct `write_text`, while `record_deployed` and
   `record_latest` stage through a temp file and rename (as `metrics.py:write_atomically`
   does). A reader can momentarily see a truncated `pending-version`, which
   `pending_version` would then reject with a `ReleaseError`.
3. **An unexpected exception skips the metrics.** `__main__.py:main` publishes metrics
   after `run()` returns; an exception escaping `run()` (a bug, not one of the handled
   errors) propagates before `metrics.publish`, so `deploy.prom` keeps the previous
   run's values while ADR-0005 says every run ends with its metrics.
4. The `failed` → `running` and `failed` → `done` transitions look wrong at first but
   are intended and documented in `progress.py:HostStates`: a rescue or always task
   re-runs a failed LXC, and `v2_playbook_on_stats` settles every LXC from Ansible's
   own count at the end of the playbook.

## See also

[README](README.md) · [Data](data.md) · [Flows](flows.md)