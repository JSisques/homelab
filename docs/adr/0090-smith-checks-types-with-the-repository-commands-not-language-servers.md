---
title: "ADR-0090: smith checks types with the repository's own commands, not with language servers"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0090: smith checks types with the repository's own commands, not with language servers

- **Status:** Accepted. Amends [ADR-0078](0078-tools-of-the-smith-work-container.md) and [ADR-0069](0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)
- **Date:** 2026-12-11

## Decision

The smith work container gets no language servers. ADR-0078 chose OpenCode's language servers as the first tool of the work container ([#223](https://github.com/JSisques/homelab/issues/223)); that row is withdrawn.

Instead, smith's [`AGENTS.md`](../../ai/smith/work-container/AGENTS.md) tells the model to run the repository's own typecheck, lint and test commands before it finishes, and to fix what they report. A type error then shows up in the run, before the pull request's CI, which was the goal of #223.

`opencode.json` sets no `lsp`, and the image installs no language server.

## Context

The work container runs OpenCode 2 (ADR-0069). OpenCode's guide to migrating from V1 says: "V2 accepts and preserves lsp configuration, but it does not run language servers, expose LSP tools, or produce LSP diagnostics. Replace workflows that depend on those capabilities with the project's lint, typecheck, or compiler commands." ([Migrate from V1](https://opencode.ai/docs/migrate-v1/), read on 2026-12-11). ADR-0078 relied on OpenCode V1's documentation of language servers.

The pilot repositories, read on 2026-12-11 from GitHub's languages API, hold no Python: `agent-radar` is TypeScript, `portfolio` TypeScript and Astro, `skills` JavaScript.

## Consequences

- The image does not grow, and nothing new needs pinning or updating.
- smith sees a type error only when it runs the command, not while it edits, and only in a repository that has one.
- The rule for any tool of ADR-0078 stays. Language servers can come back in a new ADR when OpenCode V2 runs them.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Language servers in the image, configured in `opencode.json` | OpenCode 2 keeps the configuration and runs none of them |
| A local MCP server that bridges to a language server, such as `typescript-language-server` behind an MCP bridge | A third MCP server and two more pinned packages for diagnostics the repository's `tsc` already gives |
| The language servers of Claude Code's plugins, run through the `claude-agent` provider | Unverified that OpenCode's provider loads Claude Code's plugins; not worth the image's size until it is |
