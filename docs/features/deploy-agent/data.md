---
title: Deploy agent — data
owner: TBD
sources:
  - control/agent/src/deploy_agent/**
  - control/agent.yaml
verified: 7ce0f88
status: current
---

# Data model

The agent has no database. It persists plain text records in a state directory
(`/var/lib/deploy-agent` by default, `--state-dir`; systemd `StateDirectory=deploy-agent`,
mode `0700` in `control/files/deploy-agent.service`), writes two Prometheus textfile
files into the Alloy textfile directory, and holds one lock file in
`/run/deploy-agent/`. The `.env` it reads is copied in by `control/agent.yaml`.
Every record is one line of text holding a `vMAJOR.MINOR.PATCH` tag or a number,
except the step files, the failed-versions list, the plan and the metrics files.

```mermaid
erDiagram
    STATE_DIR ||--o| DEPLOYED_VERSION : "holds the deployed tag"
    STATE_DIR ||--o| LATEST_VERSION : "holds the last read tag"
    STATE_DIR ||--o| PENDING_VERSION : "holds the held tag"
    STATE_DIR ||--o{ FAILED_VERSIONS : "one line per failed tag"
    STATE_DIR ||--o| LAST_SUCCESS : "holds a Unix time"
    STATE_DIR ||--o{ LAST_DEPLOY_STEPS : "one line per step"
    STATE_DIR ||--o| DEPLOY_STEPS : "exists only during a deploy"
    STATE_DIR ||--o| RELEASE_PLAN : "exists only during a deploy"
    RUNTIME_DIR ||--o| DEPLOY_LOCK : "exists only during a deploy"
    TEXTFILE_DIR ||--|| DEPLOY_PROM : "rewritten at the end of every run"
    TEXTFILE_DIR ||--|| DEPLOY_PROGRESS_PROM : "rewritten at every step"
    ENV_FILE }o..o| STATE_DIR : "settings passed to every tool"
```

## Data dictionary

All paths are relative to the state directory unless noted. "Absent" means the file
does not exist yet; readers treat it as "nothing recorded".

| Entity | Type / format | Meaning | Valid values | Written by |
|---|---|---|---|---|
| `deployed-version` | text, one tag + `\n` | The release last applied and healthy ([ADR-0039](../../adr/0039-deployed-version-record.md)) | `vMAJOR.MINOR.PATCH` (`release.py:TAG_PATTERN`) | `release.py:record_deployed` (temp file + rename) |
| `latest-version` | text, one tag + `\n` | The latest release the last run that reached GitHub read; kept as it was when GitHub cannot be read ([ADR-0054](../../adr/0054-agent-publishes-the-latest-release-for-the-drift-alert.md)) | `vMAJOR.MINOR.PATCH` | `release.py:record_latest`; removed on a `404` |
| `pending-version` | text, one tag + `\n` | The release held above `DEPLOY_MAX_MAJOR` ([ADR-0040](../../adr/0040-held-release-record.md)) | `vMAJOR.MINOR.PATCH` | `release.py:record_pending` (direct write, see finding in [states](states.md)) |
| `failed-versions` | text, one tag per line | Versions never retried ([ADR-0009](../../adr/0009-roll-forward.md), [ADR-0041](../../adr/0041-failed-versions-record.md)) | `vMAJOR.MINOR.PATCH`, blank lines ignored | `release.py:mark_failed` (append) |
| `last-success` | text, Unix seconds | End time of the last run that exited `0` | non-negative integer | `metrics.py:publish` (atomic) |
| `last-deploy-steps` | text, `<seconds> <step>` per line | Duration of each step of the last successful deploy | `[a-z. ]` step names (`progress.py:STEP_NAME`) | `progress.py:deployed` (atomic) |
| `deploy-steps` | text: line 1 the version, then `<Unix start> <step>` per line | The steps of the deploy in progress, carried over to the agent of the release ([ADR-0055](../../adr/0055-agent-applies-a-release-with-its-own-code.md)) | version line + step lines | `progress.py:first_step`, `progress.py:step` (atomic); removed by `progress.py:end` |
| `release.tfplan` | OpenTofu plan binary | The saved plan between `tofu plan` and `tofu apply` | — | `deploy.py:_apply_infrastructure`; removed in its `finally` |
| `.deployed-version.tmp`, `.latest-version.tmp`, `.<name>.tmp` | temp files | Transient staging of atomic writes | — | `release.py:record_deployed`, `record_latest`, `metrics.py:write_atomically` |
| `/run/deploy-agent/deploy.lock` | text, one tag + `\n` | Exists only while a deploy runs; holds the tag being deployed ([ADR-0016](../../adr/0016-host-reboot-maintenance-window.md), [ADR-0042](../../adr/0042-deploy-lock-and-apply-steps.md)) | `vMAJOR.MINOR.PATCH` | `deploy.py:deploy_lock` (`O_EXCL` create), `deploy.py:adopt_lock`, removed on exit |
| `/var/lib/alloy/textfile/deploy.prom` | Prometheus text | Result of the last finished run: `deploy_deployed_version_info`, `deploy_pending_version_info`, `deploy_latest_version_info`, `deploy_last_exit_code`, `deploy_last_success_timestamp_seconds` | — | `metrics.py:publish` → `render` (atomic) |
| `/var/lib/alloy/textfile/deploy-progress.prom` | Prometheus text | Progress while a deploy runs: `deploy_in_progress*` and `deploy_last_deploy_*` gauges, per-LXC states | — | `progress.py:step`, `progress.py:hosts`, `progress.py:end` → `render` (atomic) |
| Health snapshot (system temp dir) | JSON: `lxc.json`, `lxc/<lxc>.json` | One `docker inspect` of every container of every LXC, before and during the health check; `null` for an LXC not read | Docker inspect output or `null` | `platform/health.yaml`, read by `health.py:read_containers`; deleted with the temp dir |
| `/etc/deploy-agent/.env` | `KEY=VALUE` lines | The only `.env` the agent reads ([ADR-0006](../../adr/0006-secrets-management.md)); a copy of the operator's, `0600` | `config.py:REQUIRED_SETTINGS` + every key passed to `tofu` and `ansible-playbook` | copied by `control/agent.yaml` task "Copy the .env" |

### Configuration keys the agent enforces

`config.py:REQUIRED_SETTINGS`, an empty value counts as missing (`config.py:load_config`):
`DEPLOY_MAX_MAJOR` (non-negative integer; the highest major the agent applies,
[ADR-0008](../../adr/0008-release-versioning.md)), `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, `TF_ENCRYPTION`, `PROXMOX_VE_API_TOKEN`,
`TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET`, `PROXMOX_ROOT_PASSWORD`.
Every other key of the file is passed through to the tools untouched
(`Config.env`, `deploy.py:apply_release`).

## Money rules

Not applicable: the agent handles no money.

## Retention

No code deletes any record: `deployed-version`, `latest-version`, `pending-version`,
`failed-versions`, `last-success` and `last-deploy-steps` are rewritten or appended in
place, and `failed-versions` never loses a line. `TBD (owner: repository owner)` —
whether failed versions should be pruned is not stated in the code or the docs.
The temporary files (`deploy-steps`, `release.tfplan`, health snapshots) are removed
by the code that creates them.

## See also

[README](README.md) · [States](states.md) · [Flows](flows.md)