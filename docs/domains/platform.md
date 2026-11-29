# Platform

The ground every domain stands on ([ADR-0017](../decisions/0017-platform-includes-the-host.md)). This document covers what is built so far.

## OpenTofu foundation

One root module and one state for the whole homelab ([ADR-0026](../decisions/0026-single-opentofu-state.md)), at the repository root ([ADR-0036](../decisions/0036-opentofu-root-module-at-repository-root.md)).

| File | Contents |
|------|----------|
| [`versions.tf`](../../versions.tf) | OpenTofu and provider versions, the S3 backend, and state encryption |
| [`providers.tf`](../../providers.tf) | The `bpg/proxmox` provider |
| [`.terraform.lock.hcl`](../../.terraform.lock.hcl) | Provider hashes for Linux, macOS and Windows |
| [`platform/state-bucket/iam-policy.json`](../../platform/state-bucket/iam-policy.json) | The only permissions of the state bucket's IAM user. It cannot delete the state object: OpenTofu deletes it only when a workspace is deleted, and the homelab uses only the default workspace |

| Setting | Value | Decided by |
|---------|-------|------------|
| Provider | `bpg/proxmox`, exactly `0.124.0`, the latest release on 2026-11-29 | [ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md) |
| OpenTofu | `1.10.0` or later; CI uses `1.13.10` | [ADR-0018](../decisions/0018-state-bucket-on-aws-s3.md) |
| State | `s3://jsisques-homelab-tofu-state/homelab.tfstate`, region `eu-south-2` | [ADR-0018](../decisions/0018-state-bucket-on-aws-s3.md) |
| Lock | `use_lockfile = true`: a `homelab.tfstate.tflock` object next to the state | [ADR-0018](../decisions/0018-state-bucket-on-aws-s3.md) |
| Encryption | `pbkdf2` key provider and `aes_gcm` method, enforced for the state and saved plans | [ADR-0007](../decisions/0007-encrypted-remote-state.md) |
| Proxmox API | `https://192.168.0.200:8006/`, self-signed certificate accepted (`insecure = true`) until internal TLS is decided ([open questions](../open-questions.md)) | [ADR-0022](../decisions/0022-ip-addressing-plan.md) |

### `.env` keys

Listed, with empty values, in [`.env.example`](../../.env.example) ([ADR-0006](../decisions/0006-secrets-management.md)).

| Key | Value |
|-----|-------|
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Access key of the `homelab-opentofu` IAM user |
| `TF_ENCRYPTION` | `'key_provider "pbkdf2" "state" { passphrase = "<passphrase>" }'`, single quotes included. The passphrase needs at least 16 characters; generate it with `openssl rand -base64 32`, or in PowerShell with `$b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b)` |
| `PROXMOX_VE_API_TOKEN` | `opentofu@pve!homelab=<secret>` |

Losing the passphrase makes the state unreadable; it is backed up with the rest of the `.env`.

### Create the state bucket

Done once, from the owner's laptop, with an AWS profile that can create buckets and IAM users ([ADR-0026](../decisions/0026-single-opentofu-state.md)). Bucket names are global: if the name is taken, change it in `versions.tf`, `iam-policy.json` and this document. Run it from the repository root, since the policy path is relative.

Every command on the laptop is given for bash, then for PowerShell.

Sign in to the AWS CLI first, with an identity that can create buckets and IAM users, never with the `homelab-opentofu` access key. `aws login` opens the browser and uses the AWS console sign-in; `aws sts get-caller-identity` shows who you are signed in as.

```bash
BUCKET=jsisques-homelab-tofu-state
REGION=eu-south-2

aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" \
  --create-bucket-configuration LocationConstraint="$REGION"
aws s3api put-public-access-block --bucket "$BUCKET" \
  --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$BUCKET" \
  --versioning-configuration Status=Enabled

aws iam create-user --user-name homelab-opentofu
aws iam put-user-policy --user-name homelab-opentofu --policy-name opentofu-state \
  --policy-document file://platform/state-bucket/iam-policy.json
aws iam create-access-key --user-name homelab-opentofu  # copy both values to the .env
```

