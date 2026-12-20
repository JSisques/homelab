---
title: "Architecture Decision Records"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# Architecture Decision Records

Each file records one decision: what was decided, why, and what it costs.

The numbers 0048, 0090 and 0091 were each used by two ADRs. The later one of each pair was renumbered: ADR-0048 "One shared playbook deploys the Compose project of every LXC" is now [ADR-0097](0097-one-playbook-deploys-every-domain-compose-project.md), ADR-0090 "Release 5 builds the backups ... then Hermes" is [ADR-0098](0098-release-5-builds-backups-and-hermes.md), and ADR-0091 "Service data is backed up daily ..." is [ADR-0099](0099-service-data-backups.md). ADR-0048, 0090 and 0091 now name only the Alloy, smith type-check and Playwright decisions.

| ADR | Decision | Status |
|-----|----------|--------|
| [0001](0001-single-deployment-path.md) | One deployment path, no Kubernetes | Accepted |
| [0002](0002-lxc-grouping-rule.md) | LXC grouping rule | Accepted |
| [0003](0003-repository-layout-by-domain.md) | Repository layout by domain | Accepted |
| [0004](0004-pull-based-deployment.md) | Pull-based deployment | Accepted |
| [0005](0005-deploy-observability.md) | Deployment observability and dead man's switch | Accepted |
| [0006](0006-secrets-management.md) | Secrets management | Accepted |
| [0007](0007-encrypted-remote-state.md) | Encrypted remote infrastructure state | Accepted |
| [0008](0008-release-versioning.md) | Release versioning and the major-version gate | Accepted |
| [0009](0009-roll-forward.md) | Roll forward instead of rollback | Accepted |
| [0010](0010-vpn-only-access.md) | VPN-only access | Accepted (friends VPN proposed), amended by ADR-0083 |
| [0011](0011-greenfield-bootstrap.md) | Greenfield start and bootstrap | Accepted |
| [0012](0012-rollout-order.md) | Rollout order: one domain per release | Amended by ADR-0059, ADR-0081 |
| [0013](0013-first-version-and-pre-1-0-behaviour.md) | First version and pre-1.0 behaviour | Accepted |
| [0014](0014-dependency-updates-with-renovate.md) | Dependency updates with Renovate | Accepted |
| [0015](0015-automated-proxmox-host.md) | Automated Proxmox host | Accepted |
| [0016](0016-host-reboot-maintenance-window.md) | Host reboot maintenance window | Amended by ADR-0085 |
| [0017](0017-platform-includes-the-host.md) | `platform/` includes the Proxmox host | Accepted |
| [0018](0018-state-bucket-on-aws-s3.md) | State bucket on AWS S3 | Accepted |
| [0019](0019-diagrams-as-code-with-mermaid.md) | Diagrams as code with Mermaid | Accepted |
| [0020](0020-deploy-agent-in-python.md) | Deploy agent in Python, run by a systemd timer | Accepted |
| [0021](0021-agent-polling-and-health-check.md) | Agent polling interval and health check | Accepted |
| [0022](0022-ip-addressing-plan.md) | IP addressing plan | Accepted |
| [0023](0023-ci-checks.md) | CI checks | Amended by ADR-0089 |
| [0024](0024-plan-guard-before-apply.md) | The agent refuses plans that destroy or replace resources | Accepted |
| [0025](0025-lxc-definitions-in-domain-inventories.md) | LXC definitions live in one inventory file per domain | Accepted |
| [0026](0026-single-opentofu-state.md) | One OpenTofu root module and one state, on a bucket created by hand | Accepted |
| [0027](0027-release-please-token.md) | release-please uses a fine-grained token, and only `main` can be deployed | Accepted |
| [0028](0028-bpg-provider-and-debian-13.md) | `bpg/proxmox` provider pinned to an exact version, and Debian 13 in every LXC | Accepted |
| [0029](0029-renovate-app-and-commit-types.md) | Renovate runs as the hosted app, and its commit type follows what reaches the server | Accepted |
| [0030](0030-hermes-issue-to-pull-request-agent.md) | Hermes turns labelled issues into pull requests, and only the owner merges | Amended by ADR-0058 |
| [0031](0031-hermes-engram-memory-scope.md) | Hermes shares Engram memory only for the projects it works on | Amended by ADR-0057 and ADR-0058 |
| [0032](0032-hermes-network-egress.md) | Hermes cannot reach the LAN, and reaches the internet only through an allowlist proxy | Amended by ADR-0058 |
| [0033](0033-hermes-models-and-budget.md) | Hermes runs on fixed-cost subscriptions, with Opus only for orchestration and verification | Amended by ADR-0058, ADR-0069 |
| [0034](0034-per-lxc-secrets.md) | Each LXC receives only the secrets it declares | Accepted |
| [0035](0035-hermes-credentials.md) | Hermes credentials are generated once from the owner's PC and stored in the `.env` | Amended by ADR-0058, ADR-0069 |
| [0036](0036-opentofu-root-module-at-repository-root.md) | The OpenTofu root module lives at the repository root | Accepted |
| [0037](0037-tailscale-second-access-path.md) | Tailscale is a second access path alongside WireGuard | Amended by ADR-0082 |
| [0038](0038-ansible-reaches-lxc-through-the-host.md) | Ansible reaches every LXC through the Proxmox host, with `pct exec` | Accepted |
| [0039](0039-deployed-version-record.md) | The agent records the deployed version in a file, and ignores an older latest release | Accepted |
| [0040](0040-held-release-record.md) | The agent records a held release in a file, and holds it without failing | Accepted |
| [0041](0041-failed-versions-record.md) | The agent records failed versions in a file, and skips them without failing | Accepted |
| [0042](0042-deploy-lock-and-apply-steps.md) | The agent applies a release behind a lock file, with fixed steps and playbooks | Accepted |
| [0043](0043-health-check-of-changed-containers.md) | The agent finds the changed containers by comparing snapshots read through the host | Accepted |
| [0044](0044-deploy-metrics-file.md) | The agent publishes its state in one textfile at the end of every run | Amended by ADR-0079, ADR-0087 |
| [0045](0045-agent-installed-by-ansible-runs-from-its-clone.md) | Ansible installs the agent, which runs from its own clone on a 5-minute timer | Accepted |
| [0046](0046-reboot-window-runs-on-the-host-and-pauses-the-agent.md) | The reboot window runs on the host, pauses the agent, and publishes its metric through the control LXC | Accepted (metric superseded by ADR-0048) |
| [0047](0047-monitoring-stack.md) | The monitoring stack runs in one LXC, with Grafana Alloy as the only collector | Accepted |
| [0048](0048-alloy-on-the-host-serves-host-reboot-required.md) | The Proxmox host runs Alloy, which serves the host's metrics and `host_reboot_required` | Accepted |
| [0049](0049-container-state-as-a-textfile-metric.md) | A timer in every LXC publishes container state as a textfile metric | Accepted |
| [0050](0050-services-recreated-by-folder-compose-every-run-removed-files-deleted.md) | A changed service folder recreates its service, Compose runs on every deploy, and removed files are deleted | Accepted |
| [0051](0051-plan-guard-refuses-a-disk-shrink.md) | The plan guard also refuses a plan that shrinks the disk of an LXC | Accepted |
| [0052](0052-every-compose-service-restarts-unless-stopped.md) | Every Compose service restarts unless stopped, and the deploy refuses one that does not | Accepted (CI check alternative superseded by ADR-0053) |
| [0053](0053-ci-checks-the-compose-restart-policy.md) | CI also checks that every Compose service restarts unless stopped | Accepted |
| [0054](0054-agent-publishes-the-latest-release-for-the-drift-alert.md) | The agent publishes the latest release it read, and Prometheus compares it with the deployed version | Accepted |
| [0055](0055-agent-applies-a-release-with-its-own-code.md) | The agent applies a release with the code of that release | Accepted |
| [0056](0056-internal-domain-and-tls.md) | Services are named under `homelab.jsisques.net`, resolved only by AdGuard, with Let's Encrypt certificates from the DNS-01 challenge | Amended by ADR-0075 |
| [0057](0057-engram-cloud-lxc-tls-and-backup.md) | Engram Cloud runs alone in its LXC behind a Traefik of its own, and its database is dumped daily to S3 | Amended by ADR-0064 |
| [0058](0058-smith-agent-daemon-and-work-container.md) | The issue-to-pull-request agent is smith, written in this repository, with a daemon and a disposable work container | Accepted |
| [0059](0059-release-3-builds-only-the-network-pieces-ai-needs.md) | Release 3 ships `ai` with only the pieces of `network` it needs | Accepted |
| [0060](0060-adguard-home-replicas-configured-from-git.md) | The primary AdGuard Home reads its configuration from Git on every start, and adguard-home-sync copies it to the replica | Accepted |
| [0061](0061-egress-proxy-squid-from-debian-packages.md) | The egress proxy is Squid installed with apt in its own LXC, by a role the inventory lists, and only smith may use it | Amended by ADR-0071, ADR-0073 |
| [0062](0062-approval-bot-systemd-service-with-buttons.md) | The approval bot is a stdlib Python service in the egress-proxy LXC, answered with Telegram buttons | Accepted |
| [0063](0063-engram-lxc-compose-and-managed-users.md) | The engram LXC runs Engram Cloud, Postgres and Traefik in one Compose project, and its managed users are created once by hand | Amended by ADR-0096 |
| [0064](0064-engram-backup-with-age-to-its-own-bucket.md) | The Engram database is dumped daily, encrypted with age for a public recipient, to a bucket of its own made by hand | Accepted |
| [0065](0065-smith-lxc-and-the-proxmox-firewall.md) | An LXC declares its Proxmox firewall in its inventory, and smith reaches only the egress proxy and Engram Cloud | Amended by ADR-0073 |
| [0066](0066-smith-credentials-and-pilot-branch-rulesets.md) | smith's credentials are SMITH_ keys, and only the owner updates `main` of the pilot repositories | Amended by ADR-0069, ADR-0071, ADR-0086 |
| [0067](0067-smith-work-container-image-built-by-ci-on-ghcr.md) | The smith work container image is built by CI, published to GHCR, and tagged with the Git tree of its folder | Amended by ADR-0069, ADR-0073, ADR-0077 |
| [0068](0068-smith-daemon-service-and-rules.md) | smith's daemon is a systemd service with Debian's python3-cryptography, and reads who changed an issue from its timeline and its edit history | Amended by ADR-0070, ADR-0071 |
| [0069](0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md) | The smith work container runs gentle-ai on OpenCode 2, with every agent on Claude | Amended by ADR-0078, ADR-0090 and ADR-0091 |
| [0070](0070-smith-runs-the-work-container-and-works-its-pull-requests.md) | smith's daemon runs the work container on two clones, and works its pull requests within 3 CI attempts | Amended by ADR-0074, ADR-0080 |
| [0071](0071-smith-notifies-on-telegram-and-logs-json-by-issue.md) | smith notifies the owner on Telegram through Squid, and logs one JSON line per event with the issue and the tokens of each run | Accepted |
| [0072](0072-smith-heartbeat-and-probes-of-release-3.md) | smith's heartbeat is a file its daemon beats and a root timer publishes, and the blackbox exporter resolves names with AdGuard Home | Accepted |
| [0073](0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md) | smith reaches GHCR only through a registry port of the egress proxy that only its Docker daemon uses | Accepted |
| [0074](0074-smith-commits-as-the-owner-on-conventional-branches.md) | smith commits as the owner, on branches named after the first commit | Amended by ADR-0080 |
| [0075](0075-dns-01-without-a-local-propagation-check.md) | The DNS-01 challenge waits for Cloudflare instead of checking the TXT record from the LAN | Accepted |
| [0076](0076-post-release-checks-archived-per-release.md) | Post-release checks are archived per release, under the release that brought each change | Accepted |
| [0077](0077-smith-work-container-image-holds-only-what-it-runs.md) | The smith work container image holds only what it runs, below a size CI enforces | Amended by ADR-0091 |
| [0078](0078-tools-of-the-smith-work-container.md) | A tool joins the smith work container only if it runs inside it and sends nothing out; language servers and a local Playwright are the first | Amended by ADR-0090 and ADR-0091 |
| [0079](0079-deploy-progress-while-a-release-is-applied.md) | The deploy agent publishes its progress while it applies a release | Accepted |
| [0080](0080-redo-a-smith-issue-by-closing-its-pull-request.md) | The owner asks smith to redo an issue by closing its pull request without merging it | Accepted |
| [0081](0081-release-4-builds-the-rest-of-network.md) | Release 4 builds the rest of `network`, starting with Tailscale | Accepted |
| [0082](0082-tailscale-subnet-router-in-userspace-networking.md) | Tailscale is a subnet router in its own LXC, in userspace networking, with its policy managed by OpenTofu | Accepted |
| [0083](0083-admin-wireguard-vpn-configured-from-git.md) | The admin WireGuard VPN runs in the kernel, in its own LXC, with its peers and rules in Git | Accepted |
| [0084](0084-shared-traefik-and-homepage-from-one-list-of-routes.md) | The shared Traefik and homepage run in one LXC, configured from one list of routes | Accepted |
| [0085](0085-dns-while-the-host-is-down.md) | The LAN accepts no DNS during planned host reboots, and falls back to the router by hand when the host fails | Accepted |
| [0086](0086-owner-merges-pilot-pull-requests-without-bypass.md) | The owner merges pull requests of the pilot repositories without bypassing rules, and a merge by anyone else is alerted | Accepted |
| [0087](0087-deploy-progress-textfile.md) | The agent writes its progress to `deploy-progress.prom` at every step of a deploy | Amended by ADR-0088 |
| [0088](0088-deploy-progress-per-lxc.md) | An Ansible callback publishes which LXC each playbook of a deploy has finished | Accepted |
| [0089](0089-slow-ci-checks-run-only-when-their-paths-change.md) | The slow CI checks run only when a pull request touches what they check | Accepted |
| [0090](0090-smith-checks-types-with-the-repository-commands-not-language-servers.md) | smith checks types with the repository's own commands, not with language servers | Accepted |
| [0091](0091-playwright-in-the-smith-work-container.md) | smith's Playwright MCP server runs Chrome Headless Shell in the work container image, behind a proxy that goes nowhere | Accepted |
| [0092](0092-proxmox-backup-server-vm.md) | Proxmox Backup Server runs in a VM of `storage`, installed unattended, with its datastore on the NAS | Accepted |
| [0093](0093-nas-backup-with-snapshots-and-a-usb-copy.md) | The NAS is protected by its own snapshots and a copy of its irreplaceable folders to a USB disk, and nothing leaves the house | Accepted |
| [0094](0094-hermes-personal-assistant.md) | Hermes runs Hermes Agent in its own LXC, talks over Telegram, and cannot send anything out on its own | Accepted |
| [0095](0095-hermes-gateways-for-gmail-and-the-nas.md) | Hermes acts on Gmail and the NAS only through gateways in an LXC of their own, with plans the owner approves on the gateways' bot | Accepted |
| [0096](0096-engram-owner-token-reaches-every-project.md) | The owner's Engram token reaches every project, and the PC chooses which ones it syncs | Accepted |
| [0097](0097-one-playbook-deploys-every-domain-compose-project.md) | One shared playbook deploys the Compose project of every LXC | Accepted (Compose run superseded by ADR-0050) |
| [0098](0098-release-5-builds-backups-and-hermes.md) | Release 5 builds the backups of service data and of the NAS, then Hermes | Accepted |
| [0099](0099-service-data-backups.md) | Service data is backed up daily to Proxmox Backup Server on the NAS, and copied to S3 | Accepted |

## Statuses

| Status | Meaning |
|--------|---------|
| Proposed | Recommended, not yet confirmed by the owner |
| Accepted | Confirmed. Never edited again |
| Amended by ADR-NNNN | Partly replaced: the newer ADR names what it changes. Only this status line changes |
| Superseded by ADR-NNNN | Replaced. Only this status line changes |

## Template

```markdown
# ADR-NNNN: <Decision as a statement>

- **Status:** Proposed | Accepted | Amended by ADR-NNNN | Superseded by ADR-NNNN
- **Date:** YYYY-MM-DD

## Decision

<What was decided, in one paragraph or a short list.>

## Context

<The problem and the evidence that forced a decision.>

## Consequences

<What this makes easier, and what it costs.>

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
```
