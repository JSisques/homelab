---
title: "ADR-0094: Hermes runs Hermes Agent in its own LXC, talks over Telegram, and cannot send anything out on its own"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0094: Hermes runs Hermes Agent in its own LXC, talks over Telegram, and cannot send anything out on its own

- **Status:** Accepted
- **Date:** 2026-12-13
- **Builds:** the personal assistant of [ADR-0058](0058-smith-agent-daemon-and-work-container.md)

## Decision

| What | Decision |
|------|----------|
| Software | [Hermes Agent](https://github.com/NousResearch/hermes-agent), by Nous Research, in an image of its own, `ghcr.io/jsisques/hermes`: Hermes Agent's image pinned by digest, with its memory baked in. Built and published by CI, as smith's work container ([ADR-0067](0067-smith-work-container-image-built-by-ci-on-ghcr.md)) |
| What it does in release 5 | Sorts the owner's Gmail and helps clean up the NAS, through the gateways of [ADR-0095](0095-hermes-gateways-for-gmail-and-the-nas.md). It becomes Home Assistant's assistant in release 6 |
| Placement | One LXC `hermes` in `ai`: CT `212`, `192.168.0.212`, 2 cores, 6 GiB, 32 GB. Never in the `smith` LXC ([ADR-0058](0058-smith-agent-daemon-and-work-container.md)) |
| Channel | Telegram only, through a bot of its own. It answers only the owner's chat |
| Model | `gpt-6.1-terra`, through the OpenAI API |
| Budget | About 15 USD a month, as prepaid credit without automatic recharge. An alert at 80% of it |
| Memory | Its built-in memory, and Hindsight in local mode, whose spend counts within the budget. Holographic if the budget does not hold. Not Engram. Hindsight's daemon, its embedding and reranker models and its PostgreSQL run in Hermes's container, all baked into the image: nothing is downloaded at run time. Its model calls use `gpt-6.1-terra` and Hermes's OpenAI key |
| Running code | Its Docker terminal backend, with no network. It sees the NAS as Hermes does: its share `hermes` read-write, the rest read-only. No credential reaches the container. Its `terminal` and `file` tools run there, in a container of Hermes's own image started through the LXC's Docker; its own browser tool and its code execution, which run in Hermes's container, stay off |
| Browsing | Only through the egress proxy, to an allowlist in Git. A domain off the list is allowed by the owner for 24 hours with the approval bot ([ADR-0032](0032-hermes-network-egress.md)). The browser is Playwright MCP in a container of its own, with no secret, whose only way out is a relay to a port of the proxy for it alone: there it gets its browse list and its own temporary list, never Hermes's hosts. Each client of the proxy has its own temporary list, so an approval for smith never opens a domain to Hermes, nor the reverse |
| The LXC's way out | Only the egress proxy, the OpenAI API and Telegram |
| Gmail and the NAS | Only through the gateways ([ADR-0095](0095-hermes-gateways-for-gmail-and-the-nas.md)). Hermes holds neither the Gmail token nor write access to the NAS beyond its own share |
| Secrets | In its LXC only the OpenAI key, its Telegram bot token, and the password of the NAS user `hermes` ([ADR-0034](0034-per-lxc-secrets.md), [ADR-0095](0095-hermes-gateways-for-gmail-and-the-nas.md)) |
| Web interface | None. Its configuration comes from Git through the deploy |
| Backup | Its data, memory included, by [ADR-0099](0099-service-data-backups.md). Hindsight's database is dumped every night before the backups, so they always carry a consistent copy of it |

| Monitoring | How |
|------------|-----|
| Alive | A heartbeat every minute to a textfile metric, as smith's ([ADR-0072](0072-smith-heartbeat-and-probes-of-release-3.md)); an alert after 5 minutes without one |
| Containers | The container state every LXC publishes ([ADR-0049](0049-container-state-as-a-textfile-metric.md)) |
| Spend | Tokens and cost per day, Hermes's and Hindsight's, read from Hindsight's own counters; the alert at 80% of the monthly budget counts both |
| Memory backup | An alert when Hindsight's database has not been dumped for over 26 hours |
| Logs | To Loki through Alloy |
| Host memory | An alert when the host uses more than 85% of its memory, unless one exists already |
| Dashboard | A Grafana dashboard `Hermes`, with the gateways of [ADR-0095](0095-hermes-gateways-for-gmail-and-the-nas.md) |

## Context

Hermes will hold the owner's private data and read text written by others: emails from third parties and web pages, which may carry instructions. If it could also send data out, an email could make it leak the owner's data. Each way out is therefore closed by something other than the model's instructions:

| Way out | Closed by |
|---------|-----------|
| Sending an email | The Gmail gateway has no send operation ([ADR-0095](0095-hermes-gateways-for-gmail-and-the-nas.md)) |
| A script that uploads data | The code container has no network |
| Visiting `attacker.example/?data=...` | The egress proxy's allowlist |
| Changing or deleting the owner's files | The NAS gateway, with plans the owner approves |

**Channel.** The owner preferred WhatsApp. Hermes Agent's official WhatsApp path needs a public HTTPS URL for Meta's webhook, which [ADR-0010](0010-vpn-only-access.md) rules out, and cannot message the owner more than 24 hours after their last message without templates Hermes does not support yet. Its unofficial path, Baileys, risks a ban of the number, by Hermes's own documentation ([WhatsApp Cloud API](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/whatsapp-cloud)). Telegram needs neither, and is already the homelab's channel.

**Model and budget.** The owner proposed 10 EUR a month. At the OpenAI prices of 2026-12-13, an estimate of about 1,000 model calls a month (30,000 input tokens each, 80% cached, and 1,000 output) costs about 1.5 USD with `gpt-6-luna`, 13 with `gpt-6.1-terra` and 25 with `gpt-6.2-sol`. The owner chose `gpt-6.1-terra` with about 15 USD. OpenAI warns that the prepaid balance is not an instantaneous cutoff and can go slightly negative, so the alert is what keeps spend in view.

**Memory.** Engram is shared by the owner and smith, which reads public text. What Hermes saved there about the owner would reach smith. Hermes Agent's memory providers were filtered by where they keep data and who maintains them ([memory providers](https://hermes-agent.nousresearch.com/docs/user-guide/features/memory-providers)). A memory plugin runs inside Hermes, with its access.

**Hindsight in local mode.** Its plugin installs from Hermes's plugin catalog, and its local mode runs a separate daemon with local embedding and reranker models and an embedded PostgreSQL, which Hermes would download from PyPI and Hugging Face at first use ([Hindsight's Hermes plugin](https://github.com/hindsightai/hindsight/blob/main/hindsight-integrations/hermes/README.md)). The LXC reaches neither, so everything is baked into an image built in CI, with every version pinned. With its models the image is about 6.5 GB, and the daemon and its database add about 2 GB of memory to Hermes. The daemon's token counters are priced like Hermes's own, so its spend counts in the budget.

**Code and browser.** Hermes Agent's Docker backend can run without network (`docker_network: false`), but its browser runs in the same container by default ([configuration](https://hermes-agent.nousresearch.com/docs/user-guide/configuration)). The browser therefore runs apart from that container, through the proxy.

**How the browser is kept apart** ([#290](https://github.com/JSisques/homelab/issues/290)). In Hermes Agent v1.0.4 its own browser tool, `browser_exec`, runs Python the model writes as a process of Hermes, and `execute_code` runs its scripts there too: code in the container that holds the keys and reaches the OpenAI API and Telegram, where a bot token of an attacker's would carry the owner's data out. Both stay off. The browser is Playwright MCP instead, an MCP server in a container with nothing of Hermes's. Its container shares a source address with Hermes's, so Squid tells them apart by port: the browser reaches only a port of its own, through a relay on an internal network, and Hermes's hosts are never allowed there. Hermes reaches the browser through a second relay and stays off that network, so the browser never reaches Hermes. The approval bot asks only about denials on that port, and keeps one temporary list per client.

## Consequences

- An email or a page that fools the model still cannot send the owner's data out by these paths.
- Browsing a new site takes an approval at first, until the allowlist settles.
- What Hermes learns is not visible from the owner's coding sessions, nor theirs from Hermes.
- The host goes from about 3 GiB in use to about 10 or 11 GiB with this release, out of 15.5; Hindsight adds up to 2 more for the hermes LXC.
- Hindsight's plugin writes the OpenAI key to its profile file in Hermes's data folder, readable only by Hermes. The backups carry it, encrypted, as they carry the rest of that folder.
- Updating Hindsight is a change to the image's pins in Git, never an update inside the running container.
- The browser and the sandbox add a few hundred MB in use to the hermes LXC while idle, within its 6 GiB; their limits, 1G each, are not reserved.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| WhatsApp, official | A public URL, against ADR-0010, and no messages after 24 hours |
| WhatsApp, Baileys | Unofficial, and the number can be banned |
| Engram as its memory | Its memories would reach smith |
| Honcho, Supermemory, Mem0 cloud, Memori, RetainDB | The owner's data with a third party |
| OpenViking | Its server inherits every token of Hermes's environment, by Hermes's own documentation |
| ByteRover | Unsupported by Nous Research |
| Installing Hindsight at run time | PyPI and Hugging Face open to the LXC, and versions that change with any restart |
| Holographic from the start | The budget has not been shown not to hold; Holographic stays the fallback |
| Stopping Hermes for the backups | Hermes down every night, and the two copies of the backups would race to stop and start it |
| Free browsing | An injected instruction could send data out by visiting a page |
| Hermes Agent's own browser tool | It runs the model's Python in Hermes's container, beside its keys and its way out to the OpenAI API and Telegram |
| The browser on the proxy's general port | It would reach Hermes's hosts, Telegram among them, and a page could send data to an attacker's bot |
| One temporary list for every client | An approval for smith would open the domain to Hermes's browser too |
| A web interface behind Traefik | Another way to command an agent that holds the owner's email |
| `gpt-6-luna` | Weaker plans for the owner to approve |
| `gpt-6.2-sol` | About 25 USD a month at the estimated use |
