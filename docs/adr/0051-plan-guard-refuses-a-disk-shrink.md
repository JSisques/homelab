---
title: "ADR-0051: The plan guard also refuses a plan that shrinks the disk of an LXC"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0051: The plan guard also refuses a plan that shrinks the disk of an LXC

- **Status:** Accepted
- **Date:** 2026-11-30
- **Extends:** [ADR-0024](0024-plan-guard-before-apply.md), which refuses a plan that destroys or replaces a resource, and [ADR-0042](0042-deploy-lock-and-apply-steps.md), which defines a destroy or replace as an action `delete`

## Decision

| Topic | Decision |
|-------|----------|
| What is refused | A change of a `proxmox_virtual_environment_container` whose `disk[0].size` is smaller after the plan than before it. The plan is not applied, as for a destroy or replace |
| Where the guard reads it | `before` and `after` of each resource change in the `tofu show -json` output it already reads for the `delete` actions |
| What is not refused | A larger or equal size, and a new LXC, which has no size before. A size that is unknown until the apply cannot be compared, so it does not refuse the plan |
| Outcome | The same as for a destroy or replace: stderr names every such LXC, `release v0.2.0 is not applied: the plan shrinks the disk of module.lxc["web"]...; marked as failed`, and the tag is appended to `failed-versions` ([ADR-0041](0041-failed-versions-record.md)). A plan with both is refused once, naming both: `the plan destroys or replaces ... and shrinks the disk of ...` |

## Context

`disk` in `<domain>/lxc.yaml` sets the root disk size ([#81](https://github.com/JSisques/homelab/issues/81), [#102](https://github.com/JSisques/homelab/pull/102)). With `bpg/proxmox` 0.124.0 a smaller `disk` is planned as an update in place, not a replace, so the guard of ADR-0024 lets it through. Proxmox cannot shrink a disk, so `tofu apply` fails partway: other changes of the same release may already be applied, and the steps after the apply do not run.

## Reasoning

| Option | Verdict |
|--------|---------|
| Refuse the plan in the agent | **Chosen.** The guard already reads the plan, and nothing of the release is applied |
| A CI check against the previous `lxc.yaml` | CI does not know the deployed size: an LXC changed by hand, or a release that was never applied, would compare against the wrong value |
| Let `tofu apply` fail | A failed apply is retried on every run ([ADR-0042](0042-deploy-lock-and-apply-steps.md)), and it leaves the release half applied |
| Refuse any smaller attribute of any resource | Most smaller values, such as memory or cores, are applied in place without trouble |

## Consequences

- Shrinking the disk of an LXC needs the owner, as a destroy or replace does: the LXC is rebuilt or its data moved by hand, then a release the agent can apply cleanly is published.
- The guard knows one attribute of one resource type. A provider bump that renames `disk` or `size` would let a shrink through again, and the apply would fail as before.
