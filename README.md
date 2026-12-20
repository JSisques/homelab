# homelab

[![CI](https://github.com/JSisques/homelab/actions/workflows/ci.yml/badge.svg)](https://github.com/JSisques/homelab/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/JSisques/homelab)](LICENSE)

Infrastructure as code for my homelab: one Proxmox server, rebuilt from this repository and one `.env` file.

Latest release: [v0.4.1](CHANGELOG.md). An agent inside the LAN applies every release on its own; nobody deploys by hand.

## What runs today

Each domain is a folder at the repository root, and each LXC in it is declared in `<domain>/lxc.yaml`.

| Domain | LXC (IP) | What it does | Documented in | Since |
|--------|----------|--------------|---------------|-------|
| `platform` | Proxmox host (`.200`) | Unattended host install from an `answer.toml` ISO, host configuration, NAS mount, Saturday 04:00 reboot window, and the base every LXC gets: Docker, Grafana Alloy, its own secrets | [architecture/deployment.md](docs/architecture/deployment.md) | v0.1.0 |
| `control` | `control` (`.201`) | The deploy agent: polls GitHub every 5 minutes and applies each new release with OpenTofu and Ansible | [features/deploy-agent/operations.md](docs/features/deploy-agent/operations.md) | v0.1.0 |
| `monitoring` | `monitoring` (`.202`) | Prometheus, Alertmanager to Telegram, Grafana, Loki (30 days), blackbox exporter, and a dead man's switch heartbeat to healthchecks.io | [operations/observability.md](docs/operations/observability.md) | v0.2.0 |
| `network` | `adguard-home-1` (`.203`), `adguard-home-2` (`.204`), `egress-proxy` (`.206`) | Two AdGuard Home replicas for `homelab.jsisques.net`, and a Squid egress proxy with an approval bot for temporary domains | [operations/network.md](docs/operations/network.md) | v0.3.0 |
| `network` | `tailscale` (`.208`), `wireguard` (`.209`), `traefik` (`.210`) | The ways in: a Tailscale subnet router with its policy and split DNS from Git, and an admin WireGuard VPN at `vpn.jsisques.net`, kept at the home's public IP. A shared Traefik with a wildcard certificate serves every service by name, and the homepage at `homelab.jsisques.net` | [operations/network.md](docs/operations/network.md) | v0.4.0 |
| `ai` | `engram` (`.205`), `smith` (`.207`) | Engram Cloud with Postgres, its own TLS and a daily encrypted backup to S3; smith, the issue-to-pull-request agent, behind a Proxmox firewall | [operations/ai.md](docs/operations/ai.md) | v0.3.0 |

The rest of the catalog (`media`, `tools`, `automation`, `storage` and `games`) is planned in [docs/architecture/c4-containers.md](docs/architecture/c4-containers.md) and not built yet.

## Rebuild from nothing

If the server dies, two things bring the whole homelab back:

1. This repository: all code and configuration.
2. The `.env` file: every secret, kept outside the repository ([ADR-0006](docs/adr/0006-secrets-management.md)). [`.env.example`](.env.example) lists every key with an empty value.

The OpenTofu state lives encrypted in AWS S3, so it survives the server too.

| Step | How |
|------|-----|
| 1. Install Proxmox unattended | [Install the host](docs/operations/local-setup.md#install-the-host) |
| 2. Configure the host with Ansible | [Configure the host](docs/operations/local-setup.md#configure-the-host) |
| 3. Create the control LXC and install the agent | `scripts/bootstrap.sh`, from the repository root with the `.env` restored ([Bootstrap](docs/operations/local-setup.md#bootstrap)) |
| 4. Wait | The agent applies the latest release and creates every other LXC |

`scripts/bootstrap.sh` needs bash, `tofu` and Docker. On Windows, run it from Git Bash. A second run changes nothing.

## How a change reaches the server

```
PR, squash merge to main
  -> release-please opens the release PR -> merge -> tag vX.Y.Z
  -> the deploy agent (control LXC) sees the new tag within 5 minutes
  -> releases above DEPLOY_MAX_MAJOR are held, failed versions are never retried
  -> OpenTofu + Ansible, behind the plan guard and the deploy lock
  -> health check of the changed containers -> deploy metrics -> Prometheus
  -> Telegram on a failed deploy, a stale agent or version drift
```

Full flow, with diagrams: [docs/architecture/c4-context.md](docs/architecture/c4-context.md).

## Principles

| Principle | Meaning |
|-----------|---------|
| One deployment path | Proxmox + OpenTofu + Ansible + Docker Compose. No Kubernetes. |
| Folders by domain | A service lives in one place. Deleting a domain folder removes it entirely. |
| Pull, never push | Nothing from the internet enters the home network to deploy. |
| The release is the signal | Every release tag is applied automatically by an agent inside the LAN. |
| Roll forward | Fixes go through Git as a new release, never by hand on the server. |
| VPN by default | Nothing is published to the internet unless there is no alternative. |
| YAGNI | Nothing is built "just in case". |
| Everything is documented | A change without its documentation is not finished. See the [documentation policy](docs/README.md#documentation-policy). |

## Checks

Every pull request runs [CI](.github/workflows/ci.yml): gitleaks, actionlint, shellcheck, ansible-lint, `tofu fmt`, `tofu validate` and `tofu test`, the Prometheus, Alertmanager, Loki, Grafana and blackbox configuration, end-to-end checks of AdGuard Home, Traefik and its routes, the egress proxy, the approval bot and Engram, the tailnet policy and the WireGuard peers, and ruff and pytest for the Python projects. To run the agent's checks locally, see [Run the checks locally](docs/operations/local-setup.md#run-the-checks-locally).

## Documentation

Start at [docs/README.md](docs/README.md). Every decision has its ADR in [docs/adr/](docs/adr/README.md); what is still undecided is in [docs/open-questions.md](docs/open-questions.md).

## License

[MIT](LICENSE).
