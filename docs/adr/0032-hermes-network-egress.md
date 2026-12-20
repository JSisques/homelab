---
title: "ADR-0032: Hermes cannot reach the LAN, and reaches the internet only through an allowlist proxy"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0032: Hermes cannot reach the LAN, and reaches the internet only through an allowlist proxy

- **Status:** Accepted. Amended by [ADR-0058](0058-smith-agent-daemon-and-work-container.md): the agent, its GitHub Apps, its bot and its LXC are renamed `smith`
- **Date:** 2026-11-28

## Decision

**LAN:** blocked by default by the Proxmox firewall on the Hermes LXC, managed with OpenTofu. Hermes may reach only:

- Engram Cloud, directly on its HTTPS port in the `engram` LXC, never through Traefik ([ADR-0031](0031-hermes-engram-memory-scope.md))
- The egress proxy, on its proxy port

It cannot reach the Proxmox host, the deploy agent, the NAS, or any other service. **It has no DNS either**: Squid resolves the names of what Hermes requests, and the addresses of the proxy and Engram Cloud are fixed in the Hermes LXC configuration (`/etc/hosts`).

**Internet:** only through an **egress proxy** with a domain allowlist. The base allowlist holds GitHub, the model providers' APIs, and the package registries the owner approves.

**The proxy is Squid**, from the Debian 13 packages ([ADR-0028](0028-bpg-provider-and-debian-13.md)):

- It filters HTTPS by the host of the `CONNECT` request (`dstdomain`), without decrypting TLS.
- The permanent allowlist is a file from Git. The temporary allowlist is a separate file that the approval bot writes and cleans up when entries expire.
- After either file changes, `squid -k reconfigure` reloads them without dropping connections.
- The approval bot reads denials from the Squid access log. The access log also goes to Loki.

**Hermes cannot bypass the proxy.** `HTTPS_PROXY` is only a convention that Hermes could ignore, so the Proxmox firewall blocks every outbound connection from the Hermes LXC except to the proxy and the LAN destinations listed above.

**A domain outside the allowlist:**

1. The proxy blocks the request.
2. The **approval bot** sends the owner a Telegram message with the domain and the reason.
3. If the owner approves, the domain is allowed **temporarily**, at once. The permission expires when the current issue ends, or after 24 hours at most.
4. If the domain is needed permanently, Hermes opens an issue in `homelab` proposing it. The owner makes the change, merges it, and the deploy agent applies it.

**Where each piece runs:**

| Piece | Runs in | Holds |
|-------|---------|-------|
| Egress proxy and approval bot | Its own LXC in the `network` domain | The allowlist, the temporary permissions, the approval bot token |
| Hermes | Its own LXC in the `ai` domain | The notification bot token |

**Two Telegram bots:**

| Bot | Used for | Token held by |
|-----|----------|---------------|
| Notification bot | Hermes tells the owner a pull request is ready | Hermes |
| Approval bot | Domain approvals. Accepts replies only from the owner's chat | Only the proxy LXC |

**Two GitHub identities:**

| GitHub App | Installed on | Permissions |
|------------|--------------|-------------|
| Hermes work app | The allowed repositories only ([ADR-0030](0030-hermes-issue-to-pull-request-agent.md)) | Code, pull requests, issues |
| Hermes notify app | `homelab` only | Create issues only |

Hermes never works on `homelab`. Only the owner changes it.

## Context

Hermes runs code from pull requests and processes text from public repositories, while holding tokens for GitHub, the model providers, and Engram. An injected instruction could try to move into the LAN, or send those tokens and the repository contents to a server it controls.

- **A firewall filters by IP, not by domain.** A domain allowlist needs a proxy. The LAN block, which is by IP, stays in the Proxmox firewall.
- **Both controls live outside the Hermes LXC**, so that a Hermes with root inside its container cannot change its own rules.
- **Allowlist without on-demand approval:** a pilot would stall on every missing registry.
- **Approval applied without expiry:** permissions would pile up outside Git.

The temporary permissions are runtime state that clears itself, so permanent changes still go through Git ([ADR-0001](0001-single-deployment-path.md)).

**GitHub App permissions apply to every repository the app is installed on.** Installing the work app on `homelab` so Hermes could open issues there would also let it push code there. A second app with only issue permissions avoids that.

No current or planned repository needs Hermes to reach the LAN.

## Consequences

- Hermes cannot reach the infrastructure, even if instructed to.
- Data leaving through the internet is limited to allowed domains.
- A request to a new domain waits for the owner's reply on Telegram.
- Approval fatigue is the residual risk. An injected instruction can request an exfiltration domain with a plausible reason. The owner must read the domain, not only the reason.
- Issues that the notify app opens in `homelab` were written by an agent that reads public text. They are suggestions to review, never instructions.
- If Hermes is compromised, the worst it can do in `homelab` is open unwanted issues.
- Two more GitHub Apps and two Telegram bots to manage.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Open internet access | An injected instruction could send tokens and code anywhere |
| Smokescreen | Built for egress allowlists, but not for reloading lists at runtime |
| Tinyproxy | More limited filtering |
| A proxy written for this homelab | A security boundary written from scratch |
| A proxy that decrypts TLS | More risk and complexity, and not needed to filter by domain |
| Relying on `HTTPS_PROXY` alone | Hermes could ignore it and connect directly |
| Reaching Engram Cloud through Traefik | Traefik fronts every service. Reaching it would let Hermes request any of them |
| DNS through AdGuard | Data can be sent out encoded in DNS queries, such as `<data>.attacker-domain.com`, which AdGuard forwards to the attacker's DNS server. The proxy never sees them |
| Allowlist changed only by pull request | Every new domain would cost a merge plus a polling cycle |
| Approval from Telegram applied permanently | Permanent configuration outside Git, never reviewed |
| Firewall rules inside the Hermes LXC | Hermes, with root in its container, could remove them |
| Proxy in the Traefik LXC | A flaw in the proxy, reached by an untrusted client, would expose the entry point of every service |
| Proxy in the `ai` domain | It is network infrastructure, and other services may need an egress allowlist later |
| One Telegram bot for notifications and approvals | Hermes would hold the token that approves domains |
| The work app also installed on `homelab` | It would get code permissions there |
| Hermes reports new domains only on Telegram | A permanent change would not leave a record to act on |
