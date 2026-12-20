---
title: "ADR-0078: A tool joins the smith work container only if it runs inside it and sends nothing out; language servers and a local Playwright are the first"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0078: A tool joins the smith work container only if it runs inside it and sends nothing out; language servers and a local Playwright are the first

- **Status:** Accepted. Amends [ADR-0069](0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md). Amended by [ADR-0090](0090-smith-checks-types-with-the-repository-commands-not-language-servers.md): no language servers, since OpenCode 2 runs none. Amended by [ADR-0091](0091-playwright-in-the-smith-work-container.md): Playwright is in the work container image, not a second one
- **Date:** 2026-12-03

## Decision

**The rule for any tool.** The work container runs the model and the tests of pull requests, and holds the Claude token ([ADR-0058](0058-smith-agent-daemon-and-work-container.md)). A tool, MCP server or otherwise, joins it only if it:

- runs inside the container, never as a remote server
- needs no new credential
- downloads nothing at run time: the container reaches the internet only through the egress proxy and its allowlist ([ADR-0032](0032-hermes-network-egress.md))
- sends no free text to a host outside the container, the reason Context7 is left out (ADR-0069)

**The first two tools.**

| Tool | What smith gets | Conditions | Issue |
|------|-----------------|-----------|-------|
| OpenCode's language servers, for TypeScript and Python | Diagnostics, definitions and references while it edits | Installed in the image and pinned; OpenCode's own download off | [#223](https://github.com/JSisques/homelab/issues/223) |
| The Playwright MCP server, with a headless browser | Opening the app of a pull request, clicking through it, screenshots | The browser opens only the container's own servers (`localhost` and the ports a run starts); the size it adds is weighed against [ADR-0077](0077-smith-work-container-image-holds-only-what-it-runs.md), which may put it in a second image | [#224](https://github.com/JSisques/homelab/issues/224) |

The `smith work container` CI check lists the exact MCP servers it expects, so a server added without this ADR's conditions fails it.

## Context

The owner wants smith to have tools useful for development. Today it has two MCP servers, Engram and CodeGraph, both local (ADR-0069). Of the candidates weighed on 2026-12-03, the owner chose the language servers and Playwright.

## Consequences

- smith sees a type error before the pull request's CI, and can check a UI change itself.
- Each tool makes the image larger; Playwright's browser most of all.
- A tool that needs the network to work, such as a documentation server on the internet, stays out until it can run offline.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Context7, or a fetch or web MCP server | Sends free text out: it could carry the Claude token out of the container (ADR-0069) |
| The GitHub MCP server | Needs a GitHub credential in the container, which never holds one; the daemon writes to GitHub |
| An offline documentation server | Its choice of documents and its size were not worth it yet; it can follow this rule later |
| A sequential-thinking MCP server | Little gain over the model's own reasoning |
