---
title: Deploy agent — flows
owner: TBD
sources:
  - control/agent/src/deploy_agent/**
  - control/files/deploy-agent.timer
verified: dba8480
status: current
---

# Flows

## Scheduled run: detect the latest release

Started every 5 minutes by `control/files/deploy-agent.timer`
(`OnCalendar=*:0/5`); a oneshot service means overlapping timer fires are merged,
so two runs never overlap (`control/files/deploy-agent.service`).

```mermaid
sequenceDiagram
    autonumber
    participant T as deploy-agent.timer
    participant A as deploy_agent (__main__.py:run)
    participant C as config.py:load_config
    participant G as GitHub API
    participant S as state dir
    participant Git as git (origin)
    T->>A: ExecStart, every 5 min
    A->>C: read /etc/deploy-agent/.env
    alt .env missing, malformed, or a required setting empty
        C-->>A: ConfigError
        A-->>T: exit 1, names the file, line or setting
    end
    A->>G: GET releases/latest (30 s timeout)
    alt 404
        G-->>A: no release published
        A->>S: record_latest removes latest-version
        A-->>T: exit 0, "no release published yet"
    else HTTP error, cut-off body, no tag_name, or bad tag
        G-->>A: ReleaseError
        A-->>T: exit 1, latest-version kept as it was
    else published release
        G-->>A: tag vMAJOR.MINOR.PATCH
        A->>S: record_latest (before any other check, ADR-0054)
        A->>S: read deployed-version, failed-versions
        alt equals, older than, or in failed-versions
            A->>S: record_pending removes pending-version
            A-->>T: exit 0, nothing to do
        else newer candidate
            A->>Git: fetch --force --tags origin
            A->>Git: merge-base --is-ancestor tag origin/main
            alt not an ancestor
                A-->>T: exit 1, "its commit is not on origin/main"
            else major > DEPLOY_MAX_MAJOR
                A->>S: record_pending writes the tag (held)
                A-->>T: exit 0
            else selected
                A->>S: record_pending removes pending-version
                Note over A: proceeds to the apply flow
            end
        end
    end
    A->>A: metrics.publish (every run, ADR-0005)
```

No retry of a failed detection inside a run: the timer simply starts the next run in
5 minutes. The `git` fetch has no explicit timeout; `tofu` and `ansible-playbook`
runs are bounded only by the unit's `TimeoutStartSec=1h` (`SIGTERM`, then the agent
exits via `deploy.py:exit_on_sigterm`).

## Apply a selected release

The predecessor process holds the lock, checks out the tag and replaces itself with
the agent of that tag (`deploy.py:relaunch`, `os.execv`, same PID and environment,
[ADR-0055](../../adr/0055-agent-applies-a-release-with-its-own-code.md)).

```mermaid
sequenceDiagram
    autonumber
    participant A1 as agent (old code, __main__.py:run)
    participant L as deploy.lock
    participant D as deploy.py:apply_release
    participant TF as tofu
    participant AN as ansible-playbook
    participant H as health.py:wait_healthy
    participant A2 as agent (release code, __main__.py:apply)
    participant S as state dir
    A1->>L: deploy_lock creates it with the tag (O_EXCL)
    alt lock exists
        L-->>A1: FileExistsError
        A1-->>A1: exit 1, "a deploy is already running", lock left in place
    end
    A1->>A1: progress.first_step "checkout"; git checkout --detach refs/tags/<tag>
    A1->>A2: relaunch: python -m deploy_agent <same options> --deploy <tag>
    A2->>L: adopt_lock verifies it holds the tag
    alt lock missing or holds another version
        A2-->>A2: exit 1, "the deploy lock does not hold <tag>"
    end
    A2->>S: read .env under the lock (config.load_config)
    A2->>D: apply_release
    D->>AN: snapshot: platform/health.yaml (read_containers)
    D->>TF: tofu init -input=false -lockfile=readonly
    D->>TF: tofu plan -out=release.tfplan
    D->>TF: tofu show -json release.tfplan
    alt plan destroys/replaces a resource, or shrinks an LXC/VM disk
        TF-->>D: PlanRefused (deploy.py:destructive_changes, shrunk_disks)
        D-->>A2: PlanRefused
        A2->>S: mark_failed appends the tag
        A2-->>A2: exit 1, "is not applied ...; marked as failed"
    else plan allowed
        D->>TF: tofu apply -input=false release.tfplan
        alt any step fails
            TF-->>D: non-zero exit (DeployError)
            D-->>A2: DeployError
            A2-->>A2: exit 1, "is not deployed", tag NOT marked failed, retried next run
        end
        D->>AN: ansible-galaxy collection install -r platform/requirements.yaml
        loop host.yaml, base.yaml, services.yaml, pbs.yaml
            D->>AN: --check --diff (failure reported, does not block)
            D->>AN: real run, with the deploy_progress callback enabled
        end
        D->>H: wait_healthy (poll every 10 s, at most 600 s)
        alt restart loop (3 restarts) or timeout or unreadable
            H-->>D: Unhealthy
            D-->>A2: DeployError from Unhealthy
            A2->>S: mark_failed appends the tag
            A2-->>A2: exit 1, "failed its health check ...; marked as failed"
        else all changed containers healthy
            H-->>D: changed containers
            D-->>A2: list of changed containers
            A2->>S: record_deployed (atomic), progress.deployed
            A2-->>A2: exit 0, "<tag> deployed"
        end
    end
    A2->>L: finally: lock removed (also on SIGTERM via exit_on_sigterm)
    A2->>S: metrics.publish, progress.end if no lock
```

Notes grounded in code:

- Only the saved plan is applied (`deploy.py:_apply_infrastructure`, `tofu apply
  <plan>`), so nothing that appeared after the check runs.
- A failing `--check --diff` run is printed to stderr and the real run follows
  (`deploy.py:_configure`); check mode is informational ([ADR-0024](../../adr/0024-plan-guard-before-apply.md)).
- `platform/host/network.yaml` is never run by the agent (`deploy.py:_configure`).
- If the agent of the release cannot start, the lock is removed and the version is
  **not** marked failed: the next run tries it again (`__main__.py:run`, `OSError`
  branch). Same for a `.env` the new agent cannot read (`__main__.py:apply`,
  `ConfigError` branch).
- A container that runs once and exits never counts as `running`, so a release that
  adds one fails its health check (`health.py:Container.healthy`,
  [ADR-0043](../../adr/0043-health-check-of-changed-containers.md)).

## Deploy progress while a playbook runs

The callback and the agent publish to `deploy-progress.prom` while `ansible-playbook`
runs ([ADR-0079](../../adr/0079-deploy-progress-while-a-release-is-applied.md),
[ADR-0087](../../adr/0087-deploy-progress-textfile.md),
[ADR-0088](../../adr/0088-deploy-progress-per-lxc.md)). Progress never stops a deploy:
a file that cannot be read counts as absent, one that cannot be written is reported
and skipped (`progress.py:_report`).

```mermaid
sequenceDiagram
    autonumber
    participant A as deploy_agent (waiting on the playbook)
    participant E as ansible-playbook env (progress.ansible_env)
    participant CB as deploy_progress callback
    participant HS as progress.HostStates
    participant P as deploy-progress.prom
    A->>E: sets ANSIBLE_CALLBACKS_ENABLED, PYTHONPATH, DEPLOY_PROGRESS_* vars
    A->>P: progress.step for "host.yaml check", "host.yaml", ...
    CB->>HS: v2_playbook_on_play_start: add each LXC as pending
    HS->>P: progress.hosts publishes deploy_in_progress_host_info
    loop each task
        CB->>HS: v2_runner_on_start: LXC running
        CB->>HS: v2_runner_on_ok with tag deploy_progress_done: LXC done
        CB->>HS: v2_runner_on_failed (not ignored) / unreachable: LXC failed
    end
    CB->>HS: v2_playbook_on_stats: settle every LXC from Ansible's counts
    HS->>P: final states for this play
    A->>P: next progress.step leaves the host states out
    Note over CB: import failure of the agent code only disables the callback<br/>with a warning; the playbook runs as without it
```

The states each LXC can be in, and their transitions, are in
[states](states.md#lxc-in-a-running-playbook).

## See also

[README](README.md) · [Data](data.md) · [States](states.md)