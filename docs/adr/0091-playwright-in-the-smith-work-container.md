---
title: "ADR-0091: smith's Playwright MCP server runs Chrome Headless Shell in the work container image, behind a proxy that goes nowhere"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0091: smith's Playwright MCP server runs Chrome Headless Shell in the work container image, behind a proxy that goes nowhere

- **Status:** Accepted. Amends [ADR-0069](0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md), [ADR-0077](0077-smith-work-container-image-holds-only-what-it-runs.md) and [ADR-0078](0078-tools-of-the-smith-work-container.md)
- **Date:** 2026-12-11

## Decision

**The server.** The work container runs the Playwright MCP server, the npm package `@playwright/mcp`, as a third local MCP server next to Engram and CodeGraph (ADR-0069). OpenCode starts it from [`opencode.json`](../../ai/smith/work-container/opencode.json) with [`playwright-mcp.json`](../../ai/smith/work-container/playwright-mcp.json), which is root's, so a run cannot loosen it. It needs no credential.

**The browser.** Only Chrome Headless Shell, the build Playwright runs headless, and not the full Chromium. The `ARG` of `@playwright/mcp` in the [Dockerfile](../../ai/smith/work-container/Dockerfile) is read by Renovate, and pins the browser too: the package pins its `playwright-core` exactly, and `playwright-core` names the revision of the browser it runs. The build downloads that revision into `/opt/ms-playwright`, so a run downloads nothing. Only OpenCode's start of the server sets `PLAYWRIGHT_BROWSERS_PATH`, so the Playwright of a clone's own tests keeps its own browsers. The image adds only the libraries the browser links, as `ldd` lists them, and one font, not the fonts and X server of `playwright install --with-deps`.

**Only the container's own servers.** The browser opens `localhost`, `127.0.0.1` and `[::1]`, on any port, and nothing else:

| Layer | What it does |
|-------|--------------|
| Chromium's proxy | Points at `127.0.0.1:9`, where nothing listens, and is bypassed only for the three loopback hosts. Every other request, a redirect, a page's own `fetch` or a WebSocket included, fails at that proxy. The bypass list starts with `<-loopback>`, which removes Chromium's own bypass of `*.localhost`, the rest of `127.0.0.0/8` and the link-local `169.254.0.0/16` and `fe80::/10`: without it, a page's WebSocket reached those directly |
| WebRTC | `--force-webrtc-ip-handling-policy=disable_non_proxied_udp`: no UDP outside that proxy |
| Playwright's allowed origins | The same three hosts, on any port, so opening another host is refused with `net::ERR_BLOCKED_BY_CLIENT`. Playwright says this list is no security boundary, and it covers neither redirects nor WebSockets: the proxy is the boundary |
| The `smith` LXC | Outside the container: no DNS, and no outbound traffic but TCP to the egress proxy and Engram Cloud ([ADR-0065](0065-smith-lxc-and-the-proxmox-firewall.md)) |

The proxy is needed even with the egress proxy's allowlist ([ADR-0032](0032-hermes-network-egress.md)). The daemon passes the egress proxy to the container in `HTTPS_PROXY` and `HTTP_PROXY`, and without its own proxy the browser uses them, so a page could post the run's text to any allowed host, such as `api.telegram.org` with a bot of its own.

**How a page cannot send the run's text out.** A page the browser opens is served by the container itself, and every request it makes to another host, by navigation, redirect, `fetch`, image, form or WebSocket, goes to a proxy that refuses it. The Playwright MCP server also does not expose the tools a page registers through WebMCP, and writes its snapshots and screenshots to `/tmp/playwright-mcp`, never to the clone.

**The size.** The browser is in the work container image, not a second one, and ADR-0077's limit rises from 1.5 GB to 2 GB. Measured with `du -sxm /` on 2026-12-11: the image is 1,424 MB before and 1,958 MB after, 534 MB more: 296 MB of browser and ffmpeg, which Playwright always installs, 207 MB of libraries, about 170 MB of them Mesa and LLVM that `libgbm1` needs, 20 MB of the package and 5 MB of font.

The `smith work container` CI check expects exactly the MCP servers of Engram, CodeGraph and Playwright, connected. With no network and the egress proxy in the environment as the daemon passes it, it reads the text of a page on `localhost` through the server, and fails if opening another host is not refused, if a page's `fetch`, image or WebSocket, or a redirect, reaches a host other than the three or the egress proxy, if the image holds another browser than the one `playwright-core` names, or if the server writes to the folder it runs in.

## Context

ADR-0078 lets Playwright into the work container if its browser opens only the container's own servers, and weighs its size against ADR-0077, which might put it in a second image ([#224](https://github.com/JSisques/homelab/issues/224)). smith checks UI changes of `portfolio` and the docs site of `agent-radar` before the owner reviews them.

Measured before deciding: Playwright's allowed origins alone let a redirect from `localhost` reach an outside host; without its own proxy, Chromium sends every outside request to the proxy in `HTTPS_PROXY`. Playwright launches Chromium with `--no-sandbox` by default; the container is the boundary, as it is for the tests of a pull request.

## Consequences

- smith opens the app of a pull request, clicks through it and takes screenshots, inside the container.
- An app that loads fonts, scripts or images from another host shows them missing in the browser: smith sees the page as it renders with no internet.
- Every run pulls about 534 MB more after the first release with the browser, and the image leaves only 42 MB below the new limit.
- A new version of `@playwright/mcp` brings a new browser with it, which CI checks before the image is published.
- The server's `browser_run_code_unsafe` tool runs any Playwright code in its own Node process, which could start a browser without this proxy. It gives the model nothing its shell does not, so it stays; the confinement is against pages, not against the model.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| A second, larger image that only the runs of repositories with a UI use | A second build and publish, a setting per repository and a choice of image in the daemon, and two tags on the `smith` LXC, for 534 MB the owner accepted in one image |
| The full Chromium | Larger than the headless shell, and the work container never shows a window |
| `playwright install --with-deps` | 660 MB instead of 534 MB: 91 MB of fonts and an X server that headless runs never use |
| Allowed origins alone | Playwright's own documentation says it is no security boundary, and a redirect passes it |
| Only the egress proxy and the LXC's firewall | Both let the browser reach every host the allowlist names |
