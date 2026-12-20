---
title: Backups
owner: TBD
sources:
  - storage/**
  - platform/roles/service_backup/**
  - platform/roles/backup_test/**
verified: 1cd2945
status: current
---

# Backups


Proxmox Backup Server, the destination of the backups of service data ([ADR-0099](../adr/0099-service-data-backups.md)), in the VM `pbs` of [`storage/vm.yaml`](../../storage/vm.yaml) ([ADR-0092](../adr/0092-proxmox-backup-server-vm.md)), and the [service backups](backups.md#service-backups) themselves, to it and to S3. `rustfs` is not built.

| What | Where |
|------|-------|
| The VM | [`storage/vm.yaml`](../../storage/vm.yaml), created by OpenTofu ([platform](../architecture/deployment.md#define-a-vm)) |
| Its installation | [`storage/pbs/answer.toml.tpl`](../../storage/pbs/answer.toml.tpl) and [`storage/pbs/build-iso.sh`](../../storage/pbs/build-iso.sh), as the host's ([ADR-0015](../adr/0015-automated-proxmox-host.md)) |
| Its configuration | [`storage/pbs/pbs.yaml`](../../storage/pbs/pbs.yaml), with the inventory [`storage/pbs/inventory.yaml`](../../storage/pbs/inventory.yaml): `root` with `PBS_ROOT_PASSWORD` from the `.env` |
| The service backups | The [`service_backup`](../../platform/roles/service_backup) role, in every LXC that lists it; the user they log in as, in [`storage/pbs/service-backup.yaml`](../../storage/pbs/service-backup.yaml); the bucket's policy and lifecycle, in [`storage/backup-bucket/`](../../storage/backup-bucket) |
| The test service | The LXC `backup-test` of [`storage/lxc.yaml`](../../storage/lxc.yaml) ([The test service](backups.md#the-test-service)) |

## Proxmox Backup Server

| Setting | Value | Decided by |
|---------|-------|------------|
| Address | `192.168.0.211/24`, gateway and DNS `192.168.0.1`, set by the installer. The web interface is `https://192.168.0.211:8007/`, with a self-signed certificate | [ADR-0092](../adr/0092-proxmox-backup-server-vm.md) |
| Disk | `ext4` on `sda`, the VM's only disk, the 32 GB system disk | |
| Root password | Only its SHA-512 crypt hash reaches the answer file and the ISO. Its own password, not the host's | [ADR-0006](../adr/0006-secrets-management.md) |
| Repositories | `pbs-enterprise` disabled, `pbs-no-subscription` enabled. Package updates are installed on every deploy; the VM never reboots by itself | |
| Datastore | `nas`, in the folder `datastore` of the NAS share `pbs`, mounted over NFS at `/mnt/datastore/nas`. A folder inside the share, so while the share is not mounted the datastore is missing, and nothing is written to the VM's disk instead | [ADR-0092](../adr/0092-proxmox-backup-server-vm.md) |
| Prune job | `daily`, every day at 05:00: keeps the last 7 daily, 4 weekly and 6 monthly backups | [ADR-0099](../adr/0099-service-data-backups.md) |
| Garbage collection | Every day at 05:30, after the prune job, so pruned backups free their space | |
| Verify job | `weekly`, on Sunday at 06:00, outside the host's reboot window on Saturday at 04:00 ([ADR-0016](../adr/0016-host-reboot-maintenance-window.md)) | [ADR-0099](../adr/0099-service-data-backups.md) |
| Metrics and logs | Grafana Alloy, the same role as the host's, with `instance="pbs"`. Prometheus scrapes `192.168.0.211:12345`, and the blackbox exporter probes `https://192.168.0.211:8007/` as `Proxmox Backup Server`: a failed probe fires `ProbeFailed` ([monitoring](observability.md)) | [ADR-0099](../adr/0099-service-data-backups.md) |

The jobs are read from Git: a job that is missing is created, and a setting that differs from [`pbs.yaml`](../../storage/pbs/pbs.yaml) is set back on the next deploy. A setting added by hand that the playbook does not name is left as is.

### `.env` keys

| Key | Value |
|-----|-------|
| `PBS_ROOT_PASSWORD` | Password of `root` in the VM. Also in the `.env` of the deploy agent, which runs `pbs.yaml` ([control](../features/deploy-agent/operations.md)) |
| `PROXMOX_ROOT_EMAIL` | Email address of `root`, shared with the host |
| `PBS_ENCRYPTION_KEY` | The client-side encryption key of the backups, as base64 ([Encryption key](backups.md#encryption-key)). A secret of every LXC that backs up its data |
| `PBS_SERVICE_BACKUP_PASSWORD` | Password of `service-backup@pbs`, the user the service backups log in as. `pbs.yaml` sets it on the server, and every LXC that backs up its data declares it. `openssl rand -hex 32` |
| `SERVICE_BACKUP_AWS_ACCESS_KEY_ID`, `SERVICE_BACKUP_AWS_SECRET_ACCESS_KEY` | Access key of the IAM user `homelab-service-backup` ([Create the service backup bucket](backups.md#create-the-service-backup-bucket)). Secrets of every LXC that backs up its data |
| `<LXC>_BACKUP_AGE_IDENTITY` | The age identity that decrypts the S3 copy of one LXC, `BACKUP_TEST_BACKUP_AGE_IDENTITY` for `backup-test`. Declared by no LXC: OpenTofu refuses one that does. Only in the laptop's `.env`, not the deploy agent's, and in the password manager |

The script reads the `.env` as shell code, so a password with spaces, `$`, `&` or quotes goes in single quotes: `PBS_ROOT_PASSWORD='...'`.

## The NAS share

The datastore is in the share `pbs` of the NAS (QNAP TS-451D2, `192.168.0.111`), reached over NFS by the VM only. No PC mounts it, so ransomware on a PC cannot reach the backups ([ADR-0092](../adr/0092-proxmox-backup-server-vm.md)). The share is set up once by hand in QTS, before the first deploy that reaches an installed VM:

1. **Control Panel** → **Network & File Services** → **Win/Mac/NFS/WebDAV** → **NFS Service**: enable NFS v4 (and v3, which QTS turns on with it).
2. **Control Panel** → **Privilege** → **Shared Folders** → **Create** a shared folder `pbs`, on the mirrored volume.
3. Edit its permissions:
   - **Users and groups permission**: **Deny access** for every user and group, guest included, so no SMB client opens it.
   - **NFS host access**: access on, one rule for `192.168.0.211`, **read/write**, squash option **No squash** (`no_root_squash`). Root in the VM creates the datastore folder; Proxmox Backup Server then writes its chunks as the user `backup`, UID 34.
4. Hide it from the network neighbourhood: **Hide network drive** in the folder's properties.

Check from a PC: the export lists the VM's address only, and a mount from the PC is refused.

```bash
showmount -e 192.168.0.111    # /pbs 192.168.0.211
sudo mount -t nfs 192.168.0.111:/pbs /mnt   # mount.nfs: access denied by server
```

```powershell
net use \\192.168.0.111\pbs   # System error 5: Access is denied
```

## Install Proxmox Backup Server

From the empty VM that OpenTofu creates to an installed server. Every command on the laptop is given for bash, then for PowerShell, from the repository root, with Docker running. The VM boots nothing until then; the deploy agent runs `pbs.yaml` on every release, and it ends without a change while the VM does not answer on SSH.

1. Download the ISO into `storage/pbs/`, where `*.iso` is gitignored, and check its checksum:

   ```bash
   curl -fLo storage/pbs/proxmox-backup-server_4.2-1.iso https://enterprise.proxmox.com/iso/proxmox-backup-server_4.2-1.iso
   echo "2fb299deac3929253712c9c3dfc9237edbe70af83c8848467616b771a1d5453e  storage/pbs/proxmox-backup-server_4.2-1.iso" | sha256sum -c
   ```

   ```powershell
   curl.exe -fLo storage/pbs/proxmox-backup-server_4.2-1.iso https://enterprise.proxmox.com/iso/proxmox-backup-server_4.2-1.iso
   (Get-FileHash storage/pbs/proxmox-backup-server_4.2-1.iso -Algorithm SHA256).Hash -eq "2FB299DEAC3929253712C9C3DFC9237EDBE70AF83C8848467616B771A1D5453E"  # True
   ```

2. Build the ISO in a Debian 13 container with the Proxmox repository, as for the host ([platform](local-setup.md#install-the-host)). It prints `The answer file was parsed successfully, no errors found!` and writes `storage/pbs/proxmox-backup-server_4.2-1-auto-from-iso.iso`:

   ```bash
   docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "$PWD:/repo" -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq curl ca-certificates; curl -fsSLo /usr/share/keyrings/proxmox-archive-keyring.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg; echo deb [signed-by=/usr/share/keyrings/proxmox-archive-keyring.gpg] http://download.proxmox.com/debian/pve trixie pve-no-subscription > /etc/apt/sources.list.d/pve.list; apt-get update -qq; apt-get install -y -qq proxmox-auto-install-assistant xorriso openssl; storage/pbs/build-iso.sh storage/pbs/proxmox-backup-server_4.2-1.iso'
   ```

   ```powershell
   docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "${PWD}:/repo" -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq curl ca-certificates; curl -fsSLo /usr/share/keyrings/proxmox-archive-keyring.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg; echo deb [signed-by=/usr/share/keyrings/proxmox-archive-keyring.gpg] http://download.proxmox.com/debian/pve trixie pve-no-subscription > /etc/apt/sources.list.d/pve.list; apt-get update -qq; apt-get install -y -qq proxmox-auto-install-assistant xorriso openssl; storage/pbs/build-iso.sh storage/pbs/proxmox-backup-server_4.2-1.iso'
   ```

3. Upload it to the host's `local` storage, as `root` with `PROXMOX_ROOT_PASSWORD`:

   ```bash
   scp storage/pbs/proxmox-backup-server_4.2-1-auto-from-iso.iso root@192.168.0.200:/var/lib/vz/template/iso/pbs-auto.iso
   ```

   ```powershell
   scp storage/pbs/proxmox-backup-server_4.2-1-auto-from-iso.iso root@192.168.0.200:/var/lib/vz/template/iso/pbs-auto.iso
   ```

4. On the host, attach the ISO to the VM and boot from it. The boot order OpenTofu left is noted first, to set it back afterwards. The **Automated Installation** entry starts by itself after 10 seconds, and the VM powers off when the installation ends:

   ```bash
   ssh root@192.168.0.200
   qm config 211 | grep '^boot:'          # note it, for example boot: order=scsi0;net0
   qm stop 211
   qm set 211 --ide2 local:iso/pbs-auto.iso,media=cdrom --boot order=ide2
   qm start 211
   qm wait 211                            # returns once the installer has powered the VM off
   ```

5. Still on the host, detach the ISO, set the boot order back, delete the ISO, and start the VM:

   ```bash
   qm set 211 --delete ide2 --boot 'order=scsi0;net0'   # the value noted in step 4
   rm /var/lib/vz/template/iso/pbs-auto.iso
   qm start 211
   ```

   The VM is back as OpenTofu created it. Check it once: the next `tofu plan` should show no change for `module.vm["pbs"]`.

6. Check it from the laptop: `https://192.168.0.211:8007/` shows the login page. Then configure it: the next deploy runs `pbs.yaml`, or run it now, as for the host ([platform](local-setup.md#proxmox-host-configuration)), with the [NAS share](backups.md#the-nas-share) ready:

   ```bash
   docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "$PWD:/repo" -v homelab-ssh:/root/.ssh -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq ansible-core sshpass; set -a; . ./.env; set +a; ansible-playbook -i storage/pbs/inventory.yaml storage/pbs/pbs.yaml'
   ```

   ```powershell
   docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "${PWD}:/repo" -v homelab-ssh:/root/.ssh -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq ansible-core sshpass; set -a; . ./.env; set +a; ansible-playbook -i storage/pbs/inventory.yaml storage/pbs/pbs.yaml'
   ```

The ISO holds the root password hash: delete the built ISO and `storage/pbs/answer.toml` on the laptop once the VM is installed.

```bash
sudo rm storage/pbs/proxmox-backup-server_4.2-1-auto-from-iso.iso storage/pbs/answer.toml
```

```powershell
Remove-Item storage/pbs/proxmox-backup-server_4.2-1-auto-from-iso.iso, storage/pbs/answer.toml
```

A reinstalled VM has a new SSH host key, which Ansible refuses. Remove the old one where the playbook runs: in the `homelab-ssh` volume on the laptop (`docker run --rm -v homelab-ssh:/root/.ssh debian:trixie bash -c 'apt-get update -qq; apt-get install -y -qq openssh-client >/dev/null; ssh-keygen -R 192.168.0.211'`), and in the control LXC (`pct exec 201 -- ssh-keygen -R 192.168.0.211` on the host). A datastore already on the share is reused, with its backups: `pbs.yaml` creates it with `--reuse-datastore`.

## Encryption key

The backups are encrypted by the client before they reach Proxmox Backup Server, with one key ([ADR-0099](../adr/0099-service-data-backups.md)). The server never has it, so the NAS only holds encrypted chunks. Without the key no backup can be restored: it is kept in the `.env` as `PBS_ENCRYPTION_KEY`, and in the owner's password manager. The [service backups](backups.md#service-backups) use it.

Create it once, on the laptop, without a passphrase (`--kdf none`), since the backup jobs run unattended. The command prints the base64 for the `.env`, then the paper key for the password manager:

```bash
docker run --rm -e DEBIAN_FRONTEND=noninteractive debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq curl ca-certificates >/dev/null; curl -fsSLo /usr/share/keyrings/proxmox-archive-keyring.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg; echo deb [signed-by=/usr/share/keyrings/proxmox-archive-keyring.gpg] http://download.proxmox.com/debian/pbs-client trixie main > /etc/apt/sources.list.d/pbs-client.list; apt-get update -qq; apt-get install -y -qq proxmox-backup-client >/dev/null; proxmox-backup-client key create --kdf none /tmp/pbs.key; echo; base64 -w0 /tmp/pbs.key; echo; echo; proxmox-backup-client key paperkey /tmp/pbs.key --output-format text'
```

```powershell
docker run --rm -e DEBIAN_FRONTEND=noninteractive debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq curl ca-certificates >/dev/null; curl -fsSLo /usr/share/keyrings/proxmox-archive-keyring.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg; echo deb [signed-by=/usr/share/keyrings/proxmox-archive-keyring.gpg] http://download.proxmox.com/debian/pbs-client trixie main > /etc/apt/sources.list.d/pbs-client.list; apt-get update -qq; apt-get install -y -qq proxmox-backup-client >/dev/null; proxmox-backup-client key create --kdf none /tmp/pbs.key; echo; base64 -w0 /tmp/pbs.key; echo; echo; proxmox-backup-client key paperkey /tmp/pbs.key --output-format text'
```

The key exists only in that container's output: copy the base64 line to `PBS_ENCRYPTION_KEY` in the `.env`, and the whole output to the password manager. `printf '%s' "$PBS_ENCRYPTION_KEY" | base64 -d > pbs.key` gives the key file back.

## Service backups

Every day at `02:30`, each LXC that lists the [`service_backup`](../../platform/roles/service_backup) role backs up the paths it declares, twice: to Proxmox Backup Server and to S3 ([ADR-0099](../adr/0099-service-data-backups.md)). Only the data the service generates and Git cannot rebuild; a deploy rebuilds the rest of the LXC.

| Setting | Proxmox Backup Server | S3 |
|---------|----------------------|----|
| Timer and service | `service-backup@pbs.timer`, `service-backup@pbs.service` | `service-backup@s3.timer`, `service-backup@s3.service` |
| What | `host/<LXC>`, one `.pxar` archive per path: `/var/lib/backup-test` is `var-lib-backup-test.pxar` | One tar of every path, `s3://jsisques-homelab-service-backup/<LXC>/<UTC date and time>.tar.age`, uploaded only once complete |
| Encryption | The client's, with `PBS_ENCRYPTION_KEY` ([Encryption key](backups.md#encryption-key)): the NAS holds encrypted chunks only | age, for the public key `service_backup_recipient` of the LXC. The tar goes straight into age; the LXC cannot decrypt its own copies: the identity that can is `<LXC>_BACKUP_AGE_IDENTITY`, only in the `.env` and the password manager |
| Login | `service-backup@pbs`, with `DatastoreBackup` on the datastore `nas` only: it creates backups and reads its own, and cannot delete or prune them | `homelab-service-backup`: list the bucket, read and write its objects, nothing else, and no delete ([`iam-policy.json`](../../storage/backup-bucket/iam-policy.json)) |
| Retention | The [prune job](backups.md#proxmox-backup-server): 7 daily, 4 weekly, 6 monthly | A copy is hidden 30 days after it is written, and deleted 30 days after that ([`lifecycle.json`](../../storage/backup-bucket/lifecycle.json)) |
| Metric | `service_backup_last_success_timestamp_seconds{copy="pbs"}` | `service_backup_last_success_timestamp_seconds{copy="s3"}` |
| Log | `{instance="<LXC>", unit="service-backup@pbs.service"}` in Loki | `{instance="<LXC>", unit="service-backup@s3.service"}` in Loki |

Each copy runs on its own, so one failing does not stop the other. A copy writes its metric, in `service-backup-<copy>.prom` of the textfile directory of Alloy, only once it succeeds. A failed copy runs again every 15 minutes until it succeeds, and [`ServiceBackupStale`](observability.md#service-backup-alert) fires when a copy's last success is over 26 hours old, or its metric is missing.

The role reads its keys from the deploy environment, as the [Tailscale role](network.md) does, and writes only those four to `/etc/service-backup/credentials`, mode `0600`, so the first backup starts in the same deploy: the role starts a copy that has no metric yet instead of waiting for the night. The deploy runs `pbs.yaml` after the LXC, so on the release that adds `service-backup@pbs`, the first copy to the server fails until `pbs.yaml` has created the user, and succeeds on its next try, 15 minutes later.

The server's certificate is its own, self-signed. The LXC trust only the fingerprint in `service_backup_pbs_fingerprint` of the role's [defaults](../../platform/roles/service_backup/defaults/main.yaml), and `pbs.yaml` fails the deploy when the server's differs: after the VM is installed again, set the new one there. While the value is empty, the copy to the server does not run, and `pbs.yaml` prints the fingerprint to set instead of failing. Both print it, and so does the server:

```bash
ssh root@192.168.0.211 'openssl x509 -in /etc/proxmox-backup/proxy.pem -noout -fingerprint -sha256' | sed 's/.*=//' | tr 'A-F' 'a-f'
```

Every LXC that backs up its data shares the user, the access key and `PBS_ENCRYPTION_KEY`: a taken LXC can read the server's copies of the others, and overwrite their S3 copies, whose previous version versioning keeps for 30 days. It still cannot decrypt the S3 copies, its own included.

### Back up a service

For an LXC in `<domain>/lxc.yaml`:

1. Create its age key pair and keep the identity, as for [the bucket](backups.md#create-the-service-backup-bucket), as `<LXC>_BACKUP_AGE_IDENTITY` in the `.env`, `.env.example` and the password manager. No LXC declares it.
2. In its inventory, add the role, its paths, its recipient and the keys:

   ```yaml
   secrets:
     - PBS_SERVICE_BACKUP_PASSWORD
     - PBS_ENCRYPTION_KEY
     - SERVICE_BACKUP_AWS_ACCESS_KEY_ID
     - SERVICE_BACKUP_AWS_SECRET_ACCESS_KEY
   lxc_roles:
     - service_backup
   service_backup_paths:
     - /var/lib/<service>
   service_backup_recipient: age1...
   ```

3. Add its two `absent()` lines, one per copy, to `ServiceBackupStale` in [`service-backup.yaml`](../../monitoring/monitoring/prometheus/rules/service-backup.yaml), so a copy that never succeeds alerts too. The `Service backup` CI check fails without them.
4. An LXC behind the Proxmox firewall with outbound rules, as hermes, also needs `192.168.0.211:8007` and a way to S3 and to `download.proxmox.com`.
5. Write its restore into its runbook, from [Restore](backups.md#restore), and add the drill to the [post-release checks](post-release-checks.md).

### The test service

The LXC `backup-test`, CT `214`, `192.168.0.214`, 1 core, 256 MiB, 8 GB, holds no service: its role `backup_test` writes `/var/lib/backup-test/canary`, a file with known content, which it backs up as any service would. It proves the whole path, from an LXC to both copies, on every deploy, and alerts like any other when a copy fails. Nothing reaches it; its outbound is open.

### Create the service backup bucket

Done once, from the owner's laptop, signed in to the AWS CLI with an identity that can create buckets and IAM users, as for [Engram's](ai.md#create-the-backup-bucket). Run it from the repository root, since the policy paths are relative. If the bucket name is taken, change it in the `service_backup` role defaults, `iam-policy.json` and this document.

First the key pair of `backup-test`, with [age](https://age-encryption.org/):

```bash
age-keygen -o backup-test.key   # "Public key: age1...": service_backup_recipient in storage/lxc.yaml
cat backup-test.key             # the AGE-SECRET-KEY-1... line: BACKUP_TEST_BACKUP_AGE_IDENTITY in the .env, and the password manager
rm backup-test.key
```

```powershell
age-keygen -o backup-test.key   # "Public key: age1...": service_backup_recipient in storage/lxc.yaml
Get-Content backup-test.key     # the AGE-SECRET-KEY-1... line: BACKUP_TEST_BACKUP_AGE_IDENTITY in the .env, and the password manager
Remove-Item backup-test.key
```

Then the bucket and its IAM user:

```bash
BUCKET=jsisques-homelab-service-backup
REGION=eu-south-2

aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" \
  --create-bucket-configuration LocationConstraint="$REGION"
aws s3api put-public-access-block --bucket "$BUCKET" \
  --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$BUCKET" \
  --versioning-configuration Status=Enabled
aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" \
  --lifecycle-configuration file://storage/backup-bucket/lifecycle.json

aws iam create-user --user-name homelab-service-backup
aws iam put-user-policy --user-name homelab-service-backup --policy-name service-backup \
  --policy-document file://storage/backup-bucket/iam-policy.json
aws iam create-access-key --user-name homelab-service-backup  # SERVICE_BACKUP_AWS_ACCESS_KEY_ID and _SECRET_ACCESS_KEY in the .env
```

```powershell
$BUCKET = "jsisques-homelab-service-backup"
$REGION = "eu-south-2"

aws s3api create-bucket --bucket $BUCKET --region $REGION `
  --create-bucket-configuration LocationConstraint=$REGION
aws s3api put-public-access-block --bucket $BUCKET `
  --public-access-block-configuration "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
aws s3api put-bucket-versioning --bucket $BUCKET `
  --versioning-configuration Status=Enabled
aws s3api put-bucket-lifecycle-configuration --bucket $BUCKET `
  --lifecycle-configuration file://storage/backup-bucket/lifecycle.json

aws iam create-user --user-name homelab-service-backup
aws iam put-user-policy --user-name homelab-service-backup --policy-name service-backup `
  --policy-document file://storage/backup-bucket/iam-policy.json
aws iam create-access-key --user-name homelab-service-backup  # SERVICE_BACKUP_AWS_ACCESS_KEY_ID and _SECRET_ACCESS_KEY in the .env
```

### Before the first deploy

The release that adds the service backups needs, in the `.env` of the deploy agent and the laptop: `PBS_ENCRYPTION_KEY`, `PBS_SERVICE_BACKUP_PASSWORD` and the access key. `BACKUP_TEST_BACKUP_AGE_IDENTITY` goes only in the laptop's `.env` and the password manager: only a restore reads it, and the control LXC would hold it for nothing. And in Git, the recipient of `backup-test` and the server's fingerprint. The role stops the deploy of an LXC whose keys are empty or whose recipient is not set. While the fingerprint is empty, as before Proxmox Backup Server is installed, only the S3 copy runs, `ServiceBackupStale` fires for `copy="pbs"`, and `pbs.yaml` prints the fingerprint to set once the server answers.

### Restore

From any machine on the LAN with Docker. Each copy restores to a folder of the laptop; then copy it into the LXC with `pct push`, or with `scp` and `pct exec`. A deploy that recreates the LXC first gives an empty service, whose data the restore replaces: stop the service before copying.

From Proxmox Backup Server, with `PBS_SERVICE_BACKUP_PASSWORD` and `PBS_ENCRYPTION_KEY` in the environment:

```bash
docker run --rm -v "$PWD/restore:/restore" -e PBS_PASSWORD="$PBS_SERVICE_BACKUP_PASSWORD" -e PBS_ENCRYPTION_KEY \
  -e PBS_REPOSITORY=service-backup@pbs@192.168.0.211:nas \
  -e PBS_FINGERPRINT="$(sed -n 's/^service_backup_pbs_fingerprint: *//p' platform/roles/service_backup/defaults/main.yaml | tr -d '"')" \
  debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq curl ca-certificates jq >/dev/null
    curl -fsSLo /usr/share/keyrings/proxmox.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg
    echo "deb [signed-by=/usr/share/keyrings/proxmox.gpg] http://download.proxmox.com/debian/pbs-client trixie main" > /etc/apt/sources.list.d/pbs-client.list
    apt-get update -qq; apt-get install -y -qq proxmox-backup-client >/dev/null
    printf "%s" "$PBS_ENCRYPTION_KEY" | base64 -d > /tmp/key.json
    proxmox-backup-client snapshot list
    snapshot=$(proxmox-backup-client snapshot list --output-format json | jq -r "[.[] | select(.\"backup-id\" == \"backup-test\")] | max_by(.\"backup-time\") | \"host/backup-test/\(.\"backup-time\" | todate)\"")
    proxmox-backup-client restore "$snapshot" var-lib-backup-test.pxar /restore/var/lib/backup-test --keyfile /tmp/key.json'
