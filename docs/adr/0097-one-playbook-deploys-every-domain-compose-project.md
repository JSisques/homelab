---
title: "ADR-0097: One shared playbook deploys the Compose project of every LXC"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0097: One shared playbook deploys the Compose project of every LXC

- **Status:** Accepted (**In the LXC** decision superseded by [ADR-0050](0050-services-recreated-by-folder-compose-every-run-removed-files-deleted.md))
- **Date:** 2026-11-30
- **Renumbered:** from ADR-0048, which another ADR also used.
- **Extends:** [ADR-0042](0042-deploy-lock-and-apply-steps.md), whose fixed list of playbooks gains one, and [ADR-0003](0003-repository-layout-by-domain.md), which puts each domain's Compose files in its folder without saying where

## Decision

| Topic | Decision |
|-------|----------|
| Playbook | One playbook, **`platform/services.yaml`**, with every `<domain>/lxc.yaml` as inventory. The agent runs it after `platform/base.yaml`, first with `--check --diff` like the others ([ADR-0024](0024-plan-guard-before-apply.md)). It reaches each LXC through the host with `pct exec` ([ADR-0038](0038-ansible-reaches-lxc-through-the-host.md)) |
| Where the services of an LXC live | The folder **`<domain>/<lxc>/`**, named after the LXC's host in the inventory, with a `compose.yaml` and the files its services read. An LXC without that folder runs no services and is skipped |
| Templates | A file ending in `.j2` is rendered with the inventory before it is copied, and loses the extension. Every `<domain>/lxc.yaml` is loaded, so a template can list every LXC, for example the Prometheus scrape targets. Every other file is copied as it is |
| In the LXC | The folder is copied to **`/opt/services/`**. When anything in it changed, the playbook runs `docker compose up -d --remove-orphans` there. Compose recreates only the containers whose image or configuration changed, so the health check of changed containers still applies ([ADR-0043](0043-health-check-of-changed-containers.md)) |
| Removed services | A service removed from `compose.yaml` loses its container through `--remove-orphans`. Its named volumes are kept |
| Secrets | The Compose project reads the secrets file of its LXC with `env_file` ([ADR-0034](0034-per-lxc-secrets.md)) |
| Domain playbooks | None for now. A domain that needs more than Compose adds its own playbook, and a new ADR, when it happens |

## Context

The agent only runs `platform/host/host.yaml` and `platform/base.yaml` ([ADR-0042](0042-deploy-lock-and-apply-steps.md)). No domain can deploy its Docker Compose project, and `monitoring` is the first that needs it ([ADR-0047](0047-monitoring-stack.md)).

## Consequences

- Adding a service is adding files to `<domain>/<lxc>/`. No Ansible is written and the agent does not change again.
- The agent changes once: one more playbook in its fixed list.
- Every domain deploys the same way, and a domain with an unusual need has no hook until it gets its own playbook.
- Images are pinned in `compose.yaml`, where Renovate updates them ([ADR-0014](0014-dependency-updates-with-renovate.md)).

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| A playbook per domain, `<domain>/deploy.yaml`, found by the agent and using a shared `compose` role | Every domain repeats the same playbook, and the agent has to discover them |
| `community.docker.docker_compose_v2` | One more collection to pin for one command. The command runs only when a file changed, which is what the module would check |
