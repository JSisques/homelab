---
title: "ADR-0053: CI also checks that every Compose service restarts unless stopped"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0053: CI also checks that every Compose service restarts unless stopped

- **Status:** Accepted
- **Date:** 2026-11-30
- **Supersedes:** the **Checking in CI** alternative rejected by [ADR-0052](0052-every-compose-service-restarts-unless-stopped.md). The rest of ADR-0052 stands, the check of the deploy included

## Decision

| Topic | Decision |
|-------|----------|
| Check | A CI job, `Compose restart policy`, fails when a service in the `compose.yaml` of any `<domain>/<lxc>/` does not set `restart: unless-stopped`, naming the LXC and the services |
| Templates | A `compose.yaml.j2` is first rendered with every `<domain>/lxc.yaml` by [`platform/services-render.yaml`](../../platform/services-render.yaml), as the deploy renders it, and the rendered file is checked |
| How it reads the file | `yq`, with YAML anchors and merge keys resolved. Not `docker compose config`, which needs the `.secrets` file that only exists in the LXC |
| The deploy's check | Kept ([ADR-0052](0052-every-compose-service-restarts-unless-stopped.md)). It reads the file Docker will use, so it still refuses what CI cannot see |
| Required on `main` | After its first run on `main`, as every check ([ADR-0023](0023-ci-checks.md)) |

## Context

ADR-0052 rejected a CI check because a `compose.yaml` may be a `.j2` template, and CI would have to render it as Ansible does. Since then, `platform/services-render.yaml` renders the templates of every LXC for the `Prometheus config` check, so that reason no longer holds.

Without a CI check, a service without the line is found only when the deploy agent applies the release: the release is already published, and that LXC fails its deploy until another release fixes it.

## Consequences

- A service without `restart: unless-stopped` fails the pull request, before it is merged and released.
- The rule is checked twice, in CI and in the deploy. The deploy's check also covers what `yq` does not resolve as Compose does, such as `include` and `extends`.
- Only `compose.yaml` and `compose.yaml.j2` are checked, the names [platform.md](../architecture/deployment.md#domain-services) documents.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| `docker compose config` in CI | Fails on the `env_file` of `.secrets`, which CI does not have, and would need a fake one per LXC |
| Only the CI check, without the deploy's | CI reads the repository, not the project Docker runs. The deploy's check costs one read-only command |
