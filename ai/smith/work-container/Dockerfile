# The smith work container (ADR-0058, ADR-0067, ADR-0069): one disposable
# container per run, where OpenCode with gentle-ai implements an issue and runs
# its tests. It holds no credential: the daemon passes CLAUDE_CODE_OAUTH_TOKEN
# and ENGRAM_CLOUD_TOKEN at run time, and never a GitHub or Telegram one.
#
# Each tool is installed in a stage of its own, which BuildKit builds in
# parallel, and copied into the work container with COPY --link, so a new
# version of one rebuilds its own stage and layer only. Claude Code, which
# Renovate updates most often, is copied last, so a new version of it leaves
# the layers above it cached.

# Renovate reads the version of each npm package and release from the comment
# above it (customManagers:dockerfileVersions in renovate.json).
# renovate: datasource=github-releases depName=Gentleman-Programming/gentle-ai extractVersion=^v(?<version>.+)$
ARG GENTLE_AI_VERSION=5.1.0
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
# The Playwright MCP server pins its playwright-core exactly, and
# playwright-core's browsers.json names the Chromium it runs, so this version
# pins the browser too (ADR-0091).
# renovate: datasource=npm depName=@playwright/mcp
ARG PLAYWRIGHT_MCP_VERSION=0.0.87

# Engram's binary is static, so it is copied from its own image, the one the
# engram LXC runs.
FROM ghcr.io/gentleman-programming/engram:v3.7.2@sha256:b1c18421a4e8828739376379d2154379cb43686c0e822eed497b879e96ab84ff AS engram

# gentle-ai's release binary, checked against the checksums of its release.
# ADD downloads both, so the stage runs no package manager, and busybox checks
# and unpacks them.
FROM busybox:1.37.0@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec AS gentle-ai
ARG GENTLE_AI_VERSION
ARG TARGETARCH=amd64
SHELL ["/bin/ash", "-o", "pipefail", "-c"]
ADD https://github.com/Gentleman-Programming/gentle-ai/releases/download/v${GENTLE_AI_VERSION}/gentle-ai_${GENTLE_AI_VERSION}_linux_${TARGETARCH}.tar.gz \
    https://github.com/Gentleman-Programming/gentle-ai/releases/download/v${GENTLE_AI_VERSION}/checksums.txt \
    /download/
WORKDIR /download
RUN asset="gentle-ai_${GENTLE_AI_VERSION}_linux_${TARGETARCH}.tar.gz" \
  && grep -E "  $asset\$" checksums.txt | sha256sum -c - \
  && tar -xzf "$asset" gentle-ai

# The npm packages are installed under /out, laid out as they are in the work
# container, which copies /out to its root. npm's cache is a cache mount, so it
# is kept between local builds and never in a layer.
FROM node:24.23.0-trixie-slim@sha256:83079001d4ca6bf276035aa1c7b819b9542fc87a858a4fdc52ccc014bbf92143 AS npm
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ENV NPM_CONFIG_PREFIX=/out/usr/local \
    NPM_CONFIG_FUND=false \
    NPM_CONFIG_AUDIT=false

# The build package declares no command, so opencode links to its binary.
FROM npm AS opencode
ARG OPENCODE_VERSION
RUN --mount=type=cache,target=/root/.npm \
  npm install --global "@opencode/cli-linux-x64@${OPENCODE_VERSION}" \
  && mkdir -p /out/usr/local/bin \
  && ln -s ../lib/node_modules/@opencode/cli-linux-x64/bin/opencode /out/usr/local/bin/opencode

FROM npm AS claude-code
ARG CLAUDE_CODE_VERSION
RUN --mount=type=cache,target=/root/.npm \
  npm install --global "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}"

