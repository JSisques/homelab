---
title: "ADR-0052: Every Compose service restarts unless stopped, and the deploy refuses one that does not"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0052: Every Compose service restarts unless stopped, and the deploy refuses one that does not

- **Status:** Accepted
- **Date:** 2026-11-30
- **Extends:** [ADR-0097](0097-one-playbook-deploys-every-domain-compose-project.md), which deploys every domain's Compose project without saying what happens to its containers when Docker, the LXC or the host restarts

## Decision

| Topic | Decision |
|-------|----------|
| Rule | Every service in a `compose.yaml` of `<domain>/<lxc>/` sets **`restart: unless-stopped`** |
| Check | `platform/services.yaml` reads the project in the LXC with `docker compose config --format json` before `docker compose up`, and fails that LXC, naming the services, when any of them has another value or none. Nothing of that project is started or recreated |
| Where it is documented | The rules of *Domain services* in [platform.md](../architecture/deployment.md#domain-services) |
| One-shot services | None for now. A domain that needs a service that runs once and exits proposes the exception, and a new ADR, when it happens |

## Context

A container with no restart policy stays stopped after anything that stops it, and Docker's default is no policy. In this homelab that happens without anyone touching the service:

- **Docker restarts.** The base role's package updates upgrade `docker-ce`, whose package restarts the daemon (`_dh_action=restart` in `docker-ce.postinst`, checked in CT 201). The base role also restarts it when `daemon.json` changes ([#82](https://github.com/JSisques/homelab/issues/82)).
- **The LXC or the host reboots.** Every LXC starts with the host (`onboot: 1`), and the host reboots in its maintenance window ([ADR-0016](0016-host-reboot-maintenance-window.md)). Docker starts at boot, but not the containers.
- **The process exits.** A crash leaves the container exited.

[ADR-0050](0050-services-recreated-by-folder-compose-every-run-removed-files-deleted.md) runs `docker compose up` on every deploy, which starts a stopped container again. That covers a Docker restart during a deploy, but not a reboot or a crash: the next deploy may be hours away, since the agent only applies new releases.

`docker compose config --format json` leaves `restart` out of a service that does not set it (checked with Compose 5.8.1 in CT 201), so a missing policy is visible to the check.

## Consequences

- A service comes back on its own after a Docker restart, a reboot of its LXC or the host, and a crash, with Docker's growing delay between attempts.
- A crashing service restarts in a loop instead of staying down. The health check already treats 3 restarts as a failure ([ADR-0043](0043-health-check-of-changed-containers.md)), and the restart count is published per container ([ADR-0049](0049-container-state-as-a-textfile-metric.md)), so the loop is seen.
- A container stopped by hand with `docker stop` stays stopped across Docker restarts and reboots, until `docker compose up` or `docker start`. The next deploy starts it again (ADR-0050).
- A service written without the line fails its deploy, with the service named, instead of failing silently at the next reboot.
- The check runs on real runs only: a `--check` run reads the files still in the LXC, not the new ones.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| No rule, Docker's default `no` | Every reboot of the host leaves every service down until the next deploy |
| `restart: always` | Also starts at the next Docker restart a container stopped by hand, during maintenance for example |
| `restart: on-failure` | Docker does not start the container again when the daemon restarts, so it stays down after a Docker upgrade or a reboot |
| `live-restore: true` in `daemon.json` instead | Keeps containers running only while the daemon restarts. It does nothing for a reboot or a crash. It can still be added later to avoid the seconds of downtime of a Docker upgrade |
| Checking in CI | A `compose.yaml` may be a `.j2` template rendered with the inventory, so CI would have to render it like Ansible does. The deploy reads the file Docker will actually use |
| Starting stopped containers from a timer or the deploy agent | Rebuilds what Docker's restart policy already does |