```

From S3, signed in to the AWS CLI with an identity that can read the bucket, and `BACKUP_TEST_BACKUP_AGE_IDENTITY` in the environment:

```bash
aws s3 ls s3://jsisques-homelab-service-backup/backup-test/   # the newest is last
key=backup-test/<UTC date and time>.tar.age
mkdir -p restore
# Decrypted on this machine: the LXC never holds the identity
aws s3 cp "s3://jsisques-homelab-service-backup/$key" - |
  age --decrypt --identity <(printf '%s\n' "$BACKUP_TEST_BACKUP_AGE_IDENTITY") | tar --extract --directory restore
```

Either way, `restore/var/lib/backup-test/canary` holds the content [`backup_test`](../../platform/roles/backup_test/tasks/main.yaml) writes. The `Service backup` CI check runs both restores on every pull request that touches the backups ([repository.md](repository.md)).

### Check the service backup acceptance criteria

After the release that adds the service backups, from any machine on the LAN, signed in to the AWS CLI as the owner:

```bash
# Both copies of backup-test succeeded on the deploy, and their metrics reach Prometheus
curl -fsG http://192.168.0.202:9090/api/v1/query --data-urlencode 'query=time() - service_backup_last_success_timestamp_seconds' |
  jq -r '.data.result[] | "\(.metric.instance) \(.metric.copy) \(.value[1])"'   # backup-test pbs and s3, seconds, under 93600
