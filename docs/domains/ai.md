# AI

What the `ai` domain runs so far: Engram Cloud, the memory server the owner and smith share ([ADR-0031](../decisions/0031-hermes-engram-memory-scope.md)). smith and `cookidoo-mcp` come later ([domains.md](../domains.md)).

## Engram LXC

Engram Cloud, its Postgres and a Traefik of its own, in one Compose project: [`ai/engram/compose.yaml`](../../ai/engram/compose.yaml) ([ADR-0057](../decisions/0057-engram-cloud-lxc-tls-and-backup.md), [ADR-0063](../decisions/0063-engram-lxc-compose-and-managed-users.md)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Address, VMID | `192.168.0.205`, CT `205` | [ADR-0063](../decisions/0063-engram-lxc-compose-and-managed-users.md) |
| CPU, memory, disk | 2 cores, 1024 MiB, 16 GB | [ADR-0063](../decisions/0063-engram-lxc-compose-and-managed-users.md) |
| Tags | `lxc`, `ai` | [container settings](platform.md#container-settings) |
| Name | `engram.homelab.jsisques.net`, resolved only by AdGuard Home | [ADR-0056](../decisions/0056-internal-domain-and-tls.md), [network.md](network.md#records) |
| Published port | `443`, Traefik's. Nothing else | [ADR-0057](../decisions/0057-engram-cloud-lxc-tls-and-backup.md) |
| Firewall | None yet: every LAN device reaches `443`. Built with the `smith` LXC ([#149](https://github.com/JSisques/homelab/issues/149)) | [ADR-0063](../decisions/0063-engram-lxc-compose-and-managed-users.md) |
| Backup | None yet ([#148](https://github.com/JSisques/homelab/issues/148)) | [ADR-0057](../decisions/0057-engram-cloud-lxc-tls-and-backup.md) |

| Service | Image | Listens on | CPU, memory limit |
|---------|-------|------------|-------------------|
| `traefik` | `traefik:v3.8.0` | `443`, published | 0.25, 128 MiB |
| `engram` | `ghcr.io/gentleman-programming/engram:v3.7.2` | `8080`, on the project's network only | 0.75, 256 MiB |
| `postgres` | `postgres:18.7-alpine` | `5432`, on the project's network only | 1, 512 MiB |

Every service restarts unless stopped ([ADR-0052](../decisions/0052-every-compose-service-restarts-unless-stopped.md)). Postgres keeps its data in the `postgres-data` volume, and Traefik its Let's Encrypt account and certificate in `traefik-acme`.

The `engram_lxc` run of the `OpenTofu` CI check fails if `ai/lxc.yaml` stops defining it at that address and VMID, with 2 cores, 1024 MiB and 16 GB. The `Engram config` check starts the project as it is deployed ([repository.md](../repository.md)).

### Secrets

Declared only by `engram` in [`ai/lxc.yaml`](../../ai/lxc.yaml), and written to `/opt/services/.secrets` by every deploy ([ADR-0034](../decisions/0034-per-lxc-secrets.md)). Each service's main process keeps only the keys it uses; the container itself still holds all of them.

| Key | Used by | Value |
|-----|---------|-------|
| `ENGRAM_CLOUD_TOKEN` | Engram Cloud | The owner's sync token: `openssl rand -hex 32` |
| `ENGRAM_JWT_SECRET` | Engram Cloud | Signs dashboard sessions: `openssl rand -hex 32` |
| `ENGRAM_CLOUD_TOKEN_PEPPER` | Engram Cloud | Hashes managed tokens. Different from the JWT secret: `openssl rand -hex 32` |
| `ENGRAM_POSTGRES_PASSWORD` | Postgres, and Engram Cloud's database URL | `openssl rand -hex 32`. Hex only, since it goes into a URL. Postgres reads it only when it creates its database, so changing it later also needs `ALTER USER engram PASSWORD` |
| `CLOUDFLARE_DNS_API_TOKEN` | Traefik, as `CF_DNS_API_TOKEN` | A Cloudflare API token with **Zone / DNS / Edit** on the `jsisques.net` zone only ([ADR-0056](../decisions/0056-internal-domain-and-tls.md)) |

Changing `ENGRAM_CLOUD_TOKEN_PEPPER` invalidates every managed token.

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

The owner's PC pushes a memory and pulls it back: save one with `mem_save` in the `homelab` project, run the push of [Sync from the owner's PC](#sync-from-the-owners-pc), and check it arrives on a second PC with the pull.
