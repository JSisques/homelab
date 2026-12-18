# Hermes with its Hindsight memory in local embedded mode (#289, ADR-0094;
# S1 S3 S7 S8). Extends the pinned Hermes image with everything the hindsight
# plugin needs at run time, so a run reaches no network: the plugin source, the
# memory daemon and its ML stack, and the embedding and reranker models are all
# baked in. The daemon lives in a venv of its own and never joins Hermes' venv,
# whose pinned dependencies the server stack cannot resolve against (S3, S7).

# The Hindsight plugin (vectorize-io/hindsight, hindsight-integrations/hermes),
# pinned to the commit of its v2.0.0 release.
ARG HINDSIGHT_PLUGIN_REF=0aca9f80ec87237756c445ac27bf9e5affdc67fe
# The three Hindsight packages move in lockstep (the embed manager resolves the
# daemon version from its own), so they are pinned together, not by Renovate.
# hindsight-client satisfies the plugin's >=0.10.1,<2; 1.3.2 is the newest.
ARG HINDSIGHT_CLIENT_VERSION=1.3.2
ARG HINDSIGHT_EMBED_VERSION=1.3.2
ARG HINDSIGHT_API_VERSION=1.3.2
# CPU-only torch. The PyPI wheels carry CUDA, gigabytes the image never runs;
# these two come from the PyTorch CPU index as one matched pair, torchvision
# 0.29.0 pinning torch==2.14.0 exactly. Kept out of Renovate on purpose: a bump
# to a bare version would silently pull the CUDA wheels back in.
ARG TORCH_VERSION=2.14.0+cpu
ARG TORCHVISION_VERSION=0.29.0+cpu
# Playwright MCP, the browser of Hermes (#290), run from this image in a
# container of its own with the Chromium the base image already ships.
ARG PLAYWRIGHT_MCP_VERSION=0.0.88

# The plugin source at the pinned commit. A blobless shallow fetch plus a cone
# sparse checkout downloads only hindsight-integrations/hermes, not the whole
# monorepo; the rev-parse assert fails the build if the checkout is not the pin.
FROM nousresearch/hermes-agent:v1.0.4@sha256:d4d5a7ccb8970eb225a094b96e310c3ab72f7ce271d79e9c54e91b5e7bf2bd7b AS plugin
ARG HINDSIGHT_PLUGIN_REF
RUN git init /src \
  && git -C /src remote add origin https://github.com/vectorize-io/hindsight.git \
  && git -C /src fetch --depth 1 --filter=blob:none origin "${HINDSIGHT_PLUGIN_REF}" \
  && git -C /src sparse-checkout set hindsight-integrations/hermes \
  && git -C /src checkout --quiet FETCH_HEAD \
  && test "$(git -C /src rev-parse HEAD)" = "${HINDSIGHT_PLUGIN_REF}" \
  && test -f /src/hindsight-integrations/hermes/plugin.yaml

# The memory daemon (hindsight-api, which is hindsight-api-slim[all]) in a venv
# of its own. System Python 3.13: every wheel the stack needs exists for it
# (torch and torchvision from the CPU index above, onnxruntime and
# psycopg2-binary from PyPI, the rest abi3 or pure), and the daemon is a
# separate process, so it need not match the 3.14 of Hermes' venv.
FROM nousresearch/hermes-agent:v1.0.4@sha256:d4d5a7ccb8970eb225a094b96e310c3ab72f7ce271d79e9c54e91b5e7bf2bd7b AS daemon
ARG HINDSIGHT_API_VERSION
ARG TORCH_VERSION
ARG TORCHVISION_VERSION
RUN python3.13 -m venv /opt/hindsight/venv \
  && /opt/hindsight/venv/bin/pip install --no-cache-dir \
       "torch==${TORCH_VERSION}" \
       "torchvision==${TORCHVISION_VERSION}" \
       "hindsight-api==${HINDSIGHT_API_VERSION}" \
       --extra-index-url https://download.pytorch.org/whl/cpu

# The embedding (BAAI/bge-small-en-v1.5) and reranker (hindsight-ai/hs-rerank-1)
# models, baked into the HF cache the daemon reads at run time. The ignores
# match the daemon's own startup prefetch list (engine/local_device.py,
# _PREFETCH_IGNORE): legacy weight duplicates and ONNX exports the local torch
# provider never reads. The build fails if either repo's main has moved off the
# recorded commit, so the cache never drifts silently. The chmod at the end
# matters: huggingface_hub writes its tree cache files 0600, and the daemon
# runs as the unprivileged hermes user (uid 10000) like the rest of Hermes,
# which cannot read them and warns about a "corrupted" tree cache on every
# load.
FROM daemon AS models
ENV HF_HOME=/opt/hindsight/models
RUN <<EOF
# set -eu: the chmod below would otherwise mask a failed download or a pin
# drift with exit 0, baking a broken cache into the image.
set -eu
/opt/hindsight/venv/bin/python <<'PY'
import os
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

