# AI

What the `ai` domain runs so far: Engram Cloud, the memory server the owner and smith share ([ADR-0031](../decisions/0031-hermes-engram-memory-scope.md)), and the [`smith` LXC](#smith-lxc), with its firewall but not yet smith itself. smith's daemon and work container, and `cookidoo-mcp`, come later ([domains.md](../domains.md)).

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
| `CLOUDFLARE_DNS_API_TOKEN` | Traefik, as `CF_DNS_API_TOKEN` | A Cloudflare API token with **Zone / DNS / Edit** on the `jsisques.net` zone only ([ADR-0056](../decisions/0056-internal-domain-and-tls.md)) |
| `ENGRAM_BACKUP_AWS_ACCESS_KEY_ID`, `ENGRAM_BACKUP_AWS_SECRET_ACCESS_KEY` | `engram-backup`, outside Compose | The access key of the `homelab-engram-backup` IAM user ([Create the backup bucket](#create-the-backup-bucket)). Never the state bucket's |

Changing `ENGRAM_CLOUD_TOKEN_PEPPER` invalidates every managed token.

`ENGRAM_BACKUP_AGE_IDENTITY`, the key that decrypts the backups, is in the `.env` too, but no LXC declares it, so it never leaves the control LXC ([Backup](#backup)).

### Projects

The owner's `ENGRAM_CLOUD_TOKEN` syncs only the projects of `ENGRAM_CLOUD_ALLOWED_PROJECTS` in `compose.yaml`: `homelab`, `skills`, `portfolio` and `agent-radar`. Any other project gets `403`. A new project is a change to that line. Managed users, like smith, ignore it: they reach only the projects granted to them.

### Traefik

[`traefik.yaml`](../../ai/engram/traefik/traefik.yaml) opens `443` with a certificate for `engram.homelab.jsisques.net`, requested from Let's Encrypt with the DNS-01 challenge on Cloudflare, and renewed by Traefik before it expires. [`dynamic.yaml`](../../ai/engram/traefik/dynamic.yaml) routes that name to Engram Cloud. Any other name gets `404`. It has no dashboard and no plain HTTP port.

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
   # egc_live_...: smith's token, for the smith LXC (#149)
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

Where smith, the issue-to-pull-request agent, runs ([ADR-0058](../decisions/0058-smith-agent-daemon-and-work-container.md)). So far it holds only Docker and its network; the daemon and the work container come with [#152](https://github.com/JSisques/homelab/issues/152) and [#153](https://github.com/JSisques/homelab/issues/153).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.207`, CT `207`, the only client the egress proxy accepts | [ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md) |
| CPU, memory, disk | 2 cores, 4096 MiB, 32 GB | [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md) |
| Tags | `lxc`, `ai` | [container settings](platform.md#container-settings) |
| Software | Docker and Alloy, from the [platform base role](platform.md#platform-base-role) | [ADR-0017](../decisions/0017-platform-includes-the-host.md) |
| Firewall | Proxmox's: nothing inbound but Prometheus; outbound only the egress proxy, `192.168.0.206:3128`, Engram Cloud, `192.168.0.205:443`, and Loki. No DNS ([Firewall](platform.md#firewall)) | [ADR-0032](../decisions/0032-hermes-network-egress.md), [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md) |
| `/etc/hosts` | `egress-proxy.homelab.jsisques.net` and `engram.homelab.jsisques.net`, in a block marked `homelab: names reached with no DNS` | [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md) |
| Configured by | Ansible through the host, with `pct exec`: no network needed | [ADR-0038](../decisions/0038-ansible-reaches-lxc-through-the-host.md) |

The `smith_lxc` run of the `OpenTofu` CI check fails if `ai/lxc.yaml` stops defining it at that address and VMID, with that size, or lets it reach anything but the proxy and Engram Cloud.

### Egress

Everything smith fetches goes through the [egress proxy](network.md#egress-proxy), so only domains on its allowlists are reached. The base role sets it up from `egress_proxy` and `static_hosts` in `ai/lxc.yaml`, before it installs any package:

| What | How | Proxy |
|------|-----|-------|
| apt | `/etc/apt/apt.conf.d/80egress-proxy`, and Debian from `https://deb.debian.org` in `/etc/apt/sources.list.d/debian.sources` | `http://egress-proxy.homelab.jsisques.net:3128` |
| Docker daemon, for image pulls | `HTTP_PROXY`, `HTTPS_PROXY` and `NO_PROXY` in `/etc/systemd/system/docker.service.d/egress-proxy.conf`. The run restarts Docker while `docker info` reports another proxy | `http://egress-proxy.homelab.jsisques.net:3128` |
| Containers started by root's Docker CLI | The same variables, from `proxies` in `/root/.docker/config.json` | `http://192.168.0.206:3128`: a container gets neither `/etc/hosts` nor DNS |
| Ansible tasks of `platform/base.yaml` | `http_proxy`, `https_proxy` and `no_proxy` in their environment, for the keys `get_url` downloads | `http://egress-proxy.homelab.jsisques.net:3128` |

`NO_PROXY` holds `localhost`, `127.0.0.1`, and Engram Cloud's name and address: smith reaches Engram Cloud directly ([ADR-0032](../decisions/0032-hermes-network-egress.md)). A container that needs it gets its name with `--add-host engram.homelab.jsisques.net:192.168.0.205`.

The `Squid config` CI check applies the same tasks to a Debian 13 container at smith's address, takes its DNS away, and fails unless apt still fetches Docker, Alloy and Debian's own packages through the proxy, a second run changes nothing, and containers get the proxy by address ([repository.md](../repository.md)).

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
