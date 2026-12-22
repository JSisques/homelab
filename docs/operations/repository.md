---
title: Repository configuration
owner: TBD
sources:
  - .github/**
  - renovate.json
  - release-please-config.json
  - .release-please-manifest.json
verified: 4fbc7a3
status: current
---

# Repository configuration


How the GitHub repository `JSisques/homelab` is configured, and what is still pending.

## Applied settings

Applied on 2026-11-27 with the `github-repo-setup` skill and verified through the GitHub API.

| Setting | Value |
|---------|-------|
| Visibility | Public |
| Description | `Infrastructure as code for my homelab: one Proxmox server, rebuilt from this repository alone.` |
| Topics | `ansible`, `docker-compose`, `gitops`, `homelab`, `infrastructure-as-code`, `lxc`, `opentofu`, `proxmox`, `release-please`, `self-hosted` |
| Default branch | `main` |
| `allow_squash_merge` | `true` |
| `allow_merge_commit` | `false` |
| `allow_rebase_merge` | `false` |
| `delete_branch_on_merge` | `true` |
| `squash_merge_commit_title` | `PR_TITLE` |
| `squash_merge_commit_message` | `PR_BODY` |
| Local branch | Renamed from `master` to `main` before the first commit |

The repository was made public so branch protection is available on the free plan; private repositories return `HTTP 403: Upgrade to GitHub Pro or make this repository public`.

### Commands used

```bash
gh api -X PATCH repos/JSisques/homelab \
  -F allow_squash_merge=true -F allow_merge_commit=false -F allow_rebase_merge=false \
  -F delete_branch_on_merge=true \
  -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=PR_BODY

gh repo edit JSisques/homelab --visibility public --accept-visibility-change-consequences

gh api -X PATCH repos/JSisques/homelab \
  -f "description=Infrastructure as code for my homelab: one Proxmox server, rebuilt from this repository alone."

gh repo edit JSisques/homelab --add-topic \
  homelab,infrastructure-as-code,proxmox,ansible,docker-compose,gitops,self-hosted,release-please,lxc,opentofu

git branch -m master main
git config branch.main.merge refs/heads/main
```

### Branch protection

Applied to `main` on 2026-11-29, after the first CI run on `main` (`a2fefd8`), and verified through the GitHub API. Extended the same day with `OpenTofu`, after its first run on `main` (`eeefa40`), and with `shellcheck` and `ansible-lint`, after the first run of both on `main` (`1d7ccc1`), and with `Python`, after its first run on `main` (`9bcf5a5`). Extended on 2026-11-30 with `Prometheus config`, after its first run on `main` (`69f7fe1`), with `Loki config`, after its first run on `main` (`c59e678`), with `Alertmanager config`, after its first run on `main` (`07d2f68`), with `Compose restart policy`, after its first run on `main` (`6aae756`), with `Grafana provisioning`, after its first run on `main` (`37aa2c9`), and with `Blackbox config`, after its first run on `main` (`a896e41`), and with `AdGuard Home config`, after its first run on `main` (`db32d99`). Extended on 2026-12-01 with `Squid config`, after its first run on `main` (`cf69765`), with `Engram config`, after its first run on `main` (`8fc2d72`), with `smith work container`, after its first run on `main` (`5f3f1ae`), and with `smith daemon`, after its first run on `main` (`3c56c00`). Extended on 2026-12-04 with `Deploy progress callback`, after its first run on `main` (`366b6ea`), and with `Changed paths`, after its first run on `main` (`8f0dfeb`), so a broken selection test blocks the merge ([ADR-0089](../adr/0089-slow-ci-checks-run-only-when-their-paths-change.md)). Extended on 2026-12-17 with `hermes image`, after its first run on `main` (`3f171c1`). Extended on 2026-12-19 with `Service backup`, whose first run on `main` was `87f4cd3` (#317, 2026-12-16), and with `Traefik config`, whose first run on `main` was `d5be180` (#264, 2026-12-11). Both ran on every `main` commit since, and passed, but neither was required, so a pull request could merge with either failing.

| Setting | Value |
|---------|-------|
| Required checks | `PR title`, `gitleaks`, `actionlint`, `No pull_request_target`, `Docs links`, `OpenTofu`, `shellcheck`, `ansible-lint`, `Python`, `Prometheus config`, `Loki config`, `Alertmanager config`, `Compose restart policy`, `Grafana provisioning`, `Blackbox config`, `AdGuard Home config`, `Squid config`, `Engram config`, `smith work container`, `smith daemon`, `Deploy progress callback`, `Changed paths`, `hermes image`, `Service backup`, `Traefik config`, all from the GitHub Actions app (`app_id` 15368) |
| Branch up to date before merging (`strict`) | `true` |
| Pull request before merging | Required, 0 approvals |
| Admin enforcement (`enforce_admins`) | `true`, no bypass |
| Push restrictions | None |
| Force pushes and deletions | Not allowed |

Admin enforcement is required because `RELEASE_PLEASE_TOKEN` acts as the owner: with a bypass, the token could push straight to `main` ([ADR-0027](../adr/0027-release-please-token.md)). The owner cannot push to `main` either; every change goes through a pull request.

`PR title` reports `skipped` on pushes to `main`, since it only runs on pull requests; that does not block anything.

Check names are never invented: they are read from the latest commit on `main`. When a new check is added ([ADR-0023](../adr/0023-ci-checks.md)), merge it first, then add its name to `protection.json` and re-apply.

#### Commands used

```bash
# List the check names from the latest commit on main
gh api repos/JSisques/homelab/commits/main/check-runs --jq '.check_runs[].name'

cat > protection.json <<'EOF'
{
  "required_status_checks": {
    "strict": true,
    "checks": [
      { "context": "PR title", "app_id": 15368 },
      { "context": "gitleaks", "app_id": 15368 },
      { "context": "actionlint", "app_id": 15368 },
      { "context": "No pull_request_target", "app_id": 15368 },
      { "context": "Docs links", "app_id": 15368 },
      { "context": "OpenTofu", "app_id": 15368 },
      { "context": "shellcheck", "app_id": 15368 },
      { "context": "ansible-lint", "app_id": 15368 },
      { "context": "Python", "app_id": 15368 },
      { "context": "Prometheus config", "app_id": 15368 },
      { "context": "Loki config", "app_id": 15368 },
      { "context": "Alertmanager config", "app_id": 15368 },
      { "context": "Compose restart policy", "app_id": 15368 },
      { "context": "Grafana provisioning", "app_id": 15368 },
      { "context": "Blackbox config", "app_id": 15368 },
      { "context": "AdGuard Home config", "app_id": 15368 },
      { "context": "Squid config", "app_id": 15368 },
      { "context": "Engram config", "app_id": 15368 },
      { "context": "smith work container", "app_id": 15368 },
      { "context": "smith daemon", "app_id": 15368 },
      { "context": "Deploy progress callback", "app_id": 15368 },
      { "context": "Changed paths", "app_id": 15368 },
      { "context": "hermes image", "app_id": 15368 },
      { "context": "Service backup", "app_id": 15368 },
      { "context": "Traefik config", "app_id": 15368 }
    ]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": { "required_approving_review_count": 0 },
  "restrictions": null
}
EOF
gh api -X PUT repos/JSisques/homelab/branches/main/protection --input protection.json
```

## Labels and milestones

Work is planned as atomic issues: one issue is one unit of behavior, delivered with its tests and documentation in one pull request.

| Label | Meaning |
|-------|---------|
| `platform` | `platform/` domain: Proxmox host, LXC base, base of every LXC |
| `control` | `control/` domain: deploy agent and its LXC |
| `decision` | A design decision to take and record as an ADR |

| Milestone | Contents |
|-----------|----------|
| `platform` | Release 1, part 1: the ground every domain stands on, plus the repository baseline |
| `control` | Release 1, part 2: the deploy agent, its LXC, release-please and the bootstrap |

Milestones group work by domain; they are not versions ([ADR-0013](../adr/0013-first-version-and-pre-1-0-behaviour.md)). Each later domain gets its own label and milestone when its work is planned.

```bash
gh label create platform --color 1D76DB --description "platform/ domain: host, LXC base, every-LXC base"
gh label create control --color 5319E7 --description "control/ domain: deploy agent and its LXC"
gh label create decision --color FBCA04 --description "A design decision to take and record as an ADR"
gh api repos/JSisques/homelab/milestones -f title=platform -f "description=..."
gh api repos/JSisques/homelab/milestones -f title=control -f "description=..."
```

## CI checks

The `CI` workflow ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) runs on every pull request, with no workflow path filters, and on every push to `main` ([ADR-0023](../adr/0023-ci-checks.md)). Each check is added in the same pull request as the first code it checks. `smith work container`, `hermes image`, `Squid config`, `Engram config` and `Service backup` run on a pull request only when it touches what they check, as the `Changed paths` job lists it with [`changed-areas.sh`](../../.github/scripts/changed-areas.sh), after testing that script; skipped, they report success ([ADR-0089](../adr/0089-slow-ci-checks-run-only-when-their-paths-change.md)).

| Check name | What it fails on |
|------------|------------------|
| `PR title` | A pull request title that is not a Conventional Commit: `fix stuff` fails, `docs: fix stuff` passes. Runs on pull requests only |
| `Changed paths` | A case of [`changed-areas-test.sh`](../../.github/scripts/changed-areas-test.sh) that selects the wrong slow checks, or a diff that fails. Either way, every slow check then runs ([ADR-0089](../adr/0089-slow-ci-checks-run-only-when-their-paths-change.md)) |
| `gitleaks` | A secret in any commit |
| `actionlint` | An invalid workflow, including shellcheck findings in its `run:` scripts |
| `shellcheck` | A finding of shellcheck `v0.11.0` in any tracked `*.sh` file |
| `ansible-lint` | A finding of ansible-lint `v26.11.1` in any playbook or inventory, with every rule enabled |
| `Prometheus config` | A Prometheus configuration or alert rule file that `promtool check config` rejects, or a failing unit test of `promtool test rules` in [`monitoring/tests/`](../../monitoring/tests). The templates of every LXC are first rendered with every `<domain>/lxc.yaml`, as the deploy renders them, by [`platform/services-render.yaml`](../../platform/services-render.yaml), with the `ansible-core` of Debian 13, and the other files copied next to them. Fails when the `blackbox` job of the rendered configuration does not probe `https://<name>/` for each route of the shared Traefik in `network/lxc.yaml`, nor `https://homelab.jsisques.net/`, or probes another `https://<name>/` target under `homelab.jsisques.net` ([ADR-0084](../adr/0084-shared-traefik-and-homepage-from-one-list-of-routes.md)). `promtool` comes from the Prometheus image pinned in [`monitoring/monitoring/compose.yaml`](../../monitoring/monitoring/compose.yaml) |
| `Loki config` | A Loki configuration, [`monitoring/monitoring/loki/loki.yaml`](../../monitoring/monitoring/loki/loki.yaml), that `loki -verify-config` rejects. Loki comes from the image pinned in [`monitoring/monitoring/compose.yaml`](../../monitoring/monitoring/compose.yaml) |
| `Alertmanager config` | An Alertmanager configuration, [`monitoring/monitoring/alertmanager/alertmanager.yaml`](../../monitoring/monitoring/alertmanager/alertmanager.yaml), that `amtool check-config` rejects, or whose routes do not send `Watchdog` only to `healthchecks` and another alert only to `telegram` (`amtool config routes test`). `amtool` comes from the Alertmanager image pinned in [`monitoring/monitoring/compose.yaml`](../../monitoring/monitoring/compose.yaml) |
| `Grafana provisioning` | A provisioning file in [`monitoring/monitoring/grafana/provisioning/`](../../monitoring/monitoring/grafana/provisioning) that stops Grafana, a missing `prometheus` or `loki` data source or `homelab` dashboard folder, or a dashboard in [`monitoring/monitoring/grafana/dashboards/`](../../monitoring/monitoring/grafana/dashboards) that Grafana cannot load, that has no `uid`, that is not in the `Homelab` folder, or that refers to a data source `uid` that is not provisioned. Grafana comes from the image pinned in [`monitoring/monitoring/compose.yaml`](../../monitoring/monitoring/compose.yaml), started with both folders mounted as there, without Prometheus or Loki |
| `Blackbox config` | A blackbox exporter configuration, [`monitoring/monitoring/blackbox/blackbox.yaml`](../../monitoring/monitoring/blackbox/blackbox.yaml), that `blackbox_exporter --config.check` rejects. The exporter comes from the image pinned in [`monitoring/monitoring/compose.yaml`](../../monitoring/monitoring/compose.yaml) |
| `AdGuard Home config` | The Compose projects of [`network/adguard-home-1/`](../../network/adguard-home-1) and [`network/adguard-home-2/`](../../network/adguard-home-2), rendered as for `Prometheus config` and started with their pinned images, a throwaway admin password and its hash in `.secrets`, on published ports instead of the LXC's network ([ADR-0060](../adr/0060-adguard-home-replicas-configured-from-git.md)). Fails when a container is not healthy within 2 minutes, a replica rejects the admin password, `adguard-home-1` does not resolve `engram.homelab.jsisques.net` to `192.168.0.205`, or `adguard-home-sync` does not copy that answer to `adguard-home-2` within 60 seconds, or a route of the shared Traefik in `network/lxc.yaml`, or the bare `homelab.jsisques.net` of [homepage](network.md#homepage), does not resolve to `192.168.0.210` on both replicas ([ADR-0084](../adr/0084-shared-traefik-and-homepage-from-one-list-of-routes.md)). Then fails when `adguard-home-2` does not answer while `adguard-home-1` is stopped, or a rewrite added through the API of `adguard-home-1` survives its restart: its configuration must come from Git on every start |
| `Squid config` | The [`squid` role](../../platform/roles/squid/tasks/main.yaml), applied as [`platform/base.yaml`](../../platform/base.yaml) applies it, with [`network/lxc.yaml`](../../network/lxc.yaml) as inventory and the `ansible-core` of Debian 13, to a Debian 13 container running systemd, on a Docker network with the LAN's addresses ([ADR-0061](../adr/0061-egress-proxy-squid-from-debian-packages.md)). Fails when the role fails or a second run reports changes; when, from `192.168.0.207`, a `CONNECT` to `api.github.com` or `api.telegram.org` is not answered `200`, or one to `example.com`, `sub.api.github.com`, `evilgithub.com`, `api.github.com@example.com`, `api.github.com:80` or an IP address is not answered `403`; when one from `192.168.0.50` is not answered `403`; when, from `192.168.0.207`, a `CONNECT` to `ghcr.io` or `pkg-containers.githubusercontent.com` is not answered `403` on port `3128` and `200` on the registry port `3129`, or one to `api.github.com`, `sub.ghcr.io` or `ghcr.io:80` on `3129` is not answered `403`, or one from `192.168.0.50` on `3129` is not answered `403` ([ADR-0073](../adr/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md)); when, from hermes's `192.168.0.212`, a `CONNECT` to `api.openai.com` or `api.telegram.org` is not answered `200`, or one to `api.github.com`, `registry.npmjs.org` or `example.com` is not answered `403`, or one to `ghcr.io` or `pkg-containers.githubusercontent.com` is not answered `403` on `3128` and `200` on `3129`, or one to Docker Hub's `registry-1.docker.io` on `3129` is not answered `403` ([ADR-0094](../adr/0094-hermes-personal-assistant.md)); when a `CONNECT` on the browse port `3130` to `api.openai.com`, `api.telegram.org`, `ghcr.io` or `example.com` from hermes, to `api.github.com` from smith, or from `192.168.0.50` is not answered `403` ([#290](https://github.com/JSisques/homelab/issues/290)); when the denial of `example.com` is not in the journal of `squid.service`. Then applies the base role's egress tasks, with [`ai/lxc.yaml`](../../ai/lxc.yaml) as inventory, to a Debian 13 container at `192.168.0.207`, and takes its DNS away ([ADR-0065](../adr/0065-smith-lxc-and-the-proxmox-firewall.md)): fails when a second run reports changes; when apt cannot fetch Debian's lists, Docker and Alloy from their HTTPS repositories, or a repository key cannot be downloaded, through the proxy; when a tunnel to `deb.debian.org`, `download.docker.com` or `apt.grafana.com` from `192.168.0.207` is not in the journal of `squid.service`; when the Docker CLI does not give containers the proxy by address, or sends Engram Cloud through it. Then installs Docker there, with systemd as in the LXC, and fails when the daemon does not use the registry port, a restart does not leave exactly one `DOCKER-USER` rule, or it cannot pull the GHCR image the work container copies Engram from; when a container it runs gets anything but `403` for `ghcr.io` or `pkg-containers.githubusercontent.com` on `3128`, or anything but a refused connection on `3129`. Then fails when a deploy whose configuration Squid rejects succeeds or gets loaded; when a valid deploy that adds `example.org` does not run `squid -k reconfigure`, changes Squid's main process, closes a tunnel kept busy through it, changes smith's temporary list, or leaves `example.org` denied; when a pending reconfigure is not run by the next deploy. Then applies the [`approval_bot` role](../../platform/roles/approval_bot/tasks/main.yaml) with a fake Telegram API and approvals of 40 seconds ([ADR-0062](../adr/0062-approval-bot-systemd-service-with-buttons.md)), and fails when the bot does not start once the secrets exist; when the denial of `example.org`, removed from the permanent list again, is not sent to the owner's chat; when a button pressed in another chat changes the list or the answer; when `example.org` is not answered `200` within a minute of the owner's approval, or `403` once it expired; when hermes gets anything but `403` for it on `3128` or `3130`; when a denial of hermes on `3130` is not asked about naming hermes, or one on `3128` is asked about; when, approved for hermes, `example.net` is not answered `200` on `3130` within a minute, or is answered `200` to hermes on `3128` or to smith ([#290](https://github.com/JSisques/homelab/issues/290)); when an approval or the expiry is not in the journal of `approval-bot.service`, with its client. Reaches GitHub and `example.org` over the internet |
| `Engram config` | First, the Traefik of [`ai/engram/`](../../ai/engram) with its configuration from Git and no network: fails when it does not ask its certificate resolver for `engram.homelab.jsisques.net`, as happens when the router sets a `tls` of its own. Then the Compose project, started with its pinned images and throwaway secrets in `.secrets`, as the deploy writes them ([ADR-0063](../adr/0063-engram-lxc-compose-and-managed-users.md)). CI has no Cloudflare token, so the certificate resolver is removed from the copy Traefik reads, and Traefik serves a self-signed certificate for the name, made for the run. Fails when a service is not healthy within 3 minutes; when `https://engram.homelab.jsisques.net/health` through Traefik is not Engram Cloud's health, or another name is not answered `404`; when any service but Traefik, or any port but `443`, is published, or `8080` or `5432` can be reached from the runner. Then creates the managed admin and smith with the commands of [domains/ai.md](ai.md#managed-users), and fails when smith's token does not pull `skills` with `200` and `homelab` and `other`, a project never granted, with `403`, or the owner's token does not pull `homelab` and `other` with `200`, since `ENGRAM_CLOUD_ALLOWED_PROJECTS` is `*` ([ADR-0096](../adr/0096-engram-owner-token-reaches-every-project.md)). Then fails when a statement of [`ai/backup-bucket/iam-policy.json`](../../ai/backup-bucket/iam-policy.json) reaches anything but the backup bucket of the `engram_backup` role and its objects, or allows more than listing, reading and writing them. Last, the backup of [ADR-0064](../adr/0064-engram-backup-with-age-to-its-own-bucket.md): smith pushes a memory with the Engram client, which trusts that certificate; then [`engram-backup.sh`](../../platform/roles/engram_backup/files/engram-backup.sh) uploads the database to a local S3, [S3Mock](https://github.com/adobe/S3Mock). Fails when a `pg_dump` that fails halfway does not fail the run or leaves an object or a metric, or an upload that fails does not fail it or changes the metric; when the bucket does not hold one `engram/<date>.dump.age`, the object is not age's, holds the memory in clear or is decrypted by another identity, or the metric file has no recent last success; then when the [restore](ai.md#restore) into an empty database fails, gives data other than the database backed up, or smith does not pull the same chunks, authors and content as before the backup. Before the backup, it builds the [smith work container](../features/smith-daemon/operations.md#work-container-image) and saves a memory through `engram mcp` in it, with smith's token, as OpenCode does, two seconds before the container ends ([ADR-0067](../adr/0067-smith-work-container-image-built-by-ci-on-ghcr.md)): fails when the memory, saved for `skills`, is not in `cloud_mutations` in `skills` once the container has exited, or is not materialized attributed to `smith`; or when one saved for `homelab` is not refused by Engram Cloud as a project not granted to smith, reaches it, or the entrypoint does not say it was refused |
| `Service backup` | The [service backups](backups.md#service-backups) of [ADR-0099](../adr/0099-service-data-backups.md). First, fails when a statement of [`storage/backup-bucket/iam-policy.json`](../../storage/backup-bucket/iam-policy.json) reaches anything but the bucket of the `service_backup` role and its objects, or allows more than listing, reading and writing them; or when an LXC of a `<domain>/lxc.yaml` that lists the `service_backup` role has no `absent()` line per copy in `ServiceBackupStale`. Then [`service-backup-check.sh`](../../.github/scripts/service-backup-check.sh) starts a Proxmox Backup Server and a client in Debian 13 containers, with the Proxmox key the role checks, and [S3Mock](https://github.com/adobe/S3Mock): fails when the key does not match its checksum or the role's packages do not install; when `proxmox-backup-server` does not install on Debian 13; when the server's API, once it has its key, or its proxy exits or does not answer within 60 seconds, with the logs of both (`Proxmox Backup Server did not start`); when the test datastore cannot be created; when [`storage/pbs/service-backup.yaml`](../../storage/pbs/service-backup.yaml) fails on a new server, a second run reports changes, `service-backup@pbs` has anything but `DatastoreBackup` on `/datastore/nas`, or a fingerprint in Git that differs from the server's does not fail it. Then runs [`service-backup.sh`](../../platform/roles/service_backup/files/service-backup.sh) as the role's units do: fails when a wrong password, a missing path or an upload that fails does not fail the copy, or leaves a metric or an object; when either copy fails, or its metric has no recent last success; when the server holds anything but `host/backup-test`, an archive is not encrypted, the copy is not restored with `PBS_ENCRYPTION_KEY` or is without it, or the data is readable in the datastore; when the bucket does not hold one `backup-test/<date>.tar.age`, the object is not age's, holds the data in clear, is decrypted by another identity, or is not restored with the identity; when the client holds an age identity; or when a password changed in the `.env` does not reach the server, or leaves the user without its earlier backups |
| `Traefik config` | First, the routes of the shared Traefik in `network/lxc.yaml` and `dynamic.yaml.j2` rendered from them as for `Prometheus config`, checked by [`routes_check.py`](../../network/routes/routes_check.py): fails when two routes share a name or a title, a name is not one label under `homelab.jsisques.net`, a route has no `title` or one that is not a non-empty string, or a backend skips TLS verification without being marked so in the list ([ADR-0084](../adr/0084-shared-traefik-and-homepage-from-one-list-of-routes.md)). Then the Compose project of [`network/traefik/`](../../network/traefik): fails when a service has Docker labels or mounts the Docker socket, homepage does not mount its configuration read-only or publishes ports of its own, homepage's DNS servers are not exactly the AdGuard replicas' IPs of `network/lxc.yaml`, which its `siteMonitor` needs to resolve the routes, Traefik has any provider but `file`, a backend of `dynamic.yaml` is Engram ([ADR-0057](../adr/0057-engram-cloud-lxc-tls-and-backup.md)), or the routes of `websecure` would not take the wildcard `*.homelab.jsisques.net` with `homelab.jsisques.net`, because the entry point lacks it or a router of `dynamic.yaml` sets a `tls` of its own. Then Traefik with its configuration from Git and no network: fails when it does not ask its certificate resolver for those two names. Last, the Compose project started with its pinned images and a `.secrets` as the deploy writes it, with a self-signed wildcard made for the run in place of Let's Encrypt's, every route's backend pointed at a closed port and homepage reachable: fails when Traefik is not healthy within 2 minutes; when any port but `80`, `443` and `8080` is published; when `8080` does not serve Traefik's metrics or serves anything else; when `http://` is not redirected permanently to `https://` with the same name and path; when a name with no route is not answered `404` over TLS; when a route, its backend pointed at a closed port, is not answered `502`, so it has no router; when a name served by its own Traefik is answered anything but `404`; when `https://homelab.jsisques.net/` is not answered `200` by homepage; or when the list homepage serves is not exactly the routes of `network/lxc.yaml` with `homepage: true` |
| `smith work container` | A finding of hadolint `v2.15.1` in [`ai/smith/work-container/Dockerfile`](../../ai/smith/work-container/Dockerfile), or an image that does not build. Then fails when the image, measured with `du -sxm /` in a container of it, is larger than its size limit, naming the size and the limit ([ADR-0077](../adr/0077-smith-work-container-image-holds-only-what-it-runs.md), amended by [ADR-0091](../adr/0091-playwright-in-the-smith-work-container.md)); when Node, pnpm, OpenCode, Claude Code, CodeGraph, gentle-ai, Engram or the Playwright MCP server in the image is not the version the Dockerfile pins; when `pnpm --version` with no network does not answer the pinned version; when the image holds an OpenCode build other than `@opencode/cli-linux-x64`, such as its baseline or musl builds, CodeGraph's own Node cannot load one of the grammars it lists, `pnpm` is not corepack's shim, or a clone that asks for another pnpm does not download it through `HTTPS_PROXY` or, with no network, fails without naming it ([ADR-0077](../adr/0077-smith-work-container-image-holds-only-what-it-runs.md)); when a gentle-ai agent is set to another model or variant than [`opencode.json`](../../ai/smith/work-container/opencode.json) gives it, or has none there; when a run of `gentle-orchestrator`, with no network and a fake token, does not reach `claude-agent`'s Opus; when OpenCode loads a gentle-ai plugin other than `model-variants`, `opencode-review-transport`, `skill-registry` and `telemetry-runtime`, or a `.engram/` committed to a clone reaches the local Engram; when the MCP servers are not exactly Engram's, CodeGraph's and Playwright's, or one of them does not connect; when the Playwright MCP server, with no network and the egress proxy in `HTTPS_PROXY`, does not read the text of a page on `localhost`, is not refused opening another host, lets a page's request or a redirect from `localhost` reach that host or the egress proxy, writes to the folder it runs in, or the image holds another browser than the headless shell its `playwright-core` names ([ADR-0091](../adr/0091-playwright-in-the-smith-work-container.md)); when `gentle-ai review mode status` does not report review on, or gentle-ai's telemetry is not off ([ADR-0069](../adr/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)); when a run on a clone does not start with a new CodeGraph index, leaves one or any change in the clone, or reads an index left in it; when a run of `opencode run` on a clone that fails at the API does not keep its failure, or does not end with a `smith-usage:` line counting its session ([ADR-0071](../adr/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)); when the environment of the image holds a variable whose name looks like a credential (`GH_`, `GITHUB`, `TOKEN`, `_KEY`, `SECRET`, `PASSWORD`, `CREDENTIAL`), its history holds one or a GitHub token, or any layer, even one a later layer deletes, holds a GitHub token, a `.git-credentials` or a `gh` `hosts.yml` ([ADR-0067](../adr/0067-smith-work-container-image-built-by-ci-on-ghcr.md)) |
| `hermes image` | A finding of hadolint `v2.15.1` in [`ai/hermes/image/Dockerfile`](../../ai/hermes/image/Dockerfile), or an image that does not build, as when a model's repository has moved off its pinned commit. Then fails when the image, measured with `du -sxm /` as root, is larger than its limit of 7,000 MB; when Hermes's venv cannot import Hindsight's client packages; when the link Hermes finds the daemon through, in its venv's `site-packages/bin`, does not resolve to `/opt/hindsight/venv/bin/hindsight-api`; when `hindsight-client`, `hindsight-embed`, `hindsight-api`, PyTorch or torchvision is not the version the Dockerfile pins, or PyTorch is not a CPU build; or when, with no network and as an unprivileged user, Hindsight would start its daemon through `uvx`, `uvx` is on the `PATH`, or the embedding model does not load from the image; or when Playwright MCP is not the version the Dockerfile pins, or does not answer an MCP `initialize` request within 30 seconds with no network ([#290](https://github.com/JSisques/homelab/issues/290)) ([Hermes image](ai.md#hermes-image), [ADR-0094](../adr/0094-hermes-personal-assistant.md)) |
| `smith daemon` | The [`smith_daemon` role](../../platform/roles/smith_daemon/tasks/main.yaml), applied as [`platform/base.yaml`](../../platform/base.yaml) applies it, with [`ai/lxc.yaml`](../../ai/lxc.yaml) as inventory and the `ansible-core` of Debian 13, in a Debian 13 container running systemd. Fails when a second run reports changes. Then the daemon runs with Debian's `python3-cryptography` and a key made for the run, against a fake GitHub API, polling every 5 seconds ([ADR-0068](../adr/0068-smith-daemon-service-and-rules.md)). Fails when it does not take the issue the owner labelled `smith` and label it `smith:working`; when it writes to the issue someone else labelled, or does not log it as skipped; when the label it applied is not in the journal as attempted and done, or the installation token is; when the App's JWT is used outside `/app` or the installation token inside it; or when the daemon does not run as UID 1000 in the `docker` group. Then the run ([ADR-0070](../adr/0070-smith-runs-the-work-container-and-works-its-pull-requests.md)), with a local Git repository for GitHub and a `docker` that records what it is asked and commits in the clone it gets: fails when the pull request from `feat/1-say-hello`, named after the commit ([ADR-0074](../adr/0074-smith-commits-as-the-owner-on-conventional-branches.md)), with `Closes #1` is not opened or the owner not asked to review it; when the commit is not on `feat/1-say-hello`, or its author or committer is not the owner's name and noreply email; when the work container is not run with its label, the clone at `/workspace`, the two credentials by name, the project, the image, `opencode run`, Engram's address or the proxy; when a credential is in docker's argv or in the journal, or docker gets any other secret; when the run container is not removed after the run, or leftovers at start; when the clones are left; or when the issue keeps `smith:working`. Then the notifications and the log ([ADR-0071](../adr/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)), against a fake Telegram API that records every method: fails when the ready pull request does not send exactly one `sendMessage` to the owner's chat with its link, or the daemon calls any other method; when the request that opened the pull request and the tokens of the run are not logged with the issue; or when a line of the daemon's own is not JSON. Then the heartbeat ([ADR-0072](../adr/0072-smith-heartbeat-and-probes-of-release-3.md)), with the textfile directory the Alloy role would create: fails when `smith-heartbeat` does not write a `smith_heartbeat_timestamp_seconds` from the last 2 minutes to `smith.prom`, or `smith-heartbeat.timer` is not active |
| `Compose restart policy` | A service in the `compose.yaml` of any `<domain>/<lxc>/` that does not set `restart: unless-stopped` ([ADR-0052](../adr/0052-every-compose-service-restarts-unless-stopped.md), [ADR-0053](../adr/0053-ci-checks-the-compose-restart-policy.md)), naming the LXC and the services. A `compose.yaml.j2` is first rendered as for `Prometheus config`. Read with `yq`, anchors and merge keys resolved |
| `No pull_request_target` | A workflow triggered by `pull_request_target` ([ADR-0027](../adr/0027-release-please-token.md)) |
| `Docs links` | A broken relative link or anchor in `README.md` or `docs/`. External links are not checked |
| `Python` | In the deploy agent ([`control/agent/`](../../control/agent)), the approval bot ([`network/approval-bot/`](../../network/approval-bot)), smith's daemon ([`ai/smith/daemon/`](../../ai/smith/daemon)), the tailnet policy check ([`network/tailscale/policy_check.py`](../../network/tailscale/policy_check.py)), the WireGuard peer check, client script and dynamic DNS updater ([`network/wireguard/`](../../network/wireguard)), or the check of the shared Traefik's routes ([`network/routes/`](../../network/routes)), which `Traefik config` runs on the files, or the check of the merges to `main` of the pilot repositories ([`monitoring/pilot-merges/`](../../monitoring/pilot-merges)), or the collector of Hermes's heartbeat and spend, its Hindsight memory's included ([`ai/hermes-metrics/`](../../ai/hermes-metrics)), or the relay of Hermes's browser ([`ai/hermes-browser-relay/`](../../ai/hermes-browser-relay)): a ruff `0.17.6` lint finding, a file `ruff format` would change, a failing pytest test, including those of [`scripts/bootstrap.sh`](local-setup.md#bootstrap), or the check failing on [`network/tailscale/policy.json`](../../network/tailscale/policy.json): a rule that lets anyone but the owner reach `192.168.0.0/24`, through an IPv4, IPv4-mapped or 4via6 destination, a destination or alias it cannot resolve (it fails closed), `autogroup:danger-all` anywhere, a `tagOwners` or `autoApprovers.routes` entry that is not exactly the owner-only values, any other `autoApprovers.routes` key overlapping `192.168.0.0/24`, through an IPv4, IPv4-mapped or 4via6 key, approved for anything other than exactly `["tag:subnet-router"]` (a key that is not a valid route fails closed), an `autoApprovers.exitNode` holding anything other than absent or an empty list ([ADR-0082](../adr/0082-tailscale-subnet-router-in-userspace-networking.md)), a key written twice in the same object, or two WireGuard peers in `network/lxc.yaml` that share a public key or a tunnel address ([ADR-0083](../adr/0083-admin-wireguard-vpn-configured-from-git.md)). Python 3.13 |
| `Deploy progress callback` | A failing test of [`control/agent/tests/test_callback.py`](../../control/agent/tests/test_callback.py), run only when `DEPLOY_PROGRESS_CALLBACK_TESTS=1`, so the `Python` check, whose runner has an Ansible of its own, skips it: the deploy agent's Ansible callback run by a real `ansible-playbook`, the `ansible-core` and `pytest` of Debian 13 ([ADR-0088](../adr/0088-deploy-progress-per-lxc.md)). Fails when, with `strategy: free` and the last task of `platform/base.yaml`, an LXC is not published as `done` or `failed` while the others still run, one ended early by the `end_host` tasks of `platform/services.yaml` included; when an ignored failure, an unreachable LXC or a `--check --diff` run does not end as Ansible counts it; or when the playbook does not fail when one LXC fails, a progress that cannot be written changes its exit status, the callback writes to the output, or a playbook run outside a deploy, or without the agent's code, is changed by it |
| `OpenTofu` | `tofu fmt -check` finding unformatted `.tf` files, `tofu validate` finding invalid configuration, or a failing `tofu test`: an LXC inventory that breaks the addressing rules ([ADR-0025](../adr/0025-lxc-definitions-in-domain-inventories.md)) or declares a secret missing from `.env.example` ([ADR-0034](../adr/0034-per-lxc-secrets.md)) or an age identity, `*_AGE_IDENTITY`, which decrypts backups ([ADR-0099](../adr/0099-service-data-backups.md)), or a malformed firewall, a repository LXC that changes its address, size or firewall, or the LXC base module, its firewall included ([ADR-0065](../adr/0065-smith-lxc-and-the-proxmox-firewall.md)), or a Tailscale split DNS that no longer resolves `homelab.jsisques.net` with exactly the two AdGuard replicas ([ADR-0056](../adr/0056-internal-domain-and-tls.md), [ADR-0060](../adr/0060-adguard-home-replicas-configured-from-git.md)), or a `tailscale_acl` that no longer reads the tailnet policy file ([ADR-0082](../adr/0082-tailscale-subnet-router-in-userspace-networking.md)), with a mocked provider. Runs with no backend and no credentials, and fails if `.terraform.lock.hcl` would change |

Run the same checks locally before pushing:

```bash
tofu fmt -check -recursive -diff
tofu init -backend=false -input=false -lockfile=readonly -test-directory=platform/lxc/tests && tofu validate
tofu test -test-directory=platform/lxc/tests
docker run --rm -v "$PWD:/repo" --workdir /repo rhysd/actionlint:1.7.12 -color
git ls-files -z '*.sh' | xargs -0 -r docker run --rm -v "$PWD:/mnt" --workdir /mnt koalaman/shellcheck:v0.11.0
docker run --rm -v "$PWD:/repo" -w /repo python:3.14-slim bash -c 'pip install -q ansible-lint==26.11.1 && ansible-lint'
for p in control/agent network/approval-bot ai/smith/daemon network/tailscale network/wireguard network/routes; do docker run --rm -v "$PWD:/repo" -w "/repo/$p" python:3.13-slim bash -c 'pip install -q -r requirements-dev.txt && ruff check --no-cache && ruff format --check --no-cache && pytest -p no:cacheprovider'; done
docker run --rm -v "$PWD:/repo" --workdir /repo python:3.13-slim python3 network/tailscale/policy_check.py network/tailscale/policy.json
docker run --rm -v "$PWD:/repo:ro" --workdir /repo mikefarah/yq -o=json '.all.hosts.wireguard.peers' network/lxc.yaml > /tmp/peers.json && docker run --rm -v "$PWD:/repo:ro" -v /tmp/peers.json:/peers.json:ro --workdir /repo python:3.13-slim python3 network/wireguard/peers_check.py /peers.json
docker run --rm -e DEBIAN_FRONTEND=noninteractive -e DEPLOY_PROGRESS_CALLBACK_TESTS=1 -v "$PWD:/repo:ro" -w /repo/control/agent debian:trixie bash -c 'apt-get update -qq && apt-get install -y -qq ansible-core python3-pytest >/dev/null && python3 -m pytest -p no:cacheprovider -rs tests/test_callback.py'
mkdir -p /tmp/rendered && docker run --rm -v "$PWD:/repo:ro" -v /tmp/rendered:/rendered -w /repo debian:trixie bash -c 'apt-get update -qq && apt-get install -y -qq ansible-core git >/dev/null && git config --system safe.directory "*" && inventories=() && for f in */lxc.yaml; do inventories+=(-i "$f"); done && ansible-playbook "${inventories[@]}" -e services_render_dest=/rendered platform/services-render.yaml'
docker run --rm -v /tmp/rendered:/rendered:ro --entrypoint promtool "$(yq '.services.prometheus.image' monitoring/monitoring/compose.yaml)" check config /rendered/monitoring/prometheus/prometheus.yaml
docker run --rm -v "$PWD:/repo:ro" -w /repo --entrypoint promtool "$(yq '.services.prometheus.image' monitoring/monitoring/compose.yaml)" test rules monitoring/tests/*.yaml
docker run --rm -v "$PWD/monitoring/monitoring/loki:/etc/loki:ro" "$(yq '.services.loki.image' monitoring/monitoring/compose.yaml)" -config.file=/etc/loki/loki.yaml -verify-config
docker run --rm -v "$PWD/monitoring/monitoring/alertmanager:/config:ro" --entrypoint amtool "$(yq '.services.alertmanager.image' monitoring/monitoring/compose.yaml)" check-config /config/alertmanager.yaml
GRAFANA_PASSWORD=check  # this throwaway Grafana only
docker run -d --name grafana-check -p 3000:3000 -e GF_SECURITY_ADMIN_PASSWORD="$GRAFANA_PASSWORD" -v "$PWD/monitoring/monitoring/grafana/provisioning:/etc/grafana/provisioning:ro" -v "$PWD/monitoring/monitoring/grafana/dashboards:/etc/grafana/dashboards:ro" "$(yq '.services.grafana.image' monitoring/monitoring/compose.yaml)" && sleep 30
curl -fsS -u "admin:$GRAFANA_PASSWORD" localhost:3000/api/datasources | jq -r '.[].uid' && curl -fsS -u "admin:$GRAFANA_PASSWORD" localhost:3000/api/folders/homelab | jq -r .title && docker logs grafana-check 2>&1 | grep 'logger=provisioning.dashboard' | grep 'level=error'  # prometheus, loki, Homelab, and no error line
for f in monitoring/monitoring/grafana/dashboards/*.json; do uid=$(jq -r .uid "$f"); curl -fsS -u "admin:$GRAFANA_PASSWORD" "localhost:3000/api/dashboards/uid/$uid" | jq -r '.meta.folderUid'; jq -r '[.. | objects | select(has("datasource")) | .datasource | objects | .uid // empty] | unique | join(" ")' "$f"; done; docker rm -f grafana-check  # homelab, then only prometheus or loki, for each dashboard
docker run --rm -v "$PWD/monitoring/monitoring/blackbox:/etc/blackbox:ro" "$(yq '.services.blackbox.image' monitoring/monitoring/compose.yaml)" --config.file=/etc/blackbox/blackbox.yaml --config.check
# AdGuard Home config: run the steps of the adguard-home job of ci.yml with RUNNER_TEMP=/tmp, after the render above
# Squid config: run the steps of the squid job of ci.yml with RUNNER_TEMP=/tmp and its env set, then: docker rm -f egress-proxy telegram; docker network rm lan
# Engram config: run the steps of the engram job of ci.yml with RUNNER_TEMP=/tmp and its env set, then: docker compose -p engram down -v
# Traefik config: run the steps of the traefik job of ci.yml with RUNNER_TEMP=/tmp and its env set, then: docker compose -p traefik down -v. Its route check alone, after the render above:
docker run --rm -v "$PWD:/repo:ro" -v /tmp/rendered:/rendered:ro -w /repo mikefarah/yq -o=json '.all.hosts.traefik.routes' network/lxc.yaml > /tmp/routes.json && docker run --rm -v /tmp/rendered:/rendered:ro mikefarah/yq -o=json '.' /rendered/traefik/traefik/dynamic.yaml > /tmp/dynamic.json && docker run --rm -v "$PWD:/repo:ro" -w /repo mikefarah/yq -o=json '.' network/traefik/traefik/traefik.yaml > /tmp/static.json && docker run --rm -v "$PWD:/repo:ro" -v /tmp:/tmp:ro -w /repo python:3.13-slim python3 network/routes/routes_check.py /tmp/routes.json /tmp/dynamic.json /tmp/static.json
# smith work container: run the steps of the smith-work-container job of ci.yml with RUNNER_TEMP=/tmp and its env set, then: docker volume rm smith-clone
# hermes image: run the steps of the hermes-image job of ci.yml with its env set, after docker build -t hermes-hindsight ai/hermes/image
# smith daemon: run the steps of the smith-daemon job of ci.yml with RUNNER_TEMP=/tmp and its env set, then: docker rm -f smith github; docker network rm smith-ci
gitleaks git . --redact
lychee --offline --no-progress --include-fragments README.md 'docs/**/*.md'
for f in .github/workflows/*.yml; do
  yq '.on | .. | select(. == "pull_request_target" or key == "pull_request_target") | path | join(".")' "$f"
done  # any output is a failure
```

## Releases

The `release-please` workflow ([`.github/workflows/release-please.yml`](../../.github/workflows/release-please.yml)) runs on every push to `main` ([ADR-0008](../adr/0008-release-versioning.md)). It reads the Conventional Commits merged since the last release and keeps one release pull request open, titled `chore(main): release X.Y.Z`, with the computed version and its `CHANGELOG.md` entry. Merging that pull request tags `vX.Y.Z`, the tag the deploy agent polls for, and creates its GitHub release.

| File | Contents |
|------|----------|
| [`release-please-config.json`](../../release-please-config.json) | One `simple` package at the repository root, `initial-version` `0.1.0` and `bump-minor-pre-major` `false` ([ADR-0013](../adr/0013-first-version-and-pre-1-0-behaviour.md)) |
| [`.release-please-manifest.json`](../../.release-please-manifest.json) | The last released version. Empty until the first release, then updated by every release pull request |

- **The first release pull request proposes `v0.1.0`.** With no previous release, release-please uses `initial-version`; without it, the `simple` type would propose `v1.0.0`.
- **The first breaking change after that bumps to `v1.0.0`,** so the major-version gate works from the first release.
- **Release pull requests run CI** and merge under branch protection like any other: the workflow opens them with `RELEASE_PLEASE_TOKEN`, since pull requests opened with `GITHUB_TOKEN` start no workflows ([ADR-0027](../adr/0027-release-please-token.md)).
- Do not edit `CHANGELOG.md` or the manifest by hand; release-please owns them, with the one-off `v0.5.0` baseline below as the only exception.
- **`v0.5.0` was tagged by hand on `aa7097e`** (on `main`, as the deploy agent requires, [ADR-0027](../adr/0027-release-please-token.md)) instead of merging the release pull request #311, so the manifest and the `0.5.0` `CHANGELOG.md` section were written by hand once; release-please counts the next release from that tag.
- release-please creates and applies the `autorelease: pending` and `autorelease: tagged` labels to its pull requests, and uses them to find the release to tag. Do not remove them.

## smith work container image

The `smith work container image` workflow ([`.github/workflows/smith-work-container.yml`](../../.github/workflows/smith-work-container.yml)) publishes the image of [`ai/smith/work-container/`](../../ai/smith/work-container) to `ghcr.io/jsisques/smith-work-container` ([ADR-0067](../adr/0067-smith-work-container-image-built-by-ci-on-ghcr.md)). It runs on a push to `main` that changes that folder, or by hand on `main` (**Run workflow** in the Actions tab).

- **The tag is the Git tree of the folder:** `git rev-parse HEAD:ai/smith/work-container`. A tag that exists is not pushed again.
- **It authenticates with `GITHUB_TOKEN`,** with `packages: write` for that job only. The token is never a build argument, so no layer holds it.
- **The package must be public,** since the smith LXC pulls it with no credential. If the first push creates it private, make it public once: the package's **Package settings**, **Change visibility**.

The `smith work container` CI check builds and checks the same Dockerfile on every pull request that changes the folder, and on every push to `main` ([ADR-0089](../adr/0089-slow-ci-checks-run-only-when-their-paths-change.md)). Its layers come from the GitHub Actions cache, which only the run on `main` writes.

The CI check also fails when the image is larger than its size limit: 2,000 MB, measured with `du -sxm /` in a container of the image, as root. [ADR-0077](../adr/0077-smith-work-container-image-holds-only-what-it-runs.md) sets the limit and [ADR-0091](../adr/0091-playwright-in-the-smith-work-container.md) raises it from 1.5 GB to 2 GB; the image measured 1,958 MB on 2026-12-11. The limit lives once, as `SIZE_LIMIT_MB` in the `smith-work-container` job env of [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml). To raise it, change that value in the same pull request as the change that grows the image, with the new measured size and the reason, and record the decision in an ADR that amends ADR-0077, as ADR-0091 did.

## Hermes image

The `hermes image` workflow ([`.github/workflows/hermes-image.yml`](../../.github/workflows/hermes-image.yml)) publishes the image of [`ai/hermes/image/`](../../ai/hermes/image) to `ghcr.io/jsisques/hermes`, as the [smith work container image](repository.md#smith-work-container-image) is published: on a push to `main` that changes that folder, or by hand on `main`; tagged with the Git tree of the folder, never pushed again; with `GITHUB_TOKEN`, never a build argument ([Hermes image](ai.md#hermes-image)).

- **The package must be public,** since the hermes LXC pulls it with no credential. If the first push creates it private, make it public once: the package's **Package settings**, **Change visibility**.
- **It frees disk on the runner first,** since the image is about 6.5 GB and its layers would not fit beside the runner's toolchains.

The `hermes image` CI check builds and checks the same Dockerfile on every pull request that changes the folder, and on every push to `main`, with its layers from the GitHub Actions cache. Its size limit, 7,000 MB, is `SIZE_LIMIT_MB` in the `hermes-image` job env of [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml): the image measured 6,518 MB on 2026-12-17, the base image, CPU-only PyTorch and the models.

## Renovate

Renovate proposes every version bump as a pull request ([ADR-0014](../adr/0014-dependency-updates-with-renovate.md)). It runs as the hosted **Mend Renovate GitHub App**, installed by the owner on this repository, not as a workflow: no token is stored for it, and its pull requests run CI like any other ([ADR-0029](../adr/0029-renovate-app-and-commit-types.md)).

Its configuration is [`renovate.json`](../../renovate.json). It extends `config:recommended`, so Renovate also keeps a **Dependency Dashboard** issue listing every pending and rate-limited update.

The commit type, and therefore the pull request title, decides whether a merge creates a release and a deploy:

| Update | Renovate managers | Title |
|--------|-------------------|-------|
| Runs on the server, minor or patch | `docker-compose`, `dockerfile`, `custom.regex`, `ansible`, `terraform` (`bpg/proxmox`), `ansible-galaxy` | `fix(deps): update ...` |
| Runs on the server, major | Same managers | `feat(deps)!: update ...` |
| Anything else: GitHub Actions, linters | Every other manager | `chore(deps): update ...` |

A manager not in the list falls back to `chore(deps)`, so a new kind of dependency never deploys until it is added to the server rules.

A version Renovate has no manager for, such as an npm package installed in a Dockerfile, is an `ARG` or `ENV` ending in `_VERSION`, with a comment above it that names its source. The `customManagers:dockerfileVersions` preset reads it as a `custom.regex` dependency:

```dockerfile
# renovate: datasource=npm depName=@opencode/cli-linux-x64
ARG OPENCODE_VERSION=2.4.3
```

A GitHub release whose tags start with `v` adds `extractVersion`, so the `ARG` holds the bare version:

```dockerfile
# renovate: datasource=github-releases depName=Gentleman-Programming/gentle-ai extractVersion=^v(?<version>.+)$
ARG GENTLE_AI_VERSION=5.1.0
```

Every title passes the `PR title` check. A major update adds a note to its pull request body: before merging, either write the manual steps in a `BREAKING CHANGE:` footer at the end of the body, which becomes the squash commit message, or retitle the pull request to `fix(deps):` when no manual step is needed.

Validate the configuration locally after changing it:

```bash
npx --yes --package renovate -- renovate-config-validator --strict
```

## Secrets

| Secret | Used by | Details |
|--------|---------|---------|
| `RELEASE_PLEASE_TOKEN` | release-please workflow only, on push to `main` | Fine-grained token, this repository only, no expiration ([ADR-0027](../adr/0027-release-please-token.md)) |

## Public repository rules

Everything pushed here is public and stays in history, even after deletion.

- Secrets never enter the repository. Only `.env.example` with empty values ([ADR-0006](../adr/0006-secrets-management.md)).
- `.gitignore` excludes `.env`, `.env.*` (except `.env.example`), OpenTofu state files, the rendered `platform/host/answer.toml` and `*.iso`.
- gitleaks runs in CI as a safety net.
- Self-hosted GitHub runners are not used: on a public repository, a pull request from a fork can run code on them ([ADR-0004](../adr/0004-pull-based-deployment.md)).
