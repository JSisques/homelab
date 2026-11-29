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

The bootstrap creates the control LXC before any other, with the same code and state as the agent ([ADR-0011](../decisions/0011-greenfield-bootstrap.md), [ADR-0026](../decisions/0026-single-opentofu-state.md)). After [Configure the host](platform.md#configure-the-host) and [Initialise](platform.md#initialise), with the `.env` loaded:

```bash
tofu plan -target='module.lxc["control"]'    # Plan: 1 to add, 0 to change, 0 to destroy; only module.lxc["control"]
tofu apply -target='module.lxc["control"]'
ssh root@192.168.0.200 'pct list; pct config 201'   # only CT 201, hostname control, net0 with ip=192.168.0.201/24, tags: control;lxc
```

OpenTofu warns that the resulting plan may be incomplete; that is expected with `-target`. The next plain `tofu plan` creates the other LXCs.

The `control_lxc` run of the `OpenTofu` CI check fails if `control/lxc.yaml` stops defining `control` at `192.168.0.201`, CT `201`.

## Deploy agent

A Python project in [`control/agent/`](../../control/agent/) ([ADR-0020](../decisions/0020-deploy-agent-in-python.md)). It uses only the standard library: the control LXC already has Python for Ansible. So far it loads and checks its configuration, then [detects a new release](#release-detection); it does not deploy it yet.

| Setting | Value |
|---------|-------|
| Python | 3.13 or later, the version of Debian 13 ([ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md)) |
| Entry point | `python -m deploy_agent`, or `deploy-agent` once installed |
| Configuration | The `.env` given by `--env-file`, `./.env` by default |
| Repository | The clone given by `--repo-dir`, the current directory by default. Its `origin` is the GitHub repository |
| State | The directory given by `--state-dir`, `/var/lib/deploy-agent` by default. It holds `deployed-version` and, while a release is held, `pending-version` |
| Tests | pytest, run with ruff by the `Python` CI check ([repository.md](../repository.md#ci-checks)) |

### Configuration

The agent reads the `.env` the same way `set -a; . ./.env` does for the commands in these documents: `KEY=VALUE` lines, `#` comments, and values in single or double quotes. Nothing is expanded.

| Required setting | Why the agent needs it |
|------------------|------------------------|
| `DEPLOY_MAX_MAJOR` | Highest major version it applies ([ADR-0008](../decisions/0008-release-versioning.md)), `0` at first ([ADR-0013](../decisions/0013-first-version-and-pre-1-0-behaviour.md)). A non-negative integer |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | `tofu` reaches the state bucket ([ADR-0018](../decisions/0018-state-bucket-on-aws-s3.md)) |
| `TF_ENCRYPTION` | `tofu` decrypts the state and the plan ([ADR-0007](../decisions/0007-encrypted-remote-state.md)) |
| `PROXMOX_VE_API_TOKEN` | `tofu` calls the Proxmox API |
| `PROXMOX_ROOT_PASSWORD` | `ansible-playbook` logs in to the host, and through it to every LXC ([ADR-0038](../decisions/0038-ansible-reaches-lxc-through-the-host.md)) |

An empty value counts as missing. When the file cannot be read, a line is not `KEY=VALUE`, a required setting is missing, or `DEPLOY_MAX_MAJOR` is not a non-negative integer, the agent exits with status `1` and names the file, line or settings on stderr:

```text
deploy-agent: missing required settings in .env: DEPLOY_MAX_MAJOR, TF_ENCRYPTION
```

GitHub is not contacted until the configuration is valid.

### Release detection

Each run compares the latest GitHub release with the deployed version ([ADR-0004](../decisions/0004-pull-based-deployment.md)):

| Source | How the agent reads it |
|--------|------------------------|
| Latest release | `GET https://api.github.com/repos/JSisques/homelab/releases/latest`, unauthenticated ([ADR-0021](../decisions/0021-agent-polling-and-health-check.md)). GitHub never returns drafts or pre-releases there. Its tag must be `vMAJOR.MINOR.PATCH`, as release-please writes it ([ADR-0008](../decisions/0008-release-versioning.md)) |
| Deployed version | The file `deployed-version` in the state directory, holding one tag such as `v0.1.0` ([ADR-0039](../decisions/0039-deployed-version-record.md)). It is absent until the first deploy, and then any release counts as newer |
| Failed versions | The file `failed-versions` in the state directory, one tag per line ([ADR-0041](../decisions/0041-failed-versions-record.md)). A version is added when its deploy fails the health check, and is never retried ([ADR-0009](../decisions/0009-roll-forward.md)). It is absent until the first failure |

Versions compare as numbers: `v0.10.0` is newer than `v0.9.0`. A newer release is selected only if its tag's commit is an ancestor of `origin/main` ([ADR-0027](../decisions/0027-release-please-token.md)); the agent runs `git fetch --force --tags origin` in the clone, then `git merge-base --is-ancestor refs/tags/<tag> refs/remotes/origin/main`.

A newer release on `origin/main` whose major version is above `DEPLOY_MAX_MAJOR` is **held** ([ADR-0008](../decisions/0008-release-versioning.md)): the agent writes its tag to the file `pending-version` in the state directory and does not apply it ([ADR-0040](../decisions/0040-held-release-record.md)). With `DEPLOY_MAX_MAJOR=0`, `v0.4.0` is selected and `v1.0.0` is held. After the manual steps in the release notes, raise `DEPLOY_MAX_MAJOR` to `1` in the `.env`: the next run selects `v1.0.0`. Whenever the latest release is not held, the agent removes `pending-version`.

| Situation | Output | Exit status |
|-----------|--------|-------------|
| No release published yet (GitHub answers `404`) | stdout: `no release published yet, nothing to do` | `0` |
| Latest release equals the deployed version | stdout: `v0.2.0 is already deployed, nothing to do` | `0` |
| Latest release is older than the deployed version ([ADR-0039](../decisions/0039-deployed-version-record.md)) | stderr: `the latest release v0.1.0 is older than the deployed v0.2.0, nothing to do` | `0` |
| Latest release is newer but marked as failed ([ADR-0041](../decisions/0041-failed-versions-record.md)) | stderr: `v0.3.0 failed before and is not retried, nothing to do`. A later release, such as `v0.3.1`, is selected normally | `0` |
| Latest release is newer and on `origin/main` | stdout: `v0.2.0 selected for deployment (deployed: v0.1.0)`, or `(deployed: none)` | `0` |
| Latest release is newer, on `origin/main`, and its major is above `DEPLOY_MAX_MAJOR` | stderr: `release v1.0.0 is held: its major version is above DEPLOY_MAX_MAJOR=0, recorded as pending` | `0` |
| Latest release is newer but not on `origin/main` | stderr: `release v0.3.0 is not deployed: its commit is not on origin/main` | `1` |
| GitHub unreachable, an HTTP error, or a response without `tag_name` | stderr: `cannot read the latest release from GitHub: <reason>` | `1` |
| A tag that is not `vMAJOR.MINOR.PATCH`, an unreadable `deployed-version` or `failed-versions`, a `pending-version` that cannot be written or removed, or a failing `git` command | stderr: names the tag, the file, or the `git` error | `1` |

Every message starts with `deploy-agent: `. In every case but a selected release, the agent takes no action.

### Run the checks locally

```bash
cd control/agent
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check && ruff format --check && pytest
PYTHONPATH=src python -m deploy_agent --env-file ../../.env --repo-dir ../.. --state-dir "$(mktemp -d)"
# deploy-agent: no release published yet, nothing to do
# once a release exists: deploy-agent: v0.1.0 selected for deployment (deployed: none)
```
