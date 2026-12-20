---
title: "ADR-0050: A changed service folder recreates its service, Compose runs on every deploy, and removed files are deleted"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0050: A changed service folder recreates its service, Compose runs on every deploy, and removed files are deleted

- **Status:** Accepted
- **Date:** 2026-11-30
- **Supersedes:** the **In the LXC** decision of [ADR-0097](0097-one-playbook-deploys-every-domain-compose-project.md), which runs Compose only when a file changed and leaves a file removed from the repository in the LXC. The rest of ADR-0097 stands

## Decision

| Topic | Decision |
|-------|----------|
| Files of a service | The files a service reads go in **`<domain>/<lxc>/<service>/`**, the folder named after the service in `compose.yaml`. Files at the root of `<domain>/<lxc>/`, `compose.yaml` included, belong to no service |
| A changed service folder | When a file in `<service>/` is added, changed or deleted, `platform/services.yaml` runs **`docker compose up -d --force-recreate --no-deps <service>`**, once per service, after the project's own `up`, while the folder exists or `compose.yaml` defines the service. The services to recreate are recorded in **`/opt/services/.recreate`** before Compose runs, and the file is removed only when the recreate succeeds, so a failed one is retried by the next run. A folder that matches no service fails the run, with Compose's `no such service`, on every run until it is renamed or removed |
| Compose runs on every deploy | `docker compose up -d --remove-orphans` runs on every real run, not only when a file changed. The task reports a change only when Compose creates, recreates, starts or removes a container. Never in a `--check` run |
| Removed files | The playbook records the files it copied in **`/opt/services/.deployed`**, one path per line. A file in that list and no longer in the repository is deleted, and so is a directory it leaves empty. Files a service writes are never in the list, so they are never deleted. Only files are deleted, never a directory with its contents, and a path that could leave `/opt/services/` or name it whole is skipped, so a hand-edited list cannot delete service data. A file in the repository named `.deployed` or `.recreate` at the root, or a file and a template that render to the same path, fails the run |
| Health check | Every recreated container counts as changed, so it goes through the health check of changed containers ([ADR-0043](0043-health-check-of-changed-containers.md)) |

## Context

[ADR-0097](0097-one-playbook-deploys-every-domain-compose-project.md) runs `docker compose up -d --remove-orphans` when anything in the folder changed, and relies on Compose to recreate what needs it. Its implementation, `platform/services.yaml`, showed three gaps.

**Compose ignores the contents of mounted files.** Tested in CT 201 with Compose 5.8.1, replacing each file as Ansible does, writing a temporary file and renaming it over the old one, then running `docker compose up -d`:

| How the file reaches the container | Recreated | What the container reads |
|------------------------------------|-----------|--------------------------|
| Bind mount of the file | No | The old contents: the mount keeps the replaced file, so even a reload of the service reads it |
| Bind mount of its directory | No | The new contents, which the service reads only if it reloads |
| `configs:` with `file:` | No | The old contents |
| Any of them, with `--force-recreate <service>` | Yes | The new contents |

On Compose 5.7.1, `configs:` with `content:` was not recreated either, and kept the old contents. Compose hashes the service definition, not the contents of its files; the pull request that would change it, [docker/compose#11931](https://github.com/docker/compose/pull/11931), was closed without merging.

**A failed `up` is never retried.** The files are copied before Compose runs. When `up` fails, for example on an image pull, the next run finds nothing changed and does not run it again.

**A removed file stays.** A template or configuration file removed from the repository stays in `/opt/services/`. Deleting every file not in the repository is not an option: a service may write its data under its folder.

## Consequences

- Changing a configuration file reaches its service with no step in the service itself, whatever the service and however the file is mounted, a single-file bind mount included.
- A service whose folder changed is stopped and started: a few seconds without it. On its first deploy, its container is created, then recreated once.
- The layout of `<domain>/<lxc>/` becomes a rule: a file a service reads belongs in the folder named after it.
- A failed `up` is retried by the next agent run, as soon as its cause, such as a registry being down, goes away.
- `docker compose up` runs in every LXC with services on every deploy. It changes nothing when everything is up to date.
- Only the playbook's own files are deleted. A file copied before `.deployed` exists is not in it, and is not deleted until it is copied again.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| A label with a hash of the service's files in `compose.yaml.j2` | Plain Compose, but it holds only while every author remembers it in every service. A forgotten label fails silently: the service keeps running the old configuration |
| Mounting directories, and letting each service reload | Depends on each service, not every service can reload, and a single-file mount still serves the old file |
| `configs:` with `content:` | Not recreated either: the container keeps the old contents |
| Recreating every service of the LXC when any file changed | Restarts services whose configuration did not change |
| Deleting every file in `/opt/services/` that is not in the repository | Deletes the data services write under their folders |
| Running Compose only when a file changed, as ADR-0097 did | A failed `up` is never retried |
