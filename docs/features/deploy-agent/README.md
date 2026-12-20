---
title: Deploy agent
owner: TBD
sources:
  - control/agent/**
  - control/agent.yaml
  - control/files/deploy-agent.service
  - control/files/deploy-agent.timer
  - control/lxc.yaml
verified: 50c8399
status: current
---

# Deploy agent

The deploy agent applies the latest GitHub release of this repository to the Proxmox
homelab: every 5 minutes a systemd timer starts one run in the control LXC
(`192.168.0.201`, CT 201 — `control/lxc.yaml`), the run compares the latest release
with the deployed version (`control/agent/src/deploy_agent/release.py:latest_release`),
and a selected release is applied with OpenTofu and Ansible, then health-checked
(`control/agent/src/deploy_agent/__main__.py:run`, `apply_release`). This is the
pull-based deployment model ([ADR-0004](../../adr/0004-pull-based-deployment.md)).

Use cases:

- Apply the latest release without manual steps ([ADR-0004](../../adr/0004-pull-based-deployment.md)).
- Refuse a plan that destroys, replaces or shrinks disk before it runs
  ([ADR-0024](../../adr/0024-plan-guard-before-apply.md), [ADR-0051](../../adr/0051-plan-guard-refuses-a-disk-shrink.md)).
- Never retry a version that failed ([ADR-0009](../../adr/0009-roll-forward.md)).
- Publish what each run decided and how far a deploy has got, for Prometheus alerts and
  Grafana dashboards ([ADR-0005](../../adr/0005-deploy-observability.md),
  [ADR-0079](../../adr/0079-deploy-progress-while-a-release-is-applied.md)).

## Who uses it

- The systemd timer `deploy-agent.timer` (`control/files/deploy-agent.timer`,
  `OnCalendar=*:0/5`) starts one run of `deploy-agent.service`
  (`control/files/deploy-agent.service`); the owner interacts with it only by
  publishing a GitHub release or raising `DEPLOY_MAX_MAJOR` in `/etc/deploy-agent/.env`.
- The owner installs and re-installs the agent with `control/agent.yaml`; the
  bootstrap (`scripts/bootstrap.sh`) runs it once on a fresh build
  ([ADR-0011](../../adr/0011-greenfield-bootstrap.md)). The install procedure is in
  the Control domain document, not copied here.
- Grafana Alloy scrapes the agent's textfile metrics; Prometheus alerts and the
  deploy dashboard read them.

## Components (C4 level 3)

```mermaid
flowchart TB
    TIMER["deploy-agent.timer / .service (systemd)"] --> MAIN
    subgraph AGENT["deploy_agent package (control/agent/src)"]
        MAIN["__main__.py: main, run, apply"]
        CONFIG["config.py: load_config"]
        RELEASE["release.py: latest_release, version records"]
        DEPLOY["deploy.py: deploy_lock, plan guard, playbook runner"]
        HEALTH["health.py: read_containers, wait_healthy"]
        PROGRESS["progress.py: step, HostStates"]
        METRICS["metrics.py: publish"]
        CB["callback_plugins/deploy_progress.py"]
    end
    MAIN --> CONFIG
    MAIN --> RELEASE
    MAIN --> DEPLOY
    MAIN --> PROGRESS
    MAIN --> METRICS
    DEPLOY --> HEALTH
    DEPLOY --> CB
    RELEASE -->|"HTTPS GET releases/latest"| GH["GitHub API (external)"]
    DEPLOY -->|"git fetch / checkout"| ORIGIN["origin, JSisques/homelab (external)"]
    DEPLOY -->|"tofu init / plan / apply"| TOFU["OpenTofu (external)"]
    TOFU --> PVE["Proxmox API"]
    TOFU --> S3["AWS S3 state bucket"]
    TOFU --> TS["Tailscale API"]
    DEPLOY -->|"ansible-playbook, SSH"| HOST["Proxmox host"]
    HOST -->|"pct exec"| LXC["Every LXC"]
    PROGRESS --> PROM["/var/lib/alloy/textfile: deploy.prom, deploy-progress.prom"]
    METRICS --> PROM
    PROM --> ALLOY["Grafana Alloy"]
```

| Component | Responsibility | Code |
|---|---|---|
| Entry point | Parses options, decides whether to deploy, drives the run, always publishes metrics | `control/agent/src/deploy_agent/__main__.py:main`, `run`, `apply` |
| Configuration | Reads the `.env`, checks the required settings | `control/agent/src/deploy_agent/config.py:load_config` |
| Release | Reads the latest GitHub release, compares versions, keeps the version records | `control/agent/src/deploy_agent/release.py` |
| Deploy | Holds the lock, checks out the tag, runs the plan guard and the playbooks, relaunches the agent of the release ([ADR-0055](../../adr/0055-agent-applies-a-release-with-its-own-code.md)) | `control/agent/src/deploy_agent/deploy.py:apply_release`, `deploy_lock`, `relaunch` |
| Health | Snapshots and watches the changed containers until healthy ([ADR-0043](../../adr/0043-health-check-of-changed-containers.md)) | `control/agent/src/deploy_agent/health.py:wait_healthy` |
| Progress | Publishes step and per-LXC progress to the textfile directory ([ADR-0087](../../adr/0087-deploy-progress-textfile.md)) | `control/agent/src/deploy_agent/progress.py:step`, `HostStates` |
| Metrics | Writes `deploy.prom` at the end of every run ([ADR-0044](../../adr/0044-deploy-metrics-file.md)) | `control/agent/src/deploy_agent/metrics.py:publish` |
| Callback | Ansible callback publishing each LXC's state during a playbook run ([ADR-0088](../../adr/0088-deploy-progress-per-lxc.md)) | `control/agent/src/deploy_agent/callback_plugins/deploy_progress.py:CallbackModule` |
| Installer | Installs the tools, the clone, the `.env` and the systemd units in the control LXC | `control/agent.yaml` |
| Units | One oneshot run, started every 5 minutes, `TimeoutStartSec=1h` | `control/files/deploy-agent.service`, `control/files/deploy-agent.timer` |

## External dependencies

| Dependency | How the agent uses it | Grounded in |
|---|---|---|
| GitHub releases API | `GET https://api.github.com/repos/JSisques/homelab/releases/latest`, unauthenticated, 30 s timeout | `release.py:LATEST_RELEASE_URL`, `latest_release` |
| GitHub origin (`git`) | `git fetch --force --tags origin` and `git merge-base --is-ancestor` to check the tag is on `origin/main` ([ADR-0027](../../adr/0027-release-please-token.md)); `git checkout --detach` of the tag | `release.py:is_on_main`, `deploy.py:check_out` |
| OpenTofu | `tofu init` / `plan` / `show -json` / `apply` in the clone; reaches the Proxmox API, the encrypted S3 state bucket ([ADR-0018](../../adr/0018-state-bucket-on-aws-s3.md)) and the Tailscale API | `deploy.py:_apply_infrastructure` |
| Ansible (`ansible-galaxy`, `ansible-playbook`) | Installs collections, then runs `platform/host/host.yaml`, `platform/base.yaml`, `platform/services.yaml`, `storage/pbs/pbs.yaml`, each first with `--check --diff`; reaches every LXC through the host ([ADR-0038](../../adr/0038-ansible-reaches-lxc-through-the-host.md)) | `deploy.py:_configure` |
| Proxmox host | SSH target of every playbook; the agent's clone lives in `/opt/homelab` in the control LXC | `control/agent.yaml`, `deploy.py:PBS_PLAYBOOK` |
| Alloy textfile directory (`/var/lib/alloy/textfile`) | Write-only: `deploy.prom` and `deploy-progress.prom` are served by Alloy | `metrics.py:publish`, `progress.py:_publish` |

The playbooks `platform/host/network.yaml` is never run by the agent (it cuts the
agent's own network, [ADR-0042](../../adr/0042-deploy-lock-and-apply-steps.md), see
`deploy.py:_configure` comment).

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · Control domain document
(`docs/features/deploy-agent/operations.md`, "Deploy agent" section) ·
ADRs: [0004](../../adr/0004-pull-based-deployment.md),
[0021](../../adr/0021-agent-polling-and-health-check.md),
[0024](../../adr/0024-plan-guard-before-apply.md),
[0042](../../adr/0042-deploy-lock-and-apply-steps.md),
[0055](../../adr/0055-agent-applies-a-release-with-its-own-code.md)