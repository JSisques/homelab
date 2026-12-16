# Storage

Proxmox Backup Server, the destination of the backups of service data ([ADR-0091](../decisions/0091-service-data-backups.md)), in the VM `pbs` of [`storage/vm.yaml`](../../storage/vm.yaml) ([ADR-0092](../decisions/0092-proxmox-backup-server-vm.md)). `rustfs` is not built.

| What | Where |
|------|-------|
| The VM | [`storage/vm.yaml`](../../storage/vm.yaml), created by OpenTofu ([platform](platform.md#define-a-vm)) |
| Its installation | [`storage/pbs/answer.toml.tpl`](../../storage/pbs/answer.toml.tpl) and [`storage/pbs/build-iso.sh`](../../storage/pbs/build-iso.sh), as the host's ([ADR-0015](../decisions/0015-automated-proxmox-host.md)) |
| Its configuration | [`storage/pbs/pbs.yaml`](../../storage/pbs/pbs.yaml), with the inventory [`storage/pbs/inventory.yaml`](../../storage/pbs/inventory.yaml): `root` with `PBS_ROOT_PASSWORD` from the `.env` |

## Proxmox Backup Server

| Setting | Value | Decided by |
|---------|-------|------------|
| Address | `192.168.0.211/24`, gateway and DNS `192.168.0.1`, set by the installer. The web interface is `https://192.168.0.211:8007/`, with a self-signed certificate | [ADR-0092](../decisions/0092-proxmox-backup-server-vm.md) |
| Disk | `ext4` on `sda`, the VM's only disk, the 32 GB system disk | |
| Root password | Only its SHA-512 crypt hash reaches the answer file and the ISO. Its own password, not the host's | [ADR-0006](../decisions/0006-secrets-management.md) |
| Repositories | `pbs-enterprise` disabled, `pbs-no-subscription` enabled. Package updates are installed on every deploy; the VM never reboots by itself | |
| Datastore | `nas`, in the folder `datastore` of the NAS share `pbs`, mounted over NFS at `/mnt/datastore/nas`. A folder inside the share, so while the share is not mounted the datastore is missing, and nothing is written to the VM's disk instead | [ADR-0092](../decisions/0092-proxmox-backup-server-vm.md) |
| Prune job | `daily`, every day at 05:00: keeps the last 7 daily, 4 weekly and 6 monthly backups | [ADR-0091](../decisions/0091-service-data-backups.md) |
| Garbage collection | Every day at 05:30, after the prune job, so pruned backups free their space | |
| Verify job | `weekly`, on Sunday at 06:00, outside the host's reboot window on Saturday at 04:00 ([ADR-0016](../decisions/0016-host-reboot-maintenance-window.md)) | [ADR-0091](../decisions/0091-service-data-backups.md) |
| Metrics and logs | Grafana Alloy, the same role as the host's, with `instance="pbs"`. Prometheus scrapes `192.168.0.211:12345`, and the blackbox exporter probes `https://192.168.0.211:8007/` as `Proxmox Backup Server`: a failed probe fires `ProbeFailed` ([monitoring](monitoring.md)) | [ADR-0091](../decisions/0091-service-data-backups.md) |

The jobs are read from Git: a job that is missing is created, and a setting that differs from [`pbs.yaml`](../../storage/pbs/pbs.yaml) is set back on the next deploy. A setting added by hand that the playbook does not name is left as is.

### `.env` keys

| Key | Value |
|-----|-------|
| `PBS_ROOT_PASSWORD` | Password of `root` in the VM. Also in the `.env` of the deploy agent, which runs `pbs.yaml` ([control](control.md)) |
| `PROXMOX_ROOT_EMAIL` | Email address of `root`, shared with the host |
| `PBS_ENCRYPTION_KEY` | The client-side encryption key of the backups, as base64 ([Encryption key](#encryption-key)) |

The script reads the `.env` as shell code, so a password with spaces, `$`, `&` or quotes goes in single quotes: `PBS_ROOT_PASSWORD='...'`.

## The NAS share

The datastore is in the share `pbs` of the NAS (QNAP TS-451D2, `192.168.0.111`), reached over NFS by the VM only. No PC mounts it, so ransomware on a PC cannot reach the backups ([ADR-0092](../decisions/0092-proxmox-backup-server-vm.md)). The share is set up once by hand in QTS, before the first deploy that reaches an installed VM:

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

2. Build the ISO in a Debian 13 container with the Proxmox repository, as for the host ([platform](platform.md#install-the-host)). It prints `The answer file was parsed successfully, no errors found!` and writes `storage/pbs/proxmox-backup-server_4.2-1-auto-from-iso.iso`:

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

6. Check it from the laptop: `https://192.168.0.211:8007/` shows the login page. Then configure it: the next deploy runs `pbs.yaml`, or run it now, as for the host ([platform](platform.md#proxmox-host-configuration)), with the [NAS share](#the-nas-share) ready:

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

The backups are encrypted by the client before they reach Proxmox Backup Server, with one key ([ADR-0091](../decisions/0091-service-data-backups.md)). The server never has it, so the NAS only holds encrypted chunks. Without the key no backup can be restored: it is kept in the `.env` as `PBS_ENCRYPTION_KEY`, and in the owner's password manager. The backup jobs that use it are [#286](https://github.com/JSisques/homelab/issues/286).

Create it once, on the laptop, without a passphrase (`--kdf none`), since the backup jobs run unattended. The command prints the base64 for the `.env`, then the paper key for the password manager:

```bash
docker run --rm -e DEBIAN_FRONTEND=noninteractive debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq curl ca-certificates >/dev/null; curl -fsSLo /usr/share/keyrings/proxmox-archive-keyring.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg; echo deb [signed-by=/usr/share/keyrings/proxmox-archive-keyring.gpg] http://download.proxmox.com/debian/pbs-client trixie main > /etc/apt/sources.list.d/pbs-client.list; apt-get update -qq; apt-get install -y -qq proxmox-backup-client >/dev/null; proxmox-backup-client key create --kdf none /tmp/pbs.key; echo; base64 -w0 /tmp/pbs.key; echo; echo; proxmox-backup-client key paperkey /tmp/pbs.key --output-format text'
```

```powershell
docker run --rm -e DEBIAN_FRONTEND=noninteractive debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq curl ca-certificates >/dev/null; curl -fsSLo /usr/share/keyrings/proxmox-archive-keyring.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg; echo deb [signed-by=/usr/share/keyrings/proxmox-archive-keyring.gpg] http://download.proxmox.com/debian/pbs-client trixie main > /etc/apt/sources.list.d/pbs-client.list; apt-get update -qq; apt-get install -y -qq proxmox-backup-client >/dev/null; proxmox-backup-client key create --kdf none /tmp/pbs.key; echo; base64 -w0 /tmp/pbs.key; echo; echo; proxmox-backup-client key paperkey /tmp/pbs.key --output-format text'
```

The key exists only in that container's output: copy the base64 line to `PBS_ENCRYPTION_KEY` in the `.env`, and the whole output to the password manager. `printf '%s' "$PBS_ENCRYPTION_KEY" | base64 -d > pbs.key` gives the key file back.

## Check the acceptance criteria

After the release that holds this and the [installation](#install-proxmox-backup-server):

```bash
curl -ksSo /dev/null -w '%{http_code}\n' https://192.168.0.211:8007/   # 200
ssh root@192.168.0.211 'findmnt -no SOURCE,FSTYPE /mnt/datastore/nas; proxmox-backup-manager datastore list'
# 192.168.0.111:/pbs nfs4, and nas at /mnt/datastore/nas/datastore
ssh root@192.168.0.211 'proxmox-backup-manager prune-job list; proxmox-backup-manager verify-job list'
# daily: nas, 05:00, keep-daily 7, keep-weekly 4, keep-monthly 6; weekly: nas, sun 06:00
```

The share is not mounted by any PC: see [The NAS share](#the-nas-share).
