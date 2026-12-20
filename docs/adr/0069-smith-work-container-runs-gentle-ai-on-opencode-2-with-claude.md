---
title: "ADR-0069: The smith work container runs gentle-ai on OpenCode 2, with every agent on Claude"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0069: The smith work container runs gentle-ai on OpenCode 2, with every agent on Claude

- **Status:** Accepted. Amended by [ADR-0078](0078-tools-of-the-smith-work-container.md): the rule for any tool of the work container, and its language servers and Playwright. Amended by [ADR-0090](0090-smith-checks-types-with-the-repository-commands-not-language-servers.md): no language servers; `AGENTS.md` asks for the repository's typecheck, lint and tests. Amended by [ADR-0091](0091-playwright-in-the-smith-work-container.md): Playwright's MCP server is a third local one, its browser confined to the container's own servers
- **Date:** 2026-12-02
- **Amends:** [ADR-0033](0033-hermes-models-and-budget.md), on the models of everything but orchestration and verification; [ADR-0035](0035-hermes-credentials.md) and [ADR-0066](0066-smith-credentials-and-pilot-branch-rulesets.md), which drop the OpenCode Go key; [ADR-0067](0067-smith-work-container-image-built-by-ci-on-ghcr.md), on the OpenCode package and what the image holds

## Decision

**OpenCode 2.** The image installs OpenCode from the npm package `@opencode/cli`, not `opencode-ai`. Only OpenCode 2 has the `claude-agent` provider, which runs the unmodified Claude Code binary, as [ADR-0033](0033-hermes-models-and-budget.md) requires for Claude.

**Every agent on Claude.** The owner has no OpenCode Go subscription, so no agent runs on open models. Every agent uses `claude-agent/<model>` with variant `medium`, set in [`opencode.json`](../../ai/smith/work-container/opencode.json):

| Model | Agents |
|-------|--------|
| Opus | `gentle-orchestrator` ([ADR-0033](0033-hermes-models-and-budget.md)), and the agents the owner runs on Opus: `gentle-ai-verify`, `jd-judge-a`, `review-refuter`, `review-risk` |
| Sonnet | Every other agent: `gentleman`, `gentle-ai-explore`, `gentle-ai-worker`, `jd-fix-agent`, `jd-judge-b`, the other `review-` agents. OpenCode's own agents use the default model, also Sonnet |

**claude-agent is connected in the image, and nothing else can answer.** `opencode auth login --standalone claude-agent --method claude-login`, run while the image is built, records that Claude Code signs in by itself; the connection holds no credential, and Claude Code reads `CLAUDE_CODE_OAUTH_TOKEN` at run time. `opencode.json` disables the `opencode` provider, so a run without a Claude model fails instead of using a model of `opencode.ai`. OpenCode lists the Claude models only once Claude Code has answered its probe, some 30 seconds after it starts, so the entrypoint holds an `opencode run` until `claude-agent/opus` is listed, for up to 2 minutes, and fails the run after.

There is no OpenCode Go key: `SMITH_OPENCODE_API_KEY` leaves `.env.example`, and each run passes the work container only `CLAUDE_CODE_OAUTH_TOKEN` and `ENGRAM_CLOUD_TOKEN`.

**gentle-ai, installed while the image is built.** Its release binary, checked against the `checksums.txt` of its release, is downloaded in a build stage of its own and pinned by an `ARG` that Renovate updates through `github-releases`. As the `node` user:

| Step | What it does |
|------|--------------|
| `gentle-ai install --agent opencode --scope global --component engram,skills,gga,persona` | The owner's components without Context7. `GENTLE_AI_ENGRAM_BIN` points at the image's `engram`, so no second one is installed |
| `gentle-ai telemetry disable` | No usage report leaves the container |
| [`configure.mjs`](../../ai/smith/work-container/configure.mjs) | Merges `opencode.json` into the configuration gentle-ai wrote: the model of every agent, the settings, and CodeGraph's MCP server. Appends smith's [`AGENTS.md`](../../ai/smith/work-container/AGENTS.md) to gentle-ai's global rules. Removes gentle-ai's Engram plugin. Fails the build when gentle-ai writes an agent `opencode.json` gives no model, `opencode.json` names one gentle-ai did not write, or gentle-ai writes a plugin `configure.mjs` does not list |

**No Engram plugin.** gentle-ai's OpenCode plugin for Engram starts its own `engram serve` and, when the clone has `.engram/manifest.json`, runs `engram sync --import`, with no setting to stop it. A repository could then plant memories, under any project and `topic_key`, that autosync pushes to Engram Cloud as smith's. Without it, smith keeps Engram's MCP tools, and loses the plugin's session tracking and automatic capture. The other four plugins stay: model variants, the native review transport, the skill registry, and the telemetry hook, which reads that telemetry is off.

Native review stays on, gentle-ai's default. Without a terminal it reviews high-risk changes without asking.

**MCP servers: Engram and CodeGraph only, both local.** Engram's `engram mcp` syncs to Engram Cloud as before ([ADR-0067](0067-smith-work-container-image-built-by-ci-on-ghcr.md)). CodeGraph is the npm package `@colbymchenry/codegraph`, pinned like the others, served with `codegraph serve --mcp`.

