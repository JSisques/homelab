# The smith work container (ADR-0058, ADR-0067): one disposable container per
# run, where OpenCode implements an issue and runs its tests. It holds no
# credential: the daemon passes OPENCODE_API_KEY, CLAUDE_CODE_OAUTH_TOKEN and
# ENGRAM_CLOUD_TOKEN at run time, and never a GitHub or Telegram one.
# gentle-ai is installed on top of this image in #157.

# Engram's binary is static, so it is copied from its own image, the one the
# engram LXC runs.
FROM ghcr.io/gentleman-programming/engram:v3.7.2@sha256:b1c18421a4e8828739376379d2154379cb43686c0e822eed497b879e96ab84ff AS engram

FROM node:24.23.0-trixie-slim@sha256:83079001d4ca6bf276035aa1c7b819b9542fc87a858a4fdc52ccc014bbf92143

# Renovate reads the version of each npm package from the comment above it
# (customManagers:dockerfileVersions in renovate.json).
# renovate: datasource=npm depName=pnpm
ARG PNPM_VERSION=12.25.1
# renovate: datasource=npm depName=opencode-ai
ARG OPENCODE_VERSION=1.19.6
# renovate: datasource=npm depName=@anthropic-ai/claude-code
ARG CLAUDE_CODE_VERSION=2.1.333

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# git for the clone the daemon mounts, ripgrep so OpenCode does not download
# its own. Their versions follow the Debian release of the pinned base image.
# hadolint ignore=DL3008
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates git ripgrep \
  && rm -rf /var/lib/apt/lists/*

RUN npm install --global --no-fund --no-audit \
    "pnpm@${PNPM_VERSION}" \
    "opencode-ai@${OPENCODE_VERSION}" \
    "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
  && npm cache clean --force

COPY --from=engram /usr/local/bin/engram /usr/local/bin/engram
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

# The base image's unprivileged node user, by ID.
USER 1000:1000
COPY --chown=1000:1000 opencode.json /home/node/.config/opencode/opencode.json
COPY --chown=1000:1000 AGENTS.md /home/node/.config/opencode/AGENTS.md
COPY --chown=1000:1000 AGENTS.md /home/node/.claude/CLAUDE.md
COPY --chown=1000:1000 claude.json /home/node/.claude.json

WORKDIR /workspace
ENTRYPOINT ["smith-work-entrypoint"]
CMD ["bash"]