```powershell
$BUCKET = "jsisques-homelab-tofu-state"
$REGION = "eu-south-2"

aws s3api create-bucket --bucket $BUCKET --region $REGION `
  --create-bucket-configuration LocationConstraint=$REGION
aws s3api put-public-access-block --bucket $BUCKET `
  --public-access-block-configuration "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
aws s3api put-bucket-versioning --bucket $BUCKET `
  --versioning-configuration Status=Enabled

aws iam create-user --user-name homelab-opentofu
aws iam put-user-policy --user-name homelab-opentofu --policy-name opentofu-state `
  --policy-document file://platform/state-bucket/iam-policy.json
aws iam create-access-key --user-name homelab-opentofu  # copy both values to the .env
```

### Create the Proxmox API token

Done once on the Proxmox host, as `root`. The role grants only what creating and running LXC containers needs. A later change that needs more privileges adds them here, in the same pull request.

```bash
pveum role add HomelabOpenTofu -privs "Datastore.AllocateSpace,Datastore.AllocateTemplate,Datastore.Audit,SDN.Audit,SDN.Use,Sys.Audit,VM.Allocate,VM.Audit,VM.Config.CPU,VM.Config.Disk,VM.Config.Memory,VM.Config.Network,VM.Config.Options,VM.PowerMgmt"
pveum user add opentofu@pve --comment "OpenTofu, homelab repository"
pveum aclmod / -user opentofu@pve -role HomelabOpenTofu
# privsep 0: the token has exactly the user's privileges, and the user has only the role
pveum user token add opentofu@pve homelab --privsep 0  # copy the secret to the .env
```

### Initialise

```bash
set -a; . ./.env; set +a
tofu init
tofu apply  # with no resources yet, this only writes the first, encrypted state
```

```powershell
# Load the .env into this session; a value in single quotes loses its quotes
Get-Content .env | Where-Object { $_ -match '^[A-Za-z_][A-Za-z0-9_]*=' } | ForEach-Object {
  $name, $value = $_ -split '=', 2
  if ($value -match "^'(.*)'$") { $value = $Matches[1] }
  Set-Item -Path "Env:$name" -Value $value
}
tofu init
tofu apply  # with no resources yet, this only writes the first, encrypted state
```

### Check the acceptance criteria

Each terminal loads the `.env` first, as in [Initialise](#initialise).

```bash
# The state is not readable as plain JSON: only serial, lineage, meta,
# encrypted_data and encryption_version, no resources
aws s3 cp s3://jsisques-homelab-tofu-state/homelab.tfstate - | jq 'keys'

# A second concurrent plan is refused: leave the first apply waiting at its
# confirmation prompt, then plan from a second terminal
tofu apply                   # terminal 1, do not answer
tofu plan -lock-timeout=0s   # terminal 2: "Error acquiring the state lock"

# Versioning is enabled
aws s3api get-bucket-versioning --bucket jsisques-homelab-tofu-state  # "Status": "Enabled"
```

```powershell
# The state is not readable as plain JSON
aws s3 cp s3://jsisques-homelab-tofu-state/homelab.tfstate - | ConvertFrom-Json |
  Get-Member -MemberType NoteProperty | Select-Object -ExpandProperty Name

# A second concurrent plan is refused
tofu apply                   # terminal 1, do not answer
tofu plan -lock-timeout=0s   # terminal 2: "Error acquiring the state lock"

# Versioning is enabled
aws s3api get-bucket-versioning --bucket jsisques-homelab-tofu-state  # "Status": "Enabled"
```

A plan without `TF_ENCRYPTION` fails with `There is no key_provider "pbkdf2" "state" block declared`, so an unencrypted state is never written.
