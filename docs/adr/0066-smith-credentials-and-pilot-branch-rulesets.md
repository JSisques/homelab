---
title: "ADR-0066: smith's credentials are SMITH_ keys, and only the owner updates `main` of the pilot repositories"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0066: smith's credentials are SMITH_ keys, and only the owner updates `main` of the pilot repositories

- **Status:** Accepted. Amended by [ADR-0069](0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md): `SMITH_OPENCODE_API_KEY` is dropped, so smith has five keys. Amended by [ADR-0086](0086-owner-merges-pilot-pull-requests-without-bypass.md): the ruleset no longer restricts updates nor requires an approval
- **Date:** 2026-12-01
- **Builds:** [ADR-0035](0035-hermes-credentials.md) and [ADR-0058](0058-smith-agent-daemon-and-work-container.md), on the names of smith's keys, how a private key fits the `.env`, and how the pilot repositories stop smith's apps from changing `main`

## Decision

**Keys.** smith's credentials are six `.env` keys. Each is declared only by the `smith` inventory host ([ADR-0034](0034-per-lxc-secrets.md)), and only once it exists:

| Key | Credential | Held by ([ADR-0058](0058-smith-agent-daemon-and-work-container.md)) |
|-----|------------|------------------|
| `SMITH_WORK_APP_PRIVATE_KEY` | Private key of the `jsisques-smith` GitHub App, the work app | Daemon |
| `SMITH_NOTIFY_APP_PRIVATE_KEY` | Private key of the `jsisques-smith-notify` GitHub App | Daemon |
| `SMITH_TELEGRAM_BOT_TOKEN` | smith's notification bot | Daemon |
| `SMITH_ENGRAM_TOKEN` | smith's Engram Cloud managed token | Work container |
| `SMITH_OPENCODE_API_KEY` | OpenCode Go service account key. Not declared yet: the owner has no OpenCode Go account, and a declared key left empty stops the deploy | Work container |
| `SMITH_CLAUDE_CODE_OAUTH_TOKEN` | Token of `claude setup-token` | Work container |

- **The `SMITH_` prefix** marks them. The `smith_lxc` run of the `OpenTofu` check fails if `smith` stops declaring exactly the declared keys, or another LXC declares a `SMITH_` key.
- **A private key is stored base64-encoded on one line:** `base64 -w0 <file>.pem`. smith's daemon decodes it.

**Pilot repositories.** `main` of `skills`, `portfolio` and `agent-radar` gets one more ruleset, the same in the three:

| Rule | Setting |
|------|---------|
| Restrict updates | On: only a bypass actor changes `main`, a merge included |
| Require a pull request | 1 approving review, stale approvals dismissed on push |
| Restrict deletions, block force pushes | On |
| Bypass list | Only the `Repository admin` role, in `pull_request` mode: the owner merges through a pull request, and never pushes directly |

Neither GitHub App is in the bypass list, and neither has the `administration` permission, so neither can change the ruleset. The repositories' existing rulesets and branch protection stay as they are.

## Context

- **A `.env` value is one line.** The deploy agent reads `KEY=VALUE` lines ([`config.py`](../../control/agent/src/deploy_agent/config.py)), and [`platform/services.yaml`](../../platform/services.yaml) writes each secret as one line of `/opt/services/.secrets`. GitHub downloads an App's private key as a multi-line PEM file.
- **A required review alone does not stop the work app from merging.** It has `contents: write` and `pull_requests: write`, so once the owner approves a pull request it can merge it, and it can approve a pull request someone else opened. The issue asks that it cannot merge any pull request, so `main` takes only updates from a bypass actor.
- **The owner is the only maintainer.** A pull request author cannot approve their own pull request, so without a bypass the owner could never merge their own pull requests.
- Checked on 2026-12-01 through the GitHub API: all three are public. `skills` has classic branch protection with required checks and `0` required approvals; `portfolio` has a `protect-main` ruleset with `0` required approvals and no bypass actors; `agent-radar` has only a ruleset requiring its `check`.

## Consequences

- Every merge to `main` of a pilot repository is the owner's, through the bypass of this ruleset. The merge box asks to bypass the rules every time, smith's pull requests included.
- The existing rulesets and protections still apply to the owner: required checks keep blocking a merge.
- A credential leaked from the `smith` LXC can push branches and open pull requests, but cannot change `main`.
- **Not covered:** the work app's `contents: write` can also create tags and releases. A release in `agent-radar` publishes to npm, and a `v*` tag in `portfolio` deploys. `portfolio` already restricts `v*` tags to the owner; the other two do not. Left for a follow-up issue.
- The keys must be set in the `.env` before the release that declares them is deployed: [`platform/services.yaml`](../../platform/services.yaml) refuses an LXC whose declared secrets are empty.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| The PEM file with its line breaks in the `.env` | The deploy agent and the `.secrets` file read one line per key |
| The PEM with `\n` escapes | One more encoding to undo by hand, and easy to break when pasting |
| Only a required review, without restricting updates | The work app could merge any pull request the owner has approved |
| Required review from a code owner | Stops the app approving others' pull requests, but not merging one the owner approved, and needs a `CODEOWNERS` in each repository |
| No bypass actor | The owner could never merge their own pull requests |
| The `Repository admin` role in `always` mode | The owner could push to `main` directly, skipping the pull request |