# Commit each repo's main resolved to when this pin was recorded.
EXPECTED = {
    "BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    "hindsight-ai/hs-rerank-1": "6bc7caf42bfcd5873ed76309cd0785cb1f550f51",
}
IGNORE = ["*.bin", "onnx/*"]

hub = Path(os.environ["HF_HOME"]) / "hub"
for repo, sha in EXPECTED.items():
    snapshot_download(repo, ignore_patterns=IGNORE)
    ref = hub / ("models--" + repo.replace("/", "--")) / "refs" / "main"
    got = ref.read_text().strip()
    if got != sha:
        sys.exit(f"model pin drift: {repo} main is {got}, this image pins {sha}")
    print(f"baked {repo} @ {got}")
PY
chmod -R a+rX "$HF_HOME"
EOF

FROM nousresearch/hermes-agent:v1.0.4@sha256:d4d5a7ccb8970eb225a094b96e310c3ab72f7ce271d79e9c54e91b5e7bf2bd7b

ARG HINDSIGHT_CLIENT_VERSION
ARG HINDSIGHT_EMBED_VERSION
ARG PLAYWRIGHT_MCP_VERSION

# Offline posture (S7, S8): the daemon reads its models from the cache baked
# below and never resolves anything against huggingface.co at run time.
ENV HF_HOME=/opt/hindsight/models \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

# T3 copies the plugin source to /opt/data/plugins/hindsight at start; the
# daemon, its venv, and the model cache stay here for the whole life of the
# image. ENTRYPOINT and CMD are the base image's, unchanged.
COPY --from=plugin /src/hindsight-integrations/hermes /opt/hindsight/plugin
COPY --from=daemon /opt/hindsight/venv /opt/hindsight/venv
COPY --from=models /opt/hindsight/models /opt/hindsight/models

# The plugin's two packages into Hermes' venv, the only way in that venv having
# no pip of its own: Hermes ships its own uv, which `hermes plugins install`
# uses the same way. The import check fails the build if the venv cannot load
# them.
#
# Then the daemon symlinks. hindsight-embed 1.3.2 ignores PATH and finds the
# daemon either in the venv's scripts dir — only when sentence-transformers is
# importable there, which it deliberately is not — or unconditionally in
# <site-packages>/bin. The first symlink is that second hook; without it the
# manager falls back to `uvx hindsight-api`, a run-time download (S7). The
# second symlink in Hermes' own bin only quiets the plugin's "downloading the
# server" notice, which probes the scripts dir and never starts a download.
# Both point at the daemon venv's console script, whose shebang is that venv's
# Python, so the daemon never runs from Hermes' venv.
RUN set -eux \
  && test -x /opt/hermes/tools/uv-0.13.5-linux-x64/uv \
  && /opt/hermes/tools/uv-0.13.5-linux-x64/uv pip install --no-cache \
       --python /opt/hermes/.venv/bin/python \
       "hindsight-client==${HINDSIGHT_CLIENT_VERSION}" \
       "hindsight-embed==${HINDSIGHT_EMBED_VERSION}" \
  && /opt/hermes/.venv/bin/python -c "import hindsight_client, hindsight_embed" \
  && site_bin="$(/opt/hermes/.venv/bin/python -c 'import sysconfig; print(sysconfig.get_path("platlib"))')/bin" \
  && mkdir -p "$site_bin" \
  && ln -s /opt/hindsight/venv/bin/hindsight-api "$site_bin/hindsight-api" \
  && ln -s /opt/hindsight/venv/bin/hindsight-api /opt/hermes/.venv/bin/hindsight-api \
  && test -x /opt/hindsight/venv/bin/hindsight-api \
  && readlink -f "$site_bin/hindsight-api"

# Playwright MCP (#290, ADR-0094), with the Node of the base image. Hermes's own
# browser tool runs the model's Python inside Hermes's container, beside its
# keys, so the browser is this MCP server instead, started from this image in
# the browser container of compose.yaml.j2, which holds no secret and reaches
# only the egress proxy's browse port. It drives the Chromium the base image
# ships (/etc/hermes/chromium-executable-path), so no browser is downloaded.
# A prefix of its own: npm's global one is the base image's Node folder,
# which is not on PATH. compose.yaml.j2 runs the server by its full path.
RUN PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install --prefix /opt/playwright-mcp --omit=dev \
       --no-fund --no-audit "@playwright/mcp@${PLAYWRIGHT_MCP_VERSION}" \
  && npm cache clean --force \
  && test -x "$(cat /etc/hermes/chromium-executable-path)" \
  && /opt/playwright-mcp/node_modules/.bin/playwright-mcp --version
