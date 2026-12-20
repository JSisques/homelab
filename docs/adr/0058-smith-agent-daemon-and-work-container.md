---
title: "ADR-0058: The issue-to-pull-request agent is smith, written in this repository, with a daemon and a disposable work container"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0058: The issue-to-pull-request agent is smith, written in this repository, with a daemon and a disposable work container

- **Status:** Accepted
- **Date:** 2026-11-30
- **Amends:** [ADR-0030](0030-hermes-issue-to-pull-request-agent.md), [ADR-0031](0031-hermes-engram-memory-scope.md), [ADR-0032](0032-hermes-network-egress.md), [ADR-0033](0033-hermes-models-and-budget.md) and [ADR-0035](0035-hermes-credentials.md), on the agent's name, its code, how it splits its credentials, and the pilot repositories

## Decision

**Rename.** The agent those ADRs call Hermes is now `smith`:

| What | Was | Now |
|------|-----|-----|
| Labels | `hermes`, `hermes:working`, `hermes:blocked` | `smith`, `smith:working`, `smith:blocked` |
| Issue form | `.github/ISSUE_TEMPLATE/hermes.yml` | `.github/ISSUE_TEMPLATE/smith.yml` |
| Engram `topic_key` prefix | `hermes/` | `smith/` |
| GitHub Apps | Hermes work app, Hermes notify app | smith work app, smith notify app |
| Notification bot | Hermes's notification bot | smith's notification bot |
| LXC and its inventory host | `hermes` | `smith` |

The name Hermes is kept for a future personal assistant based on Nous Research Hermes Agent. It runs in an LXC of its own, **never in the `smith` LXC**: an agent must not hold private data and read public text at the same time.

**Code.** smith is Python in this repository, installed like the deploy agent ([ADR-0020](0020-deploy-agent-in-python.md), [ADR-0045](0045-agent-installed-by-ansible-runs-from-its-clone.md)). Its work app is never installed on `homelab` ([ADR-0032](0032-hermes-network-egress.md)), so smith cannot change its own filters.

**Two parts,** both in the `smith` LXC:

| Part | Lifetime | Does | Holds |
|------|----------|------|-------|
| Daemon | Long-running | Polls GitHub and applies every rule of [ADR-0030](0030-hermes-issue-to-pull-request-agent.md). Clones, pushes, opens pull requests, and notifies | Private keys of the work and notify GitHub Apps, the notification bot token |
| Work container | Disposable, one per run | Runs OpenCode with gentle-ai and the tests, on the clone the daemon prepared | OpenCode Go key, Claude Code token, Engram managed token |

The work container never receives a GitHub or Telegram credential, so nothing it runs can push, open a pull request, apply a label, or message the owner.

**Pilot:** three repositories, `JSisques/skills`, `JSisques/portfolio` and `JSisques/agent-radar`. The criteria of [ADR-0030](0030-hermes-issue-to-pull-request-agent.md) are unchanged: 10 issues across the pilot repositories, at least 8 pull requests mergeable without the owner changing code.

Everything else in ADR-0030, ADR-0031, ADR-0032, ADR-0033 and ADR-0035 stands, with the new names.

## Context

**Why not Hermes Agent for smith.** Every step except implementing is a rule: who applied the label, the issue sections, later edits, the comment author, CI attempts, notifications ([ADR-0030](0030-hermes-issue-to-pull-request-agent.md)). Rules are deterministic code. Hermes Agent's own model would have no work, and it brings:

- A chat gateway that accepts orders, a new way to instruct the agent besides the owner's label and comments.
- A model fallback, which conflicts with never switching model mid-issue ([ADR-0033](0033-hermes-models-and-budget.md)).

**Why two parts.** A pull request's code and the text of public issues reach the model and the tests. Whatever runs them can be instructed by that text. Keeping the GitHub and Telegram credentials in a process that runs neither the model nor the tests limits what an injected instruction can use.

**`agent-radar`**, checked on 2026-11-30 in its workflows:

| What a merge to `main` does | What publishes | CI |
|-----------------------------|----------------|----|
| release-please opens a release pull request | Merging the release pull request publishes `opencode-agent-radar` to npm, through trusted publishing | Runs on `pull_request` with `contents: read` and no secrets. There are no environments |

## Consequences

- The name Hermes stays free for the personal assistant, and the docs no longer confuse the two.
- smith's rules are reviewed and deployed like any other code in `homelab`, and smith cannot push to it.
- smith is code the owner writes and maintains, not a configured product.
- A run starts from a clean container, so nothing a previous run left behind reaches the next one.
- **Accepted risk:** code from a pull request runs in the work container next to the owner's Claude subscription token, and `api.anthropic.com` is allowed ([ADR-0032](0032-hermes-network-egress.md)). It can use the account even if it cannot send the token elsewhere. The owner accepts it for the pilot.
- The `.env` keys are declared under the `smith` inventory host ([ADR-0034](0034-per-lxc-secrets.md)). The daemon passes the three work container keys to each run, and keeps the others.
- `agent-radar` needs no preparation before the pilot: its CI holds no secrets and there is no environment to protect. Like `skills`, reviewing one of its pull requests is reviewing something other people's agents install.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Hermes Agent for smith | Its model would have no work, its chat gateway accepts orders, and its model fallback conflicts with ADR-0033 |
| Keeping the name Hermes | It belongs to the future personal assistant |
| The personal assistant in the `smith` LXC | One agent would hold private data and read public text |
| One process with every credential | Code from a pull request would run next to the GitHub App keys and the Telegram token |
| A work container kept between runs | One run could leave files or processes for the next |
| A pay-per-use Claude API key in the work container | Variable cost ([ADR-0033](0033-hermes-models-and-budget.md)). It is the way out if the accepted risk becomes too much |
