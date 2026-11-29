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
