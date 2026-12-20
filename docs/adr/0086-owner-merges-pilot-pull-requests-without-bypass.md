---
title: "ADR-0086: The owner merges pull requests of the pilot repositories without bypassing rules, and a merge by anyone else is alerted"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0086: The owner merges pull requests of the pilot repositories without bypassing rules, and a merge by anyone else is alerted

- **Status:** Accepted
- **Date:** 2026-12-04
- **Amends:** [ADR-0066](0066-smith-credentials-and-pilot-branch-rulesets.md), on the ruleset of the pilot repositories

## Decision

The `smith: only the owner updates main` ruleset of `skills`, `portfolio` and `agent-radar` changes ([#235](https://github.com/JSisques/homelab/issues/235)):

| Rule | Setting |
|------|---------|
| Restrict updates | Removed |
| Require a pull request | Kept, with `0` approving reviews |
| Restrict deletions, block force pushes | Kept |
| Bypass list | Kept: only the `Repository admin` role, in `pull_request` mode |

The ruleset is updated in place, under the same name. The repositories' other rulesets and branch protection stay as they are.

Every merge to `main` of a pilot repository whose merger is not the owner sends a Telegram notification. The check runs neither in the smith LXC nor with smith's credentials, so a leaked credential cannot silence it.

## Context

- Under ADR-0066 every merge to `main` of a pilot repository needs an approving review and the bypass checkbox, smith's pull requests included. The owner reviews smith's pull requests anyway, and wants to merge them with "Squash and merge" alone.
- The work App needs `contents: write` to push its branches. GitHub has no permission that allows pushing a branch but not merging a pull request.
- The pilot repositories belong to a user, not an organization, so classic branch protection cannot restrict who pushes to `main`. Only a ruleset's `update` rule restricts it, and under that rule the owner changes `main` only as a bypass actor.

## Consequences

- The owner merges a pull request with one click, with no approval and no bypass.
- **Accepted risk:** a credential leaked from the smith LXC can approve and merge a pull request of its own into `main`. Required checks still apply, and the merge is alerted, but not prevented.
- A direct push to `main` stays blocked: every change still goes through a pull request.
- smith's daemon never merges; this does not change.
- Tags and releases the work App can create remain uncovered, as in ADR-0066.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Keep ADR-0066 as it is | Approval and bypass on every merge, the friction this ADR removes |
| A required `owner-gate` check that passes only when the owner applies a label | Keeps merges the owner's alone, but every merge still needs one more step than "Squash and merge" |
| Only drop the required approval, keeping `update` | Under the `update` rule the owner still merges only through the bypass |
| Detecting merges from smith's daemon | A leaked credential, or a compromised LXC, could silence its own alert |
