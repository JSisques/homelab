---
title: "ADR-0033: Hermes runs on fixed-cost subscriptions, with Opus only for orchestration and verification"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0033: Hermes runs on fixed-cost subscriptions, with Opus only for orchestration and verification

- **Status:** Accepted. Amended by [ADR-0058](0058-smith-agent-daemon-and-work-container.md): the Claude Code token lives only in the disposable work container. Amended by [ADR-0069](0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md): there is no OpenCode Go subscription, and every agent runs on Claude, Opus or Sonnet
- **Date:** 2026-11-28

## Decision

Hermes uses **fixed-cost subscriptions**, not pay-per-use APIs.

| Work | Model | Access |
|------|-------|--------|
| gentle-ai orchestrator and verification | Claude Opus | The unmodified Claude Code binary (`claude -p`), launched by OpenCode, signed in with the owner's Claude subscription |
| Everything else: exploration, implementation, tests | Open models | OpenCode Go subscription |

**Budget rules:**

| Situation | What Hermes does |
|-----------|------------------|
| CI stays red | At most **3 attempts** per pull request. Each push that runs CI is one attempt. After the third failure, Hermes comments on the pull request explaining where it got stuck, leaves it open, and notifies the owner. The pull request moves again only when the owner comments |
| A subscription runs out of quota mid-issue | Hermes stops, notifies the owner, and resumes when the quota renews. It **never switches model** |
| Claude quota use | No cap during the pilot. Hermes logs the Claude quota each issue uses. A cap is decided with that data if Hermes takes the margin the owner needs |

A pull request where Hermes gave up counts as not mergeable without the owner changing code, for the pilot criteria ([ADR-0030](0030-hermes-issue-to-pull-request-agent.md)).

## Context

The owner prefers a predictable monthly cost. With subscriptions, the budget is quota, not money: a pull request looping on red CI uses quota that every other issue needs.

The Claude subscription is the same one the owner uses on their PC, where the gentle-ai orchestrator runs on Opus. Limiting Hermes's Claude use to orchestration and verification keeps most of the work off that subscription.

Switching model mid-issue would change the quality of a pull request halfway through and make the pilot results hard to read.

**Claude subscription terms**, checked on 2026-11-28 in [Claude Code legal and compliance](https://code.claude.com/docs/en/legal-and-compliance):

- Using subscription credentials inside a third-party tool is not allowed. OpenCode removed that support in February 2026. Hermes therefore launches the Claude Code binary instead of giving OpenCode a Claude login.
- Signing in to "the unmodified Claude Code binary" with one's own subscription is allowed.
- Subscription limits "assume ordinary, individual usage", and products or services are expected to use API keys.
- Unattended, headless use launched by another tool is not addressed.

## Consequences

- The monthly cost is fixed: the OpenCode Go plan plus the Claude subscription the owner already pays.
- **The owner accepts a gray zone**: unattended use of the Claude subscription is neither explicitly allowed nor prohibited. The risk is the owner's personal Claude account.
- The owner's Claude session is stored in the Hermes LXC. If an injected instruction reads it, it gets the owner's account, not a Hermes token. Only the egress allowlist ([ADR-0032](0032-hermes-network-egress.md)) stops it from leaving.
- Work stalls when a quota runs out, until it renews.
- A pull request stuck on red CI costs at most three attempts.
- Hermes can still use up the Claude quota the owner needs on their PC during the pilot. The quota log shows whether a cap is needed.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Claude API key, pay per use | Variable cost. It would avoid the gray zone and keep the owner's account out of the Hermes LXC |
| OpenCode logged in with the Claude subscription | Not allowed by Anthropic's terms |
| Switching to another model when a quota runs out | Changes the quality of a pull request halfway through |
| Unlimited CI attempts | A loop would use quota every other issue needs |
| Closing the pull request after the last attempt | The work done and the explanation of where it got stuck would be lost |
| A Claude quota cap set before the pilot | No data to choose the value |
| Cursor | Not evaluated: its terms for unattended use were not checked |
