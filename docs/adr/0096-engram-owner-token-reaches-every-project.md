---
title: "ADR-0096: The owner's Engram token reaches every project, and the PC chooses which ones it syncs"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0096: The owner's Engram token reaches every project, and the PC chooses which ones it syncs

- **Status:** Accepted. Amends [ADR-0063](0063-engram-lxc-compose-and-managed-users.md)
- **Date:** 2026-12-15

## Decision

`ENGRAM_CLOUD_ALLOWED_PROJECTS` in [`ai/engram/compose.yaml`](../../ai/engram/compose.yaml) is `*` instead of `homelab,skills,portfolio,agent-radar`. The owner's `ENGRAM_CLOUD_TOKEN` may sync any project name, and the filter is the client: autosync on the owner's PC replicates only the projects enrolled there, one `engram cloud enroll <project>` each.

Managed users are not affected: they ignore `ENGRAM_CLOUD_ALLOWED_PROJECTS` and reach only the projects granted to them, so smith still gets `403` on any project it was not granted.

## Context

- **The owner's PC holds more projects than the four of the list.** On 2026-12-15, `engram projects list` showed eleven projects with observations; eight of them got `403`, so their memories lived only on the PC ([#307](https://github.com/JSisques/homelab/issues/307)).
- **Every new project was a change to `compose.yaml` and a deploy** before its memories could leave the PC.
- **Engram v3.7.2 accepts `*`**: it allows any project name while still requiring a non-empty project on each request. Managed principals use their grants, never this list (Engram `DOCS.md`, *Cloud runtime envs*, checked on 2026-12-15).
- **Only the owner holds `ENGRAM_CLOUD_TOKEN`.** It lives in the `.env` of the control LXC and the owner's password manager; smith has its own managed token ([ADR-0063](0063-engram-lxc-compose-and-managed-users.md)).

## Consequences

- A new project needs only `engram cloud enroll <project>` on the PC, with no change in Git and no deploy.
- A project enrolled by mistake reaches the cloud. Removing it is a manual cleanup on the server.
- Git no longer lists the cloud's projects: the owner's PC, with `engram cloud status`, is where the enrolled ones are seen.
- A leaked `ENGRAM_CLOUD_TOKEN` reads every project instead of four. It already read the main one, `homelab`.
- The `Engram config` CI check expects the owner's token to pull an unknown project with `200`, and smith's with `403` ([repository.md](../operations/repository.md)).

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Keeping the explicit list and adding the eight projects | Every later project would still need a change in Git and a deploy, which is why memories stayed on the PC |
| A managed user for the owner with one grant per project | The same per-project step, done through the admin API instead of Git, and a second owner token to keep |
