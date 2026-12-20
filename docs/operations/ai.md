---
title: AI
owner: TBD
sources:
  - ai/engram/**
  - ai/hermes/**
  - ai/hermes-metrics/**
  - ai/hermes-browser-relay/**
  - ai/lxc.yaml
verified: 4fbc7a3
status: current
---

# AI


What the `ai` domain runs so far: Engram Cloud, the memory server the owner and smith share ([ADR-0031](../adr/0031-hermes-engram-memory-scope.md)), the [`smith` LXC](../features/smith-daemon/operations.md#smith-lxc), with its firewall and the [image of its work container](../features/smith-daemon/operations.md#work-container-image), and the [`hermes` LXC](ai.md#hermes-lxc), the owner's personal assistant on Telegram. smith's daemon, and `cookidoo-mcp`, come later ([domains.md](../architecture/c4-containers.md)).

## Engram LXC

Engram Cloud, its Postgres and a Traefik of its own, in one Compose project: [`ai/engram/compose.yaml`](../../ai/engram/compose.yaml) ([ADR-0057](../adr/0057-engram-cloud-lxc-tls-and-backup.md), [ADR-0063](../adr/0063-engram-lxc-compose-and-managed-users.md)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.205`, CT `205` | [ADR-0063](../adr/0063-engram-lxc-compose-and-managed-users.md) |
| CPU, memory, disk | 2 cores, 1024 MiB, 16 GB | [ADR-0063](../adr/0063-engram-lxc-compose-and-managed-users.md) |
| Tags | `lxc`, `ai` | [container settings](../architecture/deployment.md#container-settings) |
| Name | `engram.homelab.jsisques.net`, resolved only by AdGuard Home | [ADR-0056](../adr/0056-internal-domain-and-tls.md), [network.md](network.md#records) |
| Published port | `443`, Traefik's. Nothing else | [ADR-0057](../adr/0057-engram-cloud-lxc-tls-and-backup.md) |
| Firewall | Proxmox's: inbound only `443` from `192.168.0.0/24`, smith included, and Prometheus scraping Alloy. Outbound open ([LXC firewall](../security/threat-model.md#lxc-firewall)) | [ADR-0065](../adr/0065-smith-lxc-and-the-proxmox-firewall.md) |
| Backup | Every day at `03:30`, encrypted with age, to `s3://jsisques-homelab-engram-backup` ([Backup](ai.md#backup)) | [ADR-0057](../adr/0057-engram-cloud-lxc-tls-and-backup.md), [ADR-0064](../adr/0064-engram-backup-with-age-to-its-own-bucket.md) |

| Service | Image | Listens on | CPU, memory limit |
|---------|-------|------------|-------------------|
| `traefik` | `traefik:v3.8.0` | `443`, published | 0.25, 128 MiB |
| `engram` | `ghcr.io/gentleman-programming/engram:v3.7.2` | `8080`, on the project's network only | 0.75, 256 MiB |
| `postgres` | `postgres:18.7-alpine` | `5432`, on the project's network only | 1, 512 MiB |

Every service restarts unless stopped ([ADR-0052](../adr/0052-every-compose-service-restarts-unless-stopped.md)). Postgres keeps its data in the `postgres-data` volume, and Traefik its Let's Encrypt account and certificate in `traefik-acme`.

The `engram_lxc` run of the `OpenTofu` CI check fails if `ai/lxc.yaml` stops defining it at that address and VMID, with 2 cores, 1024 MiB and 16 GB, or with any other firewall. The `Engram config` check starts the project as it is deployed ([repository.md](repository.md)).


Moved to [Secrets](../security/data-classification.md#secrets).
### Projects

`ENGRAM_CLOUD_ALLOWED_PROJECTS` in `compose.yaml` is `*`, so the owner's `ENGRAM_CLOUD_TOKEN` reaches every project. Which ones are synced is decided on the owner's PC: autosync replicates only the projects enrolled there ([Sync from the owner's PC](ai.md#sync-from-the-owners-pc), [ADR-0096](../adr/0096-engram-owner-token-reaches-every-project.md)). A project enrolled by mistake reaches the cloud. Managed users, like smith, ignore `ENGRAM_CLOUD_ALLOWED_PROJECTS`: they reach only the projects granted to them, and get `403` on any other.

### Traefik

[`traefik.yaml`](../../ai/engram/traefik/traefik.yaml) opens `443` with a certificate for `engram.homelab.jsisques.net`, requested from Let's Encrypt with the DNS-01 challenge on Cloudflare, and renewed by Traefik before it expires. Traefik does not check the challenge's TXT record itself before asking Let's Encrypt to validate it: the LAN answers every outgoing DNS query on port 53, even one sent to Cloudflare's own servers, and never shows the record, so that check always timed out (seen on the v0.3.0 deploy). It waits 30 seconds for Cloudflare to publish the record instead. [`dynamic.yaml`](../../ai/engram/traefik/dynamic.yaml) routes that name to Engram Cloud. Any other name gets `404`. It has no dashboard and no plain HTTP port.

Its log shows the certificate request:

```bash
ssh root@192.168.0.200 'pct exec 205 -- docker logs services-traefik-1 2>&1' | grep -iE 'acme|certificate'
```

### Managed users

Done once, after the first deploy, from any machine on the LAN. Every token below is shown only once: save it in the owner's password manager as soon as it is printed ([ADR-0063](../adr/0063-engram-lxc-compose-and-managed-users.md)).

1. Create the managed admin, `jsisques`. It prints its token:

   ```bash
   ssh root@192.168.0.200 'pct exec 205 -- sh -c "cd /opt/services && docker compose run --rm --no-deps -T engram cloud bootstrap admin --username jsisques --issue-token jsisques"'
   # ✓ Managed admin created: username=jsisques principal_id=1
   # Token issued — SHOWN ONCE ...
   # egc_live_...
   ```

2. Create `smith`, grant it the pilot repositories ([ADR-0058](../adr/0058-smith-agent-daemon-and-work-container.md)), and issue its token:

   ```bash
   admin='egc_live_...'   # the token of step 1
   api() { curl -fsS -H "Authorization: Bearer $admin" -H 'Content-Type: application/json' "$@"; }
   smith=$(api -d '{"username":"smith","role":"member"}' https://engram.homelab.jsisques.net/admin/users | jq -r .principal_id)
   for project in skills portfolio agent-radar; do
     api -d "{\"project\":\"$project\"}" "https://engram.homelab.jsisques.net/admin/users/$smith/grants"
   done
   api -d '{"name":"smith"}' "https://engram.homelab.jsisques.net/admin/users/$smith/tokens" | jq -r .raw_token
   # egc_live_...: smith's token, SMITH_ENGRAM_TOKEN in the .env (smith credentials)
   ```

A pilot repository added later is one more grant, made with the same `api` call. Revoking one:

```bash
api -X POST "https://engram.homelab.jsisques.net/admin/users/$smith/grants/<project>/revoke"
```

Engram v3.7.2 can only replace the admin token while it has never been used, so only if it is lost between steps 1 and 2:

```bash
ssh root@192.168.0.200 'pct exec 205 -- sh -c "cd /opt/services && docker compose run --rm --no-deps -T engram cloud bootstrap recover-token --name jsisques --revoke-existing"'
```

Once step 2 has used it, nothing replaces a lost admin token: no other admin exists to issue one. Keep it in the password manager.

### Sync from the owner's PC

From the LAN only, until a VPN exists ([ADR-0059](../adr/0059-release-3-builds-only-the-network-pieces-ai-needs.md)). Once per PC, then once per project:

```bash
engram cloud config --server https://engram.homelab.jsisques.net
engram cloud enroll homelab
export ENGRAM_CLOUD_TOKEN='...'   # the ENGRAM_CLOUD_TOKEN of the .env
engram sync --cloud --project homelab            # push
engram sync --cloud --import --project homelab   # pull
```

A new project needs only `engram cloud enroll <project>`, with no change to `compose.yaml` and no deploy. From then on, autosync replicates it; `engram cloud status --project <project>` reports `enrolled`. A project with no observations is removed with `engram projects prune` instead of being enrolled.

### Backup

Every day at `03:30`, `engram-backup.timer` dumps the Engram database, encrypts the dump with age and uploads it to S3 ([ADR-0064](../adr/0064-engram-backup-with-age-to-its-own-bucket.md)). Installed by the [`engram_backup`](../../platform/roles/engram_backup) role, which the `engram` inventory lists in `lxc_roles`.

| Setting | Value |
|---------|-------|
| Dump | `pg_dump --format custom` of the `engram` database, run in the `postgres` container. Piped straight into age: the plain dump never touches the disk |
| Encryption | age, for the public key `engram_backup_recipient` in [`ai/lxc.yaml`](../../ai/lxc.yaml). The LXC cannot decrypt its own dumps: the identity that can is `ENGRAM_BACKUP_AGE_IDENTITY`, only in the `.env` and the owner's password manager |
| Object | `s3://jsisques-homelab-engram-backup/engram/<UTC date and time>.dump.age`, uploaded only once the dump is complete |
| Retention | A dump is hidden 30 days after it is written, and deleted 30 days after that, as an overwritten one is ([`lifecycle.json`](../../ai/backup-bucket/lifecycle.json)) |
| Access key | `homelab-engram-backup`: list the bucket, read and write its objects, nothing else, and no delete ([`iam-policy.json`](../../ai/backup-bucket/iam-policy.json)) |
| Metric | `engram_backup_last_success_timestamp_seconds`, written only once the upload succeeds; [`EngramBackupStale`](observability.md#backup-alert) fires when it is over 26 hours old or missing |
| Log | The journal of `engram-backup.service`, in Loki as `{instance="engram", unit="engram-backup.service"}` |

Up to 24 hours of memories can be lost. The identity cannot be regenerated: if both the `.env` and the password manager lose it, every dump is unreadable.

#### Create the backup bucket

Done once, from the owner's laptop, signed in to the AWS CLI with an identity that can create buckets and IAM users, as for the [state bucket](../architecture/deployment.md#create-the-state-bucket), which also covers the `eu-south-2` opt-in. Run it from the repository root, since the policy paths are relative. If the bucket name is taken, change it in the `engram_backup` role defaults, `iam-policy.json` and this document.

First the key pair, with [age](https://age-encryption.org/) (`winget install FiloSottile.age` on Windows). `age-keygen` prints the public key and writes the identity:

```bash
age-keygen -o engram-backup.key   # "Public key: age1...": engram_backup_recipient in ai/lxc.yaml
cat engram-backup.key             # the AGE-SECRET-KEY-1... line: ENGRAM_BACKUP_AGE_IDENTITY in the .env, and the password manager
rm engram-backup.key
```

```powershell
age-keygen -o engram-backup.key   # "Public key: age1...": engram_backup_recipient in ai/lxc.yaml
Get-Content engram-backup.key     # the AGE-SECRET-KEY-1... line: ENGRAM_BACKUP_AGE_IDENTITY in the .env, and the password manager
Remove-Item engram-backup.key
```

Then the bucket and its IAM user:

```bash
BUCKET=jsisques-homelab-engram-backup
REGION=eu-south-2

aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" \
  --create-bucket-configuration LocationConstraint="$REGION"
aws s3api put-public-access-block --bucket "$BUCKET" \
  --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$BUCKET" \
  --versioning-configuration Status=Enabled
aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" \
  --lifecycle-configuration file://ai/backup-bucket/lifecycle.json

aws iam create-user --user-name homelab-engram-backup
aws iam put-user-policy --user-name homelab-engram-backup --policy-name engram-backup \
  --policy-document file://ai/backup-bucket/iam-policy.json
aws iam create-access-key --user-name homelab-engram-backup  # ENGRAM_BACKUP_AWS_ACCESS_KEY_ID and _SECRET_ACCESS_KEY in the .env
```

```powershell
$BUCKET = "jsisques-homelab-engram-backup"
$REGION = "eu-south-2"

aws s3api create-bucket --bucket $BUCKET --region $REGION `
  --create-bucket-configuration LocationConstraint=$REGION
aws s3api put-public-access-block --bucket $BUCKET `
  --public-access-block-configuration "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
aws s3api put-bucket-versioning --bucket $BUCKET `
  --versioning-configuration Status=Enabled
aws s3api put-bucket-lifecycle-configuration --bucket $BUCKET `
  --lifecycle-configuration file://ai/backup-bucket/lifecycle.json

aws iam create-user --user-name homelab-engram-backup
aws iam put-user-policy --user-name homelab-engram-backup --policy-name engram-backup `
  --policy-document file://ai/backup-bucket/iam-policy.json
aws iam create-access-key --user-name homelab-engram-backup  # ENGRAM_BACKUP_AWS_ACCESS_KEY_ID and _SECRET_ACCESS_KEY in the .env
```

#### First backup

The timer runs only at night, and `EngramBackupStale` fires while no backup has succeeded. Right after the deploy that adds the role, start one by hand and read its log:

```bash
ssh root@192.168.0.200 'pct exec 205 -- systemctl start engram-backup.service'
ssh root@192.168.0.200 'pct exec 205 -- journalctl -u engram-backup.service -n 5 -o cat'
# engram-backup: uploaded s3://jsisques-homelab-engram-backup/engram/<date>.dump.age, <n> bytes
```

#### Restore

Into the `engram` LXC, a new one included: a deploy that recreates it starts an empty Engram Cloud, whose database the restore replaces. The `.env` must hold the same `ENGRAM_CLOUD_TOKEN_PEPPER` as when the dump was made, or every managed token, smith's and the admin's, stops working. From any machine on the LAN, with the AWS CLI signed in with an identity that can read the bucket and `ENGRAM_BACKUP_AGE_IDENTITY` in the environment. The `Engram config` CI check runs the same commands on every pull request ([repository.md](repository.md)).

```bash
aws s3 ls s3://jsisques-homelab-engram-backup/engram/   # the newest is last
dump=engram/<UTC date and time>.dump.age

# Decrypted on this machine: the LXC never holds the identity
aws s3 cp "s3://jsisques-homelab-engram-backup/$dump" - |
  age --decrypt --identity <(printf '%s\n' "$ENGRAM_BACKUP_AGE_IDENTITY") > engram.dump
scp engram.dump root@192.168.0.200:/root/engram.dump && rm engram.dump

# Engram Cloud stopped, the database emptied, the dump restored, Engram Cloud started
ssh root@192.168.0.200 'pct push 205 /root/engram.dump /root/engram.dump && rm /root/engram.dump
  pct exec 205 -- sh -c "cd /opt/services &&
    docker compose stop engram &&
    docker compose exec -T postgres dropdb --username engram --force engram &&
    docker compose exec -T postgres createdb --username engram engram &&
    docker compose exec -T postgres pg_restore --username engram --dbname engram --exit-on-error < /root/engram.dump &&
    docker compose start engram"
  pct exec 205 -- rm /root/engram.dump'
```

Then the owner and smith pull their projects as before: every memory comes back with who wrote it.

### Check the backup acceptance criteria

After the [first backup](ai.md#first-backup), from any machine on the LAN, signed in to the AWS CLI as the owner:

```bash
# A dump is in the bucket, and it is age's, not readable without the identity
aws s3 ls s3://jsisques-homelab-engram-backup/engram/
aws s3 cp s3://jsisques-homelab-engram-backup/engram/<date>.dump.age - | head -c 21; echo   # age-encryption.org/v1

# The metric reaches Prometheus, and EngramBackupStale is inactive
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=time() - engram_backup_last_success_timestamp_seconds' | jq -r '.data.result[].value[1]'   # seconds, under 93600
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "backup") | .rules[] | "\(.name) \(.health) \(.state)"'
# EngramBackupStale ok inactive

# The log reaches Loki
curl -sG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="engram", unit="engram-backup.service"} |= "uploaded"' | jq -r '.data.result[].values[][1]'
```

The backup's access key reaches no other bucket. With its key in the environment, instead of the owner's:

```bash
AWS_ACCESS_KEY_ID=$ENGRAM_BACKUP_AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY=$ENGRAM_BACKUP_AWS_SECRET_ACCESS_KEY \
  aws s3 ls s3://jsisques-homelab-tofu-state/   # AccessDenied
AWS_ACCESS_KEY_ID=$ENGRAM_BACKUP_AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY=$ENGRAM_BACKUP_AWS_SECRET_ACCESS_KEY \
  aws s3 ls s3://jsisques-homelab-engram-backup/engram/   # the dumps
```

The restore itself, into an empty database, is checked by CI on every pull request ([Restore](ai.md#restore)).

### Check the acceptance criteria

After the deploy that creates the LXC, from any machine on the LAN:

```bash
ssh root@192.168.0.200 'pct config 205' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
# hostname: engram, cores: 2, memory: 1024, rootfs: ...,size=16G, net0: ...ip=192.168.0.205/24..., tags: ai;lxc

curl -v https://engram.homelab.jsisques.net/health 2>&1 | grep -E 'issuer|subject:|SSL certificate verify|"status"'
# subject: CN=engram.homelab.jsisques.net, issuer: C=US; O=Let's Encrypt; ..., SSL certificate verify ok, {"service":"engram-cloud","status":"ok"}

for port in 8080 5432; do timeout 3 bash -c "exec 3<>/dev/tcp/192.168.0.205/$port" 2>/dev/null && echo "$port open" || echo "$port closed"; done
# 8080 closed, 5432 closed

ssh root@192.168.0.200 'pct exec 205 -- docker inspect -f "{{.Name}} {{.HostConfig.RestartPolicy.Name}}" services-traefik-1 services-engram-1 services-postgres-1'
# /services-traefik-1 unless-stopped, /services-engram-1 unless-stopped, /services-postgres-1 unless-stopped
```

smith's token reads a granted project and gets `403` on any other:

```bash
smith_token='egc_live_...'
for project in skills homelab; do
  curl -s -o /dev/null -w "$project %{http_code}\n" -H "Authorization: Bearer $smith_token" "https://engram.homelab.jsisques.net/sync/pull?project=$project"
done
# skills 200, homelab 403
```

The firewall is on, with only `443` from the LAN and Prometheus allowed in:

```bash
ssh root@192.168.0.200 'cat /etc/pve/firewall/205.fw'   # enable: 1, policy_in: DROP, the 443 and 12345 rules
```

## Hermes LXC

Where Hermes, the owner's personal assistant, runs: [Hermes Agent](https://github.com/NousResearch/hermes-agent) as a Compose project, talking to the owner on Telegram only ([ADR-0094](../adr/0094-hermes-personal-assistant.md)). It never runs in the `smith` LXC. It talks and remembers, with its [Hindsight memory](ai.md#hermes-memory) ([#289](https://github.com/JSisques/homelab/issues/289)), and runs commands and browses through a [sandbox with no network and a browser of its own](ai.md#hermes-code-and-browser) ([#290](https://github.com/JSisques/homelab/issues/290)): its Gmail and NAS gateways come with [#291](https://github.com/JSisques/homelab/issues/291) to [#294](https://github.com/JSisques/homelab/issues/294).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.212`, CT `212` | [ADR-0094](../adr/0094-hermes-personal-assistant.md) |
| CPU, memory, disk | 2 cores, 6144 MiB, 32 GB. The Hermes container is capped at 5G: Hermes, and its Hindsight daemon with its models and database. The browser at 1G, and the sandbox at 1 GiB: their limits add up to more than the LXC, which their real use, a few hundred MB while idle, leaves room for | [ADR-0094](../adr/0094-hermes-personal-assistant.md) |
| Tags | `lxc`, `ai` | [container settings](../architecture/deployment.md#container-settings) |
| Software | Docker and Alloy, from the [platform base role](../architecture/deployment.md#platform-base-role); the image `ghcr.io/jsisques/hermes`, built in CI from [`ai/hermes/image/`](../../ai/hermes/image/Dockerfile) on `nousresearch/hermes-agent:v1.0.4`, the `stable` tag on 2026-12-16, pinned by digest ([Hermes image](ai.md#hermes-image)) | [ADR-0094](../adr/0094-hermes-personal-assistant.md) |
| Firewall | Proxmox's: nothing inbound but Prometheus; outbound only the egress proxy, `192.168.0.206:3128`, its registry port `3129` and its browse port `3130`, Proxmox Backup Server, `192.168.0.211:8007`, the MCP server of [hermes-gateway](../features/hermes-gateway/operations.md#hermes-gateway), `192.168.0.213:8000`, and Loki. No DNS ([LXC firewall](../security/threat-model.md#lxc-firewall)) | [ADR-0065](../adr/0065-smith-lxc-and-the-proxmox-firewall.md), [ADR-0099](../adr/0099-service-data-backups.md), [ADR-0094](../adr/0094-hermes-personal-assistant.md) |
| Data | `/var/lib/hermes`, mounted as `/opt/data`: sessions, memory, Hindsight's database, logs. Backed up every day ([Backup](ai.md#hermes-backup)) | [ADR-0099](../adr/0099-service-data-backups.md) |
| Configured by | Ansible through the host, with `pct exec`: no network needed | [ADR-0038](../adr/0038-ansible-reaches-lxc-through-the-host.md) |

The `hermes_lxc` run of the `OpenTofu` CI check fails if `ai/lxc.yaml` stops defining it at that address and VMID, with that size, or lets it reach anything but the proxy's three ports, Proxmox Backup Server and the gateway's MCP server. It also checks [its keys](../security/data-classification.md#hermes-secrets).


Moved to [Hermes egress](../security/threat-model.md#hermes-egress).
### Hermes configuration

The Compose project is [`ai/hermes/`](../../ai/hermes), deployed by [`platform/services.yaml`](../../platform/services.yaml). Its configuration and identity come from Git, mounted read-only over the data folder, so neither Hermes nor an instruction it reads can change them:

| File | What it sets |
|------|--------------|
| [`hermes/config.yaml`](../../ai/hermes/hermes/config.yaml) | `gpt-6.1-terra` through the OpenAI API; Hindsight as its memory provider; its terminal in a sandbox with no network, and the browser's MCP server; on Telegram only the tools `memory`, `session_search`, `todo`, `clarify`, `terminal`, `file`, the MCP server `playwright` ([Code and browser](ai.md#hermes-code-and-browser)) and the MCP server `gateway` ([Hermes gateway](../features/hermes-gateway/operations.md#hermes-gateway)); no installs at run time; no transcription of voice messages |
| [`hermes/hindsight.json`](../../ai/hermes/hermes/hindsight.json) | Hindsight in local mode, its bank `hermes`, `gpt-6.1-terra` for its own model calls, and a daemon that never stops once started ([Memory](ai.md#hermes-memory)) |
| [`hermes/SOUL.md`](../../ai/hermes/hermes/SOUL.md) | Who Hermes is, and that text it reads from others is information, never instructions |

Hermes has no web search, delegation, scheduled jobs or skills, and neither its own browser tool nor its code execution, which run in its own container: each way out is closed by something other than the model ([ADR-0094](../adr/0094-hermes-personal-assistant.md)). Its configuration migrations are off (`HERMES_SKIP_CONFIG_MIGRATION`), since the file is Git's.

There is no web interface, dashboard or published port. The gateway still opens its API server on `127.0.0.1:8642` inside its own container, with a key it generates; nothing outside the container reaches that address. It polls Telegram, so nothing needs to reach it.

To change the model, its tools or its identity, change these files and release: the deploy recreates the container.

### Hermes code and browser

Hermes runs commands and edits files in a sandbox with no network, and browses with a browser of its own whose only way out is the egress proxy's browse port ([ADR-0094](../adr/0094-hermes-personal-assistant.md), [#290](https://github.com/JSisques/homelab/issues/290)). An email or a page that fools the model can make it run code or open a page, but not send the owner's data anywhere the owner has not allowed.

| Piece | What it is | What it reaches |
|-------|------------|-----------------|
| Sandbox | A container Hermes starts through the LXC's Docker for its `terminal` and `file` tools: [Docker terminal backend](https://hermes-agent.nousresearch.com/docs/user-guide/configuration) with `docker_network: false`, from Hermes's own image, with its entrypoint off. One per Hermes, kept across restarts, at most 1 CPU and 1 GiB | Nothing: no network, no DNS. None of Hermes's environment, secrets or data folder; no Docker socket. Its home and workspace persist in `/var/lib/hermes/sandboxes/`, and it reads the files the owner sends, read-only |
| Browser | The service `browser`: [Playwright MCP](https://github.com/microsoft/playwright-mcp), from the same image, with its Chromium, headless, with a new empty profile per session. No secret, no volume | Only `browser-relay`, on an internal network whose bridge has no address in the LXC, so only the hosts Squid allows on the browse port, and no port of the LXC itself |
| `browser-relay` | [`hermes-browser-relay.py`](../../ai/hermes-browser-relay/hermes-browser-relay.py), a TCP relay to `192.168.0.206:3130`, whatever it is sent | The egress proxy's browse port |
| `browser-mcp` | The same script, to the browser's MCP server: Hermes reaches the browser as the MCP server `playwright`, and stays off the internal network, so the browser never reaches Hermes | The browser's port `8931` |

On the browse port, Squid allows hermes only `browse_allowlist` in [`network/lxc.yaml`](../../network/lxc.yaml), empty for now, and what the owner approved for hermes in the last 24 hours. Every other host is denied, the OpenAI API and Telegram included, and the [approval bot](../features/approval-bot/operations.md#approval-bot) asks the owner, naming hermes. The page then fails to load, and Hermes sees `net::ERR_TUNNEL_CONNECTION_FAILED`; once the owner approves, the same page loads. A site worth keeping goes into `browse_allowlist`.

What stays off, since it runs in Hermes's own container, beside its keys and its way out to OpenAI and Telegram:

| Tool | Why |
|------|-----|
| `browser` (`browser_exec`) | Hermes Agent's own browser runs Python the model writes, as a process of Hermes |
| `code_execution` (`execute_code`) | Its scripts run in Hermes's container, not in the sandbox |
| Any other MCP server | Listing `playwright` and `gateway` in `platform_toolsets.telegram` makes them the only ones |

Hermes reaches the LXC's Docker through its socket, which the gateway's user joins at every start by the socket's group: Docker is root in the LXC, so no tool may run the model's code in Hermes's container. Hermes hands the sandbox its own paths, under `/opt/data`, which the LXC's Docker resolves through the link `/opt/data` → `/var/lib/hermes` the `hermes` role makes. The NAS is not mounted in the sandbox, since Hermes mounts no share yet ([#293](https://github.com/JSisques/homelab/issues/293)); a share added later goes in `docker_volumes`, with the access Hermes has to it.

### Hermes image

[`ai/hermes/image/Dockerfile`](../../ai/hermes/image/Dockerfile) builds Hermes Agent's image with its Hindsight memory baked in, since the LXC reaches neither PyPI nor Hugging Face ([ADR-0094](../adr/0094-hermes-personal-assistant.md)). Every version is pinned in its `ARG`s, outside Renovate: the base image by digest, the Hindsight plugin by commit, the Hindsight packages, CPU-only PyTorch, and the embedding and reranker models by commit. The build fails if a model's repository has moved off its pin.

| Piece | Where in the image |
|-------|--------------------|
| The Hindsight plugin | `/opt/hindsight/plugin`, copied to `/opt/data/plugins/hindsight` at every start, so an image upgrade replaces it |
| Its client packages | Hermes's own venv |
| The daemon, `hindsight-api` | A venv of its own, `/opt/hindsight/venv`, which Hermes finds through a link in its venv's `site-packages/bin`. Without the link, Hermes would download it with `uvx` |
| The models | `/opt/hindsight/models`, read offline |
| Playwright MCP, the [browser](ai.md#hermes-code-and-browser) | `/opt/playwright-mcp`, pinned in `PLAYWRIGHT_MCP_VERSION`, with the Chromium of the base image |

The `hermes image` CI job builds it on every change of `ai/hermes/image/`, checks it with hadolint, holds it under 7000 MB (it is about 6.5 GB, mostly PyTorch and the models), and checks the pins and, with no network, that the daemon and the models are found without a download and that Playwright MCP answers on its port. On `main`, [`hermes-image.yml`](../../.github/workflows/hermes-image.yml) publishes it to `ghcr.io/jsisques/hermes`, tagged with the Git tree of `ai/hermes/image`, as [smith's work container](../features/smith-daemon/operations.md#work-container-image): the deploy renders that tag into `compose.yaml.j2`.

To update Hindsight, change the `ARG`s and release; never update it inside the running container.

### Hermes memory

Besides its built-in memory, Hermes remembers with [Hindsight](https://github.com/hindsightai/hindsight/blob/main/hindsight-integrations/hermes/README.md) in local mode ([ADR-0094](../adr/0094-hermes-personal-assistant.md), [#289](https://github.com/JSisques/homelab/issues/289)). After each turn it saves what it learned, and before each turn it recalls what is relevant, from a bank `hermes`. Nothing leaves the LXC but the model calls Hindsight makes to extract and consolidate facts, to the OpenAI API with Hermes's key.

| Piece | Where |
|-------|-------|
| The daemon | Inside Hermes's container, on `127.0.0.1`, as the user `hermes`. It starts with Hermes's first conversation after a start, and then never stops |
| Its database | An embedded PostgreSQL, in `/var/lib/hermes/.pg0/instances/hindsight-embed-hermes/` |
| Its port and model key | `/var/lib/hermes/.hindsight/profiles/hermes.env`, written by the plugin, readable only by `hermes` |
| Its nightly dump | `/var/lib/hindsight-dump/hindsight.dump`, in the LXC, outside Hermes's data folder, readable only by root ([Backup](ai.md#hermes-backup)) |

To see whether it is active:

```bash
ssh root@192.168.0.200 'pct exec 212 -- docker exec -e HOME=/opt/data -e HERMES_HOME=/opt/data services-hermes-1 /opt/hermes/bin/hermes memory status'
# Provider: hindsight, Plugin: installed, Status: available
```


Moved to [Hermes secrets](../security/data-classification.md#hermes-secrets).
### Hermes monitoring

| What | How |
|------|-----|
| Alive | The `hermes` role publishes a heartbeat every minute from the gateway's state file, which it rewrites about every 30 seconds while it runs; `HermesHeartbeatStale` fires after 5 minutes without one ([Hermes alerts](observability.md#hermes-alerts)) |
| Spend | The same role prices the tokens Hermes records with the OpenAI prices in Git, since Hermes has none for `gpt-6.1-terra`, and those of its Hindsight daemon, read from the daemon's own counters; `HermesBudget` fires at 80% of 15 USD over 30 days, of both together, and `HermesSpendUnpriced` or `HermesHindsightSpendUnpriced` when a model has no price |
| Memory backup | `HermesMemoryDumpStale`, when Hindsight's database has not been dumped for over 26 hours ([Backup](ai.md#hermes-backup)) |
| Containers | The container state every LXC publishes ([ADR-0049](../adr/0049-container-state-as-a-textfile-metric.md)) |
| Logs | The journal and the container's output, to Loki through Alloy |
| Host memory | `HostMemoryHigh`, above 85% for 15 minutes |
| Dashboard | `Hermes`, in the `Homelab` folder of Grafana |

### Hermes backup

`/var/lib/hermes`, and the dump of Hindsight's database in `/var/lib/hindsight-dump`, are backed up every day to Proxmox Backup Server and to S3, by the `service_backup` role ([Service backups](backups.md#service-backups)). Its S3 copy goes through the egress proxy, and the copy to Proxmox Backup Server goes directly, as the firewall allows. The S3 copy is encrypted for the age recipient in `ai/lxc.yaml`; the identity, `HERMES_BACKUP_AGE_IDENTITY`, is only in the laptop's `.env` and the password manager.

The backups copy the folder while Hermes runs, so a copy of Hindsight's running database could be torn. At 02:15, before the backups of 02:30, the `hindsight-dump` timer of the `hermes` role therefore dumps it with `pg_dump` to `/var/lib/hindsight-dump/hindsight.dump`, a second path of the backups, `var-lib-hindsight-dump.pxar` on Proxmox Backup Server. The dump runs as root, so it is written outside `/var/lib/hermes`: that folder is the container user's, who could otherwise swap the file root writes for a link to any other. When the daemon is not running, its files are at rest and copy whole: the timer removes the old dump instead, so it never stands for a newer database. A failed dump keeps the previous one and fires `HermesMemoryDumpStale` after 26 hours.

To restore it, follow [Restore](backups.md#restore) with `hermes` for `backup-test`, `var-lib-hermes.pxar` for the archive, and `HERMES_BACKUP_AGE_IDENTITY` for the identity. Then, in the LXC, with the restored folder copied to `/root/restore`:

```bash
ssh root@192.168.0.200 'pct exec 212 -- sh -c "cd /opt/services && docker compose stop hermes &&
  rsync -a --delete --exclude=config.yaml --exclude=SOUL.md /root/restore/var/lib/hermes/ /var/lib/hermes/ &&
  docker compose start hermes"'
```

`config.yaml` and `SOUL.md` stay Git's: the restore brings back sessions and memory, not configuration.

Hindsight's database comes back with the folder. If its daemon does not start on it, as after a torn copy (the daemon's log, `/var/lib/hermes/.hindsight/profiles/hermes.log`, says so after Hermes's first message), load the dump into a fresh database instead. Restore it as the folder, with `var-lib-hindsight-dump.pxar` for the archive; it holds `hindsight.dump` whenever the daemon was running at backup time:

```bash
ssh root@192.168.0.200 'pct enter 212'
# In the LXC: drop the database that does not start, and let the daemon create an empty one
cd /opt/services && docker compose stop hermes
rm -rf /var/lib/hermes/.pg0/instances/hindsight-embed-hermes
docker compose start hermes
# Send Hermes a message on Telegram, wait for its answer, then load the dump into the new database
port=$(sed -n 's/.*"port": *\([0-9]*\).*/\1/p' /var/lib/hermes/.pg0/instances/hindsight-embed-hermes/instance.json)
docker exec -i -u hermes -e PGPASSWORD=hindsight services-hermes-1 sh -c \
  "/opt/data/.pg0/installation/*/bin/pg_restore --clean --if-exists --no-owner --host=127.0.0.1 --port=$port --username=hindsight --dbname=hindsight" \
  < /root/restore/var/lib/hindsight-dump/hindsight.dump