**A new CodeGraph index for every run.** When `/workspace` is a clone, the entrypoint deletes any `.codegraph/` in it, runs `gentle-ai codegraph init --cwd /workspace`, and deletes the index when the run ends. A failed init stops the run. gentle-ai adds `.codegraph/` to the clone's `.git/info/exclude`, so it is never committed.

## Context

Checked on 2026-12-02 with `@opencode/cli` 2.4.3, gentle-ai 5.1.0 and `@colbymchenry/codegraph` 1.6.7, in a container built from this image:

- npm's `opencode-ai` stops at `1.19.6`, the last OpenCode 1. The source of `v2.4.3` has `packages/core/src/plugin/provider/claude-agent/`, and `v1.19.6` has no such provider. Its [docs](https://opencode.ai/docs/providers): Claude Agent "runs Claude Code on your machine", from Claude Code `2.1.248`.
- The provider counts Claude Code as signed in when it reports a token source (`probe.ts`), which `CLAUDE_CODE_OAUTH_TOKEN` should be. Not yet confirmed with the real token.
- Without a `claude-login` connection, the provider lists no model: an agent set to `claude-agent/opus` silently ran on `opencode/big-pickle`, a model of `opencode.ai`, and `opencode debug agents` still showed `claude-agent/opus`. With the connection, no network and a fake token, a run shows `gentle-orchestrator · opus` and fails only at the API. A run started before the probe ends has no model.
- `engram.ts`, gentle-ai's Engram plugin, imported a `.engram/` committed to the clone into the local database when OpenCode started.
- `gentle-ai install` writes 14 agents, `gentle-orchestrator` the default, none with a model. The models of `~/.gentle-ai/state.json` are written only by its TUI: `gentle-ai sync` leaves them out.
- `gentle-ai install` has no flag for its community tools, CodeGraph among them.
- `gentle-ai codegraph init` refuses a root under `/tmp` and one Git does not trust, such as a clone owned by another user.
- OpenCode 2 starts a background server on its first call, and connects the MCP servers after it answers: the first `opencode mcp list` shows none.
- Context7, a component the owner uses, is a remote MCP server, `https://mcp.context7.com/mcp`, that receives free-text queries.

## Consequences

- The owner's Claude subscription carries all of smith's work, so smith uses more of the quota the owner needs on their PC than [ADR-0033](0033-hermes-models-and-budget.md) planned. Its log of the quota each issue uses ([#154](https://github.com/JSisques/homelab/issues/154)) shows how much; a cap is decided with that data.
- The monthly cost is the Claude subscription alone.
- A quota that runs out stops every agent, not only orchestration and verification. smith still never switches model.
- A gentle-ai update that adds or renames an agent fails the build until `opencode.json` gives it a model.
- [#139](https://github.com/JSisques/homelab/issues/139) is no longer needed. `opencode.ai` stays in the permanent allowlist until the access log shows OpenCode 2 never reaches it.
- smith has no Context7: library docs come from the repository, its dependencies in `node_modules`, and the model.
- The clone the daemon mounts must belong to UID `1000`, or `codegraph init` fails and the run stops ([#153](https://github.com/JSisques/homelab/issues/153)).
- Every run on a clone indexes it from scratch, which a large repository makes slower, and every `opencode run` waits some 30 seconds for the Claude probe.
- The gentle-ai download is checked against the `checksums.txt` of the same release, which proves the download is whole, not who made it. Its minisign signature is not checked.
- A gentle-ai update that adds a plugin fails the build until `configure.mjs` lists it as kept or removed.
- On a clone, the entrypoint stays the container's first process to delete the index after the command, and forwards no signal: `docker stop` ends the run after its grace period, and the index it leaves is deleted when the next run starts. Away from a clone, without `ENGRAM_PROJECT`, the command replaces the entrypoint and gets the signal itself.
- A repository that commits files under `.codegraph/` sees them deleted during the run. None of the pilot repositories does.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| OpenCode Go for exploration and implementation | The owner has no subscription |
| Staying on `opencode-ai` 1.19.6 | It has no `claude-agent`, so Claude could only be reached by giving OpenCode the subscription, which Anthropic's terms forbid ([ADR-0033](0033-hermes-models-and-budget.md)) |
| Opus for every agent | Exploration, implementation and most review lenses do not need it, and it uses the quota fastest |
| Models in `~/.gentle-ai/state.json` | Nothing but gentle-ai's TUI applies them |
| Context7, with `mcp.context7.com` in the allowlist | A remote server that receives free text would carry the Claude token out of the container, the risk [ADR-0058](0058-smith-agent-daemon-and-work-container.md) accepts only because the token cannot leave |
| Keeping the CodeGraph index between runs | An index written while pull request code ran would be read by a later run |
| Skipping the index when the clone is not a Git repository Git trusts | A run would go on without the index, with nothing saying why |
| Keeping the `opencode` provider as a fallback | A run with no Claude model would go to a third-party model on `opencode.ai`, unnoticed |
| Keeping gentle-ai's Engram plugin | It imports whatever `.engram/` the repository holds |
