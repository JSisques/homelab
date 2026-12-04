# The smith work container (ADR-0058, ADR-0067, ADR-0069): one disposable
# container per run, where OpenCode with gentle-ai implements an issue and runs
# its tests. It holds no credential: the daemon passes CLAUDE_CODE_OAUTH_TOKEN
# and ENGRAM_CLOUD_TOKEN at run time, and never a GitHub or Telegram one.

# Renovate reads the version of each npm package and release from the comment
# above it (customManagers:dockerfileVersions in renovate.json).
# renovate: datasource=github-releases depName=Gentleman-Programming/gentle-ai extractVersion=^v(?<version>.+)$
ARG GENTLE_AI_VERSION=5.1.0

# Engram's binary is static, so it is copied from its own image, the one the
# engram LXC runs.
FROM ghcr.io/gentleman-programming/engram:v3.7.2@sha256:b1c18421a4e8828739376379d2154379cb43686c0e822eed497b879e96ab84ff AS engram

# gentle-ai's release binary, checked against the checksums of its release.
# Downloaded in a stage of its own, so curl never reaches the work container.
FROM node:24.23.0-trixie-slim@sha256:83079001d4ca6bf276035aa1c7b819b9542fc87a858a4fdc52ccc014bbf92143 AS gentle-ai
ARG GENTLE_AI_VERSION
ARG TARGETARCH=amd64
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
# hadolint ignore=DL3008
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates curl \
  && rm -rf /var/lib/apt/lists/*
WORKDIR /download
RUN asset="gentle-ai_${GENTLE_AI_VERSION}_linux_${TARGETARCH}.tar.gz" \
  && url="https://github.com/Gentleman-Programming/gentle-ai/releases/download/v${GENTLE_AI_VERSION}" \
  && curl -fsSLO "$url/$asset" \
  && curl -fsSLO "$url/checksums.txt" \
  && grep -E "  $asset\$" checksums.txt | sha256sum -c - \
  && tar -xzf "$asset" gentle-ai

FROM node:24.23.0-trixie-slim@sha256:83079001d4ca6bf276035aa1c7b819b9542fc87a858a4fdc52ccc014bbf92143

# The pnpm corepack installs for the node user when a clone does not ask for
# one with packageManager (ADR-0077).
# renovate: datasource=npm depName=pnpm
ARG PNPM_VERSION=12.25.1
# OpenCode 2, the first with the claude-agent provider, which runs the Claude
# Code binary (ADR-0069). The opencode-ai package stops at OpenCode 1.
# Only its Linux x64 glibc build (ADR-0077): the @opencode/cli launcher would
# also install the baseline and musl builds, 270 MB each, that never run here.
# renovate: datasource=npm depName=@opencode/cli-linux-x64
ARG OPENCODE_VERSION=2.4.3
# renovate: datasource=npm depName=@anthropic-ai/claude-code
ARG CLAUDE_CODE_VERSION=2.1.333
# renovate: datasource=npm depName=@colbymchenry/codegraph
ARG CODEGRAPH_VERSION=1.6.7

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# git for the clone the daemon mounts, ripgrep so OpenCode does not download
# its own. Their versions follow the Debian release of the pinned base image.
# hadolint ignore=DL3008
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates git ripgrep \
  && rm -rf /var/lib/apt/lists/*

# The build package declares no command, so opencode links to its binary.
# CodeGraph reads its grammars from its own copy in dist/extraction/wasm, and
# only objc and solidity from tree-sitter-wasms (ADR-0077): the other 34 there,
# and web-tree-sitter's debug build and C sources, are never loaded. Deleted in
# the same layer, so they are not in the image at all. A path that moved in a
# new version fails the build, instead of keeping them.
RUN npm install --global --no-fund --no-audit \
    "@opencode/cli-linux-x64@${OPENCODE_VERSION}" \
    "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
    "@colbymchenry/codegraph@${CODEGRAPH_VERSION}" \
  && ln -s "$(npm root --global)/@opencode/cli-linux-x64/bin/opencode" /usr/local/bin/opencode \
  && codegraph_lib="$(npm root --global)/@colbymchenry/codegraph/node_modules/@colbymchenry/codegraph-linux-x64/lib/node_modules" \
  && find "$codegraph_lib/tree-sitter-wasms/out" -name '*.wasm' \
    ! -name tree-sitter-objc.wasm ! -name tree-sitter-solidity.wasm -delete \
  && rm -r "$codegraph_lib/web-tree-sitter/debug" "$codegraph_lib/web-tree-sitter/lib" \
  && npm cache clean --force

# pnpm is the corepack shim of the Node base image (ADR-0077), so a clone gets
# the version its packageManager asks for.
RUN corepack enable pnpm

COPY --from=engram /usr/local/bin/engram /usr/local/bin/engram
COPY --from=gentle-ai /download/gentle-ai /usr/local/bin/gentle-ai
COPY --chmod=755 entrypoint.sh /usr/local/bin/smith-work-entrypoint

# Not secrets: where Engram Cloud is and how the tools behave unattended.
# Engram's autosync pushes through POST /sync/mutations/push, which records
# the authenticated user (ADR-0031). Nothing here runs `engram sync --cloud`,
# which pushes through POST /sync/push.
ENV ENGRAM_CLOUD_SERVER=https://engram.homelab.jsisques.net \
    ENGRAM_CLOUD_AUTOSYNC=1 \
    ENGRAM_NO_UPDATE_CHECK=1 \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    DISABLE_AUTOUPDATER=1
# corepack never asks before a download, and never asks npm for a newer pnpm
# than the pinned one. A clone that asks for another version downloads it
# through the egress proxy, which corepack's Node only uses with
# NODE_USE_ENV_PROXY; with no network it fails, naming the version.
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 \
    COREPACK_DEFAULT_TO_LATEST=0 \
    NODE_USE_ENV_PROXY=1

# The base image's unprivileged node user, by ID.
USER 1000:1000
WORKDIR /home/node

# The pinned pnpm, in the node user's corepack cache, so it runs with no
# network and is the version a clone with no packageManager gets. pnpm 12's
# package downloads its native binary the first time it runs, so it runs once
# here.
RUN corepack install --global "pnpm@${PNPM_VERSION}" \
  && pnpm --version

# gentle-ai as the owner uses it, without Context7: a remote MCP server that
# receives free text is a way out for the Claude token (ADR-0069). Engram is
# the binary above, never a second one. Then the models of every agent, the
# settings and CodeGraph's MCP server from opencode.json, smith's own rules
# after gentle-ai's, and only the gentle-ai plugins configure.mjs lets in.
# Last, OpenCode's claude-agent provider is connected: the connection records
# only that Claude Code signs in by itself, with CLAUDE_CODE_OAUTH_TOKEN at
# run time, and holds no credential. Without it, claude-agent has no model.
COPY --chown=1000:1000 opencode.json configure.mjs AGENTS.md /tmp/smith/
RUN GENTLE_AI_ENGRAM_BIN=/usr/local/bin/engram gentle-ai install \
    --agent opencode --scope global --component engram,skills,gga,persona \
  && gentle-ai telemetry disable \
  && node /tmp/smith/configure.mjs /tmp/smith \
  && rm -rf /tmp/smith \
  && opencode auth login --standalone claude-agent --method claude-login < /dev/null
COPY --chown=1000:1000 AGENTS.md /home/node/.claude/CLAUDE.md
COPY --chown=1000:1000 claude.json /home/node/.claude.json

WORKDIR /workspace
ENTRYPOINT ["smith-work-entrypoint"]
CMD ["bash"]
