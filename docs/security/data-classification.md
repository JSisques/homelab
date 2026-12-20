---
title: Data classification
owner: TBD
sources:
  - ai/lxc.yaml
  - platform/services.yaml
  - platform/roles/**
verified: dba8480
status: current
---

# Data classification

## Engram

### Secrets

Declared only by `engram` in [`ai/lxc.yaml`](../../ai/lxc.yaml), and written to `/opt/services/.secrets` by every deploy ([ADR-0034](../adr/0034-per-lxc-secrets.md)). Each service's main process keeps only the keys it uses; the container itself still holds all of them.

| Key | Used by | Value |
|-----|---------|-------|
| `ENGRAM_CLOUD_TOKEN` | Engram Cloud | The owner's sync token: `openssl rand -hex 32` |
| `ENGRAM_JWT_SECRET` | Engram Cloud | Signs dashboard sessions: `openssl rand -hex 32` |
| `ENGRAM_CLOUD_TOKEN_PEPPER` | Engram Cloud | Hashes managed tokens. Different from the JWT secret: `openssl rand -hex 32` |
| `ENGRAM_POSTGRES_PASSWORD` | Postgres, and Engram Cloud's database URL | `openssl rand -hex 32`. Hex only, since it goes into a URL. Postgres reads it only when it creates its database, so changing it later also needs `ALTER USER engram PASSWORD` |
| `CLOUDFLARE_DNS_API_TOKEN` | Traefik, as `CF_DNS_API_TOKEN` | A Cloudflare API token with **Zone / DNS / Edit** on the `jsisques.net` zone only ([ADR-0056](../adr/0056-internal-domain-and-tls.md)). The one key of this table the [shared Traefik](../operations/network.md#traefik) also declares, with the same token ([ADR-0063](../adr/0063-engram-lxc-compose-and-managed-users.md)) |
| `ENGRAM_BACKUP_AWS_ACCESS_KEY_ID`, `ENGRAM_BACKUP_AWS_SECRET_ACCESS_KEY` | `engram-backup`, outside Compose | The access key of the `homelab-engram-backup` IAM user ([Create the backup bucket](../operations/ai.md#create-the-backup-bucket)). Never the state bucket's |

Changing `ENGRAM_CLOUD_TOKEN_PEPPER` invalidates every managed token.

`ENGRAM_BACKUP_AGE_IDENTITY`, the key that decrypts the backups, is in the `.env` too, but no LXC declares it, so it never leaves the control LXC ([Backup](../operations/ai.md#backup)).

## smith

### smith credentials

Declared only by `smith` in [`ai/lxc.yaml`](../../ai/lxc.yaml), and written to `/opt/services/.secrets` by every deploy ([ADR-0034](../adr/0034-per-lxc-secrets.md), [ADR-0035](../adr/0035-hermes-credentials.md), [ADR-0066](../adr/0066-smith-credentials-and-pilot-branch-rulesets.md)). The daemon keeps the first four and passes the other two to each run of the work container ([ADR-0058](../adr/0058-smith-agent-daemon-and-work-container.md)).

| Key | Credential | Generated with |
|-----|------------|----------------|
| `SMITH_WORK_APP_PRIVATE_KEY` | Private key of the `jsisques-smith` GitHub App, base64 on one line | [Create the GitHub Apps](data-classification.md#create-the-github-apps) |
| `SMITH_NOTIFY_APP_PRIVATE_KEY` | Private key of the `jsisques-smith-notify` GitHub App, base64 on one line | [Create the GitHub Apps](data-classification.md#create-the-github-apps) |
| `SMITH_TELEGRAM_BOT_TOKEN` | smith's notification bot, its own: never Alertmanager's nor the approval bot's | [Other credentials](data-classification.md#other-credentials) |
| `SMITH_TELEGRAM_CHAT_ID` | The owner's chat with smith's bot, a number: where the [notifications](../features/smith-daemon/operations.md#notifications) go. Not a secret, but the owner's ([ADR-0071](../adr/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)) | [Other credentials](data-classification.md#other-credentials) |
| `SMITH_ENGRAM_TOKEN` | smith's Engram Cloud managed token, `egc_live_...` | Step 2 of [Managed users](../operations/ai.md#managed-users) |
| `SMITH_CLAUDE_CODE_OAUTH_TOKEN` | The token of `claude setup-token`, valid for one year. Every model smith uses goes through it ([ADR-0069](../adr/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)) | [Other credentials](data-classification.md#other-credentials) |

Set the six keys in the `.env` of the control LXC **before** the release that declares them is deployed: [`platform/services.yaml`](../../platform/services.yaml) stops the deploy of an LXC whose declared secrets are empty.

The `smith_lxc` run of the `OpenTofu` CI check fails if `smith` stops declaring exactly these six keys, or any other LXC declares a `SMITH_` key. There is no OpenCode Go key: smith runs every model on the Claude subscription ([ADR-0069](../adr/0069-smith-work-container-runs-gentle-ai-on-opencode-2-with-claude.md)).

#### Create the GitHub Apps

Done once, by the owner, in the browser: GitHub has no API that creates an App. App names are global on GitHub, so both carry the owner's prefix: `jsisques-smith`, the work app, and `jsisques-smith-notify` ([ADR-0066](../adr/0066-smith-credentials-and-pilot-branch-rulesets.md)).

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
   - `jsisques-smith`: `skills`, `portfolio` and `agent-radar`. Never `homelab` ([ADR-0058](../adr/0058-smith-agent-daemon-and-work-container.md)).
   - `jsisques-smith-notify`: `homelab` only.

#### Protect main of the pilot repositories

Done once, by the owner, signed in to `gh`, from the repository root. The same ruleset, [`main-ruleset.json`](../../ai/pilot-repositories/main-ruleset.json), in each pilot repository: `main` changes only through pull requests, with no required approving review. Deletion is blocked and force pushes are blocked. The `Repository admin` role is the only bypass actor, and only in `pull_request` mode. Neither App is in its bypass list. ([ADR-0086](../adr/0086-owner-merges-pilot-pull-requests-without-bypass.md))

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

`portfolio` had no ruleset ([ADR-0066](../adr/0066-smith-credentials-and-pilot-branch-rulesets.md) left applying it to the owner), so the loop creates it there; the others are updated in place. The repositories' other rulesets and branch protection are left as they are.

A direct push to `main` stays rejected: a pull request is required, for the owner and for the work App. The owner merges a pull request with "Squash and merge", with no bypass checkbox. A merge to `main` by anyone but the owner is alerted on Telegram by a check in the monitoring LXC (alert `PilotMainMergedByNonOwner`, see [monitoring](../operations/observability.md)).

#### Other credentials

Each one printed once: put it in the `.env` as soon as it is shown.

| Key | How |
|-----|-----|
| `SMITH_TELEGRAM_BOT_TOKEN` | In Telegram, `/newbot` to [@BotFather](https://t.me/BotFather), named `smith`. It prints the token |
| `SMITH_TELEGRAM_CHAT_ID` | Send smith's bot any message, then read the chat ID from it: `curl -s "https://api.telegram.org/bot<token>/getUpdates" \| jq '.result[].message.chat.id'`. Check the pair: `curl -s "https://api.telegram.org/bot<token>/sendMessage" -d chat_id=<chat ID> -d text=test` returns `"ok":true` and the message arrives |
| `SMITH_ENGRAM_TOKEN` | Step 2 of [Managed users](../operations/ai.md#managed-users) |
| `SMITH_CLAUDE_CODE_OAUTH_TOKEN` | `claude setup-token` on the owner's PC: it opens the browser login and prints the token. Never `claude auth login` inside the LXC ([ADR-0035](../adr/0035-hermes-credentials.md)). Generate a new one before a year has passed |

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
| `SMITH_ENGRAM_TOKEN` | With the admin token of [Managed users](../operations/ai.md#managed-users): find its ID, then revoke it. Issuing a new one is the last call of step 2 |
| `SMITH_CLAUDE_CODE_OAUTH_TOKEN` | Claude Code documents no way to revoke one `setup-token` token (checked on 2026-12-01). Remove it from the `.env` and deploy, so smith stops using it; it expires a year after it was generated |

Revoking smith's Engram token:

```bash
admin='egc_live_...'   # the admin token of Managed users
api() { curl -fsS -H "Authorization: Bearer $admin" -H 'Content-Type: application/json' "$@"; }
smith=$(api https://engram.homelab.jsisques.net/admin/users | jq -r '.[] | select(.username == "smith") | .principal_id')
api "https://engram.homelab.jsisques.net/admin/users/$smith/tokens"   # the token metadata, with each ID
api -X POST "https://engram.homelab.jsisques.net/admin/tokens/<token id>/revoke"
```

### Check the credentials acceptance criteria

After [Create the GitHub Apps](data-classification.md#create-the-github-apps) and [Protect main of the pilot repositories](data-classification.md#protect-main-of-the-pilot-repositories), from the owner's PC in Git Bash, signed in to `gh` as the owner, with `openssl` and `jq`, and the two App keys of the `.env` in the environment. `app_token` turns an App's Client ID and key into a one-hour installation token for one repository:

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

In each pilot repository, the work App pushes a branch and opens a pull request, but cannot push to `main`: a pull request is required, for the work App and for the owner. The work App can merge the pull request without an approval, an accepted risk ([ADR-0086](../adr/0086-owner-merges-pilot-pull-requests-without-bypass.md)) that a merge to `main` by anyone but the owner is alerted on Telegram (`PilotMainMergedByNonOwner`). The `main` push attempt must print a `Repository rule violations` or `405` error:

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

## Hermes

### Hermes secrets

Declared only by `hermes` in [`ai/lxc.yaml`](../../ai/lxc.yaml), and written to `/opt/services/.secrets` by every deploy ([ADR-0034](../adr/0034-per-lxc-secrets.md), [ADR-0094](../adr/0094-hermes-personal-assistant.md)). The container gives Hermes its three under the names it reads, `OPENAI_API_KEY`, `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ALLOWED_USERS`, and the OpenAI key once more as `HINDSIGHT_LLM_API_KEY`, for its [memory](../operations/ai.md#hermes-memory), and drops the others before it starts. Hindsight's plugin writes that key to its profile file in the data folder, readable only by `hermes`; the backups carry it encrypted, with the rest of the folder.

| Key | Credential | How to get it |
|-----|------------|---------------|
| `HERMES_OPENAI_API_KEY` | An API key of an OpenAI project of its own | In the [OpenAI platform](https://platform.openai.com/), create the project `hermes`, buy about 15 USD of prepaid credit with automatic recharge off, and create a key restricted to that project |
| `HERMES_TELEGRAM_BOT_TOKEN` | Hermes's own bot: never smith's, Alertmanager's nor the approval bot's | `/newbot` in [@BotFather](https://t.me/BotFather) |
| `HERMES_TELEGRAM_CHAT_ID` | The owner's Telegram user ID, a number: the only user Hermes answers. Not a secret, but the owner's ([ADR-0071](../adr/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)) | [@userinfobot](https://t.me/userinfobot), or the value of `SMITH_TELEGRAM_CHAT_ID`, the same person |
| `HERMES_NAS_PASSWORD` | The password of the NAS user `hermes`, read once Hermes mounts its share ([#293](https://github.com/JSisques/homelab/issues/293)) | Create the user `hermes` on the NAS with a long random password, `openssl rand -base64 24` |

Set the four keys, and the four of the [service backups](../operations/backups.md#env-keys), in the `.env` of the control LXC **before** the release that declares them is deployed: [`platform/services.yaml`](../../platform/services.yaml) stops the deploy of an LXC whose declared secrets are empty. `HERMES_BACKUP_AGE_IDENTITY` goes only in the laptop's `.env` and the password manager ([Backup](../operations/ai.md#hermes-backup)).

The `hermes_lxc` run of the `OpenTofu` CI check fails if `hermes` stops declaring exactly these keys and the backup's, or any other LXC declares a `HERMES_` key.

## hermes-gateway

### Hermes gateway secrets

Declared only by `hermes-gateway` in [`ai/lxc.yaml`](../../ai/lxc.yaml), and written to `/opt/services/.secrets` by every deploy ([ADR-0034](../adr/0034-per-lxc-secrets.md)). The service reads them with `EnvironmentFile`, and starts once the file exists.

| Key | Credential | How to get it |
|-----|------------|---------------|
| `HERMES_GATEWAY_TELEGRAM_BOT_TOKEN` | The gateway's own bot: never Hermes's, smith's, Alertmanager's nor the approval bot's. Hermes must never hold it | `/newbot` in [@BotFather](https://t.me/BotFather), then `/start` in the new bot from the owner's account, so it may write to the owner |
| `HERMES_GATEWAY_TELEGRAM_CHAT_ID` | The owner's Telegram user ID, a number: the only chat whose button presses it obeys. Not a secret, but the owner's ([ADR-0071](../adr/0071-smith-notifies-on-telegram-and-logs-json-by-issue.md)) | The same value as `HERMES_TELEGRAM_CHAT_ID` |
| `HERMES_GATEWAY_GMAIL_CLIENT_ID`, `HERMES_GATEWAY_GMAIL_CLIENT_SECRET` | The OAuth client of the owner's Google account, scope `gmail.modify`, which can send: Hermes must never hold it ([ADR-0095](../adr/0095-hermes-gateways-for-gmail-and-the-nas.md)) | The steps below |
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

Set them all, and the four of the [service backups](../operations/backups.md#env-keys), in the `.env` of the control LXC **before** the release that declares them is deployed: [`platform/services.yaml`](../../platform/services.yaml) stops the deploy of an LXC whose declared secrets are empty. `HERMES_GATEWAY_BACKUP_AGE_IDENTITY` goes only in the laptop's `.env` and the password manager ([Backup](../features/hermes-gateway/operations.md#hermes-gateway-backup)).

The `hermes_lxc` run of the `OpenTofu` CI check fails if any LXC but `hermes-gateway` declares a `HERMES_GATEWAY_` key, or any LXC but `hermes` another `HERMES_` key.

## platform

### Secrets of an LXC

An LXC lists the `.env` keys it needs as `secrets` in its `lxc.yaml` ([Define an LXC](../architecture/deployment.md#define-an-lxc)), and receives those keys and no other ([ADR-0034](../adr/0034-per-lxc-secrets.md)). A new secret goes in the `.env`, in `.env.example`, and in the inventory of every LXC that uses it.

| Rule | Value |
|------|-------|
| File | `/opt/services/.secrets`, owned by `root`, mode `0600`. One `KEY=value` line per declared key, in the order of `secrets`, with the value from the `.env` of the control LXC as the agent read it, unquoted |
| When | Written by `platform/services.yaml` on every run, before the services, also on an LXC without services. An LXC that declares no secrets, or stops declaring them, has the file deleted |
| Missing value | A declared key that is empty or missing in the `.env` fails the run with `<lxc> declares secrets that are empty or missing in the .env: <KEY>, ...`, before anything is written. The `--check` run fails the same way |
| Logs | The task hides its values: no value appears in the agent's output, in a `--check --diff` run either |
| Read by | The Compose project, with `env_file` and `format: raw`, which keeps every character of the value, quotes, `$` and `#` included. Without `format: raw`, Compose would strip quotes and expand `$` |
| A changed value | Compose sees a changed environment and recreates the services that read the file, on the same run |

```yaml
# <domain>/<lxc>/compose.yaml
services:
  grafana:
    image: grafana/grafana:<pinned tag>
    restart: unless-stopped
    env_file:
      - path: .secrets
        format: raw
```

To check it, with an existing LXC `2NN` and not committed: add `secrets: [PROXMOX_DISK_SERIAL, PROXMOX_NIC_MAC]` to its host in `lxc.yaml`, two keys of the `.env` that are not secrets, and [deploy the services by hand](../architecture/deployment.md#deploy-the-services-by-hand). On the host, as `root`:

```bash
pct exec 2NN -- stat -c '%a %U %n' /opt/services/.secrets   # 600 root /opt/services/.secrets
pct exec 2NN -- cut -d= -f1 /opt/services/.secrets          # PROXMOX_DISK_SERIAL and PROXMOX_NIC_MAC, nothing else
```

Then remove `secrets` from `lxc.yaml` and deploy again: `/opt/services/.secrets` is gone.
