---
title: "ADR-0067: The smith work container image is built by CI, published to GHCR, and tagged with the Git tree of its folder"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0067: The smith work container image is built by CI, published to GHCR, and tagged with the Git tree of its folder

- **Status:** Accepted. Amended by [ADR-0069](0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md): OpenCode 2 from `@opencode/cli`, gentle-ai and CodeGraph in the image, and no `OPENCODE_API_KEY`. Amended by [ADR-0073](0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md): GHCR leaves the permanent list, and only the Docker daemon reaches it. Amended by [ADR-0077](0077-smith-work-container-image-holds-only-what-it-runs.md): the image holds only what it runs, below a size CI enforces
- **Date:** 2026-12-01

## Decision

**Image.** [`ai/smith/work-container/`](../../ai/smith/work-container/) builds the work container of [ADR-0058](0058-smith-agent-daemon-and-work-container.md):

| What | How |
|------|-----|
| Base | `node:24-trixie-slim`, pinned by version and digest |
| pnpm, OpenCode, Claude Code | npm packages `pnpm`, `opencode-ai` and `@anthropic-ai/claude-code`, one `ARG` each with its exact version |
| Engram | The static `engram` binary, copied from `ghcr.io/gentleman-programming/engram`, pinned by version and digest |
| Other packages | `git` and `ripgrep` from Debian, so OpenCode never downloads its own `rg` |
| User | `node`, UID `1000`. The clone is mounted at `/workspace` |