curl -fs 'http://192.168.0.202:9090/api/v1/rules?type=alert' | jq -r '.data.groups[] | select(.name == "service-backup") | .rules[] | "\(.name) \(.health) \(.state)"'
# ServiceBackupStale ok inactive

# The copy on the server is encrypted, and owned by service-backup@pbs
ssh root@192.168.0.211 'ls /mnt/datastore/nas/datastore/host/backup-test/; cat /mnt/datastore/nas/datastore/host/backup-test/owner'   # one snapshot a day; service-backup@pbs
# The copy in S3 is age's
aws s3 ls s3://jsisques-homelab-service-backup/backup-test/
aws s3 cp s3://jsisques-homelab-service-backup/backup-test/<date>.tar.age - | head -c 21; echo   # age-encryption.org/v1

# The LXC cannot decrypt its own backups in S3: it holds no age identity
ssh root@192.168.0.200 'pct exec 214 -- grep -rls AGE-SECRET-KEY- /etc /opt /var/lib /usr/local /root; echo "found: $?"'   # found: 1
```

Then [restore](backups.md#restore) both copies and compare the canary.

## Check the acceptance criteria

After the release that holds this and the [installation](backups.md#install-proxmox-backup-server):

```bash
curl -ksSo /dev/null -w '%{http_code}\n' https://192.168.0.211:8007/   # 200
ssh root@192.168.0.211 'findmnt -no SOURCE,FSTYPE /mnt/datastore/nas; proxmox-backup-manager datastore list'
# 192.168.0.111:/pbs nfs4, and nas at /mnt/datastore/nas/datastore
ssh root@192.168.0.211 'proxmox-backup-manager prune-job list; proxmox-backup-manager verify-job list'
# daily: nas, 05:00, keep-daily 7, keep-weekly 4, keep-monthly 6; weekly: nas, sun 06:00
```

The share is not mounted by any PC: see [The NAS share](backups.md#the-nas-share).