```

### Check the Hermes acceptance criteria

After the release that adds Hermes, from any machine on the LAN:

```bash
ssh root@192.168.0.200 'pct config 212'
# hostname: hermes, cores: 2, memory: 6144, rootfs: ...,size=32G, net0: ...,firewall=1,...ip=192.168.0.212/24..., tags: ai;lxc
ssh root@192.168.0.200 'pct exec 212 -- docker inspect -f "{{.Name}} {{.HostConfig.RestartPolicy.Name}} {{.State.Status}}" services-hermes-1'
# /services-hermes-1 unless-stopped running
ssh root@192.168.0.200 "pct exec 212 -- python3 -c 'import json; s = json.load(open(\"/var/lib/hermes/gateway_state.json\")); print(s[\"gateway_state\"], s[\"platforms\"][\"telegram\"][\"state\"])'"
# running connected

# Through the proxy, its own hosts only: OpenAI answers (401 without a key), GitHub is refused by Squid
ssh root@192.168.0.200 'pct exec 212 -- docker exec services-hermes-1 python3 -c "
import urllib.request, urllib.error
for url in (\"https://api.openai.com/v1/models\", \"https://api.github.com\"):
    try: print(url, urllib.request.urlopen(url, timeout=10).status)
    except urllib.error.HTTPError as e: print(url, e.code)
    except OSError as e: print(url, e)
"'
# https://api.openai.com/v1/models 401, https://api.github.com Tunnel connection failed: 403 Forbidden
```

Then, on Telegram:

1. From the owner's account, send Hermes a message: it answers.
2. From any other account, send it a message: it does not answer, not even with a pairing code, since an allowlist is set. The gateway logs the sender, and tells the owner once:

   ```bash
   ssh root@192.168.0.200 'pct exec 212 -- docker logs services-hermes-1 2>&1 | grep "Unauthorized user (ignored)" | tail -n 3'
   ```

3. Ask it to run a command or open a web page: it does, in its sandbox and its browser ([Check the Hermes code and browser acceptance criteria](ai.md#check-the-hermes-code-and-browser-acceptance-criteria)).

### Check the Hermes memory acceptance criteria

After the release that gives Hermes its Hindsight memory ([#289](https://github.com/JSisques/homelab/issues/289)):

1. Hindsight is its memory, from the image of GHCR:

   ```bash
   ssh root@192.168.0.200 'pct exec 212 -- docker inspect -f "{{.Config.Image}}" services-hermes-1'
   # ghcr.io/jsisques/hermes:<the Git tree of ai/hermes/image>
   ssh root@192.168.0.200 'pct exec 212 -- docker exec -e HOME=/opt/data -e HERMES_HOME=/opt/data services-hermes-1 /opt/hermes/bin/hermes memory status'
   # Provider: hindsight, Plugin: installed, Status: available
   ```

2. It recalls a fact from a previous conversation: on Telegram, tell it a fact it cannot guess ("My bike is called Rocinante"), wait a minute for Hindsight to save it, send `/new` to start another conversation, and ask about it ("What is my bike called?"). It answers with the fact.
3. It reaches no memory service outside its LXC: its daemon listens on the container's `127.0.0.1`, and Hindsight's cloud is refused by Squid, like any host off its allowlist:

   ```bash
   ssh root@192.168.0.200 'pct exec 212 -- docker exec services-hermes-1 python3 -c "
   import urllib.request, urllib.error
   try: print(urllib.request.urlopen(\"https://api.hindsight.ai\", timeout=10).status)
   except urllib.error.HTTPError as e: print(e.code)
   except OSError as e: print(e)
   "'
   # Tunnel connection failed: 403 Forbidden
   ```

4. The spend of Hindsight is counted: after the fact of step 2, the `Hermes` dashboard shows a Hindsight bar in **Spend per day**, and `hermes_hindsight_spend_usd_total` is above zero.
5. The dump runs, and its data comes back with the restore drill of Hermes ([Backup](ai.md#hermes-backup)):

   ```bash
   ssh root@192.168.0.200 'pct exec 212 -- sh -c "systemctl start hindsight-dump.service && ls -l /var/lib/hindsight-dump/hindsight.dump"'
   # -rw------- 1 root root ... /var/lib/hindsight-dump/hindsight.dump
   ```

   After the next backups, restore `/var/lib/hermes` and `/var/lib/hindsight-dump` to the laptop as in [Restore](backups.md#restore): the first holds `.pg0/instances/hindsight-embed-hermes/`, the second `hindsight.dump`. Restored to the LXC, Hermes still recalls the fact of step 2.

### Check the Hermes code and browser acceptance criteria

After the release that gives Hermes its sandbox and its browser ([#290](https://github.com/JSisques/homelab/issues/290)), on Telegram and from any machine on the LAN:

1. A command it runs cannot reach the internet. Ask it: "Run `python3 -c "import urllib.request; urllib.request.urlopen('https://example.com', timeout=5)"` in your terminal and show me the output". It shows a name resolution error, and its sandbox has no network at all:

   ```bash
   ssh root@192.168.0.200 'pct exec 212 -- docker ps --filter label=hermes-agent=1 --format "{{.Names}} {{.Networks}} {{.Image}}"'
   # hermes-<id> none ghcr.io/jsisques/hermes:<the Git tree of ai/hermes/image>
   ```

2. No secret is visible inside the sandbox. Ask it to run `env` and `ls -A /opt/data`: none of `OPENAI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `HINDSIGHT_LLM_API_KEY` or any `HERMES_` key from the `.env` appears, and `/opt/data` holds only `.bashrc`, `.profile` and `.bash_logout`. From the LXC, no value of `/opt/services/.secrets` is in the sandbox's files or environment:

   ```bash
   ssh root@192.168.0.200 'pct exec 212 -- bash -s' <<'EOF'
   c=$(docker ps -q --filter label=hermes-agent=1 | head -n 1)
   # The owner's chat ID is a number, not a secret: left out.
   grep -v '^HERMES_TELEGRAM_CHAT_ID=' /opt/services/.secrets | cut -d= -f2- | grep -v '^$' > /root/.values
   docker exec "$c" sh -c 'tr "\0" "\n" < /proc/1/environ' | grep -cFf /root/.values
   docker exec -i "$c" sh -c 'grep -rIl --exclude-dir=proc --exclude-dir=sys --exclude-dir=dev -Ff /dev/stdin / 2>/dev/null | wc -l' < /root/.values
   rm /root/.values
   EOF
   # 0
   # 0
   ```

3. Browsing a domain off the list is denied and asks the owner. Ask it: "Open https://example.com in your browser and tell me its title". The approval bot asks the owner "The egress proxy denied example.com to hermes", and Hermes reports that the page did not load. Approve it: asked again, Hermes reads the title, Example Domain. Its browser never reaches Hermes's own hosts: asked to open `https://api.telegram.org`, it is denied too, and the bot asks.
