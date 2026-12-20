---
title: Glossary
owner: TBD
sources:
  - control/agent/**
  - ai/smith/**
  - ai/hermes-gateway/**
  - network/approval-bot/**
  - network/lxc.yaml
  - platform/roles/squid/**
  - platform/roles/service_backup/**
  - docs/adr/**
verified: e4d4ef2
status: current
---

# Glossary

Alphabetical. Every meaning points at the code or the ADR that defines it.

| Term | Meaning | Not to be confused with | In code |
|---|---|---|---|
| ADR | An Architecture Decision Record: a numbered document in `docs/adr/` that records one decision; accepted decisions are never rewritten | — | [`docs/adr/`](adr/), next number after the highest existing one |
| action log | The one JSON line per step of a hermes-gateway plan, logged to Loki | — | `ai/hermes-gateway/src/hermes_gateway/plans.py:Gateway._step` |
| allowlist | The permanent list of domains the egress proxy allows for one client; a host in one client's list is never allowed to another client | temporary allowlist | `network/lxc.yaml` (`squid_client_lists[].allowlist`), `platform/roles/squid/defaults/main.yaml` |
| approvable denial | A Squid denial of a client's request to a host not in its allowlist, which the approval bot asks the owner about before allowing it for 24 hours | — | `platform/roles/squid/templates/squid.conf.j2` (`acl approvable_*`), `network/approval-bot/src/approval_bot/access_log.py:parse_denial`, [ADR-0062](adr/0062-approval-bot-systemd-service-with-buttons.md) |
| approval bot | The systemd service on the egress-proxy LXC that asks the owner on Telegram about approvable denials and writes the approvals to each client's temporary allowlist | — | `network/approval-bot/`, [ADR-0062](adr/0062-approval-bot-systemd-service-with-buttons.md) |
| browse port | Squid's port 3130, which only Hermes's browser reaches, through the relay in the hermes LXC | registry port 3129 | `network/lxc.yaml:squid_browse_port` (:164), `platform/roles/squid/templates/squid.conf.j2:22` |
| changed container | A container whose state differs between the before and after snapshots of a deploy; only these are health-checked after a deploy | — | `control/agent/src/deploy_agent/health.py:_changed` (:110), [ADR-0043](adr/0043-health-check-of-changed-containers.md) |
| CI attempt | One of up to three CI runs smith posts for a pull request since its reset point, labelled `CI attempt <k> of 3` | — | `ai/smith/daemon/src/smith_daemon/rules.py:attempt_number` (:269) |
| deploy agent | The Python agent on the control LXC that polls GitHub every 5 minutes and applies each new release with OpenTofu and Ansible | smith | `control/agent/`, [ADR-0004](adr/0004-pull-based-deployment.md), [ADR-0020](adr/0020-deploy-agent-in-python.md) |
| deploy lock | The lock that keeps deploy runs from applying two versions at once | — | `control/agent/src/deploy_agent/deploy.py:deploy_lock` (:69), [ADR-0042](adr/0042-deploy-lock-and-apply-steps.md) |
| domain | A folder at the repository root and a functional area of the homelab; it can hold several LXCs when the grouping rule requires it | — | [ADR-0003](adr/0003-repository-layout-by-domain.md), [Catalog](architecture/c4-containers.md#catalog) |
| egress proxy | The Squid proxy on the egress-proxy LXC: the only way out to the internet for smith, hermes and hermes-gateway | — | `platform/roles/squid/`, `network/lxc.yaml`, [ADR-0032](adr/0032-hermes-network-egress.md), [ADR-0061](adr/0061-egress-proxy-squid-from-debian-packages.md) |
| Engram | Engram Cloud, the shared memory of the coding agents, running in the engram LXC with its own Postgres and TLS | — | `ai/engram/`, [ADR-0057](adr/0057-engram-cloud-lxc-tls-and-backup.md) |
| held release | A newer release whose major version is above `DEPLOY_MAX_MAJOR`: the agent records it as pending instead of applying it | — | `control/agent/src/deploy_agent/release.py:PENDING_VERSION_FILE` (:31), [ADR-0008](adr/0008-release-versioning.md), [ADR-0040](adr/0040-held-release-record.md) |
| Hermes | The owner's personal assistant (Hermes Agent), running in the hermes LXC with its Hindsight memory | hermes-gateway | `ai/hermes/`, [ADR-0094](adr/0094-hermes-personal-assistant.md) |
| hermes-gateway | The LXC and service that carries out approved plans between Hermes and what Hermes must never hold: the Gmail token and the NAS write access | Hermes | `ai/hermes-gateway/`, [ADR-0095](adr/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| kind | A kind of plan the hermes-gateway can carry out: so far `test` and `gmail_trash` | — | `ai/hermes-gateway/src/hermes_gateway/plans.py:Kind` (:55), `ai/hermes-gateway/src/hermes_gateway/gmail_tools.py:234` |
| LXC | A Linux container on the Proxmox host, created by OpenTofu from a `<domain>/lxc.yaml` and configured by Ansible | VM | `platform/lxc/`, [ADR-0002](adr/0002-lxc-grouping-rule.md), [ADR-0025](adr/0025-lxc-definitions-in-domain-inventories.md) |
| major-version gate | `DEPLOY_MAX_MAJOR`: the highest major version the deploy agent applies; a release above it is held | held release (the gate is what causes a hold) | `control/agent/src/deploy_agent/config.py:69`, `control/agent/src/deploy_agent/__main__.py:151`, [ADR-0008](adr/0008-release-versioning.md), [ADR-0013](adr/0013-first-version-and-pre-1-0-behaviour.md) |
| plan (hermes-gateway) | A proposal Hermes sends to the gateway, carried out only after the owner approves it on the gateway's own Telegram bot | — | `ai/hermes-gateway/src/hermes_gateway/plans.py:Gateway` (:141), [ADR-0095](adr/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| plan guard | The check the deploy agent runs on an OpenTofu plan before applying it: it refuses destroys and disk shrinks | — | `control/agent/src/deploy_agent/deploy.py:destructive_changes` (:102), `shrunk_disks` (:134), [ADR-0024](adr/0024-plan-guard-before-apply.md), [ADR-0051](adr/0051-plan-guard-refuses-a-disk-shrink.md) |
| post-release check | A manual checklist run after a release, archived per release version | — | `docs/operations/post-release-checks.md`, [ADR-0076](adr/0076-post-release-checks-archived-per-release.md) |
| quota pause | The smith daemon stops starting work containers while a model quota is exhausted, for one hour; the time survives a restart in a file | — | `ai/smith/daemon/src/smith_daemon/daemon.py:QuotaPause` (:78) |
| release | A versioned GitHub release: the deploy agent applies each new one on its own, nobody deploys by hand | — | [ADR-0008](adr/0008-release-versioning.md), `release-please-config.json`, `control/agent/src/deploy_agent/release.py` |
| reset point | The first owner comment or review newer than the last `smith:blocked` label, or the pull request's creation: the CI attempt counter starts there | — | `ai/smith/daemon/src/smith_daemon/rules.py:_reset_point` (:255) |
| review queue | The smith pull requests, oldest first, that have work: a merge conflict, red CI on the head, or owner feedback newer than the last push | — | `ai/smith/daemon/src/smith_daemon/rules.py:pending` (:330) |
| roll forward | Never roll back: a failed version is abandoned and the next release is applied instead | rollback | [ADR-0009](adr/0009-roll-forward.md) |
| service backup | The daily encrypted backup of a service's data to Proxmox Backup Server, plus an age-encrypted copy to S3 | Engram's backup (S3 only, its own role) | `platform/roles/service_backup/`, [ADR-0099](adr/0099-service-data-backups.md) |
| smith | The issue-to-pull-request agent: a daemon and a disposable work container in the smith LXC | deploy agent | `ai/smith/`, [ADR-0030](adr/0030-hermes-issue-to-pull-request-agent.md), [ADR-0058](adr/0058-smith-agent-daemon-and-work-container.md) |
| smith daemon | The systemd service that polls GitHub and applies the rules of ADR-0030 | smith (the whole agent) | `ai/smith/daemon/src/smith_daemon/daemon.py:Daemon` (:144), [ADR-0068](adr/0068-smith-daemon-service-and-rules.md) |
| squid_client_lists | The Squid role's inventory of the egress proxy's clients, each with its own permanent, temporary and registry allowlists | — | `platform/roles/squid/defaults/main.yaml:20` |
| temporary allowlist | A client's temporary domain list, written by the approval bot from the owner's Telegram approvals; it expires (24 hours by default) | allowlist | `network/approval-bot/src/approval_bot/bot.py:_sync_list` (:136), [ADR-0062](adr/0062-approval-bot-systemd-service-with-buttons.md) |
| work container | The disposable Docker container smith runs per pull request; it holds only what it runs | — | `ai/smith/daemon/src/smith_daemon/runner.py:Docker.run` (:271), [ADR-0058](adr/0058-smith-agent-daemon-and-work-container.md), [ADR-0077](adr/0077-smith-work-container-image-holds-only-what-it-runs.md) |

## Open questions

- `owner` of this document is TBD (T10).