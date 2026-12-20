---
title: "ADR-0036: The OpenTofu root module lives at the repository root"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0036: The OpenTofu root module lives at the repository root

- **Status:** Accepted
- **Date:** 2026-11-29
- **Extends:** [ADR-0026](0026-single-opentofu-state.md), deciding where its one root module lives

## Decision

The root module of [ADR-0026](0026-single-opentofu-state.md) is the `*.tf` files at the **repository root**, together with `.terraform.lock.hcl`. `tofu` runs from the root.

Modules it calls, such as the LXC base module, live in the domain that owns them ([ADR-0003](0003-repository-layout-by-domain.md)).

## Context

ADR-0026 decided one root module for the whole homelab, but not where it lives. ADR-0003 forbids folders by tool, such as `opentofu/`. The root module collects every `*/lxc.yaml` ([ADR-0025](0025-lxc-definitions-in-domain-inventories.md)), so it belongs to no single domain.

## Consequences

- `fileset(path.root, "*/lxc.yaml")` reads every domain inventory with no `../` paths.
- The deploy agent and the bootstrap run `tofu` from the repository checkout, with no `-chdir`.
- The root gains a few `.tf` files.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| `platform/` | `platform/` holds the ground every domain stands on ([ADR-0017](0017-platform-includes-the-host.md)), not the code that orchestrates every domain; it would read `../*/lxc.yaml` |
| An `opentofu/` folder | A folder by tool, which ADR-0003 rejects |