gentle-ai is installed on top of it in [#157](https://github.com/JSisques/homelab/issues/157).

**Credentials, at run time only.** The image holds no credential. The daemon passes three variables with `docker run -e`, under the names the tools read, from the `SMITH_` keys of [ADR-0066](0066-smith-credentials-and-pilot-branch-rulesets.md):

| In the container | From | Read by |
|------------------|------|---------|
| `OPENCODE_API_KEY` | `SMITH_OPENCODE_API_KEY` | OpenCode, for `opencode-go/<model>` ([ADR-0035](0035-hermes-credentials.md)) |
| `CLAUDE_CODE_OAUTH_TOKEN` | `SMITH_CLAUDE_CODE_OAUTH_TOKEN` | Claude Code ([ADR-0035](0035-hermes-credentials.md)) |
| `ENGRAM_CLOUD_TOKEN` | `SMITH_ENGRAM_TOKEN` | Engram's autosync |

No GitHub or Telegram credential is ever passed. The daemon also sets `ENGRAM_PROJECT`, the Engram project of the run, one of those granted to smith.

**Engram.** OpenCode (`~/.config/opencode/opencode.json`) and Claude Code (`~/.claude.json`) start `engram mcp`. The image sets `ENGRAM_CLOUD_SERVER=https://engram.homelab.jsisques.net` and `ENGRAM_CLOUD_AUTOSYNC=1`, so the MCP server's autosync pushes every memory through `POST /sync/mutations/push` ([ADR-0031](0031-hermes-engram-memory-scope.md)). The entrypoint enrolls `ENGRAM_PROJECT`, since autosync replicates only enrolled projects. After the command, it runs `engram serve` until autosync's first cycle ends, which pushes what the run saved, for up to 2 minutes, and says on stderr when the memories could not be pushed. Nothing runs `engram sync --cloud`, which also pushes through `POST /sync/push`. `AGENTS.md`, copied as OpenCode's global rules and as Claude Code's `CLAUDE.md`, tells the model to start every `topic_key` with `smith/`.

**Built by CI, published to GHCR.**

| Workflow | When | Does |
|----------|------|------|
| `CI`, job `smith work container` | Every pull request and push to `main` | Lints the Dockerfile, builds it, and checks the versions and that no GitHub credential is in the image ([repository.md](../operations/repository.md#ci-checks)) |
| `CI`, job `Engram config` | The same | Saves a memory through `engram mcp` in the container, against the Engram Cloud of the job |
| `smith work container image` | Push to `main` that changes the folder, or by hand on `main` | Pushes `ghcr.io/jsisques/smith-work-container:<tag>` with `GITHUB_TOKEN` |

**The tag is the Git tree of the folder**, `git rev-parse HEAD:ai/smith/work-container`. The same files give the same tag, so the smith LXC finds the image that matches the commit it was deployed from, with no registry lookup and no file written back to the repository. A tag that exists is never pushed again, so it always names the same image.

**The smith LXC pulls it through the egress proxy.** `ghcr.io` and `pkg-containers.githubusercontent.com`, where GHCR redirects layer downloads, join the permanent allowlist ([network.md](../security/threat-model.md#allowlists)). [ADR-0073](0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md) moves them to a port of the proxy that only the LXC's Docker daemon reaches.

**Renovate** updates both `FROM` images through its `dockerfile` manager, and the three npm `ARG`s through the `customManagers:dockerfileVersions` preset, which reads the `# renovate:` comment above each one. Both are titled `fix(deps)`, or `feat(deps)!` for a major, like everything that runs on the server ([ADR-0029](0029-renovate-app-and-commit-types.md)).

## Context

[#151](https://github.com/JSisques/homelab/issues/151) left the build location open: CI to a registry, or on the LXC through the proxy. The owner chose CI on 2026-12-01.

Checked on 2026-12-01, with Engram `3.7.2` ([`DOCS.md`](https://github.com/Gentleman-Programming/engram/blob/v3.7.2/DOCS.md), *Cloud Autosync*) and in this repository's CI job:

- Autosync runs inside `engram mcp` and `engram serve` when `ENGRAM_CLOUD_AUTOSYNC` is exactly `1` and `ENGRAM_CLOUD_TOKEN` and `ENGRAM_CLOUD_SERVER` are set, and uses the mutation endpoints. It replicates only enrolled projects.
- A `mem_save` through `engram mcp` in the container, with smith's managed token and `ENGRAM_PROJECT=skills`, reaches Engram Cloud as a row of `cloud_mutations` in `skills`, and is materialized as a chunk with `created_by = smith`. With `ENGRAM_PROJECT=homelab`, the server logs `project authorization denied: project="homelab" ... reason=project_forbidden` and stores nothing. Without the enrollment, nothing reaches the server.
- Autosync neither pushes when it stops nor runs a cycle when it starts: the first comes with its 30-second poll (`internal/cloud/autosync/manager.go`). A memory saved by `engram mcp` 15 seconds before it ends never reaches the server. Waiting for the first cycle of an `engram serve` started after the command pushes it, and the local `GET /sync/status` reports the end of that cycle: `healthy`, or `degraded` with a `reason_code` such as `policy_forbidden`.
- `engram sync --cloud --project skills` pushes the mutations, and also a chunk through `POST /sync/push`, stored with the author the client sends (the instance ID), not `smith`.
- GHCR answers a layer download with `307` to `pkg-containers.githubusercontent.com`.
- The `ghcr.io/gentleman-programming/engram` image is Alpine, and its binary is static, so it runs on Debian unchanged.

The repository is public, so the package can be public, and the LXC pulls it without a GitHub credential. The image holds nothing secret.

## Consequences

- The LXC builds nothing, so it needs neither Docker Hub nor npm to get the image, only GHCR.
- Every pull request that changes the image is built and checked before merge. A merge publishes the image before the release that uses it is deployed.
- The first push creates the package. If GitHub makes it private, the owner makes it public once, in the package settings: the LXC has no GitHub credential to pull a private one.
- The Debian packages follow the base image's Debian release, not a pin. A tree that does not change is not rebuilt, so its image keeps the packages it was built with.
- The `smith/` prefix is still a convention the model follows ([ADR-0031](0031-hermes-engram-memory-scope.md)). The server's attribution to smith does not depend on it.
- A memory saved without `ENGRAM_PROJECT` stays in the container and is lost with it.
- Every run with `ENGRAM_PROJECT` lasts about 30 seconds longer, while the entrypoint waits for autosync, and up to 2 minutes while Engram Cloud cannot be reached. A refused project or token ends the wait at once. The entrypoint is PID 1 and does not forward signals, so `docker stop` ends the run after its grace period.
- How the daemon runs the container (mounts, limits, the tag it computes) is [#153](https://github.com/JSisques/homelab/issues/153).
- `opencode run` answering with a real OpenCode Go key is still open ([#139](https://github.com/JSisques/homelab/issues/139)). It is checked after the deploy, once the account exists.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Building on the smith LXC | Two cores for every Renovate update, Docker Hub and npm needed at build time, and CI would still have to build the image to check it |
| A moving tag such as `latest` or `main` | The LXC could not tell which image matches its commit, and a tag could change under a running deploy |
| The release version as tag | The image is pushed on merge, before release-please tags the release, and a release that does not change the image would need a new one |
| The installers `curl ... \| bash` of OpenCode and Claude Code | Renovate cannot read their versions, and they need more domains |
| `engram sync --cloud` from the entrypoint | It pushes through `POST /sync/push`, whose author the client sets ([ADR-0031](0031-hermes-engram-memory-scope.md)) |
| The `SMITH_` names inside the container | OpenCode, Claude Code and Engram read their own names; a wrapper to rename them is code with no benefit |