# CodeGraph reads its grammars from its own copy in dist/extraction/wasm, and
# only objc and solidity from tree-sitter-wasms (ADR-0077): the other 34 there,
# and web-tree-sitter's debug build and C sources, are never loaded, so they
# never reach the work container. A path that moved in a new version fails the
# build, instead of keeping them.
FROM npm AS codegraph
ARG CODEGRAPH_VERSION
RUN --mount=type=cache,target=/root/.npm \
  npm install --global "@colbymchenry/codegraph@${CODEGRAPH_VERSION}" \
  && codegraph_lib="$(npm root --global)/@colbymchenry/codegraph/node_modules/@colbymchenry/codegraph-linux-x64/lib/node_modules" \
  && find "$codegraph_lib/tree-sitter-wasms/out" -name '*.wasm' \
    ! -name tree-sitter-objc.wasm ! -name tree-sitter-solidity.wasm -delete \
  && rm -r "$codegraph_lib/web-tree-sitter/debug" "$codegraph_lib/web-tree-sitter/lib"

# Only Chrome Headless Shell, the build Playwright runs headless, and not the
# full Chromium (ADR-0091). It is downloaded here, while the image is built,
# into the folder the work container reads it from, so a run downloads
# nothing. Playwright also installs ffmpeg, 6 MB, which only records videos.
FROM npm AS playwright
ARG PLAYWRIGHT_MCP_VERSION
ENV PLAYWRIGHT_BROWSERS_PATH=/out/opt/ms-playwright
RUN --mount=type=cache,target=/root/.npm \
  npm install --global "@playwright/mcp@${PLAYWRIGHT_MCP_VERSION}" \
  && "$(npm root --global)/@playwright/mcp/node_modules/playwright/cli.js" install --only-shell chromium

FROM node:24.23.0-trixie-slim@sha256:83079001d4ca6bf276035aa1c7b819b9542fc87a858a4fdc52ccc014bbf92143

# The label the daemon removes the dangling images by, even untagged (ADR-0077, #221).
LABEL net.jsisques.homelab.smith.work-container="1"

ARG PNPM_VERSION

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# git for the clone the daemon mounts, ripgrep so OpenCode does not download
# its own. Then the libraries Chrome Headless Shell links that the base image
# lacks, the ones `ldd` lists, and one font for the text of its screenshots:
# not the fonts and X server of `playwright install --with-deps` (ADR-0091).
# Their versions follow the Debian release of the pinned base image.
# apt's lists and packages are cache mounts, kept between local builds and
# never in a layer, so the base image's docker-clean, which empties them, goes.
# hadolint ignore=DL3008
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
  rm -f /etc/apt/apt.conf.d/docker-clean \
  && apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates git ripgrep \
    libasound2t64 libatk-bridge2.0-0t64 libatk1.0-0t64 libatspi2.0-0t64 libdbus-1-3 libdrm2 libgbm1 \
    libglib2.0-0t64 libnspr4 libnss3 libx11-6 libxcb1 libxcomposite1 libxdamage1 libxext6 libxfixes3 \
    libxi6 libxkbcommon0 libxrandr2 libxrender1 fonts-liberation

# pnpm is the corepack shim of the Node base image (ADR-0077), so a clone gets
# the version its packageManager asks for.
RUN corepack enable pnpm

COPY --link --from=engram /usr/local/bin/engram /usr/local/bin/engram
COPY --link --from=gentle-ai /download/gentle-ai /usr/local/bin/gentle-ai
COPY --link --from=opencode /out/ /
# OpenCode starts CodeGraph's MCP server when the claude-agent provider is
# connected below.
COPY --link --from=codegraph /out/ /
# The Playwright MCP server and its browser, which OpenCode starts with
# PLAYWRIGHT_BROWSERS_PATH set to /opt/ms-playwright. The variable is not in
# the image's environment, so the Playwright of a clone's own tests keeps its
# own browsers. Its configuration is root's, so a run cannot loosen it
# (ADR-0091).
COPY --link --from=playwright /out/ /
COPY --link playwright-mcp.json /usr/local/etc/playwright-mcp.json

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

# Nothing above runs Claude Code, so it comes last: it has a new version
# almost every day.
COPY --link --chmod=755 entrypoint.sh /usr/local/bin/smith-work-entrypoint
COPY --link --from=claude-code /out/ /

WORKDIR /workspace
ENTRYPOINT ["smith-work-entrypoint"]
CMD ["bash"]
