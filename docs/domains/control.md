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

A Python project in [`control/agent/`](../../control/agent/) ([ADR-0020](../decisions/0020-deploy-agent-in-python.md)). It uses only the standard library: the control LXC already has Python for Ansible. So far it only loads and checks its configuration.

| Setting | Value |
|---------|-------|
| Python | 3.13 or later, the version of Debian 13 ([ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md)) |
| Entry point | `python -m deploy_agent`, or `deploy-agent` once installed |
| Configuration | The `.env` given by `--env-file`, `./.env` by default |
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

### Run the checks locally

```bash
cd control/agent
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check && ruff format --check && pytest
PYTHONPATH=src python -m deploy_agent --env-file ../../.env && echo configuration OK
```
