# Control

The LXC where the deploy agent runs ([ADR-0004](../decisions/0004-pull-based-deployment.md)). This document covers what is built so far.

## Control LXC

Defined in [`control/lxc.yaml`](../../control/lxc.yaml) and created, like every LXC, by the [LXC base module](platform.md#lxc-base-module) ([ADR-0025](../decisions/0025-lxc-definitions-in-domain-inventories.md)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Name | `control`, so its OpenTofu address is `module.lxc["control"]` | |
| Address, VMID | `192.168.0.201`, CT `201` | [ADR-0022](../decisions/0022-ip-addressing-plan.md) |
| CPU, memory | 2 cores, 2048 MiB, for `tofu` and `ansible-playbook` runs of the agent | |
| Tags | `control`, `lxc` ([container settings](platform.md#container-settings)) | |

A change that recreates this container cannot be applied by the agent on itself; it is applied through the bootstrap ([ADR-0011](../decisions/0011-greenfield-bootstrap.md)).

### Create only the control LXC

The [bootstrap](#bootstrap) creates the control LXC before any other, with the same code and state as the agent ([ADR-0011](../decisions/0011-greenfield-bootstrap.md), [ADR-0026](../decisions/0026-single-opentofu-state.md)). The same step by hand, after [Configure the host](platform.md#configure-the-host) and [Initialise](platform.md#initialise), with the `.env` loaded:

```bash
tofu plan -target='module.lxc["control"]'    # Plan: 1 to add, 0 to change, 0 to destroy; only module.lxc["control"]
tofu apply -target='module.lxc["control"]'
ssh root@192.168.0.200 'pct list; pct config 201'   # only CT 201, hostname control, net0 with ip=192.168.0.201/24, tags: control;lxc
```

OpenTofu warns that the resulting plan may be incomplete; that is expected with `-target`. The next plain `tofu plan` creates the other LXCs.

The `control_lxc` run of the `OpenTofu` CI check fails if `control/lxc.yaml` stops defining `control` at `192.168.0.201`, CT `201`.

## Deploy agent

A Python project in [`control/agent/`](../../control/agent/) ([ADR-0020](../decisions/0020-deploy-agent-in-python.md)). It uses only the standard library: the control LXC already has Python for Ansible. A systemd timer runs it every 5 minutes once it is [installed](#install-the-agent). Each run loads and checks its configuration, [detects a new release](#release-detection), then [applies it](#release-apply) and [checks the containers it changed](#health-check). Every run ends by [publishing its metrics](#metrics).

| Setting | Value |
|---------|-------|
| Python | 3.13 or later, the version of Debian 13 ([ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md)) |
| Entry point | `python -m deploy_agent`, or `deploy-agent` once installed |
| Configuration | The `.env` given by `--env-file`, `./.env` by default |
| Repository | The clone given by `--repo-dir`, the current directory by default. Its `origin` is the GitHub repository. The agent checks out each release tag in it, so it is the agent's own clone, never one someone works in |
| State | The directory given by `--state-dir`, `/var/lib/deploy-agent` by default. It holds `deployed-version`, `failed-versions` once a version failed, `pending-version` while a release is held, `latest-version` once a run read a release, `last-success` once a run exited `0`, `last-deploy-steps` once a deploy succeeded, and `release.tfplan` and `deploy-steps` during a deploy |
| Deploy lock | The file given by `--lock-file`, `/run/deploy-agent/deploy.lock` by default. It exists only while a deploy runs ([ADR-0042](../decisions/0042-deploy-lock-and-apply-steps.md)) |
| Metrics | The files `deploy.prom`, rewritten at the end of every run, and `deploy-progress.prom`, rewritten at every step of a deploy, in the directory given by `--textfile-dir`, `/var/lib/alloy/textfile` by default ([Metrics](#metrics)). Only `root` can write there |
| Tools | `git`, `tofu`, `ansible-galaxy` and `ansible-playbook` on the `PATH` |
| Tests | pytest, run with ruff by the `Python` CI check ([repository.md](../repository.md#ci-checks)) |

### Configuration

The agent reads the `.env` the same way `set -a; . ./.env` does for the commands in these documents: `KEY=VALUE` lines, `#` comments, and values in single or double quotes. Nothing is expanded.

| Required setting | Why the agent needs it |
|------------------|------------------------|
| `DEPLOY_MAX_MAJOR` | Highest major version it applies ([ADR-0008](../decisions/0008-release-versioning.md)), `0` at first ([ADR-0013](../decisions/0013-first-version-and-pre-1-0-behaviour.md)). A non-negative integer |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | `tofu` reaches the state bucket ([ADR-0018](../decisions/0018-state-bucket-on-aws-s3.md)) |
| `TF_ENCRYPTION` | `tofu` decrypts the state and the plan ([ADR-0007](../decisions/0007-encrypted-remote-state.md)) |
| `PROXMOX_VE_API_TOKEN` | `tofu` calls the Proxmox API |
| `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET` | `tofu` calls the Tailscale API for the tailnet policy and the split DNS ([ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md)) |
| `PROXMOX_ROOT_PASSWORD` | `ansible-playbook` logs in to the host, and through it to every LXC ([ADR-0038](../decisions/0038-ansible-reaches-lxc-through-the-host.md)) |

An empty value counts as missing. When the file cannot be read, a line is not `KEY=VALUE`, a required setting is missing, or `DEPLOY_MAX_MAJOR` is not a non-negative integer, the agent exits with status `1` and names the file, line or settings on stderr:

```text
deploy-agent: missing required settings in .env: DEPLOY_MAX_MAJOR, TF_ENCRYPTION
```

GitHub is not contacted until the configuration is valid.

`PBS_ROOT_PASSWORD` and `PBS_SERVICE_BACKUP_PASSWORD` are not required to start: `storage/pbs/pbs.yaml` reads them, and fails without them, only once the VM `pbs` is installed and answers on SSH ([storage](storage.md)).

### Release detection

Each run compares the latest GitHub release with the deployed version ([ADR-0004](../decisions/0004-pull-based-deployment.md)):

| Source | How the agent reads it |
|--------|------------------------|
| Latest release | `GET https://api.github.com/repos/JSisques/homelab/releases/latest`, unauthenticated ([ADR-0021](../decisions/0021-agent-polling-and-health-check.md)). GitHub never returns drafts or pre-releases there. Its tag must be `vMAJOR.MINOR.PATCH`, as release-please writes it ([ADR-0008](../decisions/0008-release-versioning.md)) |
| Deployed version | The file `deployed-version` in the state directory, holding one tag such as `v0.1.0` ([ADR-0039](../decisions/0039-deployed-version-record.md)). It is absent until the first deploy, and then any release counts as newer |
| Failed versions | The file `failed-versions` in the state directory, one tag per line ([ADR-0041](../decisions/0041-failed-versions-record.md)). A version is added when its plan destroys or replaces a resource ([ADR-0024](../decisions/0024-plan-guard-before-apply.md)) or shrinks the disk of an LXC or a VM ([ADR-0051](../decisions/0051-plan-guard-refuses-a-disk-shrink.md), [ADR-0092](../decisions/0092-proxmox-backup-server-vm.md)), or its deploy fails the health check, and is never retried ([ADR-0009](../decisions/0009-roll-forward.md)). It is absent until the first failure |

Versions compare as numbers: `v0.10.0` is newer than `v0.9.0`. A newer release is selected only if its tag's commit is an ancestor of `origin/main` ([ADR-0027](../decisions/0027-release-please-token.md)); the agent runs `git fetch --force --tags origin` in the clone, then `git merge-base --is-ancestor refs/tags/<tag> refs/remotes/origin/main`.

A newer release on `origin/main` whose major version is above `DEPLOY_MAX_MAJOR` is **held** ([ADR-0008](../decisions/0008-release-versioning.md)): the agent writes its tag to the file `pending-version` in the state directory and does not apply it ([ADR-0040](../decisions/0040-held-release-record.md)). With `DEPLOY_MAX_MAJOR=0`, `v0.4.0` is selected and `v1.0.0` is held. After the manual steps in the release notes, raise `DEPLOY_MAX_MAJOR` to `1` in the `.env`: the next run selects `v1.0.0`. Whenever the latest release is not held, the agent removes `pending-version`.

Every run that reads the latest release records its tag in the file `latest-version` in the state directory, right after reading it and before any other check, through a temporary file it renames ([ADR-0054](../decisions/0054-agent-publishes-the-latest-release-for-the-drift-alert.md)). A run that fails later, such as one whose release is not on `origin/main`, still records it. A `404` removes the file. When the latest release cannot be read (GitHub unreachable, an HTTP error, a response without `tag_name`, or a tag that is not `vMAJOR.MINOR.PATCH`) the file stays as it was, so the [drift alert](monitoring.md#deploy-alerts) keeps the last release read.

| Situation | Output | Exit status |
|-----------|--------|-------------|
| No release published yet (GitHub answers `404`) | stdout: `no release published yet, nothing to do` | `0` |
| Latest release equals the deployed version | stdout: `v0.2.0 is already deployed, nothing to do` | `0` |
| Latest release is older than the deployed version ([ADR-0039](../decisions/0039-deployed-version-record.md)) | stderr: `the latest release v0.1.0 is older than the deployed v0.2.0, nothing to do` | `0` |
| Latest release is newer but marked as failed ([ADR-0041](../decisions/0041-failed-versions-record.md)) | stderr: `v0.3.0 failed before and is not retried, nothing to do`. A later release, such as `v0.3.1`, is selected normally | `0` |
| Latest release is newer and on `origin/main` | Selected: the agent [applies it](#release-apply) | See below |
| Latest release is newer, on `origin/main`, and its major is above `DEPLOY_MAX_MAJOR` | stderr: `release v1.0.0 is held: its major version is above DEPLOY_MAX_MAJOR=0, recorded as pending` | `0` |
| Latest release is newer but not on `origin/main` | stderr: `release v0.3.0 is not deployed: its commit is not on origin/main` | `1` |
| GitHub unreachable, an HTTP error, or a response without `tag_name` | stderr: `cannot read the latest release from GitHub: <reason>` | `1` |
| A tag that is not `vMAJOR.MINOR.PATCH`, an unreadable `deployed-version` or `failed-versions`, a `pending-version` or `latest-version` that cannot be written or removed, or a failing `git` command | stderr: names the tag, the file, or the `git` error | `1` |

Every message starts with `deploy-agent: `. In every case but a selected release, the agent takes no action and runs neither `tofu` nor `ansible-playbook`.

### Release apply

A selected release is applied in these steps, in the clone, with every setting of the `.env` in the environment ([ADR-0024](../decisions/0024-plan-guard-before-apply.md), [ADR-0042](../decisions/0042-deploy-lock-and-apply-steps.md)). The first step that fails stops the deploy.

```mermaid
flowchart TD
  A["Create the deploy lock"] --> B["git checkout --detach<br/>of the release tag"]
  B --> R["Start the agent of the tag<br/>with --deploy, which takes over the lock"]
  R --> S["health.yaml: snapshot<br/>of every container"]
  S --> C["tofu init, then tofu plan -out"]
  C --> D{"Plan destroys or<br/>replaces anything?"}
  D -- "yes" --> E["Not applied<br/>version marked as failed"]
  D -- "no" --> F["tofu apply of the saved plan"]
  F --> G["ansible-galaxy collection install"]
  G --> H["host.yaml: --check --diff, then for real"]
  H --> I["base.yaml: --check --diff, then for real"]
  I --> V["services.yaml: --check --diff, then for real"]
  V --> W{"Changed containers<br/>healthy within 10 minutes?"}
  W -- "yes" --> J["Write deployed-version"]
  W -- "no" --> X["Version marked as failed"]
  E --> K["Remove the deploy lock"]
  J --> K
  X --> K
```

| Step | Command |
|------|---------|
| Checkout | `git checkout --quiet --detach refs/tags/<tag>`. Local changes to tracked files make it fail |
| Agent of the release | The agent replaces itself with `python -m deploy_agent <same options> --deploy <tag>`, which loads the code of the tag just checked out, so every later step is the release's own ([ADR-0055](../decisions/0055-agent-applies-a-release-with-its-own-code.md)). The new process takes over the deploy lock only if it holds `<tag>` |
| Snapshot | `ansible-playbook -i <domain>/lxc.yaml ... -e health_dir=<temporary directory> platform/health.yaml`: every container of every LXC, before anything changes ([Health check](#health-check)) |
| Initialise | `tofu init -input=false -lockfile=readonly` |
| Plan | `tofu plan -input=false -out=<state dir>/release.tfplan`, then `tofu show -json` of that file. The plan is removed once applied or refused |
| Plan guard | Any resource change whose actions include `delete`, a destroy or a replace, stops the deploy before `tofu apply`. So does a `proxmox_virtual_environment_container` change whose `disk[0].size` is smaller after than before, which Proxmox cannot apply ([ADR-0051](../decisions/0051-plan-guard-refuses-a-disk-shrink.md)) |
| Apply | `tofu apply -input=false <state dir>/release.tfplan`: only the saved plan |
| Collections | `ansible-galaxy collection install -r platform/requirements.yaml` |
| Host | `ansible-playbook -i platform/host/inventory.yaml platform/host/host.yaml`, first with `--check --diff` |
| Every LXC | `ansible-playbook -i <domain>/lxc.yaml ... platform/base.yaml`, with every `<domain>/lxc.yaml` of the tag, first with `--check --diff`. It also applies the roles an LXC lists as `lxc_roles`, such as Squid on `egress-proxy` ([ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md)) |
| Services | `ansible-playbook -i <domain>/lxc.yaml ... platform/services.yaml`, with the same inventories, first with `--check --diff`: the Compose project of every LXC that has one ([ADR-0048](../decisions/0048-one-playbook-deploys-every-domain-compose-project.md)) |
| Proxmox Backup Server | `ansible-playbook -i storage/pbs/inventory.yaml storage/pbs/pbs.yaml`, first with `--check --diff`. It ends without a change while the VM `pbs` does not answer on SSH, before it is installed ([storage](storage.md)). Last, it creates the user the service backups log in as, and fails when the server's certificate is not the one Git trusts ([Service backups](storage.md#service-backups)) |
| Health check | `platform/health.yaml` again, every 10 seconds, until the [changed containers are healthy](#health-check) |

`platform/host/network.yaml` is never run by the agent: it cuts the agent's own network, so the owner applies it by hand ([Apply a bridge change](platform.md#apply-a-bridge-change)). The `--check --diff` runs only inform: a failing one is reported and the real run follows. The first release that installs a systemd unit always fails its check run, because check mode does not copy the unit file, so the task that starts it finds nothing: v0.1.0 logged `Could not find the requested service host-reboot-required.timer` and still deployed. The first release that installs Alloy on the host fails its check run of `host.yaml` the same way: check mode adds no Grafana repository, so the `alloy` package is not found ([ADR-0048](../decisions/0048-alloy-on-the-host-serves-host-reboot-required.md)). The first check run of `pbs.yaml` on a freshly installed VM fails the same way, at `Mount the datastore share`: check mode writes no mount unit. Only the real run decides.

| Situation | Output | Exit status |
|-----------|--------|-------------|
| Every step succeeds | stdout: `deploying v0.2.0 (deployed: v0.1.0)`, `starting the agent of v0.2.0`, then `changed containers healthy: web/web-app-1, ...` or `no container changed`, then `v0.2.0 deployed`. `deployed-version` now holds `v0.2.0` | `0` |
| The agent of the release cannot start | stderr: `release v0.2.0 is not deployed: cannot start the agent of v0.2.0: <reason>`. The lock is removed; the version is not marked as failed, and the next run tries it again | `1` |
| `--deploy v0.2.0` without a deploy lock that holds `v0.2.0`, such as a run started by hand | stderr: `release v0.2.0 is not deployed: the deploy lock /run/deploy-agent/deploy.lock does not hold v0.2.0`. No step runs, GitHub is not contacted, and the lock is left as it was. The run still writes its [metrics](#metrics) | `1` |
| The agent of the release cannot read the `.env`, or a setting it requires is missing | stderr: `release v0.2.0 is not deployed: <the configuration error>`. The lock is removed; the version is not marked as failed, and the next run tries it again | `1` |
| The health check fails | stderr: `release v0.2.0 failed its health check: <reason>; marked as failed` ([Health check](#health-check)). `v0.2.0` is added to `failed-versions` and never retried; `deployed-version` is unchanged | `1` |
| The plan destroys or replaces a resource | stderr: `release v0.2.0 is not applied: the plan destroys or replaces module.lxc["web"]...; marked as failed`, naming every such resource. `v0.2.0` is added to `failed-versions` and never retried | `1` |
| The plan shrinks the disk of an LXC or a VM | stderr: `release v0.2.0 is not applied: the plan shrinks the disk of module.lxc["web"]...; marked as failed`, naming every such LXC or VM, such as `module.vm["pbs"].proxmox_virtual_environment_vm.this`. The disks of a VM are compared by interface, so adding or removing a disk is not a shrink. With a destroy or replace in the same plan: `the plan destroys or replaces ... and shrinks the disk of ...`. `v0.2.0` is added to `failed-versions` and never retried | `1` |
| A step fails, such as `tofu apply` | stderr: `release v0.2.0 is not deployed: tofu apply failed with exit status 1`. No later step runs: a failing `tofu apply` stops before Ansible. The version is not marked as failed, and the next run tries it again | `1` |
| A tool is not installed | stderr: `release v0.2.0 is not deployed: cannot run tofu init: <reason>`, or `cannot run ansible-playbook: <reason>` when the snapshot cannot run | `1` |
| `ansible-playbook --check --diff` fails | stderr: `ansible-playbook --check --diff platform/host/host.yaml exited with status 2; it does not block, running it for real` | as the real run |
| The deploy lock already exists | stderr: `release v0.2.0 is not deployed: a deploy is already running: /run/deploy-agent/deploy.lock exists`. Nothing runs and the lock is left in place | `1` |

The output of `tofu` and `ansible-playbook` goes to the agent's own stdout and stderr, between these lines.

#### Health check

After the playbooks, the agent watches only the containers the deploy changed, for at most 10 minutes ([ADR-0021](../decisions/0021-agent-polling-and-health-check.md), [ADR-0043](../decisions/0043-health-check-of-changed-containers.md)). It reads them with [`platform/health.yaml`](../../platform/health.yaml), which reaches each LXC through the host like `platform/base.yaml` ([ADR-0038](../decisions/0038-ansible-reaches-lxc-through-the-host.md)), runs `docker inspect` of every container, and changes nothing. Its output is not shown.

| Rule | Value |
|------|-------|
| Changed container | One whose ID was not in the snapshot taken before `tofu apply`. Docker Compose gives a container a new ID whenever its image or configuration changes. In an LXC that could not be read before, such as one created by this release, every container counts as changed |
| Healthy | Status `running`, not `restarting`, and health `healthy` if the image defines a `HEALTHCHECK` |
| Read | Every 10 seconds. A read in which any LXC could not be read decides nothing |
| OK | As soon as every changed container is healthy, or at once when none changed |
| Failed at once | A changed container with 3 restarts or more: `web/web-app-1 is in a restart loop (3 restarts)` |
| Failed at the timeout | After 10 minutes, naming each container that is not healthy and its state: `not healthy after 10 minutes: web/web-app-1 is unhealthy, web/web-worker-1 is gone`, or `the containers could not be read in every LXC within 10 minutes` |

A container that only runs once and exits never counts as `running`, so a release that adds one fails its health check ([ADR-0043](../decisions/0043-health-check-of-changed-containers.md)). The deploy lock is held, and `deployed-version` is not written, until the health check ends.

#### Deploy lock

The lock holds the tag being deployed. It is created before the checkout and removed when the deploy ends, after a failure too, so other components can test whether a deploy is running, as the host reboot window does ([ADR-0016](../decisions/0016-host-reboot-maintenance-window.md)):

```bash
ssh root@192.168.0.200 'pct exec 201 -- test -e /run/deploy-agent/deploy.lock' && echo "a deploy is running"
```

The lock never outlives the deploy that created it, except in one case:

| How the deploy ends | The lock |
|---------------------|----------|
| It succeeds, a step fails, or the plan is refused | Removed by the agent |
| `SIGTERM`, as `systemctl stop` or a systemd timeout sends | Removed by the agent as it exits |
| A reboot or a power loss | Gone: `/run` is emptied at every boot |
| `SIGKILL` (`kill -9`, the out-of-memory killer) while run by systemd | Removed by systemd with the unit's runtime directory: [`deploy-agent.service`](#install-the-agent) sets `RuntimeDirectory=deploy-agent` without `RuntimeDirectoryPreserve=` ([ADR-0042](../decisions/0042-deploy-lock-and-apply-steps.md)) |
| `SIGKILL` while run by hand, outside systemd, with no reboot | **Left in place** |

In that last case every later run reports the lock and exits `1`. Check that no `deploy-agent`, `tofu` or `ansible-playbook` process runs in the LXC, then remove it:

```bash
ssh root@192.168.0.200 'pct exec 201 -- pgrep -af "deploy_agent|deploy-agent|tofu|ansible"; pct exec 201 -- rm /run/deploy-agent/deploy.lock'
```

### Metrics

At the end of every run, whatever its outcome, the agent rewrites `deploy.prom` in the Alloy textfile directory, through a temporary file it renames ([ADR-0005](../decisions/0005-deploy-observability.md), [ADR-0044](../decisions/0044-deploy-metrics-file.md)). Alloy serves it on the endpoint of the control LXC ([Grafana Alloy](platform.md#grafana-alloy)), where Prometheus alerts on a failed run, a stale agent, a held release and drift from the latest release ([Deploy alerts](monitoring.md#deploy-alerts)), and Grafana shows them in the [deploy agent dashboard](monitoring.md#deploy-agent-dashboard).

| Metric | Value |
|--------|-------|
| `deploy_deployed_version_info{version="v0.2.0"}` | `1`, labelled with the tag in `deployed-version`. Absent when nothing is deployed yet or the file cannot be read |
| `deploy_pending_version_info{version="v1.0.0"}` | `1`, labelled with the tag in `pending-version`. Absent when no release is held or the file cannot be read |
| `deploy_latest_version_info{version="v0.3.0"}` | `1`, labelled with the tag in `latest-version`: the latest release the last run that reached GitHub read. Absent before the first run that reads a release, when no release is published, or when the file cannot be read |
| `deploy_last_exit_code` | The exit status of the run, `0` or `1` |
| `deploy_last_success_timestamp_seconds` | The Unix time at which the last run that exited `0` ended, kept in `last-success` in the state directory. A failing run keeps the previous value. Absent until the first run that exits `0` |

A run with nothing to deploy also exits `0`, so a running agent refreshes the timestamp every run. A run stopped by a signal writes nothing, and the previous file stays.

| Situation | Output | Exit status |
|-----------|--------|-------------|
| `deploy.prom` cannot be written, for example when the directory is missing | stderr: `cannot write the metrics to /var/lib/alloy/textfile: <reason>`, after the run's own output. Alloy keeps serving the previous file | `1` |
| `last-success` cannot be read or written | stderr: names the file. `deploy.prom` is not written | `1` |

Check the metrics on the endpoint, from any machine on the LAN or the VPN:

```bash
curl -s http://192.168.0.201:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep '^deploy_'
```

#### Deploy progress

While a release is applied, the agent also rewrites `deploy-progress.prom` at the start of every step, the same way, and sets it to idle when the run ends, fails, or is stopped by systemd ([ADR-0079](../decisions/0079-deploy-progress-while-a-release-is-applied.md), [ADR-0087](../decisions/0087-deploy-progress-textfile.md)). The agent of the release carries on the run its predecessor started, through `deploy-steps` in the state directory.

| Step | What runs ([Release apply](#release-apply)) |
|------|---------------------------------------------|
| `checkout` | `git checkout` of the release tag |
| `agent` | The start of the agent of the release, and its reading of the `.env` |
| `snapshot` | `platform/health.yaml` before anything changes |
| `tofu init`, `tofu plan`, `tofu apply` | The OpenTofu command of that name |
| `plan guard` | `tofu show -json` of the plan, and its checks |
| `collections` | `ansible-galaxy collection install` |
| `host.yaml check`, `base.yaml check`, `services.yaml check`, `pbs.yaml check` | The playbook's `--check --diff` run |
| `host.yaml`, `base.yaml`, `services.yaml`, `pbs.yaml` | The playbook's real run |
| `health check` | `platform/health.yaml` until the changed containers are healthy |

| Metric | Value |
|--------|-------|
| `deploy_in_progress` | `1` while a deploy runs, `0` otherwise |
| `deploy_in_progress_version_info{version="v0.4.0"}` | `1`, labelled with the release being applied. Absent when no deploy runs |
| `deploy_in_progress_start_timestamp_seconds` | When the deploy started, at its `checkout` step, in Unix seconds. Absent when no deploy runs |
| `deploy_in_progress_step_info{step="base.yaml"}` | `1`, labelled with the current step. Absent when no deploy runs |
| `deploy_in_progress_step_start_timestamp_seconds` | When the current step started, in Unix seconds. Absent when no deploy runs |
| `deploy_last_deploy_step_duration_seconds{step="base.yaml"}` | How long each step of the last deploy that succeeded took, in seconds, kept in `last-deploy-steps` in the state directory. A failed or stopped deploy keeps the previous values. Absent before the first one |
| `deploy_last_deploy_duration_seconds` | How long that deploy took, the sum of its steps. Absent before the first one |
| `deploy_in_progress_host_info{host="grafana",state="done"}` | `1` for each LXC of the running playbook, labelled with its state: `pending`, `running`, `done` or `failed`. Only during the `host.yaml`, `base.yaml`, `services.yaml` and `pbs.yaml` steps and their `check` steps |
| `deploy_in_progress_hosts{state="done"}` | How many LXC of the running playbook are in each of the four states; their sum is the total. Only during the same steps |

During those eight steps, the playbook runs with the agent's Ansible callback, `deploy_progress`, which rewrites the file each time an LXC changes state ([ADR-0088](../decisions/0088-deploy-progress-per-lxc.md)). The LXC plays of `platform/base.yaml` and `platform/services.yaml` run with `strategy: free`, so each LXC finishes on its own, and end with a task tagged `deploy_progress_done`: an LXC that reaches it is `done`, as is one without services, which `services.yaml` reports with the same tag before it ends it. One where a task fails, and is not ignored, or that cannot be reached is `failed`, and the others go on; the playbook then fails and the run ends as before. At the end of the playbook, Ansible's own count settles every LXC. The callback writes nothing to the agent's log, but a `[WARNING]` when it cannot import the agent's code and so publishes nothing; the log keeps Ansible's output, the results of several LXC now interleaved.

A run that ends while another deploy holds the [deploy lock](#deploy-lock) leaves the file as that deploy wrote it. A run killed with `SIGKILL` leaves `deploy_in_progress 1` until the next run, or, when it was run by hand and left its lock, until the lock is removed. A state file with a step name the agent does not write, or the same step twice, counts as absent. The first release with this code is started by an agent without it, so its run starts at `snapshot`.

| Situation | Output | Exit status |
|-----------|--------|-------------|
| `deploy-progress.prom` or a state file of the progress cannot be written | stderr: `cannot write the progress to /var/lib/alloy/textfile: <reason>`, once per write. The deploy goes on | Unchanged |

### Install the agent

[`control/agent.yaml`](../../control/agent.yaml) installs the agent in the control LXC and starts its timer ([ADR-0045](../decisions/0045-agent-installed-by-ansible-runs-from-its-clone.md)). It reaches the LXC through the host like `platform/base.yaml` ([ADR-0038](../decisions/0038-ansible-reaches-lxc-through-the-host.md)), and a second run reports no changes.

| Installed | Where |
|-----------|-------|
| Tools | `git`, `ansible-core`, `python3-paramiko` and `sshpass` from Debian; `tofu` from the OpenTofu apt repository, `https://packages.opentofu.org/opentofu/tofu/any/`, whose keys are checked against pinned SHA-256 checksums; fingerprints `E3E6 E43D 84CB 852E ADB0 051D 0C0A F313 E5FD 9F80` and `F4AF 70F6 6EAC 4337 EEEC C974 07D3 DFCD 4C61 499F`. The base role's package updates upgrade them |
| Clone | `/opt/homelab`, cloned once from `main`. The agent runs from it and checks out each release tag in it, and the agent of that tag applies the release ([ADR-0055](../decisions/0055-agent-applies-a-release-with-its-own-code.md)). Never work in it |
| `.env` | `/etc/deploy-agent/.env`, mode `0600`: a copy of the `.env` of the machine that runs the playbook. Running it again overwrites the LXC's copy |
| Host key | The ed25519 key of `192.168.0.200`, read from the host, in `/root/.ssh/known_hosts` |
| [`deploy-agent.service`](../../control/files/deploy-agent.service) | One run, as `root`: `python3 -m deploy_agent --env-file /etc/deploy-agent/.env --repo-dir /opt/homelab`, with the default state, lock and textfile paths. `Type=oneshot`, `RuntimeDirectory=deploy-agent`, `StateDirectory=deploy-agent`, `TimeoutStartSec=1h`: a run stuck for an hour gets `SIGTERM` |
| [`deploy-agent.timer`](../../control/files/deploy-agent.timer) | `OnCalendar=*:0/5`: at `:00`, `:05`, `:10`... Enabled at every boot |

Two runs never overlap: a oneshot unit stays active until its run ends, and a timer that fires meanwhile is merged into that run. The deploy lock still stops a run started by hand during a deploy.

The [bootstrap](#bootstrap) runs it the first time. By hand, run it after [Configure every LXC](platform.md#configure-every-lxc), whose host key it reuses, from the repository root, with Docker running. Run it again after changing `control/agent.yaml` or its units: the agent never runs it. The same command works in bash and PowerShell:

```bash
docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "${PWD}:/repo" -v homelab-ssh:/root/.ssh -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq ansible-core python3-paramiko sshpass; ansible-galaxy collection install -r platform/requirements.yaml; set -a; . ./.env; set +a; ansible-playbook -i platform/host/inventory.yaml -i control/lxc.yaml control/agent.yaml'
```

The run ends with `PLAY RECAP` lines for `pve` and `control`; a second run shows `changed=0` for both. Then check the acceptance criteria on the host, as `root`:

```bash
pct exec 201 -- systemctl list-timers deploy-agent.timer      # NEXT at the next multiple of 5 minutes
pct exec 201 -- systemctl start deploy-agent.service           # one run now
pct exec 201 -- journalctl -u deploy-agent.service -n 3 -o cat # deploy-agent: no release published yet, nothing to do
pct exec 201 -- systemctl show deploy-agent.service -p Type,RuntimeDirectory,RuntimeDirectoryPreserve
# Type=oneshot, RuntimeDirectory=deploy-agent, RuntimeDirectoryPreserve=no
```

Change the `.env` by editing `/etc/deploy-agent/.env` in the LXC, or by editing your copy and running the playbook again. The next run reads it.

### Run the checks locally

The tests stand in for `tofu`, `ansible-galaxy`, `ansible-playbook` and `docker`, so they change nothing on the server. `tests/test_bootstrap.py` also runs [`scripts/bootstrap.sh`](#bootstrap), and needs `bash`.

```bash
cd control/agent
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check && ruff format --check && pytest
```

A real run applies the latest release to the server, and checks its tag out in the clone it is given. Run it only from a separate clone, never from the one you work in:

```bash
git clone https://github.com/JSisques/homelab.git /tmp/homelab-agent
PYTHONPATH=src python -m deploy_agent --env-file ../../.env --repo-dir /tmp/homelab-agent --state-dir "$(mktemp -d)" --lock-file "$(mktemp -d)/deploy.lock" --textfile-dir "$(mktemp -d)"
# deploy-agent: no release published yet, nothing to do
# once a release exists: deploy-agent: deploying v0.1.0 (deployed: none), the tofu and ansible output, then: deploy-agent: v0.1.0 deployed
```

## Bootstrap

[`scripts/bootstrap.sh`](../../scripts/bootstrap.sh) is the only manual step of a rebuild ([ADR-0011](../decisions/0011-greenfield-bootstrap.md)): it creates the control LXC and installs the agent, whose timer then applies the latest release and creates every other LXC. A second run changes nothing.

| Step | What runs |
|------|-----------|
| Checks | The `.env` exists at the repository root, `tofu` and `docker` are installed, and `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `TF_ENCRYPTION`, `PROXMOX_VE_API_TOKEN`, `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET`, `PROXMOX_ROOT_PASSWORD` and `DEPLOY_MAX_MAJOR` are set. Otherwise it stops before any change |
| Control LXC | `tofu init -input=false -lockfile=readonly`, then `tofu apply -target='module.lxc["control"]'` on the laptop, with the same code and remote state as the agent ([Create only the control LXC](#create-only-the-control-lxc)). It shows the plan and asks for `yes`; with nothing to change it prints `No changes` and asks nothing |
| Agent | In a `debian:trixie` container with the `homelab-ssh` volume, like the other Ansible commands: `platform/base.yaml` on the control LXC only, then [`control/agent.yaml`](#install-the-agent) |

The first step that fails stops the script with its exit status: a failing `tofu apply` installs nothing.

| Situation | Output | Exit status |
|-----------|--------|-------------|
| Every step succeeds | stdout ends with `bootstrap: the deploy agent timer is active; the agent applies the latest release within 5 minutes` | `0` |
| No `.env` | stderr: `bootstrap: .env not found; restore it from the locked note` | `1` |
| A setting is empty or missing | stderr: `bootstrap: missing settings in .env: TF_ENCRYPTION DEPLOY_MAX_MAJOR`, naming each one | `1` |
| `tofu` or `docker` is not on the `PATH` | stderr: `bootstrap: tofu is not installed` | `1` |
| `tofu` or `ansible-playbook` fails | Their own output | Theirs |

Run it after [Install the host](platform.md#install-the-host), [Configure the host](platform.md#configure-the-host), which downloads the LXC template and records the host key, and [Initialise](platform.md#initialise), with the `.env` restored at the repository root and Docker running. On Windows, run it from Git Bash, in a terminal, since `tofu apply` asks for confirmation:

```bash
scripts/bootstrap.sh
```

```powershell
& "C:\Program Files\Git\bin\bash.exe" scripts/bootstrap.sh
```

Then check the [agent's acceptance criteria](#install-the-agent) on the host. A change that recreates the control LXC is applied the same way: the plan shows `must be replaced`, and answering `yes` recreates it, and the rest of the run installs the agent in the new container.
