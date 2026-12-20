---
title: "ADR-0061: The egress proxy is Squid installed with apt in its own LXC, by a role the inventory lists, and only smith may use it"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0061: The egress proxy is Squid installed with apt in its own LXC, by a role the inventory lists, and only smith may use it

- **Status:** Accepted. Amended by [ADR-0073](0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md): a second port, `3129`, for the registry only. Amended by [ADR-0094](0094-hermes-personal-assistant.md): each client has its own lists, a third port, `3130`, for Hermes's browser only, and one temporary list per client, `temporary-<client>.txt`, instead of `temporary.txt` ([#290](https://github.com/JSisques/homelab/issues/290))
- **Date:** 2026-11-30

## Decision

| Topic | Decision |
|-------|----------|
| LXC | `egress-proxy`: CT `206`, `192.168.0.206`. 1 core, 512 MiB and 8 GB of disk ([ADR-0022](0022-ip-addressing-plan.md)) |
| `smith` | CT `207`, `192.168.0.207` is reserved for the `smith` LXC, the only client the proxy accepts |
| How Squid is installed | The `squid` package of Debian 13, installed in the LXC by the Ansible role `platform/roles/squid`, not in Docker Compose ([ADR-0028](0028-bpg-provider-and-debian-13.md), [ADR-0032](0032-hermes-network-egress.md)) |
| How the role is applied | An LXC lists the roles it needs as `lxc_roles` in its inventory. `platform/base.yaml` applies them after the base role. Most LXCs list none |
| Port and filter | `3128`. Only `CONNECT` to port `443`, allowed when the host of the request is written exactly as an entry of the permanent or the temporary list. Hosts are compared without DNS lookups (`dstdomain -n`), so a subdomain or an IP address matches no entry |
| Permanent list | `squid_allowlist` in `network/lxc.yaml`, written to `/etc/squid/allowlist/permanent.txt` on every deploy |
| Temporary list | `/etc/squid/allowlist/temporary.txt`, created empty when missing and never written by a deploy. The approval bot owns it ([#146](https://github.com/JSisques/homelab/issues/146)) |
| Reload | A deploy that changes the configuration or the permanent list runs `squid -k parse`, then `squid -k reconfigure`. The change is recorded in `/etc/squid/reconfigure.pending` until the reconfigure succeeds, so a deploy that fails in between leaves it to the next one |
| Access log | `/var/log/squid/access.log`, for the approval bot, and the systemd journal, which Alloy ships to Loki as `unit="squid.service"` ([ADR-0047](0047-monitoring-stack.md)) |
| Claude Code telemetry | `http-intake.logs.us5.datadoghq.com`, recorded in [ADR-0035](0035-hermes-credentials.md), is not allowed. smith turns Claude Code's telemetry off instead |

The base allowlist: `github.com`, `api.github.com`, `codeload.github.com`, `objects.githubusercontent.com`, `api.anthropic.com`, `opencode.ai` and `registry.npmjs.org`.

## Context

- **`platform/services.yaml` recreates a Compose service whenever a file in its folder changes** ([ADR-0050](0050-services-recreated-by-folder-compose-every-run-removed-files-deleted.md)). With Squid in Compose and the list in its folder, a new domain would restart the proxy and cut every open tunnel. [ADR-0032](0032-hermes-network-egress.md) requires the lists to reload without that.
- **Checked on 2026-11-30 with Squid 6.13 from Debian 13**, in a Debian 13 container running systemd, as the `Squid config` CI check runs it: `squid -k reconfigure` keeps a tunnel that is moving data open, with the same process. An idle tunnel to `api.github.com` was closed after about 5 seconds with or without a reconfigure: that is GitHub's own idle timeout, not Squid.
- **The deploy agent runs three fixed playbooks** ([ADR-0097](0097-one-playbook-deploys-every-domain-compose-project.md)). A role applied by `platform/base.yaml` needs no change to the agent.
- **The Datadog intake accepts logs from any account whose API key the sender has.** An injected instruction in smith could send data to an account of its own through it, while the allowlist would show only a Claude Code domain.

## Consequences

- Squid is upgraded with every other package by the base role's `apt dist-upgrade`.
- The deploy agent's [health check](../features/deploy-agent/operations.md#health-check) only reads Docker containers, so it does not see Squid. The role fails the deploy if `squid -k parse` rejects the configuration or `squid -k check` finds no running Squid.
- A configuration Squid rejects fails the deploy before Squid is told to load it. The running proxy keeps the previous one, but would not start with the new one after a reboot until it is fixed.
- Without the pending record, a deploy that wrote the files and then failed would leave the next one with nothing changed to notice: Squid would keep the old lists, and a domain removed from them would stay allowed.
- A new permanent domain is a change to `network/lxc.yaml`, reviewed like any other.
- smith must set `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` for Claude Code. If it does not, its telemetry is denied and shows in Loki.
- The `smith` LXC must use CT `207` and `192.168.0.207`, or the proxy refuses it.
- The Proxmox firewall rule that forces smith through the proxy ([ADR-0032](0032-hermes-network-egress.md)) is built with the `smith` LXC, not here.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Squid in Docker Compose, from an image built on `debian:trixie` | A changed list would recreate the container and cut open tunnels, unless `platform/services.yaml` learned an exception, and the image would only get Squid updates when rebuilt |
| `ubuntu/squid` image | Not Debian 13 ([ADR-0028](0028-bpg-provider-and-debian-13.md)), and the same recreate problem |
| A new playbook for the proxy | The deploy agent would need to know about it, and every other LXC with installed software would add another |
| Entries with a leading dot, such as `.github.com` | Would allow every subdomain, more than smith needs |
| Allowing the Datadog intake | An exfiltration path that looks like a Claude Code domain |
| Waiting for [#139](https://github.com/JSisques/homelab/issues/139) to merge before listing `opencode.ai` | It found the endpoint already. If it changes, the list changes with it |
