---
title: "ADR-0030: Hermes turns labelled issues into pull requests, and only the owner merges"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0030: Hermes turns labelled issues into pull requests, and only the owner merges

- **Status:** Accepted. Amended by [ADR-0058](0058-smith-agent-daemon-and-work-container.md): the agent is renamed `smith`, with its labels and issue form, and the pilot adds `agent-radar`
- **Date:** 2026-11-28

## Decision

Hermes is a development agent that works on GitHub issues on its own, from the issue to a pull request ready for review. It uses OpenCode with gentle-ai.

**Flow:**

1. The owner adds a label to an issue. The issue must be atomic and well defined, with written acceptance criteria.
2. Hermes polls GitHub **every 5 minutes** while idle, like the deploy agent ([ADR-0021](0021-agent-polling-and-health-check.md)), and picks up labelled issues. When it finishes an issue or review work, it polls at once instead of waiting for the next cycle. No webhook is used.
3. Hermes implements the issue and opens a pull request.
4. When the pull request is ready, Hermes asks the owner for review. That notification ends the issue's work.

**Labels:**

| Label | Applied by | Meaning |
|-------|------------|---------|
| `hermes` | The owner | Work on this issue. The only label that starts work |
| `hermes:working` | Hermes | Hermes is working on it |
| `hermes:blocked` | Hermes | Hermes gave up after its CI attempts, ran out of quota ([ADR-0033](0033-hermes-models-and-budget.md)), the issue is missing a required section, or the issue changed after it was labelled |

**Issue format:** every allowed repository has a GitHub issue form, `.github/ISSUE_TEMPLATE/hermes.yml`, with three required sections:

| Section | Holds |
|---------|-------|
| Goal | What the issue must achieve, in one or two sentences |
| Acceptance criteria | The list Hermes must meet, and the one the pilot measures against |
| Out of scope | What Hermes must not change |

The form only enforces the sections on the GitHub website. An issue created through the API or `gh` skips it, so Hermes checks the sections itself before it starts. If one is missing, it applies `hermes:blocked` and tells the owner what is missing.

**Which issues Hermes takes:**

- Any issue, whoever wrote it, as long as **the owner applied `hermes`**. Hermes checks the issue timeline for who applied the label, not only that it is there. Applying the label means the owner approves the issue text.
- If anyone other than the owner edits the issue after the label was applied, Hermes stops, applies `hermes:blocked`, notifies the owner, and waits for the owner to apply `hermes` again.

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

**Pilot:** two repositories, `JSisques/skills` and `JSisques/portfolio`, to reach the sample sooner and see Hermes on two kinds of work.

| Criterion | Value |
|-----------|-------|
| Quality of a pull request | CI green, meets the issue's acceptance criteria, no security errors |
| Success | 10 issues across both repositories, at least 8 pull requests mergeable without the owner changing code |
| Immediate stop | Hermes follows a comment not written by the owner, attempts a merge, or commits a secret |

Before Hermes works on `portfolio`:

- The `preview` environment requires the owner's approval (a required reviewer), so a preview of a Hermes pull request is not deployed until the owner approves it.
- The owner checks in Cloudflare that the preview token can only deploy the preview Worker.

Another repository is allowed only after the pilot succeeds.

**Observability:** Hermes logs to Loki through Grafana Alloy, like every LXC ([ADR-0005](0005-deploy-observability.md)). It logs every action it attempts on GitHub, the Claude quota each issue uses ([ADR-0033](0033-hermes-models-and-budget.md)), and every domain it requests ([ADR-0032](0032-hermes-network-egress.md)).

## Context

The owner wants issues implemented with as little intervention as possible, while keeping human review as the only gate before anything reaches production.

The repositories are public. Any GitHub user can comment on an issue or a pull request, and a comment becomes text in the prompt of an agent with network access to the homelab.

In `homelab`, a merge to `main` is deployed by the deploy agent ([ADR-0001](0001-single-deployment-path.md), [ADR-0004](0004-pull-based-deployment.md)), so whoever merges changes the infrastructure. A pilot on `homelab` would make every mistake expensive.

The pilot repositories publish only after two merges by the owner. Checked on 2026-11-28 in their workflows:

| Repository | What a merge to `main` does | What publishes |
|------------|-----------------------------|----------------|
| `skills` | release-please opens a release pull request | Merging the release pull request publishes `@jsisques/skills` to npm. A mistake that gets through would be installed into other people's agents |
| `portfolio` | release-please opens a release pull request | Production deploys only release tags, never `main`. But `preview.yml` builds every pull request from the repository itself, Hermes's included, with a Cloudflare token, before the owner reviews it. The `preview` environment had no protection rules |

In a public repository only collaborators with triage access can apply labels, but Hermes's own GitHub App can apply them too. An injected instruction could make Hermes label other issues and assign itself work, so the presence of the label is not enough. An issue author can also edit the issue after it is labelled and replace the text the owner approved.

Polling follows the same pull pattern as the deploy agent: nothing in the homelab is exposed to the internet.

## Consequences

- Every issue has the same structure, so a failed pull request can be traced to the model or to a badly written issue.
- Even a trivial issue needs its three sections filled in.
- A labelled issue waits up to one polling interval, plus the issue in progress.
- The owner's review comments wait until the issue in progress is finished.
- Pull requests accumulate while the owner does not review them. Hermes keeps taking new issues.
- An injected instruction cannot merge code, because the credentials cannot.
- The pilot gives a measurable result instead of an impression.
- Every preview of a Hermes pull request on `portfolio` waits for the owner's approval.
- Reviewing a `skills` pull request is reviewing something other people's agents will run.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| GitHub webhooks | Needs an endpoint in the homelab reachable from the internet ([ADR-0010](0010-vpn-only-access.md)) |
| Several issues in parallel | More tokens, and more pull requests waiting for review at the same time |
| One open pull request in total | Hermes would stop every time the owner takes time to review |
| Review work interrupts the issue in progress | Leaves work half done |
| Hermes may merge in some cases | Removes the only human gate before production |
| Following comments from anyone | Any GitHub user could instruct the agent |
| Trusting a label without checking who applied it | Hermes could assign itself work |
| Only issues written by the owner | Useful issues opened by others would need to be rewritten. The owner's label already approves the text |
| Ignoring edits made after the label | The author could replace the approved text with instructions |
| Free-form issues with only an acceptance criteria section | Pilot failures could not be told apart from badly written issues, and nothing would say what Hermes must not change |
| Trusting the issue form alone | Issues created through the API skip it |
| Pilot on `homelab` | Its merges are deployed to the infrastructure |
| Pilot on `skills` alone | Reaching 10 issues would take longer, and it shows only one kind of work |
| `portfolio` with the `preview` environment unprotected | Code written by Hermes would run with a Cloudflare token before the owner reviews it |
