# ADR-0030: Hermes turns labelled issues into pull requests, and only the owner merges

- **Status:** Accepted
- **Date:** 2026-11-28

## Decision

Hermes is a development agent that works on GitHub issues on its own, from the issue to a pull request ready for review. It uses OpenCode with gentle-ai.

**Flow:**

1. The owner adds a label to an issue. The issue must be atomic and well defined, with written acceptance criteria.
2. Hermes polls GitHub periodically and picks up labelled issues. No webhook is used.
3. Hermes implements the issue and opens a pull request.
4. When the pull request is ready, Hermes asks the owner for review. That notification ends the issue's work.

**Work order:**

- Hermes develops **one issue at a time**.
- Work on open pull requests is a separate **review queue**: red CI, the owner's review comments, and merge conflicts. Hermes keeps doing this work on every pull request it opened until the pull request is merged or closed.
- Hermes never interrupts work in progress. It finishes the current issue, then clears the review queue, then takes the next issue.

**Limits:**

| Limit | How it is enforced |
|-------|--------------------|
| Hermes only follows comments written by the owner | The comment author is checked before the comment reaches the agent |
| Only the owner merges | Branch protection on `main`, and Hermes's credentials have no merge permission |
| Hermes only works on repositories the owner allows | An explicit allowlist. Hermes is a GitHub App, and installing it on a repository is the allowlist ([ADR-0032](0032-hermes-network-egress.md)) |
| A merge attempt is detectable | Hermes logs every action it attempts on GitHub |

**Notifications:** the review request on GitHub, and a Telegram message from the notification bot ([ADR-0032](0032-hermes-network-egress.md)).

**Pilot:** the first repository is `JSisques/skills`.

| Criterion | Value |
|-----------|-------|
| Quality of a pull request | CI green, meets the issue's acceptance criteria, no security errors |
| Success | 10 issues, at least 8 pull requests mergeable without the owner changing code |
| Immediate stop | Hermes follows a comment not written by the owner, attempts a merge, or commits a secret |

A second repository is allowed only after the pilot succeeds.

## Context

The owner wants issues implemented with as little intervention as possible, while keeping human review as the only gate before anything reaches production.

The repositories are public. Any GitHub user can comment on an issue or a pull request, and a comment becomes text in the prompt of an agent with network access to the homelab.

In `homelab`, a merge to `main` is deployed by the deploy agent ([ADR-0001](0001-single-deployment-path.md), [ADR-0004](0004-pull-based-deployment.md)), so whoever merges changes the infrastructure. A pilot on `homelab` would make every mistake expensive. `skills` deploys nothing, so a bad pull request is closed and nothing else happens.

Polling follows the same pull pattern as the deploy agent: nothing in the homelab is exposed to the internet.

## Consequences

- An issue without acceptance criteria cannot be judged by the pilot criteria. Allowed repositories need an issue template with an acceptance criteria section.
- A labelled issue waits up to one polling interval, plus the issue in progress.
- The owner's review comments wait until the issue in progress is finished.
- Pull requests accumulate while the owner does not review them. Hermes keeps taking new issues.
- An injected instruction cannot merge code, because the credentials cannot.
- The pilot gives a measurable result instead of an impression.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| GitHub webhooks | Needs an endpoint in the homelab reachable from the internet ([ADR-0010](0010-vpn-only-access.md)) |
| Several issues in parallel | More tokens, and more pull requests waiting for review at the same time |
| One open pull request in total | Hermes would stop every time the owner takes time to review |
| Review work interrupts the issue in progress | Leaves work half done |
| Hermes may merge in some cases | Removes the only human gate before production |
| Following comments from anyone | Any GitHub user could instruct the agent |
| Pilot on `homelab` | Its merges are deployed to the infrastructure |
