---
title: "ADR-0077: The smith work container image holds only what it runs, below a size CI enforces"
owner: TBD
sources:
  - TBD
verified: 7ce0f88
status: current
---
# ADR-0077: The smith work container image holds only what it runs, below a size CI enforces

- **Status:** Accepted. Amends [ADR-0067](0067-smith-work-container-image-built-by-ci-on-ghcr.md). Amended by [ADR-0091](0091-playwright-in-the-smith-work-container.md): the limit is 2 GB
- **Date:** 2026-12-03

## Decision

The image of [`ai/smith/work-container/`](../../ai/smith/work-container/) holds only the files its tools run on Debian x64 with glibc, and stays below 1.5 GB uncompressed.

| Rule | Issue |
|------|-------|
| One build of OpenCode: `@opencode/cli-linux-x64`, not its baseline and musl variants | [#217](https://github.com/JSisques/homelab/issues/217) |
| Claude Code and CodeGraph keep only the binaries and native modules they load; where nothing can go, the issue says so and closes | [#218](https://github.com/JSisques/homelab/issues/218), [#219](https://github.com/JSisques/homelab/issues/219) |
| pnpm comes from the `corepack` of the Node base image, not a global npm install, with no download at run time | [#220](https://github.com/JSisques/homelab/issues/220) |
| The `smith` LXC keeps only the image tag its daemon runs; older tags are removed, never during a run | [#221](https://github.com/JSisques/homelab/issues/221) |
| The `smith work container` CI check fails, naming the size and the limit, when the image is larger than its limit | [#222](https://github.com/JSisques/homelab/issues/222) |

Amended by [#220](https://github.com/JSisques/homelab/issues/220): only the pinned pnpm runs with no download. A clone whose `packageManager` asks for another version downloads it at run time through the egress proxy, as `registry.npmjs.org` is already allowed, and with no network fails naming it. corepack saves no space: pnpm 12 runs a native binary of 59 MB, which the image keeps in corepack's cache.

Amended by [ADR-0091](0091-playwright-in-the-smith-work-container.md): the limit rises to 2 GB for Playwright's browser, which adds 534 MB to an image of 1,424 MB, measured with `du -sxm /` in a container of it.

Every version stays pinned and read by Renovate. How each rule is done is decided in the PR of its issue, and written in the docs of the image; a choice that changes this ADR amends it.

## Context

The image is 3.37 GB uncompressed, measured on the `smith` LXC on 2026-12-03 for tag `67c4967d`. Its global npm install is 1.91 GB of it: `@opencode/cli` is 1.1 GB because npm installs four Linux x64 builds of about 270 MB, `@anthropic-ai/claude-code` 396 MB, `@colbymchenry/codegraph` 301 MB and `pnpm` 65 MB. Each release that changes the image leaves another 3.4 GB tag on the LXC's 32 GB disk, and the first run after it pulls the whole image.

## Consequences

- The first run after a release starts sooner, and the LXC's disk no longer fills with old tags.
- A tool that needs a build or a file the image dropped fails in CI's run of `gentle-orchestrator`, not on the server.
- Tools added later ([ADR-0078](0078-tools-of-the-smith-work-container.md)) count against the limit, which is raised only in a PR that says why.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Keeping the image as it is | 2 GB of builds that never run, pulled on every release |
| A distroless or Alpine base | Claude Code and OpenCode ship glibc builds; Alpine would need the musl ones and a different Node |
| Removing old images by hand | Forgotten until `FilesystemAlmostFull` fires |
