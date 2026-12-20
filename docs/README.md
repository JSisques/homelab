# Documentation

Everything about this homelab is documented here. If it is not in `docs/`, it does not officially exist.

The homelab is one Proxmox host whose LXCs and VMs, grouped by domain, are defined in this repository and deployed by a pull-based agent from each release ([ADR-0001](adr/0001-single-deployment-path.md), [ADR-0004](adr/0004-pull-based-deployment.md)). The layout follows the architecture-docs skill: documents by type, and one folder per feature.

## Start here

- [System context](architecture/c4-context.md) → [Containers](architecture/c4-containers.md) → [Deployment](architecture/deployment.md)
- [Local setup and bootstrap](operations/local-setup.md)
- [Glossary](glossary.md)
- [ROADMAP.md](../ROADMAP.md): what is built next, release by release
- [Open questions](open-questions.md): what is still undecided

## Architecture

| Document | Read it when you want to know |
|----------|-------------------------------|
| [architecture/c4-context.md](architecture/c4-context.md) | How the pieces fit together, the addressing plan and the grouping rule |
| [architecture/c4-containers.md](architecture/c4-containers.md) | Which services exist, in which domain and LXC, and why |
| [architecture/deployment.md](architecture/deployment.md) | The OpenTofu foundation, the LXC and VM modules, the base role, Alloy and the domain services playbook |

## Features

| Feature | What it does |
|---------|--------------|
| [deploy-agent](features/deploy-agent/README.md) | Detects a release, applies it to the host and the LXCs, checks their health and publishes its metrics |
| [smith-daemon](features/smith-daemon/README.md) | Turns issues labelled `smith` into pull requests and keeps working them |
| [hermes-gateway](features/hermes-gateway/README.md) | Carries out what Hermes proposes for Gmail only after the owner approves it on Telegram |
| [approval-bot](features/approval-bot/README.md) | Lets the owner allow a domain off the egress allowlist for 24 hours from Telegram |

Each feature folder holds `README.md` (components), `data.md`, `states.md`, `flows.md` and `operations.md` (install, configuration and acceptance checks).

## Operations

| Document | Read it when you want to know |
|----------|-------------------------------|
| [operations/deploy-and-rollback.md](operations/deploy-and-rollback.md) | How a change reaches the server, how to rebuild from nothing, and the host maintenance window |
| [operations/local-setup.md](operations/local-setup.md) | How to install and configure the host and the control LXC, bootstrap, and run the checks locally |
| [operations/observability.md](operations/observability.md) | Prometheus, Loki, Alertmanager, Grafana, the blackbox probes and the alerts |
| [operations/backups.md](operations/backups.md) | Proxmox Backup Server, the service backups, the NAS backup and restores |
| [operations/ai.md](operations/ai.md) | The Engram and Hermes LXCs and the rest of the `ai` domain |
| [operations/network.md](operations/network.md) | AdGuard Home, Tailscale, WireGuard, Traefik and the homepage |
| [operations/repository.md](operations/repository.md) | How this GitHub repository is configured: branch protection, CI checks, releases, Renovate |
| [operations/post-release-checks.md](operations/post-release-checks.md) | What to check on the server once a release is deployed |
| [operations/post-release-checks/](operations/post-release-checks) | The checks that passed on each deployed release, one `<version>/check-list.md` per release |

## Security

| Document | Read it when you want to know |
|----------|-------------------------------|
| [security/auth.md](security/auth.md) | How the homelab is reached (VPN only) and the admin users |
| [security/data-classification.md](security/data-classification.md) | Which secrets and credentials exist, where they live and who receives them |
| [security/threat-model.md](security/threat-model.md) | Egress, the egress proxy and the firewalls |

## Decisions

[adr/](adr/README.md) lists every Architecture Decision Record with its status: why each decision was made.

Not written yet, for lack of material in the repository: `architecture/nfr.md`, `operations/config.md`, `operations/errors.md` and `operations/runbooks/` of the architecture-docs layout. See [Open questions](open-questions.md).

## Documentation policy

**Every change ships with its documentation in the same pull request.** A change without documentation is incomplete and must not be merged.

| When you... | Document it in |
|-------------|----------------|
| Make or change an architectural decision | A new ADR in [`adr/`](adr/README.md) |
| Add, change, or remove a domain or service | [`architecture/c4-containers.md`](architecture/c4-containers.md) and `docs/operations/<domain>.md`, or the feature's folder in `docs/features/` |
| Change how deployment, releases, or recovery work | [`operations/deploy-and-rollback.md`](operations/deploy-and-rollback.md) |
| Change GitHub settings, CI, or branch protection | [`operations/repository.md`](operations/repository.md) |
| Ship a change that can only be checked once a release is deployed | [`operations/post-release-checks.md`](operations/post-release-checks.md), as commands with their expected output; once checked, move them to `operations/post-release-checks/<version>/check-list.md` |
| Add a manual step of any kind | The document of the area it belongs to, as exact commands |
| Plan a release, or deploy one | [`ROADMAP.md`](../ROADMAP.md): add the release with its ADRs and issues when planned, remove it once deployed and checked |
| Resolve an open question | Remove it from [`open-questions.md`](open-questions.md) and link the ADR that answers it |
| Add a domain term | [`glossary.md`](glossary.md), and link it from other documents instead of defining it again |

### Rules

- **Accepted ADRs are never edited.** To change a decision, write a new ADR that supersedes the old one and update the old one's status line only. Their front matter is metadata, not part of the decision: it may change.
- **Manual steps are written as commands**, never as descriptions. If a step cannot be scripted, its exact procedure is documented.
- **Recommendations are not decisions.** An ADR that was proposed but not explicitly confirmed stays `Proposed` until it is.
- **Partly proposed ADRs.** When the proposed part is confirmed, only the status line changes. When it is rejected, a new ADR supersedes it.
- **Documentation is in English.**
- **Diagrams are Mermaid, inside the Markdown** ([ADR-0019](adr/0019-diagrams-as-code-with-mermaid.md)). A change that alters what a diagram shows updates the diagram in the same pull request. Undecided parts are labelled `proposed` or `not decided`.
- **Every document has front matter**: `title`, `owner`, `sources` (the code it describes), `verified` (the commit it was last checked against) and `status`.

## Keeping this current

Run `/skill:architecture-docs check` to list documents whose sources changed since their `verified` commit, broken links and malformed Mermaid, and `/skill:architecture-docs update` to bring them up to date.
