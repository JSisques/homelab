---
title: "ADR-0073: smith reaches GHCR only through a registry port of the egress proxy that only its Docker daemon uses"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0073: smith reaches GHCR only through a registry port of the egress proxy that only its Docker daemon uses

- **Status:** Accepted. Amends [ADR-0061](0061-egress-proxy-squid-from-debian-packages.md), [ADR-0065](0065-smith-lxc-and-the-proxmox-firewall.md) and [ADR-0067](0067-smith-work-container-image-built-by-ci-on-ghcr.md)
- **Date:** 2026-12-03

## Decision

**A second Squid port, for the registry only.** The egress proxy listens on `3129` as well as `3128`. `3129` tunnels only to `ghcr.io` and `pkg-containers.githubusercontent.com`, the registry of the [smith work container image](0067-smith-work-container-image-built-by-ci-on-ghcr.md) and the host it redirects layer downloads to. `3128` tunnels to everything else the allowlists hold, and denies those two hosts even when the approval bot adds them to the temporary list. Both ports accept only `192.168.0.207`.

| Port | Tunnels to | Used by |
|------|-----------|---------|
| `3128` | The permanent and the temporary list | apt, the Ansible tasks, smith's daemon and every container of the LXC |
| `3129` | `squid_registry_allowlist` in [`network/lxc.yaml`](../../network/lxc.yaml) | The Docker daemon of the `smith` LXC, to pull images |

**The daemon pulls on `3129`, its containers cannot reach it.** The drop-in `/etc/systemd/system/docker.service.d/egress-proxy.conf` gives the daemon `http://egress-proxy.homelab.jsisques.net:3129`. Containers keep `http://192.168.0.206:3128` from `/root/.docker/config.json`. The same drop-in adds a rule to the `DOCKER-USER` chain on every start of the daemon:

```text
DOCKER-USER -p tcp -d 192.168.0.206 --dport 3129 -j REJECT --reject-with tcp-reset
```

Traffic from a container is forwarded through the LXC and crosses `DOCKER-USER` first. The daemon's own connections leave from the LXC and never do. The rule is added in `ExecStartPost`, so a daemon that cannot add it fails to start, and `smith-daemon.service`, ordered after `docker.service`, starts its first run with the rule in place. Docker never changes the rules of `DOCKER-USER` itself.

**The Proxmox firewall of `smith`** allows `192.168.0.206:3129` next to `3128`, and the blackbox exporter probes both ports.

## Context

[#151](https://github.com/JSisques/homelab/issues/151) put `ghcr.io` and `pkg-containers.githubusercontent.com` on the permanent list. Squid sees every process of the LXC, and every container in it, as `192.168.0.207`, so the work container, which runs the model and the tests of pull requests, could also download any public GHCR package. The review of [#180](https://github.com/JSisques/homelab/pull/180) raised it as a non-blocking warning, and [#181](https://github.com/JSisques/homelab/issues/181) asks for only the daemon to reach GHCR. The owner chose the second port on 2026-12-03.

The Docker daemon already read its proxy from its systemd drop-in, and containers theirs from root's Docker CLI configuration, so each could point at a different port with no other change. The daemon does not run `docker pull` at deploy: `docker run` pulls the image the first time a run needs it, which can be hours after the deploy. The work container gets no Docker socket and does not run with `--network host`, so it has no other way to the daemon's port.

## Consequences

- A container of `smith` that sends `CONNECT ghcr.io:443` gets `403` on `3128`, and its connection to `3129` is reset. The `Squid config` CI check runs both from a container of a Docker daemon installed with the base role's egress tasks, and a pull of a GHCR image through that daemon ([repository.md](../operations/repository.md#ci-checks)).
- Any process of the LXC that is not in a container could still use `3129`. Only the daemon, root's processes and smith's daemon run there; smith's daemon is root through the `docker` group anyway ([ADR-0070](0070-smith-runs-the-work-container-and-works-its-pull-requests.md)).
- The deploy that brings this changes the egress proxy and the `smith` LXC. Until both are deployed, a run that needs to pull the image fails and is retried on the next cycle. The base role restarts Docker when it reports another proxy or lacks the rule, which stops a run in progress, as any change of the drop-in already did.
- A denial on `3129` reaches the approval bot as any other, but approving it changes nothing: the temporary list is not read on that port. A new registry host is added to `squid_registry_allowlist` and merged.
- Pulling from another registry, such as Docker Hub, needs its hosts in `squid_registry_allowlist`.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Pulling the image only during the deploy, through a domain the deploy allows and removes | The daemon pulls when a run starts, not at deploy. Pulling at deploy would need `--pull never` and a deploy that writes to the approval bot's temporary list, which only the bot owns |
| Keeping GHCR on the permanent list, with the risk written down | The work container keeps a download path it does not need. `registry.npmjs.org` is already allowed, so the exposure is small, but closing it is a few lines |
| A `DOCKER-USER` rule that drops GHCR by its host | Containers send `CONNECT` to the proxy's address; the host is inside the request, which iptables does not read |
| A second proxy LXC for the daemon | One more LXC to deploy and monitor for two hosts |
