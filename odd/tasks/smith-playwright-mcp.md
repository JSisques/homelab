# smith Playwright MCP server (#224)

Objective: smith can open the app of a pull request in a headless browser inside the work container, confined to the container's own servers (issue #224, ADR-0078). Branch: `feat/smith-playwright-mcp`. Delivery: `ask-on-risk`. Test runner: the `smith work container` CI job in `.github/workflows/ci.yml`, run locally against the image built with Docker Desktop.

## Specs

- S1: "Add the Playwright MCP server to the image, as a local MCP server in `opencode.json`, with its version and its Chromium pinned and read by Renovate"
  - How: `@playwright/mcp` pinned by an `ARG` with a `# renovate:` comment; it pins `playwright-core` exactly, whose `browsers.json` names the Chromium revision installed at build time, so a Renovate update of the package updates Chromium.
- S2: "Keep the browser on the container's own servers (`localhost` and the ports a run starts): decide how, such as Playwright's allowed origins, and what the egress proxy already blocks"
  - Decision: Chromium's proxy points at a closed port on loopback, bypassed only for `localhost`, `127.0.0.1` and `[::1]`; WebRTC sends no UDP outside the proxy; Playwright's allowed origins list the same hosts on any port, for a clear refusal. Measured: allowed origins alone let a redirect from `localhost` reach `example.com`; the proxy blocks it.
- S3: "Weigh the size of Chromium against the slimming of the image (#217 to #222): a headless shell, or Chromium only, and whether the browser belongs in the image or in a second, larger image only some runs use"
  - Decision (owner, L3): the headless shell only, in the same image; ADR-0077's limit rises from 1.5 GB to 2 GB.
- S4: "Record the decision in an ADR that amends ADR-0069, including how a page the browser opens cannot send the run's text out"
- S5: "`opencode mcp list` in the container lists Engram, CodeGraph and Playwright, connected, and the `smith work container` CI check expects the three"
- S6: "In CI, a run serves a page on `localhost`, opens it through the MCP server and reads its text, with no network"
- S7: "Opening an outside URL through the MCP server is refused"
- S8: "The size the browser adds to the image is in the PR"
- S9: "Documentation updated in the same PR, as the documentation policy requires"
- S10: "Any new check is added in the same PR as the first code it checks (ADR-0023)"
- Constraints (ADR-0078): "runs inside the container, never as a remote server"; "needs no new credential"; "downloads nothing at run time"; "sends no free text to a host outside the container"; "the browser opens only the container's own servers: a page cannot load or post to an outside host".

## Tasks

| ID | Specs | Files | Risk | Route | Status | Commit |
|----|-------|-------|------|-------|--------|--------|
| T1 | S1, S2, S5-S7, S10 | `ai/smith/work-container/Dockerfile`, `ai/smith/work-container/opencode.json`, `ai/smith/work-container/playwright-mcp.json`, `.github/workflows/ci.yml` | item 2 (browser confinement), item 5 (image, CI) | inline | done | 0dd3f21 |
| T2 | S3, S4, S8, S9 | `docs/decisions/0091-*.md`, ADR-0069, ADR-0077, ADR-0078, `docs/decisions/README.md`, `docs/domains/ai.md`, `docs/repository.md` | none | inline | done | see branch |

## Log

- L1 (2026-12-11): "En un worktree nuevo haz la https://github.com/JSisques/homelab/issues/224". Issue comment: "The decision this issue implements is ADR-0078, in #230".
- L2: Measured on Docker Desktop with `@playwright/mcp` 0.0.87 (playwright-core 1.66.0-alpha-2026-12-10, Chrome Headless Shell 160.0.8195.19, revision 1259). The current image is 1,424 MB (`du -sxm /`). `install --with-deps` adds 660 MB (91 MB of fonts). The headless shell is 291 MB, ffmpeg 6 MB, the package 20 MB; the libraries it links add about 190 MB, about 170 MB of them Mesa and LLVM pulled by `libgbm1`. Playwright launches Chromium with `--no-sandbox` by default; the container is the boundary.
- L3 (2026-12-11): owner chose "Same image, raise limit (Recommended)".
- L5 (T1 evidence): local harness (`docker:cli`, steps extracted with yq) against the built image: "Check the pinned versions", "Check the browser opens only the container's own servers", "Check gentle-ai, the models and the MCP servers", "Check the image holds no GitHub credential" GREEN. RED with `playwright-mcp.json` loosened: no proxy → "the browser reached outside.test: proxy GET http://outside.test:8123/redirected" (Chromium uses `HTTPS_PROXY` without its own proxy); no proxy and no allowed origins → not refused, and page POST, image and redirect reach it; no `outputDir` → "left '.playwright-mcp'". No allowed origins alone stays green: the proxy is the boundary. hadolint and actionlint clean.
- L6 (S8): image 1,958 MB after (`du -sxm /`), 534 MB more: browser and ffmpeg 296 MB, libraries 207 MB, package 20 MB, font 5 MB. 42 MB below the 2 GB limit.
- L7 (independent verifier): S2/S4 unmet, blocker B1: with `localhost` in the bypass list Playwright does not add `<-loopback>`, so Chromium keeps its own bypass of `*.localhost`, 127/8 and link-local 169.254/16 and fe80::/10; a page's WebSocket reached 169.254.169.254 directly (allowed origins do not see WebSockets). Fix: bypass `<-loopback>,localhost,127.0.0.1,[::1]`. Regression probe added to the CI step (WebSockets to outside.test, foo.localhost, 127.0.0.2, 0.0.0.0; any Host other than the three is a hit; refusal must name `net::ERR_BLOCKED_BY_CLIENT` or `net::ERR_PROXY_CONNECTION_FAILED`). RED on the old image: "WebSocket foo.localhost:8123/ws, WebSocket 0.0.0.0:8123/ws"; GREEN after. ADR-0090 corrected; `browser_run_code_unsafe` recorded as accepted. Non-blocking: no size check enforces the limit yet (#222).
- L8 (2026-12-12): native review `review-172004b6bc624e3a` (lenses risk, reliability) granted. review-risk admitted, no blocker; review-reliability refused (`invalid_finding_location`), then `lens_already_in_progress` on the reoffered slot. Owner: "Skip". The review is left unfinished, not abandoned. Unapplied findings: 127.0.0.1:9 can be bound by clone code (no new capability); the 2 GB limit is not enforced (#222); the CI browser step reports a crash or timeout only as "no result".
- L9 (2026-12-12): owner: "Crea la pr". #274 merged ADR-0090 (language servers) meanwhile, so this branch was rebased onto main and its ADR renumbered to ADR-0091; earlier log lines say ADR-0090 for it.
- L4: Unmerged branch `perf/smith-work-container-build` also edits the Dockerfile; a rebase of whichever merges second resolves it.
