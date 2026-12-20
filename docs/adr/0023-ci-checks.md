---
title: "ADR-0023: CI checks"
owner: TBD
sources:
  - TBD
verified: dba8480
status: current
---
# ADR-0023: CI checks

- **Status:** Accepted, rule 2 amended by [ADR-0089](0089-slow-ci-checks-run-only-when-their-paths-change.md)
- **Date:** 2026-11-27

## Decision

| Check | Protects |
|-------|----------|
| **PR title follows Conventional Commits** | The version release-please computes |
| gitleaks | Against secrets committed to a public repository ([ADR-0006](0006-secrets-management.md)) |
| ruff + pytest | The deploy agent ([ADR-0020](0020-deploy-agent-in-python.md)) |
| `tofu fmt -check` + `tofu validate` | OpenTofu code |
| ansible-lint | Ansible code |
| promtool check config, on the configuration rendered from the inventories, with its rule files | The Prometheus configuration and its alert rules |
| promtool test rules | What each alert rule fires on |
| `loki -verify-config` | The Loki configuration |
| amtool check-config | The Alertmanager configuration |
| Grafana started with its provisioning files | The Grafana data sources, dashboard folder and dashboards |
| `blackbox_exporter --config.check` | The blackbox exporter configuration |
| `restart: unless-stopped` on every service, on the `compose.yaml` rendered from the inventories | The restart policy of every Compose service ([ADR-0053](0053-ci-checks-the-compose-restart-policy.md)) |
| shellcheck | The bootstrap script |
| actionlint | The GitHub Actions workflows |
| Documentation link check | Links between documents |

Two rules:

1. **Each check is added in the same pull request as the first code it checks.** No check exists before its code.
2. **Required checks have no path filters.** A required check that does not run because a pull request does not touch its paths stays pending and blocks the merge.

## Context

Branch protection needs real check names from a first CI run ([repository.md](../operations/repository.md)).

## Reasoning

Squash merges use the pull request title as the commit message (`squash_merge_commit_title = PR_TITLE`), and release-please computes versions from commit messages ([ADR-0008](0008-release-versioning.md)). A title it cannot parse produces no release; an accidental `feat!:` produces a major version. Validating the title is therefore the check that protects the version.

## Consequences

- Branch protection is configured, and extended, as each check first runs on `main`.
- Every check runs on every pull request, including documentation-only ones.
