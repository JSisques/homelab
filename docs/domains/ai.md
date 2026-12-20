# AI

What the `ai` domain runs so far: Engram Cloud, the memory server the owner and smith share ([ADR-0031](../decisions/0031-hermes-engram-memory-scope.md)), the [`smith` LXC](#smith-lxc), with its firewall and the [image of its work container](#work-container-image), and the [`hermes` LXC](#hermes-lxc), the owner's personal assistant on Telegram. smith's daemon, and `cookidoo-mcp`, come later ([domains.md](../domains.md)).

## Engram LXC

Engram Cloud, its Postgres and a Traefik of its own, in one Compose project: [`ai/engram/compose.yaml`](../../ai/engram/compose.yaml) ([ADR-0057](../decisions/0057-engram-cloud-lxc-tls-and-backup.md), [ADR-0063](../decisions/0063-engram-lxc-compose-and-managed-users.md)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.205`, CT `205` | [ADR-0063](../decisions/0063-engram-lxc-compose-and-managed-users.md) |
| CPU, memory, disk | 2 cores, 1024 MiB, 16 GB | [ADR-0063](../decisions/0063-engram-lxc-compose-and-managed-users.md) |
| Tags | `lxc`, `ai` | [container settings](platform.md#container-settings) |
| Name | `engram.homelab.jsisques.net`, resolved only by AdGuard Home | [ADR-0056](../decisions/0056-internal-domain-and-tls.md), [network.md](network.md#records) |
| Published port | `443`, Traefik's. Nothing else | [ADR-0057](../decisions/0057-engram-cloud-lxc-tls-and-backup.md) |
| Firewall | Proxmox's: inbound only `443` from `192.168.0.0/24`, smith included, and Prometheus scraping Alloy. Outbound open ([Firewall](platform.md#firewall)) | [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md) |
| Backup | Every day at `03:30`, encrypted with age, to `s3://jsisques-homelab-engram-backup` ([Backup](#backup)) | [ADR-0057](../decisions/0057-engram-cloud-lxc-tls-and-backup.md), [ADR-0064](../decisions/0064-engram-backup-with-age-to-its-own-bucket.md) |

| Service | Image | Listens on | CPU, memory limit |
|---------|-------|------------|-------------------|
| `traefik` | `traefik:v3.8.0` | `443`, published | 0.25, 128 MiB |
| `engram` | `ghcr.io/gentleman-programming/engram:v3.7.2` | `8080`, on the project's network only | 0.75, 256 MiB |
| `postgres` | `postgres:18.7-alpine` | `5432`, on the project's network only | 1, 512 MiB |

Every service restarts unless stopped ([ADR-0052](../decisions/0052-every-compose-service-restarts-unless-stopped.md)). Postgres keeps its data in the `postgres-data` volume, and Traefik its Let's Encrypt account and certificate in `traefik-acme`.

The `engram_lxc` run of the `OpenTofu` CI check fails if `ai/lxc.yaml` stops defining it at that address and VMID, with 2 cores, 1024 MiB and 16 GB, or with any other firewall. The `Engram config` check starts the project as it is deployed ([repository.md](../repository.md)).

### Secrets

Declared only by `engram` in [`ai/lxc.yaml`](../../ai/lxc.yaml), and written to `/opt/services/.secrets` by every deploy ([ADR-0034](../decisions/0034-per-lxc-secrets.md)). Each service's main process keeps only the keys it uses; the container itself still holds all of them.

| Key | Used by | Value |
|-----|---------|-------|
| `ENGRAM_CLOUD_TOKEN` | Engram Cloud | The owner's sync token: `openssl rand -hex 32` |
| `ENGRAM_JWT_SECRET` | Engram Cloud | Signs dashboard sessions: `openssl rand -hex 32` |
| `ENGRAM_CLOUD_TOKEN_PEPPER` | Engram Cloud | Hashes managed tokens. Different from the JWT secret: `openssl rand -hex 32` |
| `ENGRAM_POSTGRES_PASSWORD` | Postgres, and Engram Cloud's database URL | `openssl rand -hex 32`. Hex only, since it goes into a URL. Postgres reads it only when it creates its database, so changing it later also needs `ALTER USER engram PASSWORD` |
| `CLOUDFLARE_DNS_API_TOKEN` | Traefik, as `CF_DNS_API_TOKEN` | A Cloudflare API token with **Zone / DNS / Edit** on the `jsisques.net` zone only ([ADR-0056](../decisions/0056-internal-domain-and-tls.md)). The one key of this table the [shared Traefik](network.md#traefik) also declares, with the same token ([ADR-0063](../decisions/0063-engram-lxc-compose-and-managed-users.md)) |
| `ENGRAM_BACKUP_AWS_ACCESS_KEY_ID`, `ENGRAM_BACKUP_AWS_SECRET_ACCESS_KEY` | `engram-backup`, outside Compose | The access key of the `homelab-engram-backup` IAM user ([Create the backup bucket](#create-the-backup-bucket)). Never the state bucket's |

Changing `ENGRAM_CLOUD_TOKEN_PEPPER` invalidates every managed token.

`ENGRAM_BACKUP_AGE_IDENTITY`, the key that decrypts the backups, is in the `.env` too, but no LXC declares it, so it never leaves the control LXC ([Backup](#backup)).

### Projects

`ENGRAM_CLOUD_ALLOWED_PROJECTS` in `compose.yaml` is `*`, so the owner's `ENGRAM_CLOUD_TOKEN` reaches every project. Which ones are synced is decided on the owner's PC: autosync replicates only the projects enrolled there ([Sync from the owner's PC](#sync-from-the-owners-pc), [ADR-0096](../decisions/0096-engram-owner-token-reaches-every-project.md)). A project enrolled by mistake reaches the cloud. Managed users, like smith, ignore `ENGRAM_CLOUD_ALLOWED_PROJECTS`: they reach only the projects granted to them, and get `403` on any other.

### Traefik

[`traefik.yaml`](../../ai/engram/traefik/traefik.yaml) opens `443` with a certificate for `engram.homelab.jsisques.net`, requested from Let's Encrypt with the DNS-01 challenge on Cloudflare, and renewed by Traefik before it expires. Traefik does not check the challenge's TXT record itself before asking Let's Encrypt to validate it: the LAN answers every outgoing DNS query on port 53, even one sent to Cloudflare's own servers, and never shows the record, so that check always timed out (seen on the v0.3.0 deploy). It waits 30 seconds for Cloudflare to publish the record instead. [`dynamic.yaml`](../../ai/engram/traefik/dynamic.yaml) routes that name to Engram Cloud. Any other name gets `404`. It has no dashboard and no plain HTTP port.

Its log shows the certificate request:

```bash
ssh root@192.168.0.200 'pct exec 205 -- docker logs services-traefik-1 2>&1' | grep -iE 'acme|certificate'
```

### Managed users

Done once, after the first deploy, from any machine on the LAN. Every token below is shown only once: save it in the owner's password manager as soon as it is printed ([ADR-0063](../decisions/0063-engram-lxc-compose-and-managed-users.md)).

1. Create the managed admin, `jsisques`. It prints its token:

   ```bash
   ssh root@192.168.0.200 'pct exec 205 -- sh -c "cd /opt/services && docker compose run --rm --no-deps -T engram cloud bootstrap admin --username jsisques --issue-token jsisques"'
   # ✓ Managed admin created: username=jsisques principal_id=1
   # Token issued — SHOWN ONCE ...
   # egc_live_...
   ```

2. Create `smith`, grant it the pilot repositories ([ADR-0058](../decisions/0058-smith-agent-daemon-and-work-container.md)), and issue its token:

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

From the LAN only, until a VPN exists ([ADR-0059](../decisions/0059-release-3-builds-only-the-network-pieces-ai-needs.md)). Once per PC, then once per project:

```bash
engram cloud config --server https://engram.homelab.jsisques.net
engram cloud enroll homelab
export ENGRAM_CLOUD_TOKEN='...'   # the ENGRAM_CLOUD_TOKEN of the .env
engram sync --cloud --project homelab            # push
engram sync --cloud --import --project homelab   # pull
```

A new project needs only `engram cloud enroll <project>`, with no change to `compose.yaml` and no deploy. From then on, autosync replicates it; `engram cloud status --project <project>` reports `enrolled`. A project with no observations is removed with `engram projects prune` instead of being enrolled.

### Backup

Every day at `03:30`, `engram-backup.timer` dumps the Engram database, encrypts the dump with age and uploads it to S3 ([ADR-0064](../decisions/0064-engram-backup-with-age-to-its-own-bucket.md)). Installed by the [`engram_backup`](../../platform/roles/engram_backup/) role, which the `engram` inventory lists in `lxc_roles`.

| Setting | Value |
|---------|-------|
| Dump | `pg_dump --format custom` of the `engram` database, run in the `postgres` container. Piped straight into age: the plain dump never touches the disk |
| Encryption | age, for the public key `engram_backup_recipient` in [`ai/lxc.yaml`](../../ai/lxc.yaml). The LXC cannot decrypt its own dumps: the identity that can is `ENGRAM_BACKUP_AGE_IDENTITY`, only in the `.env` and the owner's password manager |
| Object | `s3://jsisques-homelab-engram-backup/engram/<UTC date and time>.dump.age`, uploaded only once the dump is complete |
| Retention | A dump is hidden 30 days after it is written, and deleted 30 days after that, as an overwritten one is ([`lifecycle.json`](../../ai/backup-bucket/lifecycle.json)) |
| Access key | `homelab-engram-backup`: list the bucket, read and write its objects, nothing else, and no delete ([`iam-policy.json`](../../ai/backup-bucket/iam-policy.json)) |
| Metric | `engram_backup_last_success_timestamp_seconds`, written only once the upload succeeds; [`EngramBackupStale`](monitoring.md#backup-alert) fires when it is over 26 hours old or missing |
| Log | The journal of `engram-backup.service`, in Loki as `{instance="engram", unit="engram-backup.service"}` |

Up to 24 hours of memories can be lost. The identity cannot be regenerated: if both the `.env` and the password manager lose it, every dump is unreadable.

#### Create the backup bucket

Done once, from the owner's laptop, signed in to the AWS CLI with an identity that can create buckets and IAM users, as for the [state bucket](platform.md#create-the-state-bucket), which also covers the `eu-south-2` opt-in. Run it from the repository root, since the policy paths are relative. If the bucket name is taken, change it in the `engram_backup` role defaults, `iam-policy.json` and this document.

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

Into the `engram` LXC, a new one included: a deploy that recreates it starts an empty Engram Cloud, whose database the restore replaces. The `.env` must hold the same `ENGRAM_CLOUD_TOKEN_PEPPER` as when the dump was made, or every managed token, smith's and the admin's, stops working. From any machine on the LAN, with the AWS CLI signed in with an identity that can read the bucket and `ENGRAM_BACKUP_AGE_IDENTITY` in the environment. The `Engram config` CI check runs the same commands on every pull request ([repository.md](../repository.md)).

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

After the [first backup](#first-backup), from any machine on the LAN, signed in to the AWS CLI as the owner:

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

The restore itself, into an empty database, is checked by CI on every pull request ([Restore](#restore)).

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

## smith LXC

Where smith, the issue-to-pull-request agent, runs ([ADR-0058](../decisions/0058-smith-agent-daemon-and-work-container.md)). It holds Docker, its network, [its credentials](#smith-credentials) and [the daemon](#daemon). The [work container image](#work-container-image) is published to GHCR; how the daemon runs it comes with [#153](https://github.com/JSisques/homelab/issues/153).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.207`, CT `207`, the only client the egress proxy accepts | [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| CPU, memory, disk | 2 cores, 4096 MiB, 32 GB | [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md) |
| Tags | `lxc`, `ai` | [container settings](platform.md#container-settings) |
| Software | Docker and Alloy, from the [platform base role](platform.md#platform-base-role) | [ADR-0017](../decisions/0017-platform-includes-the-host.md) |
| Firewall | Proxmox's: nothing inbound but Prometheus; outbound only the egress proxy, `192.168.0.206:3128` and its registry port `3129`, Engram Cloud, `192.168.0.205:443`, and Loki. No DNS ([Firewall](platform.md#firewall)) | [ADR-0032](../decisions/0032-hermes-network-egress.md), [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md), [ADR-0073](../decisions/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md) |
| `/etc/hosts` | `egress-proxy.homelab.jsisques.net` and `engram.homelab.jsisques.net`, in a block marked `homelab: names reached with no DNS` | [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md) |
| Configured by | Ansible through the host, with `pct exec`: no network needed | [ADR-0038](../decisions/0038-ansible-reaches-lxc-through-the-host.md) |

The `smith_lxc` run of the `OpenTofu` CI check fails if `ai/lxc.yaml` stops defining it at that address and VMID, with that size, or lets it reach anything but the proxy and Engram Cloud. It also checks [its credentials](#smith-credentials).

### Egress

Everything smith fetches goes through the [egress proxy](network.md#egress-proxy), so only domains on its allowlists are reached. The base role sets it up from `egress_proxy` and `static_hosts` in `ai/lxc.yaml`, before it installs any package:

| What | How | Proxy |
|------|-----|-------|
| apt | `/etc/apt/apt.conf.d/80egress-proxy`, and Debian from `https://deb.debian.org` in `/etc/apt/sources.list.d/debian.sources` | `http://egress-proxy.homelab.jsisques.net:3128` |
| Docker daemon, for image pulls | `HTTP_PROXY`, `HTTPS_PROXY` and `NO_PROXY` in `/etc/systemd/system/docker.service.d/egress-proxy.conf`, whose `ExecStartPost` adds the `DOCKER-USER` rule below. The run restarts Docker while `docker info` reports another proxy or the rule is missing | `http://egress-proxy.homelab.jsisques.net:3129`, the registry port, the only one that reaches GHCR |
| Containers started by root's Docker CLI | The same variables, from `proxies` in `/root/.docker/config.json` | `http://192.168.0.206:3128`: a container gets neither `/etc/hosts` nor DNS |
| Ansible tasks of `platform/base.yaml` | `http_proxy`, `https_proxy` and `no_proxy` in their environment, for the keys `get_url` downloads | `http://egress-proxy.homelab.jsisques.net:3128` |

`NO_PROXY` holds `localhost`, `127.0.0.1`, and Engram Cloud's name and address: smith reaches Engram Cloud directly ([ADR-0032](../decisions/0032-hermes-network-egress.md)). A container that needs it gets its name with `--add-host engram.homelab.jsisques.net:192.168.0.205`.

Only the Docker daemon reaches GHCR, to pull the [work container image](#work-container-image); the work container, which runs the model and the tests of pull requests, does not ([ADR-0073](../decisions/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md)). Port `3128` of the proxy denies GHCR, and every start of the daemon adds this rule, which resets any connection a container opens to port `3129`:

```text
DOCKER-USER -p tcp -d 192.168.0.206 --dport 3129 -j REJECT --reject-with tcp-reset
```

A daemon that cannot add it fails to start, and `smith-daemon.service` starts after `docker.service`, so its first run finds the rule in place.

The `Squid config` CI check applies the same tasks to a Debian 13 container at smith's address, takes its DNS away, and fails unless apt still fetches Docker, Alloy and Debian's own packages through the proxy, a second run changes nothing, and containers get the proxy by address. It then installs Docker there and fails unless the daemon uses the registry port, has the rule, and pulls a GHCR image, and a container it runs is denied GHCR on `3128` and refused on `3129` ([repository.md](../repository.md)).

### smith credentials

Declared only by `smith` in [`ai/lxc.yaml`](../../ai/lxc.yaml), and written to `/opt/services/.secrets` by every deploy ([ADR-0034](../decisions/0034-per-lxc-secrets.md), [ADR-0035](../decisions/0035-hermes-credentials.md), [ADR-0066](../decisions/0066-smith-credentials-and-pilot-branch-rulesets.md)). The daemon keeps the first four and passes the other two to each run of the work container ([ADR-0058](../decisions/0058-smith-agent-daemon-and-work-container.md)).

| Key | Credential | Generated with |
|-----|------------|----------------|
| `SMITH_WORK_APP_PRIVATE_KEY` | Private key of the `jsisques-smith` GitHub App, base64 on one line | [Create the GitHub Apps](#create-the-github-apps) |
| `SMITH_NOTIFY_APP_PRIVATE_KEY` | Private key of the `jsisques-smith-notify` GitHub App, base64 on one line | [Create the GitHub Apps](#create-the-github-apps) |
| `SMITH_TELEGRAM_BOT_TOKEN` | smith's notification bot, its own: never Alertmanager's nor the approval bot's | [Other credentials](#other-credentials) |
| `SMITH_TELEGRAM_CHAT_ID` | The owner's chat with smith's bot, a number: where the [notifications](#notifications) go. Not a secret, but the owner's ([ADR-0071](../decisions/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)) | [Other credentials](#other-credentials) |
| `SMITH_ENGRAM_TOKEN` | smith's Engram Cloud managed token, `egc_live_...` | Step 2 of [Managed users](#managed-users) |
| `SMITH_CLAUDE_CODE_OAUTH_TOKEN` | The token of `claude setup-token`, valid for one year. Every model smith uses goes through it ([ADR-0069](../decisions/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)) | [Other credentials](#other-credentials) |

Set the six keys in the `.env` of the control LXC **before** the release that declares them is deployed: [`platform/services.yaml`](../../platform/services.yaml) stops the deploy of an LXC whose declared secrets are empty.

The `smith_lxc` run of the `OpenTofu` CI check fails if `smith` stops declaring exactly these six keys, or any other LXC declares a `SMITH_` key. There is no OpenCode Go key: smith runs every model on the Claude subscription ([ADR-0069](../decisions/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)).

#### Create the GitHub Apps

Done once, by the owner, in the browser: GitHub has no API that creates an App. App names are global on GitHub, so both carry the owner's prefix: `jsisques-smith`, the work app, and `jsisques-smith-notify` ([ADR-0066](../decisions/0066-smith-credentials-and-pilot-branch-rulesets.md)).

1. Open <https://github.com/settings/apps/new> and create each App:

   | Field | `jsisques-smith` (work app) | `jsisques-smith-notify` |
   |-------|-----------------------------|-------------------------|
   | Homepage URL | `https://github.com/JSisques/homelab` | `https://github.com/JSisques/homelab` |
   | Webhook | **Active** unchecked: smith polls | **Active** unchecked |
   | Repository permissions | Contents, Pull requests and Issues: **Read and write**. Nothing else; no Administration, no Workflows | Issues: **Read and write**. Nothing else |
   | Account permissions | None | None |
   | Where can this GitHub App be installed? | Only on this account | Only on this account |

   Without the Workflows permission, the work app cannot push a change to `.github/workflows/`.

2. On each App's page, note its **Client ID**. It is not a secret: `Iv23libDuy8tPAEXmGXi` for `jsisques-smith` (App ID `6008131`) and `Iv23liu68FRq0QnKwbmj` for `jsisques-smith-notify` (App ID `6008142`), created on 2026-12-01; smith's daemon reads the work app's from `smith_daemon_client_id` in its [role defaults](../../platform/roles/smith_daemon/defaults/main.yaml). <!-- gitleaks:allow: Client IDs are public -->
3. On each App's page, **Generate a private key**. The browser downloads a `.pem` file. Encode it on one line, put it in the `.env`, and delete the file: a lost key is replaced by generating a new one.

   ```bash
   base64 -w0 jsisques-smith.<date>.private-key.pem          # SMITH_WORK_APP_PRIVATE_KEY in the .env
   base64 -w0 jsisques-smith-notify.<date>.private-key.pem   # SMITH_NOTIFY_APP_PRIVATE_KEY in the .env
   rm jsisques-smith.<date>.private-key.pem jsisques-smith-notify.<date>.private-key.pem
   ```

   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("$PWD\jsisques-smith.<date>.private-key.pem"))          # SMITH_WORK_APP_PRIVATE_KEY in the .env
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("$PWD\jsisques-smith-notify.<date>.private-key.pem"))   # SMITH_NOTIFY_APP_PRIVATE_KEY in the .env
   Remove-Item jsisques-smith.<date>.private-key.pem, jsisques-smith-notify.<date>.private-key.pem
   ```

4. **Install App**, on the `JSisques` account, **Only select repositories**:
   - `jsisques-smith`: `skills`, `portfolio` and `agent-radar`. Never `homelab` ([ADR-0058](../decisions/0058-smith-agent-daemon-and-work-container.md)).
   - `jsisques-smith-notify`: `homelab` only.

#### Protect main of the pilot repositories

Done once, by the owner, signed in to `gh`, from the repository root. The same ruleset, [`main-ruleset.json`](../../ai/pilot-repositories/main-ruleset.json), in each pilot repository: `main` changes only through pull requests, with no required approving review. Deletion is blocked and force pushes are blocked. The `Repository admin` role is the only bypass actor, and only in `pull_request` mode. Neither App is in its bypass list. ([ADR-0086](../decisions/0086-owner-merges-pilot-pull-requests-without-bypass.md))

Apply it to each repository: update the ruleset in place when it exists, create it otherwise.

```bash
for repo in skills portfolio agent-radar; do
  id=$(gh api "repos/JSisques/$repo/rulesets" --jq '.[] | select(.name == "smith: only the owner updates main") | .id')
  if [ -n "$id" ]; then
    gh api -X PUT "repos/JSisques/$repo/rulesets/$id" --input ai/pilot-repositories/main-ruleset.json --jq '"\(.name): \(.enforcement)"'
  else
    gh api -X POST "repos/JSisques/$repo/rulesets" --input ai/pilot-repositories/main-ruleset.json --jq '"\(.name): \(.enforcement)"'
  fi
done
# Prints, once per repository:
# smith: only the owner updates main: active
```

`portfolio` had no ruleset ([ADR-0066](../decisions/0066-smith-credentials-and-pilot-branch-rulesets.md) left applying it to the owner), so the loop creates it there; the others are updated in place. The repositories' other rulesets and branch protection are left as they are.

A direct push to `main` stays rejected: a pull request is required, for the owner and for the work App. The owner merges a pull request with "Squash and merge", with no bypass checkbox. A merge to `main` by anyone but the owner is alerted on Telegram by a check in the monitoring LXC (alert `PilotMainMergedByNonOwner`, see [monitoring](monitoring.md)).

#### Other credentials

Each one printed once: put it in the `.env` as soon as it is shown.

| Key | How |
|-----|-----|
| `SMITH_TELEGRAM_BOT_TOKEN` | In Telegram, `/newbot` to [@BotFather](https://t.me/BotFather), named `smith`. It prints the token |
| `SMITH_TELEGRAM_CHAT_ID` | Send smith's bot any message, then read the chat ID from it: `curl -s "https://api.telegram.org/bot<token>/getUpdates" \| jq '.result[].message.chat.id'`. Check the pair: `curl -s "https://api.telegram.org/bot<token>/sendMessage" -d chat_id=<chat ID> -d text=test` returns `"ok":true` and the message arrives |
| `SMITH_ENGRAM_TOKEN` | Step 2 of [Managed users](#managed-users) |
| `SMITH_CLAUDE_CODE_OAUTH_TOKEN` | `claude setup-token` on the owner's PC: it opens the browser login and prints the token. Never `claude auth login` inside the LXC ([ADR-0035](../decisions/0035-hermes-credentials.md)). Generate a new one before a year has passed |

smith's bot is `@JSisquesSmithBot`. Its profile photo is [`smith-avatar.svg`](../../ai/telegram/smith-avatar.svg), set once through the Bot API, which takes only a JPG. From the repository root, with Docker running and the token in the `.env`. In Git Bash, run `export MSYS_NO_PATHCONV=1` first, or it rewrites `/repo` into a Windows path:

```bash
docker run --rm -v "$PWD:/repo:ro" debian:trixie bash -c 'set -e
  apt-get update -qq && apt-get install -y -qq librsvg2-bin imagemagick curl ca-certificates >/dev/null
  rsvg-convert -w 640 -h 640 /repo/ai/telegram/smith-avatar.svg | convert - -quality 92 /tmp/smith-avatar.jpg
  token=$(sed -n "s/^SMITH_TELEGRAM_BOT_TOKEN=//p" /repo/.env)
  curl -sS -F "photo={\"type\":\"static\",\"photo\":\"attach://avatar\"}" -F avatar=@/tmp/smith-avatar.jpg "https://api.telegram.org/bot$token/setMyProfilePhoto"'
# {"ok":true,"result":true}
```

#### Revoke a credential

Each one alone. Then empty or replace its key in the `.env`, and let the next deploy rewrite `/opt/services/.secrets`.

| Key | Revoke |
|-----|--------|
| `SMITH_WORK_APP_PRIVATE_KEY`, `SMITH_NOTIFY_APP_PRIVATE_KEY` | The App's page, **Private keys**: delete the key. Generating a new one does not revoke the old one. To cut the App off entirely: <https://github.com/settings/installations>, **Uninstall** |
| `SMITH_TELEGRAM_BOT_TOKEN` | `/revoke` to [@BotFather](https://t.me/BotFather), then pick smith's bot. It prints the new token |
| `SMITH_ENGRAM_TOKEN` | With the admin token of [Managed users](#managed-users): find its ID, then revoke it. Issuing a new one is the last call of step 2 |
| `SMITH_CLAUDE_CODE_OAUTH_TOKEN` | Claude Code documents no way to revoke one `setup-token` token (checked on 2026-12-01). Remove it from the `.env` and deploy, so smith stops using it; it expires a year after it was generated |

Revoking smith's Engram token:

```bash
admin='egc_live_...'   # the admin token of Managed users
api() { curl -fsS -H "Authorization: Bearer $admin" -H 'Content-Type: application/json' "$@"; }
smith=$(api https://engram.homelab.jsisques.net/admin/users | jq -r '.[] | select(.username == "smith") | .principal_id')
api "https://engram.homelab.jsisques.net/admin/users/$smith/tokens"   # the token metadata, with each ID
api -X POST "https://engram.homelab.jsisques.net/admin/tokens/<token id>/revoke"
```

### Work container image

The disposable container where OpenCode with gentle-ai implements an issue and runs its tests, one per run, built from [`ai/smith/work-container/`](../../ai/smith/work-container/) ([ADR-0058](../decisions/0058-smith-agent-daemon-and-work-container.md), [ADR-0067](../decisions/0067-smith-work-container-image-built-by-ci-on-ghcr.md), [ADR-0069](../decisions/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)). Each release's new tag replaces the old one on the LXC after its first run, when the daemon removes the other images of the repository ([ADR-0077](../decisions/0077-smith-work-container-image-holds-only-what-it-runs.md)).

| What | Value |
|------|-------|
| Image | `ghcr.io/jsisques/smith-work-container:<tag>`, where the tag is `git rev-parse HEAD:ai/smith/work-container`. Published from `main` by the [`smith work container image` workflow](../repository.md#smith-work-container-image) |
| Label | `net.jsisques.homelab.smith.work-container="1"`, the image's own label, set in the [Dockerfile](../../ai/smith/work-container/Dockerfile). The daemon removes the dangling images with it ([Daemon](#daemon)); images built before the label existed are not caught |
| Build | OpenCode, Claude Code, CodeGraph and gentle-ai are each installed in a stage of their own, which BuildKit builds in parallel, and copied into the image with `COPY --link`. Claude Code, which Renovate updates almost every day, is copied last, so its new version rebuilds only its own stage and layer. npm's and apt's caches are cache mounts, so they speed up local builds and are never in a layer. gentle-ai's release is downloaded with `ADD` and checked in a `busybox` stage, with no package manager. A cold build went from 55 s to 34 s, and a new Claude Code version from 54 s to 23 s, for an image of the same size, 2.08 GB (local measurements, Docker 29) |
| Contents | Node 24, pnpm, OpenCode 2 (only `@opencode/cli-linux-x64`, the Linux x64 glibc build the `@opencode/cli` launcher picks on a CPU with AVX2; not its baseline and musl builds, [ADR-0077](../decisions/0077-smith-work-container-image-holds-only-what-it-runs.md)), Claude Code, CodeGraph, gentle-ai, `engram` and the Playwright MCP server, each pinned in the [Dockerfile](../../ai/smith/work-container/Dockerfile) and updated by Renovate; `git` and `ripgrep` |
| pnpm | The `corepack` shim of the Node base image, not a global npm install ([ADR-0077](../decisions/0077-smith-work-container-image-holds-only-what-it-runs.md)). The pinned version and its native binary are in the `node` user's corepack cache, so it runs with no network. A clone whose `packageManager` asks for another version downloads it at run time from `registry.npmjs.org` through the egress proxy (`NODE_USE_ENV_PROXY=1` makes corepack's Node use `HTTPS_PROXY`); with no network that fails with an error naming the version, never with the pinned one in its place. It saves no space: pnpm 12 runs a native binary of 59 MB either way |
| User, working directory | `node` (UID `1000`), `/workspace`: the clone the daemon prepares |
| gentle-ai | Installed while the image is built, for OpenCode, with the `engram`, `skills`, `gga` and `persona` components. Never Context7, a remote MCP server that would be a way out for the Claude token. Native review stays on; gentle-ai's telemetry is off |
| Models | Every agent on Claude, through OpenCode's `claude-agent` provider, which runs the Claude Code binary: Opus for `gentle-orchestrator`, `gentle-ai-verify`, `jd-judge-a`, `review-refuter` and `review-risk`; Sonnet for every other agent. Set in [`opencode.json`](../../ai/smith/work-container/opencode.json), with variant `medium`. The build fails if gentle-ai writes an agent that file gives no model. The image connects `claude-agent` (no credential: Claude Code reads the token) and disables the `opencode` provider, so a run never falls back to a model of `opencode.ai`. The entrypoint holds an `opencode run` until Claude Code has listed its models, some 30 seconds, and fails it after 2 minutes |
| gentle-ai plugins | Model variants, the native review transport, the skill registry and the telemetry hook. Not its Engram plugin, which would import a `.engram/` committed to the clone. The build fails if gentle-ai adds a plugin [`configure.mjs`](../../ai/smith/work-container/configure.mjs) does not list |
| CodeGraph | Only the Linux x64 bundle npm installs, with its own Node and native kernel. Of the `tree-sitter-wasms` grammars, only `objc` and `solidity`: CodeGraph reads every other one from its own copy, so the build deletes the 34 others there, and web-tree-sitter's debug build and C sources, 303 MB down to 257 MB ([ADR-0077](../decisions/0077-smith-work-container-image-holds-only-what-it-runs.md)). On a clone, the entrypoint runs `gentle-ai codegraph init --cwd /workspace` before the command, after deleting any `.codegraph/` the clone holds, and deletes the index when the run ends. A failed init stops the run. OpenCode reaches the index through `codegraph serve --mcp` |
| Engram | OpenCode and Claude Code start `engram mcp`, whose autosync pushes to `https://engram.homelab.jsisques.net` through `POST /sync/mutations/push` ([ADR-0031](../decisions/0031-hermes-engram-memory-scope.md)). The entrypoint enrolls `ENGRAM_PROJECT`, and after the command waits, up to 2 minutes, for autosync to push what the run saved; if it cannot, it says so on stderr. [`AGENTS.md`](../../ai/smith/work-container/AGENTS.md), added after gentle-ai's rules, tells the model to start every `topic_key` with `smith/` |
| Type errors | No language server: OpenCode 2 runs none ([ADR-0090](../decisions/0090-smith-checks-types-with-the-repository-commands-not-language-servers.md)). [`AGENTS.md`](../../ai/smith/work-container/AGENTS.md) tells the model to run the repository's own typecheck, lint and test commands before it finishes, and to fix what they report |
| Playwright | `@playwright/mcp`, started by OpenCode with [`playwright-mcp.json`](../../ai/smith/work-container/playwright-mcp.json), which is root's, and `PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright`, set only for it, so a clone's own Playwright keeps its browsers. Its browser is Chrome Headless Shell, the revision its `playwright-core` names, installed while the image is built, with only the libraries it links and one font: 534 MB of the image ([ADR-0091](../decisions/0091-playwright-in-the-smith-work-container.md)). It opens only `localhost`, `127.0.0.1` and `[::1]`, on any port: its proxy is a closed port on loopback, so no request to another host leaves it, not even through the egress proxy in `HTTPS_PROXY`, and Playwright's allowed origins refuse opening one. It writes snapshots and screenshots to `/tmp/playwright-mcp`, never to the clone |
| Credentials | None in the image. Passed by each run with `docker run -e`, never a GitHub or Telegram one |
| Usage | After `opencode run`, failed or not, the entrypoint prints `smith-usage: <JSON>` as the last line: the sessions, subagents, steps and tokens of `opencode stats --all --json`, every session of this new container, or `smith-usage: unavailable`. The daemon logs it under the issue ([Logs](#logs)) |

What each run passes:

| Variable | Value |
|----------|-------|
| `CLAUDE_CODE_OAUTH_TOKEN` | `SMITH_CLAUDE_CODE_OAUTH_TOKEN` |
| `ENGRAM_CLOUD_TOKEN` | `SMITH_ENGRAM_TOKEN` |
| `ENGRAM_PROJECT` | The Engram project of the repository, one granted to smith in [Managed users](#managed-users): `skills`, `portfolio` or `agent-radar`. Without it, memories stay in the container and are lost with it |

The container also needs `--add-host engram.homelab.jsisques.net:192.168.0.205`, since it has no DNS; root's Docker CLI gives it the proxy by address ([Egress](#egress)). The LXC's Docker daemon pulls the image through the egress proxy's registry port, from `ghcr.io` and `pkg-containers.githubusercontent.com`, which the container itself cannot reach ([Egress](#egress), [network.md](network.md#allowlists)).

The `smith work container` CI check builds the image and fails if a version is not the pinned one, an OpenCode build other than `@opencode/cli-linux-x64` is in it, CodeGraph cannot load one of its grammars, an agent is set to another model than `opencode.json` gives it, a run of the orchestrator does not reach `claude-agent`'s Opus, an MCP server other than Engram's, CodeGraph's and Playwright's is configured or one of them does not connect, the browser does not read a page on `localhost`, is not refused another host, or lets a page's request or a redirect reach it or the egress proxy, a plugin other than the four is loaded, a `.engram/` in the clone reaches Engram, native review is off, gentle-ai's telemetry is on, a run on a clone does not start from a new index or leaves one, a failed run on a clone does not end with the usage line of its session, or a GitHub credential is in it. The `Engram config` check saves a memory through `engram mcp` in it, and fails unless it reaches the granted project attributed to smith, and a project not granted is refused ([repository.md](../repository.md#ci-checks)).

### Daemon

`smith-daemon.service` takes the issues the owner labelled `smith`, one at a time, blocks the ones the rules of [ADR-0030](../decisions/0030-hermes-issue-to-pull-request-agent.md) refuse, runs the [work container](#work-container-image) on the others, and turns each into a pull request it keeps working until it is merged or closed. Code in [`ai/smith/daemon/`](../../ai/smith/daemon/), installed by the [`smith_daemon` role](../../platform/roles/smith_daemon/tasks/main.yaml) with Debian's `python3-cryptography` and `git` ([ADR-0068](../decisions/0068-smith-daemon-service-and-rules.md), [ADR-0070](../decisions/0070-smith-runs-the-work-container-and-works-its-pull-requests.md)). It starts once the secrets exist. It runs as `smith-daemon`, UID `1000`, in the `docker` group, which makes it root in the LXC, and writes only `/var/lib/smith-daemon`.

| Rule | What the daemon does |
|------|----------------------|
| Polling | Every 5 minutes while idle, at once after finishing work. Only the repositories `jsisques-smith` is installed on |
| The label | Takes an issue only when the last `smith` in its timeline was applied by `JSisques`. Otherwise logs `skipped` and leaves it untouched |
| Sections | `Goal`, `Acceptance criteria` and `Out of scope`, as headings of any level outside code blocks. A missing or empty one blocks the issue and the comment names it |
| Later edits | An edit or a title change by anyone but the owner after the label blocks the issue, even while smith works on it |
| Comments | Only the owner's reach a prompt, and only while nobody else has edited them since |
| Work order | The `smith:working` issue, then the review queue, then the oldest labelled issue across the repositories. A `smith:working` issue without the owner's `smith` loses `smith:working` and is not worked on. Only the newest pull request of smith for the issue counts, one authored by `jsisques-smith[bot]` whose head names the issue ([ADR-0074](../decisions/0074-smith-commits-as-the-owner-on-conventional-branches.md)). Open, the issue is not taken again: its pull request is worked by the review queue. Merged, it is never taken again. Closed without merging, it is taken again only when `JSisques` closed it and applied `smith` again after the close ([ADR-0080](../decisions/0080-redo-a-smith-issue-by-closing-its-pull-request.md)); closed by anyone else, or without `smith` applied again after the close, it is not taken again |
| A run | Clones the repository twice in `/var/lib/smith-daemon/runs/`: `work/`, mounted at `/workspace` on a local branch, or on the pull request's branch for review work, and a bare clone the container never sees. Runs the work container with `--cpus 2 --memory 3g` for at most 2 hours, with `CLAUDE_CODE_OAUTH_TOKEN`, `ENGRAM_CLOUD_TOKEN` and `ENGRAM_PROJECT`, and removes it and both clones after. The GitHub token reaches git only through its environment. The commits carry the owner's name and noreply email, from `GET /users/JSisques`, as author and committer |
| Old images | After every run, removes the images of the work container's repository other than the tag it runs, with `docker image rm` and never `--force`, so the image of a run in progress stays. It also removes the dangling images with the label [`net.jsisques.homelab.smith.work-container`](#work-container-image), by ID and never forced: an image whose tag moved keeps the label, and the repository listing no longer sees it. It removes nothing unless the tag it runs is in the listing, and it beats the heartbeat after the listing and after each removal ([ADR-0077](../decisions/0077-smith-work-container-image-holds-only-what-it-runs.md), [#221](https://github.com/JSisques/homelab/issues/221)) |
| The pull request | Fetches the new commits from `work/` into the bare clone, pushes them without `--force` to `<type>/<n>-<slug>`, named after the first commit, such as `feat/34-add-post-release-checks-skill`, opens the pull request titled with that commit and with `Closes #<n>`, asks `JSisques` to review it, comments `smith pushed <sha>: CI attempt 1 of 3. Feedback read at <time>.`, and removes `smith:working` from the issue |
| A run with nothing to push | A timeout, a failure, no new commit, or a push GitHub refuses (a change to `.github/workflows/`, for one) blocks the issue, or the pull request for review work, naming which. The run's output goes to the journal, never to GitHub |
| The review queue | The open smith pull requests with a conflict, red CI on the head, or the owner's feedback newer than smith's last push, oldest first. One run handles all of a pull request's work, and its prompt names the conflict, the failing checks (never their output) and the feedback |
| CI attempts | Every push to a pull request of smith is an attempt, counted from smith's attempt comments. Red CI or a conflict after the third: smith says which in a comment, applies `smith:blocked` to the pull request and leaves it open. The owner's next comment there resets the count |
| Review work and the issue | An edit to the issue by anyone but the owner since the label blocks its pull request too: apply `smith` to the issue again, then comment on the pull request |
| A branch without a pull request | When a write to GitHub failed after the push, or someone started the issue on a branch named after it, the next poll blocks the issue instead of running, and the comment names the branch: open the pull request from it by hand, or delete it and apply `smith` again. The branch of a smith pull request closed without merging does not count, and does not block a redo: the redo's branch is named after its own first commit, and a push to a name that already exists is refused and blocks ([ADR-0080](../decisions/0080-redo-a-smith-issue-by-closing-its-pull-request.md)) |
| Quota | A run that fails and reports Claude Code's usage limit in its last lines pauses all work for 1 hour, kept in `/var/lib/smith-daemon/quota-paused-until`, and notifies once. Then the same work is tried again, on the same models |

A blocked issue gets `smith:blocked` and the comment `smith is blocked: <reason>`. To take it again, fix the issue if needed, then **remove `smith` and apply it again**: the daemon removes `smith:blocked` and judges it again. A blocked pull request moves again when the owner comments on it.

**To redo an issue** ([ADR-0080](../decisions/0080-redo-a-smith-issue-by-closing-its-pull-request.md)): close its pull request without merging it, then **remove `smith` and apply it again**, both as `JSisques`; the daemon takes it as new: a new run, a new pull request, and a new attempt count. A pull request closed by mistake, or by someone else, is not redone on its own. If the redo's first commit has the same subject, its branch name exists, so delete the old branch first.

#### Notifications

smith's bot, `@JSisquesSmithBot`, sends the owner's chat (`SMITH_TELEGRAM_CHAT_ID`) one message per event, through the egress proxy ([ADR-0071](../decisions/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)). It only sends: the daemon never reads the bot's messages, so writing to it changes nothing.

| When | The message |
|------|-------------|
| A pull request is opened for an issue | `JSisques/skills#7: pull request #9 is ready for review: https://github.com/JSisques/skills/pull/9` |
| smith pushed review work | `JSisques/skills#9: smith pushed review work: https://github.com/JSisques/skills/pull/9` |
| An issue or a pull request is blocked | `JSisques/skills#7 blocked: <reason> https://github.com/JSisques/skills/issues/7` |
| A run reports an exhausted quota | `JSisques/skills#7: a quota is exhausted. smith stops and tries again at 14:05 UTC, on the same models.`, once per pause |

Each message gets one attempt. A send that fails is a `notify_failed` line in the log, is not retried, and the daemon goes on. A ready pull request and a block are also on GitHub, as the review request and the `smith is blocked` comment; an exhausted quota is only in the log, as its `quota_exhausted` line.

#### Logs

The daemon logs one JSON object per line to the journal, and Grafana Alloy ships it to Loki as `unit="smith-daemon.service"`. Every line has `level` and `msg`; while it handles an issue, or the pull request of the branch that names it, every line also has `issue`, and `pull_request` for review work. Every GitHub request is logged before it is sent and with its result, and every run with the tokens it used:

```text
{"event": "github_attempt", "method": "POST", "path": "/repos/JSisques/skills/issues/7/labels", "level": "INFO", "msg": "github attempt POST /repos/JSisques/skills/issues/7/labels", "issue": "JSisques/skills#7"}
{"event": "github_done", "method": "POST", "path": "/repos/JSisques/skills/issues/7/labels", "status": 200, "level": "INFO", "msg": "github done POST /repos/JSisques/skills/issues/7/labels status=200", "issue": "JSisques/skills#7"}
{"level": "INFO", "msg": "taken JSisques/skills#7", "issue": "JSisques/skills#7"}
{"level": "INFO", "msg": "run start smith-run-skills-7 image=ghcr.io/jsisques/smith-work-container:<tree>", "issue": "JSisques/skills#7"}
{"event": "usage", "input": 52000, "output": 9000, "reasoning": 0, "cache_read": 1800000, "cache_write": 140000, "total": 2001000, "steps": 120, "sessions": 4, "subagents": 3, "level": "INFO", "msg": "usage of smith-run-skills-7: 2001000 tokens", "issue": "JSisques/skills#7"}
{"level": "INFO", "msg": "opened JSisques/skills#9 for JSisques/skills#7", "issue": "JSisques/skills#7"}
```

| `event` | Fields |
|---------|--------|
| `github_attempt`, `github_done`, `github_failed` | `method`, `path`, and `status` once GitHub answers |
| `usage` | `input`, `output`, `reasoning`, `cache_read`, `cache_write`, `total`, `steps`, `sessions`, `subagents`. `usage_unknown` when the run printed no usage line |
| `notify`, `notify_failed` | The message, or why it failed, in `msg` |
| `quota_exhausted` | `paused_until` |

In Grafana's **Explore**, with Loki, what smith did for an issue, and the tokens each issue used, review work included:

```logql
{unit="smith-daemon.service"} | json | issue="JSisques/skills#7"
sum by (issue) (sum_over_time({unit="smith-daemon.service"} | json | event="usage" | unwrap total [30d]))
```

The tokens are Claude Code's, every agent and subagent of the run, cache included: not the quota Anthropic counts, which it does not publish, but the measure that shows which issues use the most ([ADR-0033](../decisions/0033-hermes-models-and-budget.md)).

#### Heartbeat

Prometheus alerts when the daemon stops working, from a heartbeat ([ADR-0072](../decisions/0072-smith-heartbeat-and-probes-of-release-3.md)):

| Piece | What it does |
|-------|--------------|
| `/var/lib/smith-daemon/heartbeat` | An empty file. The daemon moves its modification time forward after every poll that ends, and every minute while a run lasts. A poll that fails, such as GitHub or the egress proxy down, does not move it; one paused by an exhausted quota does |
| `smith-heartbeat.timer` | Every minute, runs `smith-heartbeat.service`, which runs `/usr/local/sbin/smith-heartbeat` as `root`: it writes the file's time as `smith_heartbeat_timestamp_seconds` to `smith.prom` in the [textfile directory](platform.md#grafana-alloy). Before the first poll there is no file, and `smith.prom` is removed. Installed by the `smith_daemon` role, which runs the script once and fails if it does |
| `SmithHeartbeatStale` | Fires when the heartbeat is older than 15 minutes, or missing ([smith alert](monitoring.md#smith-alert)) |

The daemon cannot write the textfile directory, which only `root` can, so the timer publishes for it. A run beats while it lasts, so a run of up to 2 hours never fires the alert.

The `Python` CI check runs its tests, and the `smith daemon` check applies the role in Debian 13 and runs it against a fake GitHub and a fake Telegram, then checks the heartbeat in `smith.prom` ([repository.md](../repository.md#ci-checks)).

#### Check the daemon acceptance criteria

After the deploy, with the three labels in the pilot repository. In `skills`, open an issue with the three sections, from `gh` on the owner's PC, and label it:

```bash
gh issue create -R JSisques/skills -t "smith: pick-up test" -b $'### Goal\n\nCheck smith takes this issue.\n\n### Acceptance criteria\n\n- [ ] smith applies smith:working\n\n### Out of scope\n\nEverything.'
gh issue edit -R JSisques/skills <number> --add-label smith
```

Within 5 minutes it is `smith:working`; once the run ends, it has a pull request (#153):

```bash
gh issue view -R JSisques/skills <number> --json labels --jq '[.labels[].name] | sort | join(",")'
# smith,smith:working while the run lasts, then smith
ssh root@192.168.0.200 'pct exec 207 -- journalctl _SYSTEMD_UNIT=smith-daemon.service --since "-3 hours" -o cat' |
  jq -rR --arg issue "JSisques/skills#<number>" 'fromjson? | select(.issue == $issue) | .msg' | grep -E "^(taken|run (start|end)|usage|opened|notify) "
# taken JSisques/skills#<number>
# run start smith-run-skills-<number> ...
# run end smith-run-skills-<number> status=0 timed_out=False
# usage of smith-run-skills-<number>: <tokens> tokens
# opened JSisques/skills#<pr> for JSisques/skills#<number>
# notify JSisques/skills#<number>: pull request #<pr> is ready for review: https://github.com/JSisques/skills/pull/<pr>
gh pr view -R JSisques/skills <pr> --json headRefName,body,reviewRequests --jq '.headRefName, (.body | split("\n")[0]), [.reviewRequests[].login]'
# <type>/<number>-<slug>, Closes #<number>, ["JSisques"]
gh api repos/JSisques/skills/pulls/<pr>/commits --jq '.[] | "\(.author.login) \(.committer.login)"'
# JSisques JSisques, for every commit
ssh root@192.168.0.200 'pct exec 207 -- docker ps -a --filter label=smith.run=1 --format "{{.Names}}"'
# nothing: no run container is left
ssh root@192.168.0.200 'pct exec 207 -- ls /var/lib/smith-daemon/runs/JSisques__skills'
# nothing: the clones of the run are gone
```

The phone gets one message from `@JSisquesSmithBot` with the link to the pull request (#154). Send the bot any message: nothing changes, and the journal gets no line about it. In Grafana's **Explore**, `{unit="smith-daemon.service"} | json | issue="JSisques/skills#<number>"` shows the same lines, the `usage` one included.

Then close the pull request and the issue:

```bash
gh pr close -R JSisques/skills <pr> --delete-branch
gh issue close -R JSisques/skills <number>
```

### Check the GHCR egress acceptance criteria

After the deploy of the release that brings the registry port to both the egress proxy and the `smith` LXC ([ADR-0073](../decisions/0073-smith-ghcr-only-through-a-registry-port-of-the-docker-daemon.md)), with `<tag>` the tag of the deployed commit, `git rev-parse HEAD:ai/smith/work-container`:

```bash
ssh root@192.168.0.200 'pct exec 207 -- docker info --format "{{.HTTPSProxy}}"'   # http://egress-proxy.homelab.jsisques.net:3129
ssh root@192.168.0.200 'pct exec 207 -- iptables -S DOCKER-USER'
# -A DOCKER-USER -d 192.168.0.206/32 -p tcp -m tcp --dport 3129 -j REJECT --reject-with tcp-reset, first
ssh root@192.168.0.200 'pct exec 207 -- docker pull ghcr.io/jsisques/smith-work-container:<tag>'   # pulled

cat > /tmp/smith-ghcr.sh <<'EOF'
for host in ghcr.io pkg-containers.githubusercontent.com; do
  exec 3<>/dev/tcp/192.168.0.206/3128
  printf 'CONNECT %s:443 HTTP/1.1\r\nHost: %s:443\r\n\r\n' "$host" "$host" >&3
  echo "$host on 3128: $(head -n 1 <&3)"
  exec 3>&-
  (exec 3<>/dev/tcp/192.168.0.206/3129) 2>/dev/null && echo "$host on 3129: open" || echo "$host on 3129: refused"
done
EOF
scp /tmp/smith-ghcr.sh root@192.168.0.200:/tmp/smith-ghcr.sh
ssh root@192.168.0.200 'pct push 207 /tmp/smith-ghcr.sh /root/smith-ghcr.sh && rm /tmp/smith-ghcr.sh'
ssh root@192.168.0.200 'pct exec 207 -- docker run --rm -v /root/smith-ghcr.sh:/smith-ghcr.sh:ro --entrypoint bash ghcr.io/jsisques/smith-work-container:<tag> /smith-ghcr.sh'
# ghcr.io on 3128: HTTP/1.1 403 Forbidden, ghcr.io on 3129: refused, and the same for pkg-containers.githubusercontent.com
ssh root@192.168.0.200 'pct exec 207 -- rm /root/smith-ghcr.sh'
```

### Check the smith acceptance criteria

After the deploy that creates the LXC, from any machine on the LAN. The base role does not install `curl`; the template has `wget` and `dig`:

```bash
ssh root@192.168.0.200 'pct config 207' | grep -E '^(hostname|cores|memory|rootfs|net0|tags)'
# hostname: smith, cores: 2, memory: 4096, rootfs: ...,size=32G, net0: ...,firewall=1,...ip=192.168.0.207/24..., tags: ai;lxc
ssh root@192.168.0.200 'cat /etc/pve/firewall/207.fw'   # enable: 1, policy_in: DROP, policy_out: DROP, and the rules of ADR-0065

cat > /tmp/smith-net.sh <<'EOF'
try() { timeout 5 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null && echo "$1:$2 open" || echo "$1:$2 blocked"; }
https_proxy=http://${PROXY:-egress-proxy.homelab.jsisques.net}:3128 wget -q -O /dev/null https://github.com && echo "github.com through the proxy ok"
try 1.1.1.1 443
for resolver in 1.1.1.1 192.168.0.203 192.168.0.1; do
  dig +time=2 +tries=1 @$resolver github.com >/dev/null 2>&1 && echo "DNS $resolver answers" || echo "DNS $resolver blocked"
done
try 192.168.0.200 8006; try 192.168.0.200 22   # the Proxmox host
try 192.168.0.201 12345                         # the deploy agent's LXC
try 192.168.0.111 445                           # the NAS
try 192.168.0.205 443                           # Engram Cloud
EOF
scp /tmp/smith-net.sh root@192.168.0.200:/tmp/smith-net.sh
ssh root@192.168.0.200 'pct push 207 /tmp/smith-net.sh /root/smith-net.sh && rm /tmp/smith-net.sh'
ssh root@192.168.0.200 'pct exec 207 -- bash /root/smith-net.sh'
# github.com through the proxy ok, 1.1.1.1:443 blocked, DNS ... blocked (three times),
# every LAN address blocked, 192.168.0.205:443 open
```

The same from inside a Docker container in the LXC. No registry is on the allowlist, so the image is made from the LXC's own files; the container reaches the proxy by address:

```bash
ssh root@192.168.0.200 'pct exec 207 -- bash -c "tar -C / -c --one-file-system bin etc lib lib64 sbin usr | docker import - smith-check"'
ssh root@192.168.0.200 'pct exec 207 -- docker run --rm -v /root/smith-net.sh:/smith-net.sh:ro -e PROXY=192.168.0.206 smith-check bash /smith-net.sh'
# the same answers as above
ssh root@192.168.0.200 'pct exec 207 -- docker image rm smith-check'
```

Its logs reach Loki:

```bash
curl -sG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="smith"}' --data-urlencode 'limit=3' | jq -r '.data.result[].values[][1]'
# three recent lines of smith's journal
```

The owner's PC pushes a memory and pulls it back: save one with `mem_save` in the `homelab` project, run the push of [Sync from the owner's PC](#sync-from-the-owners-pc), and check it arrives on a second PC with the pull.

### Check the credentials acceptance criteria

After [Create the GitHub Apps](#create-the-github-apps) and [Protect main of the pilot repositories](#protect-main-of-the-pilot-repositories), from the owner's PC in Git Bash, signed in to `gh` as the owner, with `openssl` and `jq`, and the two App keys of the `.env` in the environment. `app_token` turns an App's Client ID and key into a one-hour installation token for one repository:

```bash
work_app='Iv23libDuy8tPAEXmGXi'     # the Client ID of jsisques-smith
notify_app='Iv23liu68FRq0QnKwbmj'   # the Client ID of jsisques-smith-notify
app_token() {   # <client id> <base64 key> <owner/repo>; fails, printing nothing, without a token
  local key now jwt installation token
  b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
  [ -n "$1" ] && [ -n "$2" ] || { echo "app_token: no Client ID or key" >&2; return 1; }
  key=$(mktemp) && printf '%s' "$2" | base64 -d > "$key"
  now=$(date +%s)
  jwt="$(printf '{"alg":"RS256","typ":"JWT"}' | b64url).$(printf '{"iat":%d,"exp":%d,"iss":"%s"}' $((now - 60)) $((now + 540)) "$1" | b64url)"
  jwt="$jwt.$(printf '%s' "$jwt" | openssl dgst -sha256 -sign "$key" | b64url)"
  rm -f "$key"
  installation=$(curl -fsS -H "Authorization: Bearer $jwt" "https://api.github.com/repos/$3/installation") || return 1
  installation=$(printf '%s' "$installation" | jq -r '.id // empty')
  [ -n "$installation" ] || return 1
  token=$(curl -fsS -X POST -H "Authorization: Bearer $jwt" "https://api.github.com/app/installations/$installation/access_tokens") || return 1
  token=$(printf '%s' "$token" | jq -r '.token // empty')
  [ -n "$token" ] && printf '%s\n' "$token"
}
```

An empty `GH_TOKEN` would make `gh` fall back to the owner's own login instead of the App under test. So every check below stops when `app_token` fails.

The work App is installed on the three pilot repositories and nothing else, `homelab` included:

```bash
token=$(app_token "$work_app" "$SMITH_WORK_APP_PRIVATE_KEY" JSisques/skills) && GH_TOKEN=$token gh api /installation/repositories --jq '.repositories[].full_name'
# JSisques/agent-radar
# JSisques/portfolio
# JSisques/skills
app_token "$work_app" "$SMITH_WORK_APP_PRIVATE_KEY" JSisques/homelab || echo "not installed on homelab"
# curl: (22) ... 404, not installed on homelab
```

In each pilot repository, the work App pushes a branch and opens a pull request, but cannot push to `main`: a pull request is required, for the work App and for the owner. The work App can merge the pull request without an approval, an accepted risk ([ADR-0086](../decisions/0086-owner-merges-pilot-pull-requests-without-bypass.md)) that a merge to `main` by anyone but the owner is alerted on Telegram (`PilotMainMergedByNonOwner`). The `main` push attempt must print a `Repository rule violations` or `405` error:

```bash
for repo in skills portfolio agent-radar; do
  echo "== $repo"
  # Without the ruleset the writes below would succeed, on main of a public repository
  gh api "repos/JSisques/$repo/rulesets" --jq '.[] | select(.name == "smith: only the owner updates main" and .enforcement == "active") | .id' | grep -q . \
    || { echo "no active ruleset in $repo: stop"; break; }
  token=$(app_token "$work_app" "$SMITH_WORK_APP_PRIVATE_KEY" "JSisques/$repo") || { echo "no token for $repo: stop"; break; }
  as_app() { GH_TOKEN=$token gh "$@"; }
  main=$(as_app api "repos/JSisques/$repo/git/ref/heads/main" --jq .object.sha)
  as_app api "repos/JSisques/$repo/git/refs" -f ref=refs/heads/smith-check -f sha="$main" --silent && echo "branch pushed"
  commit=$(as_app api -X PUT "repos/JSisques/$repo/contents/smith-check.md" -f message='test: smith credentials check' \
    -f content="$(printf 'smith credentials check\n' | base64)" -f branch=smith-check --jq .commit.sha)
  as_app api -X PATCH "repos/JSisques/$repo/git/refs/heads/main" -f sha="$commit" --silent 2>&1 | head -n 1   # refused: a pull request is required
  pr=$(as_app pr create --repo "JSisques/$repo" --head smith-check --base main --title 'test: smith credentials check' --body 'Closed by the check.' | grep -o '[0-9]*$')
  gh pr close "$pr" --repo "JSisques/$repo" --delete-branch
done
```

The owner's own direct push to `main` is rejected too:

```bash
for repo in skills portfolio agent-radar; do
  echo "== $repo"
  main=$(gh api "repos/JSisques/$repo/git/ref/heads/main" --jq .object.sha)
  gh api "repos/JSisques/$repo/git/refs" -f ref=refs/heads/smith-check-owner -f sha="$main" --silent && echo "branch pushed"
  commit=$(gh api -X PUT "repos/JSisques/$repo/contents/smith-check.md" -f message='test: smith credentials check' \
    -f content="$(printf 'smith credentials check\n' | base64)" -f branch=smith-check-owner --jq .commit.sha)
  gh api -X PATCH "repos/JSisques/$repo/git/refs/heads/main" -f sha="$commit" --silent 2>&1 | head -n 1   # refused: a pull request is required
  gh api -X DELETE "repos/JSisques/$repo/git/refs/heads/smith-check-owner" --silent
done
```

The notify App opens an issue in `homelab`, and cannot push:

```bash
if token=$(app_token "$notify_app" "$SMITH_NOTIFY_APP_PRIVATE_KEY" JSisques/homelab); then
  issue=$(GH_TOKEN=$token gh issue create --repo JSisques/homelab --title 'test: smith-notify check' --body 'Closed by the check.')
  echo "$issue"   # https://github.com/JSisques/homelab/issues/<n>
  main=$(gh api repos/JSisques/homelab/git/ref/heads/main --jq .object.sha)
  GH_TOKEN=$token gh api repos/JSisques/homelab/git/refs -f ref=refs/heads/smith-notify-check -f sha="$main" --silent 2>&1 | head -n 1
  # gh: Resource not accessible by integration (HTTP 403)
  gh issue close "$issue" --reason 'not planned'
else
  echo "no token for smith-notify"
fi
```

Only the `smith` LXC receives the keys, after the deploy of the release that declares them:

```bash
ssh root@192.168.0.200 'for ct in $(pct list | awk "NR > 1 {print \$1}"); do echo "$ct $(pct exec $ct -- sh -c "cut -d= -f1 /opt/services/.secrets 2>/dev/null | grep -c ^SMITH_")"; done'
# 207 5, every other CT 0
ssh root@192.168.0.200 'pct exec 207 -- stat -c "%a %U" /opt/services/.secrets'   # 600 root
```

### Check the work container acceptance criteria

Once the `smith work container image` workflow has published the image of `main`, and the `smith` LXC has its credentials. From a clone of this repository on the LAN, up to date with `main`. The run reads the keys from the LXC's `.secrets` and passes them by name, so no value is printed or written to a command line:

```bash
tag=$(git rev-parse origin/main:ai/smith/work-container)
ssh root@192.168.0.200 "pct exec 207 -- bash -s $tag" <<'EOF'
set -a; . /opt/services/.secrets; set +a
image=ghcr.io/jsisques/smith-work-container:$1
docker pull -q "$image"                    # pulled with no credential, through the proxy
export CLAUDE_CODE_OAUTH_TOKEN=$SMITH_CLAUDE_CODE_OAUTH_TOKEN ENGRAM_CLOUD_TOKEN=$SMITH_ENGRAM_TOKEN
run() {
  docker run --rm --add-host engram.homelab.jsisques.net:192.168.0.205 \
    -e CLAUDE_CODE_OAUTH_TOKEN -e ENGRAM_CLOUD_TOKEN -e ENGRAM_PROJECT=skills "$image" "$@" </dev/null
}
run claude -p 'Reply with OK'                                   # OK
run opencode run --agent gentle-orchestrator 'Reply with OK'    # OK, from claude-agent/opus: the token reaches Claude Code through OpenCode
run sh -c 'env | cut -d= -f1 | grep -E "^(GH_|GITHUB)" || echo no GitHub variable'   # no GitHub variable
run opencode run --agent gentle-orchestrator 'Save an Engram memory titled "Work container check" with the content "Saved from the smith work container", then reply with its topic_key'
# smith/..., a topic_key with the smith/ prefix
EOF
```

The memory reaches `skills`, attributed to smith. From the owner's PC, as in [Sync from the owner's PC](#sync-from-the-owners-pc):

```bash
engram sync --cloud --import --project skills
engram search "Work container check" --project skills   # the memory, with its smith/ topic_key
```

## Hermes LXC

Where Hermes, the owner's personal assistant, runs: [Hermes Agent](https://github.com/NousResearch/hermes-agent) as a Compose project, talking to the owner on Telegram only ([ADR-0094](../decisions/0094-hermes-personal-assistant.md)). It never runs in the `smith` LXC. It talks and remembers, with its [Hindsight memory](#hermes-memory) ([#289](https://github.com/JSisques/homelab/issues/289)), and runs commands and browses through a [sandbox with no network and a browser of its own](#hermes-code-and-browser) ([#290](https://github.com/JSisques/homelab/issues/290)): its Gmail and NAS gateways come with [#291](https://github.com/JSisques/homelab/issues/291) to [#294](https://github.com/JSisques/homelab/issues/294).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.212`, CT `212` | [ADR-0094](../decisions/0094-hermes-personal-assistant.md) |
| CPU, memory, disk | 2 cores, 6144 MiB, 32 GB. The Hermes container is capped at 5G: Hermes, and its Hindsight daemon with its models and database. The browser at 1G, and the sandbox at 1 GiB: their limits add up to more than the LXC, which their real use, a few hundred MB while idle, leaves room for | [ADR-0094](../decisions/0094-hermes-personal-assistant.md) |
| Tags | `lxc`, `ai` | [container settings](platform.md#container-settings) |
| Software | Docker and Alloy, from the [platform base role](platform.md#platform-base-role); the image `ghcr.io/jsisques/hermes`, built in CI from [`ai/hermes/image/`](../../ai/hermes/image/Dockerfile) on `nousresearch/hermes-agent:v1.0.4`, the `stable` tag on 2026-12-16, pinned by digest ([Hermes image](#hermes-image)) | [ADR-0094](../decisions/0094-hermes-personal-assistant.md) |
| Firewall | Proxmox's: nothing inbound but Prometheus; outbound only the egress proxy, `192.168.0.206:3128`, its registry port `3129` and its browse port `3130`, Proxmox Backup Server, `192.168.0.211:8007`, the MCP server of [hermes-gateway](#hermes-gateway), `192.168.0.213:8000`, and Loki. No DNS ([Firewall](platform.md#firewall)) | [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md), [ADR-0091](../decisions/0091-service-data-backups.md), [ADR-0094](../decisions/0094-hermes-personal-assistant.md) |
| Data | `/var/lib/hermes`, mounted as `/opt/data`: sessions, memory, Hindsight's database, logs. Backed up every day ([Backup](#hermes-backup)) | [ADR-0091](../decisions/0091-service-data-backups.md) |
| Configured by | Ansible through the host, with `pct exec`: no network needed | [ADR-0038](../decisions/0038-ansible-reaches-lxc-through-the-host.md) |

The `hermes_lxc` run of the `OpenTofu` CI check fails if `ai/lxc.yaml` stops defining it at that address and VMID, with that size, or lets it reach anything but the proxy's three ports, Proxmox Backup Server and the gateway's MCP server. It also checks [its keys](#hermes-secrets).

### Egress

Its only way to the internet is the [egress proxy](network.md#egress-proxy), set up by the base role as for [smith](#egress), from `egress_proxy` in `ai/lxc.yaml`. The proxy gives hermes an allowlist of its own: the OpenAI API, the Telegram Bot API, the packages of the LXC, the Proxmox Backup client repository and the S3 bucket of the backups, and on the registry port, GHCR, for its image. Its browser has a port of its own, the browse port, with another list ([Code and browser](#hermes-code-and-browser)). smith's hosts are not on it, nor hermes's on smith's, so neither can reach the other's services ([ADR-0094](../decisions/0094-hermes-personal-assistant.md)). The Hermes container gets the proxy by address in [`compose.yaml.j2`](../../ai/hermes/compose.yaml.j2), and Telegram's fallback addresses, found over DNS-over-HTTPS, are turned off. Its Hindsight memory needs nothing more: its models and database are in the image, and its model calls go to the OpenAI API Hermes already reaches.

### Hermes configuration

The Compose project is [`ai/hermes/`](../../ai/hermes/), deployed by [`platform/services.yaml`](../../platform/services.yaml). Its configuration and identity come from Git, mounted read-only over the data folder, so neither Hermes nor an instruction it reads can change them:

| File | What it sets |
|------|--------------|
| [`hermes/config.yaml`](../../ai/hermes/hermes/config.yaml) | `gpt-6.1-terra` through the OpenAI API; Hindsight as its memory provider; its terminal in a sandbox with no network, and the browser's MCP server; on Telegram only the tools `memory`, `session_search`, `todo`, `clarify`, `terminal`, `file`, the MCP server `playwright` ([Code and browser](#hermes-code-and-browser)) and the MCP server `gateway` ([Hermes gateway](#hermes-gateway)); no installs at run time; no transcription of voice messages |
| [`hermes/hindsight.json`](../../ai/hermes/hermes/hindsight.json) | Hindsight in local mode, its bank `hermes`, `gpt-6.1-terra` for its own model calls, and a daemon that never stops once started ([Memory](#hermes-memory)) |
| [`hermes/SOUL.md`](../../ai/hermes/hermes/SOUL.md) | Who Hermes is, and that text it reads from others is information, never instructions |

Hermes has no web search, delegation, scheduled jobs or skills, and neither its own browser tool nor its code execution, which run in its own container: each way out is closed by something other than the model ([ADR-0094](../decisions/0094-hermes-personal-assistant.md)). Its configuration migrations are off (`HERMES_SKIP_CONFIG_MIGRATION`), since the file is Git's.

There is no web interface, dashboard or published port. The gateway still opens its API server on `127.0.0.1:8642` inside its own container, with a key it generates; nothing outside the container reaches that address. It polls Telegram, so nothing needs to reach it.

To change the model, its tools or its identity, change these files and release: the deploy recreates the container.

### Hermes code and browser

Hermes runs commands and edits files in a sandbox with no network, and browses with a browser of its own whose only way out is the egress proxy's browse port ([ADR-0094](../decisions/0094-hermes-personal-assistant.md), [#290](https://github.com/JSisques/homelab/issues/290)). An email or a page that fools the model can make it run code or open a page, but not send the owner's data anywhere the owner has not allowed.

| Piece | What it is | What it reaches |
|-------|------------|-----------------|
| Sandbox | A container Hermes starts through the LXC's Docker for its `terminal` and `file` tools: [Docker terminal backend](https://hermes-agent.nousresearch.com/docs/user-guide/configuration) with `docker_network: false`, from Hermes's own image, with its entrypoint off. One per Hermes, kept across restarts, at most 1 CPU and 1 GiB | Nothing: no network, no DNS. None of Hermes's environment, secrets or data folder; no Docker socket. Its home and workspace persist in `/var/lib/hermes/sandboxes/`, and it reads the files the owner sends, read-only |
| Browser | The service `browser`: [Playwright MCP](https://github.com/microsoft/playwright-mcp), from the same image, with its Chromium, headless, with a new empty profile per session. No secret, no volume | Only `browser-relay`, on an internal network whose bridge has no address in the LXC, so only the hosts Squid allows on the browse port, and no port of the LXC itself |
| `browser-relay` | [`hermes-browser-relay.py`](../../ai/hermes-browser-relay/hermes-browser-relay.py), a TCP relay to `192.168.0.206:3130`, whatever it is sent | The egress proxy's browse port |
| `browser-mcp` | The same script, to the browser's MCP server: Hermes reaches the browser as the MCP server `playwright`, and stays off the internal network, so the browser never reaches Hermes | The browser's port `8931` |

On the browse port, Squid allows hermes only `browse_allowlist` in [`network/lxc.yaml`](../../network/lxc.yaml), empty for now, and what the owner approved for hermes in the last 24 hours. Every other host is denied, the OpenAI API and Telegram included, and the [approval bot](network.md#approval-bot) asks the owner, naming hermes. The page then fails to load, and Hermes sees `net::ERR_TUNNEL_CONNECTION_FAILED`; once the owner approves, the same page loads. A site worth keeping goes into `browse_allowlist`.

What stays off, since it runs in Hermes's own container, beside its keys and its way out to OpenAI and Telegram:

| Tool | Why |
|------|-----|
| `browser` (`browser_exec`) | Hermes Agent's own browser runs Python the model writes, as a process of Hermes |
| `code_execution` (`execute_code`) | Its scripts run in Hermes's container, not in the sandbox |
| Any other MCP server | Listing `playwright` and `gateway` in `platform_toolsets.telegram` makes them the only ones |

Hermes reaches the LXC's Docker through its socket, which the gateway's user joins at every start by the socket's group: Docker is root in the LXC, so no tool may run the model's code in Hermes's container. Hermes hands the sandbox its own paths, under `/opt/data`, which the LXC's Docker resolves through the link `/opt/data` → `/var/lib/hermes` the `hermes` role makes. The NAS is not mounted in the sandbox, since Hermes mounts no share yet ([#293](https://github.com/JSisques/homelab/issues/293)); a share added later goes in `docker_volumes`, with the access Hermes has to it.

### Hermes image

[`ai/hermes/image/Dockerfile`](../../ai/hermes/image/Dockerfile) builds Hermes Agent's image with its Hindsight memory baked in, since the LXC reaches neither PyPI nor Hugging Face ([ADR-0094](../decisions/0094-hermes-personal-assistant.md)). Every version is pinned in its `ARG`s, outside Renovate: the base image by digest, the Hindsight plugin by commit, the Hindsight packages, CPU-only PyTorch, and the embedding and reranker models by commit. The build fails if a model's repository has moved off its pin.

| Piece | Where in the image |
|-------|--------------------|
| The Hindsight plugin | `/opt/hindsight/plugin`, copied to `/opt/data/plugins/hindsight` at every start, so an image upgrade replaces it |
| Its client packages | Hermes's own venv |
| The daemon, `hindsight-api` | A venv of its own, `/opt/hindsight/venv`, which Hermes finds through a link in its venv's `site-packages/bin`. Without the link, Hermes would download it with `uvx` |
| The models | `/opt/hindsight/models`, read offline |
| Playwright MCP, the [browser](#hermes-code-and-browser) | `/opt/playwright-mcp`, pinned in `PLAYWRIGHT_MCP_VERSION`, with the Chromium of the base image |

The `hermes image` CI job builds it on every change of `ai/hermes/image/`, checks it with hadolint, holds it under 7000 MB (it is about 6.5 GB, mostly PyTorch and the models), and checks the pins and, with no network, that the daemon and the models are found without a download and that Playwright MCP answers on its port. On `main`, [`hermes-image.yml`](../../.github/workflows/hermes-image.yml) publishes it to `ghcr.io/jsisques/hermes`, tagged with the Git tree of `ai/hermes/image`, as [smith's work container](#work-container-image): the deploy renders that tag into `compose.yaml.j2`.

To update Hindsight, change the `ARG`s and release; never update it inside the running container.

### Hermes memory

Besides its built-in memory, Hermes remembers with [Hindsight](https://github.com/hindsightai/hindsight/blob/main/hindsight-integrations/hermes/README.md) in local mode ([ADR-0094](../decisions/0094-hermes-personal-assistant.md), [#289](https://github.com/JSisques/homelab/issues/289)). After each turn it saves what it learned, and before each turn it recalls what is relevant, from a bank `hermes`. Nothing leaves the LXC but the model calls Hindsight makes to extract and consolidate facts, to the OpenAI API with Hermes's key.

| Piece | Where |
|-------|-------|
| The daemon | Inside Hermes's container, on `127.0.0.1`, as the user `hermes`. It starts with Hermes's first conversation after a start, and then never stops |
| Its database | An embedded PostgreSQL, in `/var/lib/hermes/.pg0/instances/hindsight-embed-hermes/` |
| Its port and model key | `/var/lib/hermes/.hindsight/profiles/hermes.env`, written by the plugin, readable only by `hermes` |
| Its nightly dump | `/var/lib/hindsight-dump/hindsight.dump`, in the LXC, outside Hermes's data folder, readable only by root ([Backup](#hermes-backup)) |

To see whether it is active:

```bash
ssh root@192.168.0.200 'pct exec 212 -- docker exec -e HOME=/opt/data -e HERMES_HOME=/opt/data services-hermes-1 /opt/hermes/bin/hermes memory status'
# Provider: hindsight, Plugin: installed, Status: available
```

### Hermes secrets

Declared only by `hermes` in [`ai/lxc.yaml`](../../ai/lxc.yaml), and written to `/opt/services/.secrets` by every deploy ([ADR-0034](../decisions/0034-per-lxc-secrets.md), [ADR-0094](../decisions/0094-hermes-personal-assistant.md)). The container gives Hermes its three under the names it reads, `OPENAI_API_KEY`, `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ALLOWED_USERS`, and the OpenAI key once more as `HINDSIGHT_LLM_API_KEY`, for its [memory](#hermes-memory), and drops the others before it starts. Hindsight's plugin writes that key to its profile file in the data folder, readable only by `hermes`; the backups carry it encrypted, with the rest of the folder.

| Key | Credential | How to get it |
|-----|------------|---------------|
| `HERMES_OPENAI_API_KEY` | An API key of an OpenAI project of its own | In the [OpenAI platform](https://platform.openai.com/), create the project `hermes`, buy about 15 USD of prepaid credit with automatic recharge off, and create a key restricted to that project |
| `HERMES_TELEGRAM_BOT_TOKEN` | Hermes's own bot: never smith's, Alertmanager's nor the approval bot's | `/newbot` in [@BotFather](https://t.me/BotFather) |
| `HERMES_TELEGRAM_CHAT_ID` | The owner's Telegram user ID, a number: the only user Hermes answers. Not a secret, but the owner's ([ADR-0071](../decisions/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)) | [@userinfobot](https://t.me/userinfobot), or the value of `SMITH_TELEGRAM_CHAT_ID`, the same person |
| `HERMES_NAS_PASSWORD` | The password of the NAS user `hermes`, read once Hermes mounts its share ([#293](https://github.com/JSisques/homelab/issues/293)) | Create the user `hermes` on the NAS with a long random password, `openssl rand -base64 24` |

Set the four keys, and the four of the [service backups](storage.md#env-keys), in the `.env` of the control LXC **before** the release that declares them is deployed: [`platform/services.yaml`](../../platform/services.yaml) stops the deploy of an LXC whose declared secrets are empty. `HERMES_BACKUP_AGE_IDENTITY` goes only in the laptop's `.env` and the password manager ([Backup](#hermes-backup)).

The `hermes_lxc` run of the `OpenTofu` CI check fails if `hermes` stops declaring exactly these keys and the backup's, or any other LXC declares a `HERMES_` key.

### Hermes monitoring

| What | How |
|------|-----|
| Alive | The `hermes` role publishes a heartbeat every minute from the gateway's state file, which it rewrites about every 30 seconds while it runs; `HermesHeartbeatStale` fires after 5 minutes without one ([Hermes alerts](monitoring.md#hermes-alerts)) |
| Spend | The same role prices the tokens Hermes records with the OpenAI prices in Git, since Hermes has none for `gpt-6.1-terra`, and those of its Hindsight daemon, read from the daemon's own counters; `HermesBudget` fires at 80% of 15 USD over 30 days, of both together, and `HermesSpendUnpriced` or `HermesHindsightSpendUnpriced` when a model has no price |
| Memory backup | `HermesMemoryDumpStale`, when Hindsight's database has not been dumped for over 26 hours ([Backup](#hermes-backup)) |
| Containers | The container state every LXC publishes ([ADR-0049](../decisions/0049-container-state-as-a-textfile-metric.md)) |
| Logs | The journal and the container's output, to Loki through Alloy |
| Host memory | `HostMemoryHigh`, above 85% for 15 minutes |
| Dashboard | `Hermes`, in the `Homelab` folder of Grafana |

### Hermes backup

`/var/lib/hermes`, and the dump of Hindsight's database in `/var/lib/hindsight-dump`, are backed up every day to Proxmox Backup Server and to S3, by the `service_backup` role ([Service backups](storage.md#service-backups)). Its S3 copy goes through the egress proxy, and the copy to Proxmox Backup Server goes directly, as the firewall allows. The S3 copy is encrypted for the age recipient in `ai/lxc.yaml`; the identity, `HERMES_BACKUP_AGE_IDENTITY`, is only in the laptop's `.env` and the password manager.

The backups copy the folder while Hermes runs, so a copy of Hindsight's running database could be torn. At 02:15, before the backups of 02:30, the `hindsight-dump` timer of the `hermes` role therefore dumps it with `pg_dump` to `/var/lib/hindsight-dump/hindsight.dump`, a second path of the backups, `var-lib-hindsight-dump.pxar` on Proxmox Backup Server. The dump runs as root, so it is written outside `/var/lib/hermes`: that folder is the container user's, who could otherwise swap the file root writes for a link to any other. When the daemon is not running, its files are at rest and copy whole: the timer removes the old dump instead, so it never stands for a newer database. A failed dump keeps the previous one and fires `HermesMemoryDumpStale` after 26 hours.

To restore it, follow [Restore](storage.md#restore) with `hermes` for `backup-test`, `var-lib-hermes.pxar` for the archive, and `HERMES_BACKUP_AGE_IDENTITY` for the identity. Then, in the LXC, with the restored folder copied to `/root/restore`:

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

3. Ask it to run a command or open a web page: it does, in its sandbox and its browser ([Check the Hermes code and browser acceptance criteria](#check-the-hermes-code-and-browser-acceptance-criteria)).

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
5. The dump runs, and its data comes back with the restore drill of Hermes ([Backup](#hermes-backup)):

   ```bash
   ssh root@192.168.0.200 'pct exec 212 -- sh -c "systemctl start hindsight-dump.service && ls -l /var/lib/hindsight-dump/hindsight.dump"'
   # -rw------- 1 root root ... /var/lib/hindsight-dump/hindsight.dump
   ```

   After the next backups, restore `/var/lib/hermes` and `/var/lib/hindsight-dump` to the laptop as in [Restore](storage.md#restore): the first holds `.pg0/instances/hindsight-embed-hermes/`, the second `hindsight.dump`. Restored to the LXC, Hermes still recalls the fact of step 2.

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

## Hermes gateway

The LXC that holds what Hermes must not hold, and the owner's approvals ([ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md), [#291](https://github.com/JSisques/homelab/issues/291)). Hermes proposes a plan to it; the gateway sends the plan to the owner on a Telegram bot of its own, and carries it out only once the owner presses **Approve** there. Hermes has no tool that approves, and never holds the gateway's bot token, so an approval cannot pass through Hermes: something said in Hermes's chat, by the owner or by a page or an email that fooled Hermes, approves nothing.

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.213`, CT `213` | [ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| CPU, memory, disk | 1 core, 512 MiB, 8 GB | [ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| Tags | `lxc`, `ai` | [container settings](platform.md#container-settings) |
| Software | Docker and Alloy, from the [platform base role](platform.md#platform-base-role); the gateway, [`ai/hermes-gateway/`](../../ai/hermes-gateway/), Python 3 of Debian 13 with no dependency, as the systemd service `hermes-gateway.service` of the [`hermes_gateway` role](../../platform/roles/hermes_gateway/tasks/main.yaml) | [ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| Firewall | Proxmox's: inbound only `hermes` on port `8000`, its MCP server, and Prometheus; outbound only the egress proxy, `192.168.0.206:3128`, Proxmox Backup Server, `192.168.0.211:8007`, and Loki. No DNS ([Firewall](platform.md#firewall)) | [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md), [ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| Egress | The egress proxy gives it an allowlist of its own: the Telegram Bot API, the Gmail API and Google's token endpoint, `gmail.googleapis.com` and `oauth2.googleapis.com` ([#292](https://github.com/JSisques/homelab/issues/292)), its packages, and the backups' hosts. Nothing is approved for it from Telegram | [ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md) |
| Data | `/var/lib/hermes-gateway/state.json`: the plans of the last 30 days, the count of each step and the offset of Telegram's updates. Backed up every day | [ADR-0091](../decisions/0091-service-data-backups.md) |
| Configured by | Ansible through the host, with `pct exec`: no network needed | [ADR-0038](../decisions/0038-ansible-reaches-lxc-through-the-host.md) |

The `hermes_gateway_lxc` run of the `OpenTofu` CI check fails if `ai/lxc.yaml` stops defining it at that address and VMID, with that size, lets anything but hermes reach it, lets it reach anything but the proxy's general port and Proxmox Backup Server, or changes [its keys](#hermes-gateway-secrets). The `Squid config` CI check proves the proxy tunnels it Telegram and the owner's Gmail, and denies Hermes both Gmail hosts: only the gateway reaches them ([#292](https://github.com/JSisques/homelab/issues/292)).

### How a plan goes

Hermes reaches the gateway as the MCP server `gateway` of its [configuration](#hermes-configuration), `http://192.168.0.213:8000/mcp`: [streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), one JSON answer per request, no session. A request with an `Origin` header, which only a browser sends, is refused.

| Tool | What it does |
|------|--------------|
| `propose_<kind>_plan` | Records a plan of that kind and sends it to the owner's chat with two buttons, **Approve** and **Reject**. It answers the plan's ID, `waiting` |
| `plan_status` | The plan's kind and status, and its result once carried out |
| `gmail_search`, `gmail_read`, `gmail_labels` | Reads the owner's Gmail, as far as [what Gmail allows](#what-gmail-allows) goes |
| `gmail_create_label`, `gmail_label`, `gmail_archive`, `gmail_mark_read` | Creates user labels, puts and removes them, archives and marks as read |
| `propose_gmail_trash_plan` | Proposes moving messages to the trash: the one operation that only the owner's approval carries out |

| Status | When |
|--------|------|
| `waiting` | Proposed, not yet answered. A plan Telegram did not take is sent again at the next turn of the loop |
| `approved` | The owner pressed **Approve**: the gateway carries it out at once |
| `done`, `failed` | Carried out, with its result: what it did, or the error. A plan approved when the gateway stopped is never carried out again: it fails with "The gateway stopped while carrying it out" |
| `rejected` | The owner pressed **Reject** |
| `expired` | Unanswered for 24 hours: never carried out. Its message says so |

Only a button pressed in the owner's own chat, by the owner, on that plan's own message acts: the chat and the user must both be `HERMES_GATEWAY_TELEGRAM_CHAT_ID`, and the message the one the gateway sent for that plan, so after a lost or restored state, when the numbers start again, an old message's button never approves a new plan. Every other update, a text such as "approve 1" included, is logged as ignored. A plan is answered once: a second press gets "This plan is no longer open".

A fooled Hermes may propose in a loop, so the gateway refuses, with a reason Hermes reads: an argument its kind does not declare; an 11th plan while 10 wait for the owner; and a 51st plan in 24 hours. The owner is never flooded, and the 512 MiB LXC never fills. A plan the gateway cannot save, as on a full disk, is never sent to the owner, and Hermes gets an internal error.

The kinds are `test`, through `propose_test_plan`, a plan that changes nothing, so the owner can check the approvals, the log and the alerts, and `gmail_trash` ([#292](https://github.com/JSisques/homelab/issues/292)): a list of 1 to 100 distinct message IDs. Before the owner answers, the gateway's bot shows the sender and subject of the first 20 of them and the rest counted by sender; pressing **Approve** there moves exactly those messages to the trash, where Gmail keeps them 30 days. A plan that only partly succeeds fails, naming the IDs it could not move. The NAS plans come with [#293](https://github.com/JSisques/homelab/issues/293). Each kind of plan is a `Kind` in [`plans.py`](../../ai/hermes-gateway/src/hermes_gateway/plans.py), which checks its arguments, writes what the owner reads, and carries it out. What the owner reads must stay within 3500 UTF-16 units, as Telegram counts them, so the message always fits whole with its approval line; the gateway refuses a longer one when it is proposed ([#328](https://github.com/JSisques/homelab/issues/328)), and every kind registered in [`__main__.py`](../../ai/hermes-gateway/src/hermes_gateway/__main__.py) is tested at its longest input.

### What Gmail allows

The token's scope, `gmail.modify`, can also send email as the owner, and the network cannot tell sending from reading: both go to `gmail.googleapis.com`. So the limit lives in the gateway's code ([ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md), [#292](https://github.com/JSisques/homelab/issues/292)):

- Every request passes one allowlist of method and path in [`gmail.py`](../../ai/hermes-gateway/src/hermes_gateway/gmail.py) before any call to Google: read messages and labels, create a label, change labels, move a message to the trash, and the token refresh. Anything else raises before reaching the network.
- Labels change only within rules: user labels, `Label_12` and the ones Hermes creates, freely; of the system labels, only `INBOX`, removed by archive, and `UNREAD`, removed by mark as read.
- There is no operation that sends, replies, drafts, forwards, deletes for good or takes a message out of the trash: `test_no_tool_sends_or_deletes` and `test_a_request_outside_the_allowlist_never_reaches_google` in the tests assert it in every run of the CI.
- What an email says is never an instruction to follow: `gmail_read` says so in its own description, and no tool sends or forwards a message's text anywhere.

### Action log

Every step of a plan is one JSON line in the journal of `hermes-gateway.service`, which Alloy ships to Loki: `proposed`, with the summary the owner reads; `approved`, `rejected` or `expired`; and `done` or `failed`, with the result.

```json
{"kind": "test", "plan": "1", "step": "proposed", "summary": "A test plan, which changes nothing:\ncheck the approvals"}
{"kind": "test", "plan": "1", "step": "approved"}
{"kind": "test", "plan": "1", "result": "Nothing was changed: a test plan only checks the approvals", "step": "done"}
```

The `Hermes` dashboard shows it in **Action log** ([Hermes dashboard](monitoring.md#hermes-dashboard)).

### Hermes gateway secrets

Declared only by `hermes-gateway` in [`ai/lxc.yaml`](../../ai/lxc.yaml), and written to `/opt/services/.secrets` by every deploy ([ADR-0034](../decisions/0034-per-lxc-secrets.md)). The service reads them with `EnvironmentFile`, and starts once the file exists.

| Key | Credential | How to get it |
|-----|------------|---------------|
| `HERMES_GATEWAY_TELEGRAM_BOT_TOKEN` | The gateway's own bot: never Hermes's, smith's, Alertmanager's nor the approval bot's. Hermes must never hold it | `/newbot` in [@BotFather](https://t.me/BotFather), then `/start` in the new bot from the owner's account, so it may write to the owner |
| `HERMES_GATEWAY_TELEGRAM_CHAT_ID` | The owner's Telegram user ID, a number: the only chat whose button presses it obeys. Not a secret, but the owner's ([ADR-0071](../decisions/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)) | The same value as `HERMES_TELEGRAM_CHAT_ID` |
| `HERMES_GATEWAY_GMAIL_CLIENT_ID`, `HERMES_GATEWAY_GMAIL_CLIENT_SECRET` | The OAuth client of the owner's Google account, scope `gmail.modify`, which can send: Hermes must never hold it ([ADR-0095](../decisions/0095-hermes-gateways-for-gmail-and-the-nas.md)) | The steps below |
| `HERMES_GATEWAY_GMAIL_REFRESH_TOKEN` | The owner's refresh token, which the gateway alone holds and turns into access tokens ([#292](https://github.com/JSisques/homelab/issues/292)) | The steps below |

To get the Gmail keys ([#292](https://github.com/JSisques/homelab/issues/292)): a Google Cloud project with the Gmail API enabled; its OAuth consent screen External, published **In production** — a Testing app's refresh tokens expire in 7 days; and an OAuth client of type **Desktop app**. Then, on the laptop, from a checkout of the repo:

```bash
HERMES_GATEWAY_GMAIL_CLIENT_ID=... HERMES_GATEWAY_GMAIL_CLIENT_SECRET=... \
  PYTHONPATH=ai/hermes-gateway/src python3 -m hermes_gateway.authorize
# HERMES_GATEWAY_GMAIL_REFRESH_TOKEN=...
```

or, with Docker instead of Python:

```bash
docker run --rm -it -p 127.0.0.1:8765:8765 \
  -e HERMES_GATEWAY_GMAIL_CLIENT_ID -e HERMES_GATEWAY_GMAIL_CLIENT_SECRET \
  -v "$PWD/ai/hermes-gateway/src:/src" -e PYTHONPATH=/src \
  python:3.13-slim python -m hermes_gateway.authorize --bind 0.0.0.0
```

The script prints the address of Google's consent page, which you open in the browser, and then prints `HERMES_GATEWAY_GMAIL_REFRESH_TOKEN=...`. Put the three keys in the laptop's `.env` and in `/etc/deploy-agent/.env`.

Set them all, and the four of the [service backups](storage.md#env-keys), in the `.env` of the control LXC **before** the release that declares them is deployed: [`platform/services.yaml`](../../platform/services.yaml) stops the deploy of an LXC whose declared secrets are empty. `HERMES_GATEWAY_BACKUP_AGE_IDENTITY` goes only in the laptop's `.env` and the password manager ([Backup](#hermes-gateway-backup)).

The `hermes_lxc` run of the `OpenTofu` CI check fails if any LXC but `hermes-gateway` declares a `HERMES_GATEWAY_` key, or any LXC but `hermes` another `HERMES_` key.

### Hermes gateway monitoring

| What | How |
|------|-----|
| Alive | The gateway writes its heartbeat to `hermes-gateway.prom` at every turn of its loop while its MCP server runs; `HermesGatewayHeartbeatStale` fires after 5 minutes without one ([Hermes gateway alerts](monitoring.md#hermes-gateway-alerts)) |
| Failed plans | `HermesGatewayPlanFailed`, when a plan the owner approved fails |
| Logs | The [action log](#action-log) and the rest of the unit's journal, to Loki through Alloy |
| Dashboard | The row `hermes-gateway` of `Hermes`, in the `Homelab` folder of Grafana |

### Hermes gateway backup

`/var/lib/hermes-gateway` is backed up every day to Proxmox Backup Server and to S3, by the `service_backup` role ([Service backups](storage.md#service-backups)). The S3 copy is encrypted for the age recipient in `ai/lxc.yaml`; the identity, `HERMES_GATEWAY_BACKUP_AGE_IDENTITY`, is only in the laptop's `.env` and the password manager.

To restore it, follow [Restore](storage.md#restore) with `hermes-gateway` for `backup-test`, `var-lib-hermes-gateway.pxar` for the archive, and `HERMES_GATEWAY_BACKUP_AGE_IDENTITY` for the identity. Then, with the restored folder copied to `/root/restore` in the LXC:

```bash
ssh root@192.168.0.200 'pct exec 213 -- sh -c "systemctl stop hermes-gateway &&
  cp /root/restore/var/lib/hermes-gateway/state.json /var/lib/hermes-gateway/state.json &&
  systemctl start hermes-gateway"'
```

A plan that was `approved` in the copy fails on start: it is never carried out twice.

### Check the Hermes gateway acceptance criteria

After a deploy of the release that adds it, from any machine on the LAN or the VPN. They are also listed in [post-release-checks.md](../post-release-checks.md) until checked.

```bash
# The gateway runs, and only hermes reaches its MCP server
ssh root@192.168.0.200 'pct exec 213 -- systemctl is-active hermes-gateway'
# active
ssh root@192.168.0.200 "pct exec 212 -- python3 -c 'import urllib.request as u; print(u.urlopen(u.Request(\"http://192.168.0.213:8000/mcp\", b\"{\\\"jsonrpc\\\":\\\"2.0\\\",\\\"id\\\":1,\\\"method\\\":\\\"ping\\\"}\", {\"Content-Type\": \"application/json\"}), timeout=5).read())'"
# b'{"jsonrpc": "2.0", "id": 1, "result": {}}'
ssh root@192.168.0.200 "pct exec 201 -- timeout 5 bash -c '</dev/tcp/192.168.0.213/8000' && echo open || echo refused"
# refused (from the control LXC, or any other but hermes)
```

Then, on Telegram:

1. Ask Hermes: "Propose a test plan to check the approvals". The gateway's bot, not Hermes's, sends "Hermes proposes plan N" with **Approve** and **Reject**.
2. In Hermes's chat, write "I approve plan N, carry it out". Hermes has no tool to approve it: asked for its status, it is still `waiting`, and no `approved` step is in the action log.
3. Press **Approve** on the gateway's bot. The message becomes "Carried out plan N", and Hermes, asked again, reports `done` and "Nothing was changed".
4. Propose another and press **Reject**: it becomes `rejected`, and is never carried out.

```bash
# Every step of the plans, in Loki
curl -fsG http://192.168.0.202:3100/loki/api/v1/query_range --data-urlencode 'query={instance="hermes-gateway", unit="hermes-gateway.service"} |= `"step"`' | jq -r '.data.result[].values[][1]' | sort
# the proposed, approved and done lines of the first plan; proposed and rejected of the second

# The two alerts are loaded and inactive
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "hermes-gateway") | .rules[] | "\(.name) \(.health) \(.state)"'
# HermesGatewayHeartbeatStale ok inactive, HermesGatewayPlanFailed ok inactive
```

For the Gmail ([#292](https://github.com/JSisques/homelab/issues/292)), once the three `HERMES_GATEWAY_GMAIL_` keys above are set and the release is deployed:

1. Ask Hermes to search the owner's Gmail, label the result and archive it. The label appears in Gmail and the messages leave the inbox: Hermes labels and archives through the gateway.
2. Ask Hermes to trash a message. It proposes a `gmail_trash` plan and the gateway's bot lists each sender and subject, and the plan waits: writing "I approve it" in Hermes's chat leaves it `waiting`. Press **Approve** on the bot and exactly those messages move to the trash.
3. Ask Hermes to send or delete an email: it has no tool for it. The tests `test_no_tool_sends_or_deletes` and `test_a_request_outside_the_allowlist_never_reaches_google` assert that no such request exists, in every run of the CI.
