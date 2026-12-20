# Platform

The ground every domain stands on ([ADR-0017](../decisions/0017-platform-includes-the-host.md)). This document covers what is built so far.

## Proxmox host installation

The host is installed unattended from a USB stick: the Proxmox VE ISO with an `answer.toml` embedded by `proxmox-auto-install-assistant prepare-iso` ([ADR-0015](../decisions/0015-automated-proxmox-host.md)).

| File | Contents |
|------|----------|
| [`platform/host/answer.toml.tpl`](../../platform/host/answer.toml.tpl) | The answer file, with `@...@` placeholders for the values in the `.env` |
| [`platform/host/build-iso.sh`](../../platform/host/build-iso.sh) | Renders `platform/host/answer.toml`, validates it with `validate-answer` and builds the ISO. The rendered file is gitignored |

| Setting | Value | Decided by |
|---------|-------|------------|
| Proxmox VE | `9.3-1`, the latest ISO on 2026-11-29. Not tracked by Renovate: a newer ISO means changing the version and checksum in this document | |
| FQDN | `pve.home.arpa`. `home.arpa` is reserved for home networks (RFC 8375); services are named under `homelab.jsisques.net` ([ADR-0056](../decisions/0056-internal-domain-and-tls.md)) | Owner, 2026-11-29 |
| Locale | Keyboard `es`, country `es`, time zone `Europe/Madrid` | Owner, 2026-11-29 |
| Network | `192.168.0.200/24`, gateway and DNS `192.168.0.1`, on the network card whose MAC address is `PROXMOX_NIC_MAC` | [ADR-0022](../decisions/0022-ip-addressing-plan.md) |
| Disk | `ext4` on LVM-thin, on the disk whose serial (`ID_SERIAL_SHORT`) is `PROXMOX_DISK_SERIAL`. No other disk can match, so no other disk is wiped | Owner, 2026-11-29 |
| Root password | Only its SHA-512 crypt hash (`root-password-hashed`) reaches the answer file and the ISO | [ADR-0006](../decisions/0006-secrets-management.md) |
| After installing | The server powers off (`reboot-mode = "power-off"`), so it cannot boot the USB stick again and start a second installation | |

### `.env` keys

| Key | Value |
|-----|-------|
| `PROXMOX_ROOT_PASSWORD` | Password of `root` on the host |
| `PROXMOX_ROOT_EMAIL` | Email address of `root`, for Proxmox notifications |
| `PROXMOX_DISK_SERIAL` | Serial of the disk to install on, as read below |
| `PROXMOX_NIC_MAC` | MAC address of the wired network card, as `aa:bb:cc:dd:ee:ff` |

The script reads the `.env` as shell code, so a password with spaces, `$`, `&` or quotes goes in single quotes: `PROXMOX_ROOT_PASSWORD='...'`.

The serial and the MAC address identify the hardware rather than being secrets; they are kept in the `.env` so the public repository does not publish them.

### Install the host

From an empty disk to an installed host. Every command on the laptop is given for bash, then for PowerShell, from the repository root, with Docker running.

1. Read the disk serial and MAC address once, from any Linux running on the server (the Proxmox ISO's debug shell, or a Debian live USB), and copy them to the `.env`:

   ```bash
   lsblk -dno NAME,SIZE,MODEL                                         # find the disk, for example nvme0n1
   udevadm info --query=property --name=/dev/nvme0n1 | grep ID_SERIAL_SHORT
   ip -br link                                                        # MAC address of the wired card
   ```

2. Download the ISO into `platform/host/`, where `*.iso` is gitignored, and check its checksum:

   ```bash
   curl -fLo platform/host/proxmox-ve_9.3-1.iso https://enterprise.proxmox.com/iso/proxmox-ve_9.3-1.iso
   echo "cc4fc97b9ac3a5712ad5b665195753571923a18e11f5c2ebb113fdc29a50bd36  platform/host/proxmox-ve_9.3-1.iso" | sha256sum -c
   ```

   ```powershell
   curl.exe -fLo platform/host/proxmox-ve_9.3-1.iso https://enterprise.proxmox.com/iso/proxmox-ve_9.3-1.iso
   (Get-FileHash platform/host/proxmox-ve_9.3-1.iso -Algorithm SHA256).Hash -eq "CC4FC97B9AC3A5712AD5B665195753571923A18E11F5C2EBB113FDC29A50BD36"  # True
   ```

3. Build the ISO in a Debian 13 container with the Proxmox repository, the only place `proxmox-auto-install-assistant` is packaged. It prints `The answer file was parsed successfully, no errors found!` and writes `platform/host/proxmox-ve_9.3-1-auto-from-iso.iso`:

   ```bash
   docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "$PWD:/repo" -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq curl ca-certificates; curl -fsSLo /usr/share/keyrings/proxmox-archive-keyring.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg; echo deb [signed-by=/usr/share/keyrings/proxmox-archive-keyring.gpg] http://download.proxmox.com/debian/pve trixie pve-no-subscription > /etc/apt/sources.list.d/pve.list; apt-get update -qq; apt-get install -y -qq proxmox-auto-install-assistant xorriso openssl; platform/host/build-iso.sh platform/host/proxmox-ve_9.3-1.iso'
   ```

   ```powershell
   docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "${PWD}:/repo" -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq curl ca-certificates; curl -fsSLo /usr/share/keyrings/proxmox-archive-keyring.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg; echo deb [signed-by=/usr/share/keyrings/proxmox-archive-keyring.gpg] http://download.proxmox.com/debian/pve trixie pve-no-subscription > /etc/apt/sources.list.d/pve.list; apt-get update -qq; apt-get install -y -qq proxmox-auto-install-assistant xorriso openssl; platform/host/build-iso.sh platform/host/proxmox-ve_9.3-1.iso'
   ```

4. Write the ISO to a USB stick. This erases the stick; check the device name with `lsblk` first.

   ```bash
   sudo dd if=platform/host/proxmox-ve_9.3-1-auto-from-iso.iso of=/dev/sdX bs=4M conv=fsync status=progress
   ```

   Windows has no built-in command for raw images. With [Rufus](https://rufus.ie/): select the stick and the `-auto-from-iso.iso` file, press **Start**, and answer **Write in DD Image mode** when asked.

5. Boot the server from the stick. The **Automated Installation** entry starts by itself after 10 seconds, and the server powers off when the installation ends.

6. Remove the stick, power the server on, and check the host from the laptop:

   ```bash
   ssh root@192.168.0.200 pveversion   # pve-manager/9.3...
   ```

   The web interface is at `https://192.168.0.200:8006/`, with a self-signed certificate.

The ISO holds the root password hash: delete it, and `platform/host/answer.toml`, once the host is installed. On a Linux laptop both are owned by `root`, since the container runs as `root`:

```bash
sudo rm platform/host/proxmox-ve_9.3-1-auto-from-iso.iso platform/host/answer.toml
```

```powershell
Remove-Item platform/host/proxmox-ve_9.3-1-auto-from-iso.iso, platform/host/answer.toml
```

## Proxmox host configuration

Ansible configures the installed host instead of the community `post-pve-install` script ([ADR-0015](../decisions/0015-automated-proxmox-host.md)). No step asks a question, and a second run reports no changes.

| File | Contents |
|------|----------|
| [`platform/host/host.yaml`](../../platform/host/host.yaml) | The playbook |
| [`platform/host/inventory.yaml`](../../platform/host/inventory.yaml) | The host, reached as `root` with `PROXMOX_ROOT_PASSWORD` from the `.env` |
| [`platform/host/files/remove-subscription-notice.sh`](../../platform/host/files/remove-subscription-notice.sh) | Removes the subscription notice from the web and mobile interfaces |
| [`platform/host/files/maintenance-reboot.sh`](../../platform/host/files/maintenance-reboot.sh) and its units | The [host reboot window](#host-reboot-window) |

| Change | How |
|--------|-----|
| Enterprise repositories disabled | `pve-enterprise.sources` and `ceph.sources` get `Enabled: false`. Without a subscription, `apt update` fails on them with `401 Unauthorized` |
| No-subscription repository enabled | `proxmox.sources`, with `pve-no-subscription` for Debian `trixie` |
| Subscription notice removed | The script is installed as `/usr/local/bin/remove-subscription-notice` and runs after every package change, through `/etc/apt/apt.conf.d/no-subscription-notice`, since an upgrade of the interface packages restores the notice. Reload the browser page without its cache to see the change |
| Package updates | `apt dist-upgrade`, keeping the current configuration files. The host never reboots here, only in the [maintenance window](#host-reboot-window) ([ADR-0016](../decisions/0016-host-reboot-maintenance-window.md)) |
| Grafana Alloy | The [Alloy role](#grafana-alloy), the same as every LXC: the host's system metrics on `http://192.168.0.200:12345/api/v0/component/prometheus.exporter.unix.system/metrics`, and its own textfile directory. The base role is not used, since it also installs Docker and is written for LXC ([ADR-0048](../decisions/0048-alloy-on-the-host-serves-host-reboot-required.md)). The run fails unless the endpoint serves system metrics |
| Reboot window | The script and timers of the [host reboot window](#host-reboot-window). Only the timers are started. The `host.prom` that ADR-0046 wrote in CT `201` is removed, when CT `201` is running |
| NAS mounted | The SMB share `homelab` on `192.168.0.111` ([ADR-0022](../decisions/0022-ip-addressing-plan.md)) is added as the Proxmox storage `nas`, with content `backup`. Proxmox mounts it at `/mnt/pve/nas` and mounts it again after every boot. The password is kept in `/etc/pve/priv/storage/nas.pw`, readable only by `root`, and never in the repository |
| LXC template downloaded | `debian-13-standard_13.6-1_amd64.tar.zst` ([ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md)) is downloaded to the `local` storage with `pveam`, which checks it against the signed Proxmox index. It runs only while the template is missing. See [LXC base module](#lxc-base-module) |
| WireGuard module loaded | `/etc/modules-load.d/wireguard.conf` loads the `wireguard` kernel module at every boot, and the run loads it now if it is not loaded yet: the `wireguard` LXC needs it and, unprivileged, cannot load it itself ([WireGuard](network.md#wireguard), [ADR-0083](../decisions/0083-admin-wireguard-vpn-configured-from-git.md)) |
| Datacenter firewall on | `pvesh set /cluster/firewall/options --enable 1 --policy_in ACCEPT --policy_out ACCEPT`, and the host's own firewall off, with `pvesh set /nodes/pve/firewall/options --enable 0`, each only when it differs. Only an LXC that declares a [firewall](#firewall) is filtered ([ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md)) |

### `.env` keys

| Key | Value |
|-----|-------|
| `NAS_USERNAME`, `NAS_PASSWORD` | SMB user of the `homelab` share. The run stops before any change if either is empty |

The storage is only added when it does not exist yet, so changing `NAS_PASSWORD` later does not reach the host. Apply a new password on the host, as `root`:

```bash
pvesm set nas --password   # asks for the new password
```

### Configure the host

Run after [Install the host](#install-the-host), and again whenever the playbook changes, from the repository root, with Docker running. It runs in a Debian 13 container, since Ansible does not run on Windows. The `homelab-ssh` volume keeps the host key between runs: the first run records it, and a later run fails if it changes.

```bash
docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "$PWD:/repo" -v homelab-ssh:/root/.ssh -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq ansible-core sshpass; set -a; . ./.env; set +a; ansible-playbook -i platform/host/inventory.yaml platform/host/host.yaml'
```

```powershell
docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "${PWD}:/repo" -v homelab-ssh:/root/.ssh -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq ansible-core sshpass; set -a; . ./.env; set +a; ansible-playbook -i platform/host/inventory.yaml platform/host/host.yaml'
```

The run ends with a `PLAY RECAP` line for `pve`. Running it a second time shows `changed=0`.

Check that the NAS is mounted, and still mounted after a reboot in the maintenance window:

```bash
ssh root@192.168.0.200 'pvesm status --storage nas; findmnt /mnt/pve/nas'   # status "active", and a cifs mount of //192.168.0.111/homelab
```

If the host is reinstalled, its host key changes and the run fails with `REMOTE HOST IDENTIFICATION HAS CHANGED`. Forget the old key, then run it again:

```bash
docker volume rm homelab-ssh
```

## Host reboot window

The host installs updates without rebooting, and reboots only on **Saturday at 04:00**, only if an update requires it, and never while a deploy runs ([ADR-0016](../decisions/0016-host-reboot-maintenance-window.md), [ADR-0046](../decisions/0046-reboot-window-runs-on-the-host-and-pauses-the-agent.md), [ADR-0048](../decisions/0048-alloy-on-the-host-serves-host-reboot-required.md)). [Configure the host](#configure-the-host) installs it, and the deploy agent keeps it up to date with every release that changes it.

| File on the host | From | Contents |
|------------------|------|----------|
| `/usr/local/sbin/maintenance-reboot` | [`maintenance-reboot.sh`](../../platform/host/files/maintenance-reboot.sh) | `maintenance-reboot metric` publishes the metric; `maintenance-reboot reboot` publishes it, then runs the window |
| `maintenance-reboot.timer`, `.service` | [`platform/host/files/`](../../platform/host/files/) | `OnCalendar=Sat *-*-* 04:00:00`, host time, `Europe/Madrid`. A window missed while the host was off is not caught up |
| `host-reboot-required.timer`, `.service` | [`platform/host/files/`](../../platform/host/files/) | `OnCalendar=*:0/15`: the metric every 15 minutes |

| Rule | Value |
|------|-------|
| Reboot required | While `/run/reboot-required` exists. Proxmox writes it after installing a kernel other than the running one, and names the package in `/run/reboot-required.pkgs`. `/run` is emptied at every boot. Other packages never set it |
| Metric | `host_reboot_required`, `1` or `0`, in `host.prom` in the [textfile directory](#grafana-alloy) of the host's own Alloy, served on `192.168.0.200:12345`. It does not depend on CT `201`, and keeps updating while it is stopped |
| Deploy running | The [deploy lock](control.md#deploy-lock) exists, or the `ActiveState` of `deploy-agent.service` is anything but `inactive` or `failed`, in CT `201`. A oneshot run is `activating`, not `active`, while it runs, which is why `systemctl is-active` is not used. `deploy-agent.timer` is stopped before the check, so no deploy can start before the reboot; the timer fires at 04:00 too, so a run started at that instant counts as running |

```mermaid
flowchart TD
  A["Saturday 04:00"] --> B{"/run/reboot-required?"}
  B -- "no" --> N["No reboot"]
  B -- "yes" --> C{"CT 201 running?"}
  C -- "no" --> R["Reboot"]
  C -- "yes" --> D["Stop deploy-agent.timer"]
  D --> E{"Deploy lock, or<br/>deploy-agent.service running?"}
  E -- "no" --> R
  E -- "yes" --> F["Start the timer again<br/>no reboot until next Saturday"]
```

| Situation | Journal of `maintenance-reboot.service` | Exit status |
|-----------|----------------------------------------|-------------|
| No reboot required | `maintenance-reboot: no reboot required` | `0` |
| A deploy runs | `maintenance-reboot: reboot required but skipped: a deploy is running (locked); next window next Saturday`, or `(running)` before the run takes the lock | `0` |
| Required, no deploy | `maintenance-reboot: rebooting: proxmox-kernel-7.0.15-1-pve`, then the host reboots. `deploy-agent.timer` starts again with CT `201` | `0` |
| CT `201` cannot be read, or the timer cannot be stopped, or the lock cannot be checked | `maintenance-reboot: reboot required but not done: <reason>`. No reboot, and the timer is started again | `1` |
| `host.prom` cannot be written, for example when the textfile directory is missing | The shell's own error, such as `cannot create /var/lib/alloy/textfile/.host.prom.tmp: Directory nonexistent`, then `maintenance-reboot: cannot write /var/lib/alloy/textfile/host.prom`. In the window, the reboot decision goes on | `1` for `metric` |

### Check the acceptance criteria

On the host, as `root`. The timers, and the metric:

```bash
systemctl list-timers maintenance-reboot.timer host-reboot-required.timer   # NEXT: Sat ... 04:00:00, and the next quarter hour
systemctl start host-reboot-required.service
curl -fs http://192.168.0.200:12345/api/v0/component/prometheus.exporter.unix.system/metrics | grep '^host_reboot_required'   # 0, or 1 after a kernel update
pct exec 201 -- ls /var/lib/alloy/textfile   # deploy.prom only: no host.prom in the control LXC
```

No reboot when none is required. Run the window now, only if `/run/reboot-required` is absent; it prints `no reboot required`:

```bash
test -e /run/reboot-required && echo "a reboot is required: not running the window" || {
  systemctl start maintenance-reboot.service; journalctl -u maintenance-reboot.service -n 1 -o cat; }
```

No reboot while the deploy lock is held, without rebooting even if the logic is wrong: run the script with a flag and a lock of its own, and a `systemctl` that only prints. It prints `skipped: a deploy is running (locked)`, never `fake reboot`:

```bash
dir=$(mktemp -d); touch "$dir/reboot-required"
printf '#!/bin/sh\necho "fake $*"\n' > "$dir/systemctl"; chmod +x "$dir/systemctl"
pct exec 201 -- sh -c 'echo test > /tmp/deploy.lock'
PATH="$dir:$PATH" REBOOT_REQUIRED_FILE="$dir/reboot-required" DEPLOY_LOCK=/tmp/deploy.lock /usr/local/sbin/maintenance-reboot reboot
pct exec 201 -- rm /tmp/deploy.lock; rm -r "$dir"
pct exec 201 -- systemctl is-active deploy-agent.timer   # active: started again
systemctl start host-reboot-required.service             # the metric back to the real flag
```

The tests run the script with `pct` and `systemctl` replaced by fakes, in [`control/agent/tests/test_maintenance_reboot.py`](../../control/agent/tests/test_maintenance_reboot.py), as part of the `Python` CI check.

## Proxmox host network bridge

The bridge `vmbr0` is defined in [`platform/host/templates/interfaces.j2`](../../platform/host/templates/interfaces.j2) and written to `/etc/network/interfaces` by [`platform/host/network.yaml`](../../platform/host/network.yaml).

| Setting | Value | Decided by |
|---------|-------|------------|
| Bridge | `vmbr0`, `192.168.0.200/24`, gateway `192.168.0.1`, STP off, forward delay `0`, the same values the installer writes | [ADR-0022](../decisions/0022-ip-addressing-plan.md) |
| Bridge port | The network card whose MAC address is `PROXMOX_NIC_MAC`, the key the ISO already uses. The run stops before any change unless exactly one physical card has it | |
| Who applies it | The owner, by hand, with console access. Changing the bridge cuts the network of the host and of every LXC, the deploy agent included, so `network.yaml` is not part of `host.yaml` | [ADR-0015](../decisions/0015-automated-proxmox-host.md) |

The file is owned by the repository: a bridge change made in the web interface (**System > Network**) is overwritten by the next run. The web interface keeps unapplied changes in `/etc/network/interfaces.new` and applies them at the next boot, so the run stops before any change while that file exists. A change to `interfaces.j2` is a breaking change, `feat!:` ([ADR-0008](../decisions/0008-release-versioning.md)).

### Apply a bridge change

Run it after [Configure the host](#configure-the-host) the first time, and again after every change to `interfaces.j2`. The first run only rewrites the installer's file with the same settings.

1. Stand at the server with a screen and keyboard, logged in as `root` on its console, before touching the network.

2. On the laptop, show the change without applying it. The diff must contain only the intended change:

   ```bash
   docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "$PWD:/repo" -v homelab-ssh:/root/.ssh -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq ansible-core sshpass; set -a; . ./.env; set +a; ansible-playbook -i platform/host/inventory.yaml platform/host/network.yaml --check --diff'
   ```

   ```powershell
   docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "${PWD}:/repo" -v homelab-ssh:/root/.ssh -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq ansible-core sshpass; set -a; . ./.env; set +a; ansible-playbook -i platform/host/inventory.yaml platform/host/network.yaml --check --diff'
   ```

3. Apply it: the same command without `--check --diff`. The file is parsed with `ifquery` before it replaces the old one, which catches a broken file but not a wrong value such as an invalid address; the diff in step 2 is the check for those. The old file is kept as `/etc/network/interfaces.<pid>.<date>@<time>~`, and `ifreload --all` applies the new one.

4. Check the host from the laptop, and from the console if the laptop cannot reach it:

   ```bash
   ssh root@192.168.0.200 'ip -br addr show vmbr0; ip route show default'   # vmbr0 UP with 192.168.0.200/24; default via 192.168.0.1 dev vmbr0
   ```

   ```bash
   ping -c 3 192.168.0.1   # on the console
   ```

5. Run step 3 again: it shows `changed=0`.

If the host is not reachable after step 3, restore the previous file from the console and apply it:

```bash
ls -t /etc/network/interfaces.*~ | head -n 1                                 # the newest backup
cp "$(ls -t /etc/network/interfaces.*~ | head -n 1)" /etc/network/interfaces
ifreload --all
```

Then revert the change in the repository, so the next run does not write it again.

## OpenTofu foundation

One root module and one state for the whole homelab ([ADR-0026](../decisions/0026-single-opentofu-state.md)), at the repository root ([ADR-0036](../decisions/0036-opentofu-root-module-at-repository-root.md)).

| File | Contents |
|------|----------|
| [`versions.tf`](../../versions.tf) | OpenTofu and provider versions, the S3 backend, and state encryption |
| [`providers.tf`](../../providers.tf) | The `bpg/proxmox` and `tailscale/tailscale` providers |
| [`.terraform.lock.hcl`](../../.terraform.lock.hcl) | Provider hashes for Linux, macOS and Windows |
| [`platform/state-bucket/iam-policy.json`](../../platform/state-bucket/iam-policy.json) | The only permissions of the state bucket's IAM user. It cannot delete the state object: OpenTofu deletes it only when a workspace is deleted, and the homelab uses only the default workspace |

| Setting | Value | Decided by |
|---------|-------|------------|
| Provider | `bpg/proxmox`, exactly `0.124.0`, the latest release on 2026-11-29 | [ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md) |
| OpenTofu | `1.10.0` or later; CI uses `1.13.10` | [ADR-0018](../decisions/0018-state-bucket-on-aws-s3.md) |
| State | `s3://jsisques-homelab-tofu-state/homelab.tfstate`, region `eu-south-2` | [ADR-0018](../decisions/0018-state-bucket-on-aws-s3.md) |
| Lock | `use_lockfile = true`: a `homelab.tfstate.tflock` object next to the state | [ADR-0018](../decisions/0018-state-bucket-on-aws-s3.md) |
| Encryption | `pbkdf2` key provider and `aes_gcm` method, enforced for the state and saved plans | [ADR-0007](../decisions/0007-encrypted-remote-state.md) |
| Proxmox API | `https://192.168.0.200:8006/`, self-signed certificate accepted (`insecure = true`). Certificates for service names come with the `network` domain ([ADR-0056](../decisions/0056-internal-domain-and-tls.md)); the host keeps its self-signed one | [ADR-0022](../decisions/0022-ip-addressing-plan.md) |
| Tailscale API | The `tailscale/tailscale` provider, exactly `0.30.0`, pinned like `bpg/proxmox`. It authenticates with the OAuth client of `TAILSCALE_OAUTH_CLIENT_ID` and `TAILSCALE_OAUTH_CLIENT_SECRET`, and manages the tailnet policy and the split DNS ([network.md](network.md#tailscale)) | [ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md), [ADR-0082](../decisions/0082-tailscale-subnet-router-in-userspace-networking.md) |

### `.env` keys

Listed, with empty values, in [`.env.example`](../../.env.example) ([ADR-0006](../decisions/0006-secrets-management.md)).

| Key | Value |
|-----|-------|
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Access key of the `homelab-opentofu` IAM user |
| `TF_ENCRYPTION` | `'key_provider "pbkdf2" "state" { passphrase = "<passphrase>" }'`, single quotes included. The passphrase needs at least 16 characters; generate it with `openssl rand -base64 32`, or in PowerShell with `$b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b)` |
| `PROXMOX_VE_API_TOKEN` | `opentofu@pve!homelab=<secret>` |
| `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET` | The ID and secret of the Tailscale OAuth client the owner creates once ([network.md](network.md#tailscale)) |

Losing the passphrase makes the state unreadable; it is backed up with the rest of the `.env`.

### Create the state bucket

Done once, from the owner's laptop, with an AWS profile that can create buckets and IAM users ([ADR-0026](../decisions/0026-single-opentofu-state.md)). Bucket names are global: if the name is taken, change it in `versions.tf`, `iam-policy.json` and this document. Run it from the repository root, since the policy path is relative.

Every command on the laptop is given for bash, then for PowerShell.

Sign in to the AWS CLI first, with an identity that can create buckets and IAM users, never with the `homelab-opentofu` access key. `aws login` opens the browser and uses the AWS console sign-in; `aws sts get-caller-identity` shows who you are signed in as.

`eu-south-2` is an opt-in Region, disabled on a new AWS account. While it is disabled, `create-bucket` fails with `InvalidToken: The provided token is malformed or otherwise invalid`. Check its status first, and enable it only when it reports `DISABLED`; enabling takes a few minutes.

```bash
BUCKET=jsisques-homelab-tofu-state
REGION=eu-south-2

aws account get-region-opt-status --region-name "$REGION"
aws account enable-region --region-name "$REGION"          # only if it was DISABLED
aws account get-region-opt-status --region-name "$REGION"  # repeat until "ENABLED"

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

aws account get-region-opt-status --region-name $REGION
aws account enable-region --region-name $REGION          # only if it was DISABLED
aws account get-region-opt-status --region-name $REGION  # repeat until "ENABLED"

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

Done once on the Proxmox host, as `root`. The role grants only what creating and running LXC containers and VMs needs. A later change that needs more privileges adds them here, in the same pull request.

```bash
pveum role add HomelabOpenTofu -privs "Datastore.AllocateSpace,Datastore.AllocateTemplate,Datastore.Audit,SDN.Audit,SDN.Use,Sys.Audit,VM.Allocate,VM.Audit,VM.Config.CPU,VM.Config.Disk,VM.Config.HWType,VM.Config.Memory,VM.Config.Network,VM.Config.Options,VM.PowerMgmt"
pveum user add opentofu@pve --comment "OpenTofu, homelab repository"
pveum aclmod / -user opentofu@pve -role HomelabOpenTofu
# privsep 0: the token has exactly the user's privileges, and the user has only the role
pveum user token add opentofu@pve homelab --privsep 0  # copy the secret to the .env
```

`VM.Config.HWType` came with the first VM ([VM base module](#vm-base-module)): creating a VM sets its SCSI controller, ACPI and tablet device, which Proxmox allows only with it. A role created before needs it once, before the first `tofu apply` that creates a VM:

```bash
pveum role modify HomelabOpenTofu -privs VM.Config.HWType -append 1
pveum role list --output-format json | jq -r '.[] | select(.roleid == "HomelabOpenTofu") | .privs'  # includes VM.Config.HWType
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

## LXC base module

Every LXC is defined in its domain's `<domain>/lxc.yaml` and created, empty, by OpenTofu ([ADR-0025](../decisions/0025-lxc-definitions-in-domain-inventories.md)). What runs inside it is configured by Ansible.

| File | Contents |
|------|----------|
| [`lxc.tf`](../../lxc.tf) | Reads every inventory and creates one container per LXC, as `module.lxc["<name>"]` |
| [`platform/lxc-inventory/main.tf`](../../platform/lxc-inventory/main.tf) | Collects every `*/lxc.yaml` with `fileset` and `yamldecode`, and stops the plan if an inventory breaks the rules below |
| [`platform/lxc/main.tf`](../../platform/lxc/main.tf) | The base module: one container |
| [`platform/lxc/tests/`](../../platform/lxc/tests/) | `tofu test` files and the fixture inventories they read. The fixtures are one folder deeper than a domain, so the root module never reads them. A refused fixture's run asserts which check refused it, through the inventory module's `problems` output |

### Define an LXC

```yaml
# <domain>/lxc.yaml
all:
  hosts:
    monitoring:
      vmid: 205
      ip: 192.168.0.205
      cores: 2
      memory: 4096   # MiB
      disk: 32       # GB, optional: 8 when unset
      secrets:       # optional: the .env keys this LXC receives
        - MONITORING_GRAFANA_PASSWORD
      firewall:      # optional: the Proxmox firewall, see Firewall
        inbound:
          - source: 192.168.0.0/24
            port: 3000
            comment: Grafana from the LAN
```

OpenTofu builds the container from the first five keys and `firewall`; all but `disk` and `firewall` are required, and any other host variable is for Ansible. `secrets` is only checked here; Ansible delivers it ([Secrets of an LXC](#secrets-of-an-lxc)). Every plan, and the `OpenTofu` CI check, fails when:

- a required key is missing, or `disk` is not a whole number of GB;
- `secrets` is not a list of `.env` key names, or names a key that is not in [`.env.example`](../../.env.example) as a `KEY=` line ([ADR-0034](../decisions/0034-per-lxc-secrets.md));
- a name is used in two files, or an IP address or VMID is used twice, in one file or across files, `vm.yaml` files included ([VM base module](#vm-base-module)). A name repeated in one file is not refused: YAML keeps only its last entry, and the earlier one is silently dropped;
- an address is outside `192.168.0.201` – `192.168.0.250` ([ADR-0022](../decisions/0022-ip-addressing-plan.md));
- the VMID is not the last octet of the address;
- `firewall` is not the shape below, a rule's address is not an IPv4 address or network, or its port is not a number from 1 to 65535.

### Firewall

An LXC that sets `firewall` in its `lxc.yaml` goes through the Proxmox firewall, written by OpenTofu with the LXC base module ([ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md)). Its rules are applied on the host, where root in the container cannot change them. Every rule is TCP, and replies to an accepted connection are always let through.

| Key | Rule | When unset |
|-----|------|------------|
| `firewall.inbound` | `{source, port, comment}`: accepted from that address or network | Nothing inbound |
| `firewall.outbound` | `{dest, port, comment}`: accepted to that address or network. Everything else outbound is dropped, DNS included | Everything outbound is accepted |

Without declaring them, every LXC with a firewall accepts the monitoring paths: Prometheus scraping Alloy on `12345` from `192.168.0.202`, and, when `outbound` is set, Alloy pushing to Loki on `192.168.0.202:3100`. The IP and MAC filters are on, so the container cannot use another address; DHCP, router advertisements and IPv6 neighbour discovery are off. Drops are not logged.

| LXC | Inbound | Outbound |
|-----|---------|----------|
| [`engram`](ai.md#engram-lxc) | `443` from the LAN | Open |
| [`smith`](ai.md#smith-lxc) | Nothing | The egress proxy and Engram Cloud |
| [`hermes`](ai.md#hermes-lxc) | Nothing | The egress proxy and Proxmox Backup Server |

A container's firewall works only while the datacenter firewall is on. `root` turns it on in [Configure the host](#configure-the-host), with every datacenter policy at `ACCEPT` and the host's own firewall off, so the host and every LXC without `firewall` keep their traffic. The OpenTofu token needs only `VM.Config.Network`, already in its role, for the rest.

Turning a firewall on or off for an existing LXC reboots it once: `bpg/proxmox` reboots a container after any change to its interface.

### Container settings

| Setting | Value | Decided by |
|---------|-------|------------|
| Template | `local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst`, the latest Debian 13 template on 2026-11-29, downloaded by [Configure the host](#configure-the-host) | [ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md) |
| Network | `eth0` on `vmbr0`, the address from `lxc.yaml` with `/24`, gateway `192.168.0.1`. Through the Proxmox firewall only when `lxc.yaml` sets `firewall` ([Firewall](#firewall)) | [ADR-0022](../decisions/0022-ip-addressing-plan.md), [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md) |
| Disk | `disk` GB from `lxc.yaml`, 8 when unset, on `local-lvm`. A larger value grows the disk in place. A smaller one is also planned in place, but Proxmox cannot shrink a disk, so the deploy agent refuses the plan and marks the release as failed ([ADR-0051](../decisions/0051-plan-guard-refuses-a-disk-shrink.md)) | |
| Privileges | Unprivileged | |
| Features | `nesting`, which Docker needs in an unprivileged container. The only feature flag a token other than `root@pam` may set, and only through `VM.Allocate` | |
| Start | Started when created, and at every host boot | |
| CPU, memory | `cores` and `memory` from `lxc.yaml`, changed in place | |
| Tags | `lxc` and the domain, the folder of its `lxc.yaml`; nothing to set by hand. The Proxmox UI shows them next to the container and can sort and filter by them. Changed in place. A VM gets `vm` and its domain ([VM base module](#vm-base-module)) | Owner, 2026-11-29 |

The template is not tracked by Renovate. A newer one means changing its file name in `platform/lxc/main.tf` and in `platform/host/host.yaml`, then running [Configure the host](#configure-the-host) before `tofu apply`. Only new containers use it: OpenTofu ignores a template change on an existing container, which would otherwise recreate it, and apt upgrades it in place.

A change that recreates a container is shown by the plan as `must be replaced`: changing its VMID, its disk storage or `unprivileged`.

A container created before `nesting` was added gets it as an in-place change, but on an update `bpg/proxmox` sends every feature flag, which Proxmox allows only for `root@pam`, so `tofu apply` fails with `changing feature flags (except nesting) is only allowed for root@pam`. Set the flag on the host once, as `root`; the next plan then shows no change:

```bash
ssh root@192.168.0.200 'pct set 2NN --features nesting=1 && pct reboot 2NN'
```

### Check the acceptance criteria

Run with a container defined in some `<domain>/lxc.yaml`, after [Configure the host](#configure-the-host) and [Initialise](#initialise), with the `.env` loaded. `<name>` is its key in `lxc.yaml` and `2NN` its VMID.

```bash
tofu apply
ssh root@192.168.0.200 'pct list; pct config 2NN'   # CT 2NN, hostname <name>, net0 with ip=192.168.0.2NN/24

# Change its memory in lxc.yaml, then:
tofu plan    # module.lxc["<name>"] ... will be updated in-place; no "must be replaced"
tofu apply
ssh root@192.168.0.200 'pct config 2NN | grep memory'   # the new value, same container

# Raise its disk in lxc.yaml, then:
tofu plan    # disk { size = <old> -> <new> } ... 0 to destroy
tofu apply
ssh root@192.168.0.200 'pct config 2NN | grep rootfs'   # size=<new>G, same container
```

The CI test runs the same rules locally:

```bash
tofu init -backend=false -input=false -lockfile=readonly -test-directory=platform/lxc/tests
tofu test -test-directory=platform/lxc/tests
```

## VM base module

A VM is defined in its domain's `<domain>/vm.yaml`, in the shape of an `lxc.yaml`, and created, empty, by OpenTofu ([ADR-0092](../decisions/0092-proxmox-backup-server-vm.md)). The [catalog](../domains.md) says which services need a VM. What runs inside it is installed from its ISO and configured by Ansible, as each VM's domain documents.

| File | Contents |
|------|----------|
| [`vm.tf`](../../vm.tf) | Creates one VM per entry of every `vm.yaml`, as `module.vm["<name>"]` |
| [`platform/lxc-inventory/main.tf`](../../platform/lxc-inventory/main.tf) | Also collects every `*/vm.yaml`, and checks it with every `lxc.yaml` |
| [`platform/vm/main.tf`](../../platform/vm/main.tf) | The base module: one VM |
| [`platform/lxc/tests/vm.tftest.hcl`](../../platform/lxc/tests/vm.tftest.hcl) | Its `tofu test`, run with the LXC tests |

| VM | VMID, address | Cores, memory, disk | Defined in |
|----|---------------|---------------------|------------|
| `pbs`, Proxmox Backup Server | `211`, `192.168.0.211` | 2, 4096 MiB, 32 GB | [`storage/vm.yaml`](../../storage/vm.yaml) |

### Define a VM

```yaml
# <domain>/vm.yaml
all:
  hosts:
    pbs:
      vmid: 211
      ip: 192.168.0.211
      cores: 2
      memory: 4096   # MiB, all of it taken by the VM
      disk: 32       # GB, required: a VM has no default
```

Every key is required; any other host variable is ignored by OpenTofu. Every plan, and the `OpenTofu` CI check, fails when a key is missing or not a number, `disk` is not a whole number of GB, or the VM breaks a rule of [Define an LXC](#define-an-lxc) that reads the address and the VMID: a name used in two files, or an address or VMID used twice, across every `lxc.yaml` and `vm.yaml`, an address outside `192.168.0.201` – `192.168.0.250`, or a VMID that is not the last octet of the address. The error names the file, so it shows which is the VM: `A VMID is used twice: 205: web (web/lxc.yaml), backup (storage/vm.yaml).`

### VM settings

| Setting | Value | Decided by |
|---------|-------|------------|
| Address | Not set by OpenTofu: a VM has no cloud-init here. Its installer sets the address of `vm.yaml` | [ADR-0092](../decisions/0092-proxmox-backup-server-vm.md) |
| Network | `virtio` on `vmbr0`, without the Proxmox firewall | |
| Disk | `scsi0`, `disk` GB on `local-lvm`, raw, with an I/O thread and discard. A larger value grows the disk in place; a smaller one is refused by the deploy agent, as for an LXC ([ADR-0051](../decisions/0051-plan-guard-refuses-a-disk-shrink.md)) | |
| CPU | `cores` from `vm.yaml`, type `x86-64-v2-AES`, the default of a new VM in Proxmox VE | |
| Memory | `memory` from `vm.yaml`, without ballooning: the VM takes all of it | [ADR-0092](../decisions/0092-proxmox-backup-server-vm.md) |
| Start | Started when created, and at every host boot. Until its system is installed, it finds nothing to boot | |
| Guest agent | Off, so a destroy stops the VM instead of asking it to shut down | |
| Tags | `vm` and the domain, the folder of its `vm.yaml` | Owner, 2026-11-29 |

Ansible does not read `vm.yaml`: the base role and the deploy's health check run on every `lxc.yaml` only. Each VM has its own inventory and playbook, which the deploy agent runs; Proxmox Backup Server's are in [storage](storage.md).

### Check the acceptance criteria

Run after [Create the Proxmox API token](#create-the-proxmox-api-token) and [Initialise](#initialise), with the `.env` loaded.

```bash
tofu plan    # module.vm["pbs"].proxmox_virtual_environment_vm.this will be created: vm_id 211, cores 2, dedicated 4096, floating 0, scsi0 size 32 on local-lvm
tofu apply
ssh root@192.168.0.200 'qm config 211'   # name: pbs, cores: 2, memory: 4096, balloon: 0, scsi0: local-lvm:vm-211-disk-0,...,size=32G
```

A smaller `disk` in `vm.yaml` is refused by the deploy agent, which names `module.vm["pbs"].proxmox_virtual_environment_vm.this` ([Deploy agent](control.md#deploy-agent)).

## Platform base role

Every LXC gets the same base from one Ansible role ([ADR-0017](../decisions/0017-platform-includes-the-host.md)), on Debian 13 only ([ADR-0028](../decisions/0028-bpg-provider-and-debian-13.md)). No step asks a question, and a second run reports no changes.

| File | Contents |
|------|----------|
| [`platform/base.yaml`](../../platform/base.yaml) | The playbook: applies the role to every host of the inventories it is given, every `<domain>/lxc.yaml`, then the roles each LXC lists as `lxc_roles`. Each LXC runs at its own pace (`strategy: free`), and its last task tells the deploy agent it is done ([Deploy progress](control.md#deploy-progress)) |
| [`platform/roles/squid/tasks/main.yaml`](../../platform/roles/squid/tasks/main.yaml) | The `squid` role, listed only by `egress-proxy`: Squid from the Debian packages ([Egress proxy](network.md#egress-proxy)) |
| [`platform/roles/approval_bot/tasks/main.yaml`](../../platform/roles/approval_bot/tasks/main.yaml) | The `approval_bot` role, listed only by `egress-proxy`, after `squid`: the approval bot as a systemd service ([Approval bot](network.md#approval-bot)) |
| [`platform/roles/tailscale/tasks/main.yaml`](../../platform/roles/tailscale/tasks/main.yaml) | The `tailscale` role, listed only by `tailscale`: tailscaled from Tailscale's official repository, in userspace networking, the tailnet join once with `TAILSCALE_AUTH_KEY` and the advertised LAN routes ([Tailscale](network.md#tailscale)) |
| [`platform/roles/wireguard/tasks/main.yaml`](../../platform/roles/wireguard/tasks/main.yaml) | The `wireguard` role, listed only by `wireguard`: kernel WireGuard with `wg0` and its peers from `network/lxc.yaml`, the server key from `WIREGUARD_PRIVATE_KEY`, and the forwarding and nftables rules that let the peers reach `192.168.0.0/24` only, and the timer that keeps `vpn.jsisques.net` at the home's public IP ([WireGuard](network.md#wireguard), [Dynamic DNS](network.md#dynamic-dns)) |
| [`platform/roles/base/tasks/main.yaml`](../../platform/roles/base/tasks/main.yaml) | The role |
| [`platform/roles/base/tasks/egress.yaml`](../../platform/roles/base/tasks/egress.yaml) | Only for an LXC whose inventory sets `egress_proxy`, as `smith`: its way out through the egress proxy ([Egress](ai.md#egress)) |
| [`platform/roles/base/defaults/main.yaml`](../../platform/roles/base/defaults/main.yaml) | The proxy addresses and the environment `platform/base.yaml` gives every task, empty for an LXC without `egress_proxy` |
| [`platform/roles/base/handlers/main.yaml`](../../platform/roles/base/handlers/main.yaml) | Restarts Docker when `daemon.json` changes |
| [`platform/roles/base/files/container-metrics.sh`](../../platform/roles/base/files/container-metrics.sh) | Writes the [container state](#container-state) to `containers.prom`, installed as `/usr/local/sbin/container-metrics` |
| [`platform/roles/base/files/container-metrics.timer`](../../platform/roles/base/files/container-metrics.timer) | Runs [`container-metrics.service`](../../platform/roles/base/files/container-metrics.service) every minute |
| [`platform/roles/alloy/tasks/main.yaml`](../../platform/roles/alloy/tasks/main.yaml) | The [Alloy role](#grafana-alloy), included by the base role and by [`host.yaml`](#proxmox-host-configuration) |
| [`platform/roles/alloy/defaults/main.yaml`](../../platform/roles/alloy/defaults/main.yaml) | The instance label of the logs: the LXC's inventory name, unless the caller sets another |
| [`platform/roles/alloy/handlers/main.yaml`](../../platform/roles/alloy/handlers/main.yaml) | Restarts Alloy when its configuration, flags, instance label or groups change |
| [`platform/roles/alloy/files/config.alloy`](../../platform/roles/alloy/files/config.alloy) | The Alloy configuration, the same on every LXC and on the host |
| [`platform/requirements.yaml`](../../platform/requirements.yaml) | The `community.proxmox` collection, pinned; Renovate proposes its updates |
| [`platform/health.yaml`](../../platform/health.yaml) | Not part of the role: reads every Docker container of every LXC, the same way, for the deploy agent's [health check](control.md#health-check). It changes nothing |

Ansible reaches each container through the host ([ADR-0038](../decisions/0038-ansible-reaches-lxc-through-the-host.md)): it logs in to `192.168.0.200` as `root` with `PROXMOX_ROOT_PASSWORD`, and runs every task inside the container with `pct exec`, using the container's `vmid` from `lxc.yaml`. No LXC needs SSH or a key.

| Change | How |
|--------|-----|
| Python | Installed first, with a raw command, if the template lacks it; every other task needs it |
| Egress proxy | Only with `egress_proxy` in the inventory, before any package: `/etc/hosts`, apt over HTTPS through the proxy, and the proxy for Docker and its containers ([Egress](ai.md#egress), [ADR-0065](../decisions/0065-smith-lxc-and-the-proxmox-firewall.md)). The run fails unless `docker info` reports the proxy, and restarts Docker while it reports another |
| Debian 13 only | The run stops before any change on any other distribution or release |
| Time zone | `Europe/Madrid`, the same as the host |
| Docker repository | `https://download.docker.com/linux/debian`, `trixie`, `stable`. Its key is downloaded and checked against a pinned SHA-256; fingerprint `9DC8 5822 9FC7 DD38 854A E2D8 8D81 803C 0EBF CD88`. If Docker replaces the key, the run fails until the checksum in the role is updated |
| Package updates | `apt dist-upgrade`, keeping the current configuration files, Docker and Alloy included. The container never reboots here |
| Docker | `docker-ce`, `docker-ce-cli`, `containerd.io` and `docker-compose-plugin`, started now and at every boot |
| Container logs | `/etc/docker/daemon.json` sets the `journald` log driver, so every container logs to the systemd journal, where Alloy reads it without the Docker socket ([ADR-0047](../decisions/0047-monitoring-stack.md)); `docker logs` still works. The run fails unless `docker info` reports `journald`. When the file changes, Docker restarts and stops every running container; only those with a restart policy start again |
| Grafana Alloy | The [Alloy role](#grafana-alloy). The run fails unless the endpoint serves system metrics |
| Container state | The script and timer of the [container state](#container-state), last, since Alloy creates the textfile directory. Only the timer is started. The run executes the script once and fails if it does |
| Roles of the LXC | After the base role, `platform/base.yaml` applies the roles the LXC lists as `lxc_roles` in its inventory, in order, from `platform/roles/`. They are for software installed from the Debian packages instead of Docker Compose ([ADR-0061](../decisions/0061-egress-proxy-squid-from-debian-packages.md)); most LXCs list none |

Docker Compose files set CPU and memory limits per container ([ADR-0002](../decisions/0002-lxc-grouping-rule.md)) under `deploy.resources.limits`; Docker applies them inside the LXC, as the check below shows.

A container keeps the log driver it was created with. One created before the `journald` driver keeps logging to `json-file`, and Alloy does not see its logs, until it is recreated. Inside the LXC, in the folder of its Compose project:

```bash
docker inspect --format '{{.Name}} {{.HostConfig.LogConfig.Type}}' $(docker ps -aq)   # json-file marks the old ones
docker compose up -d --force-recreate
```

### Grafana Alloy

Every LXC and the Proxmox host expose their system metrics, and the metrics other components write, through Alloy, and ship their systemd journal to Loki with it ([ADR-0005](../decisions/0005-deploy-observability.md), [ADR-0047](../decisions/0047-monitoring-stack.md), [ADR-0048](../decisions/0048-alloy-on-the-host-serves-host-reboot-required.md)). One role, [`platform/roles/alloy`](../../platform/roles/alloy/tasks/main.yaml), installs it with the same settings everywhere: the base role applies it to every LXC, and [`host.yaml`](#proxmox-host-configuration) to the host. [Prometheus](monitoring.md#prometheus), in the `monitoring` LXC, scrapes them all, and [Loki](monitoring.md#loki), in the same LXC, stores their logs.

| Setting | Value |
|---------|-------|
| Grafana repository | `https://apt.grafana.com`, `stable`, `main`. Its key is downloaded and checked against a pinned SHA-256; fingerprint `B53A E77B ADB6 30A6 8304 6005 963F A277 1045 8545`, expiring 2027-08-22. If Grafana replaces the key, the run fails until the checksum in the role is updated |
| Package | `alloy`, started now and at every boot. Not pinned: the package updates of the base role and of `host.yaml` upgrade it |
| Endpoint | `http://192.168.0.2NN:12345/api/v0/component/prometheus.exporter.unix.system/metrics` on an LXC, `http://192.168.0.200:12345/...` on the host, on every address of the machine, so Prometheus can reach it from the `monitoring` LXC. Port `12345` also serves, with no authentication, the Alloy debugging interface at `/`, which shows the configuration of every component, and Go profiling at `/debug/pprof`. It is reachable only from the LAN and the VPN ([ADR-0010](../decisions/0010-vpn-only-access.md)), and no secret goes in this configuration |
| System metrics | `prometheus.exporter.unix`, with its default collectors: CPU, memory, disks, filesystems, network. Inside an unprivileged LXC they describe the container; on the host, the physical machine: its disks, total memory and CPU. In an LXC, at every start the log shows one `Failed to open directory, disabling udev device properties` error, since a container has no `/run/udev`; disk metrics are still served |
| Textfile directory | `/var/lib/alloy/textfile`. Every `*.prom` file in it, in the [Prometheus text format](https://prometheus.io/docs/instrumenting/exposition_formats/), is served on the endpoint at each scrape. Only `root` can write there, since `/var/lib/alloy` is closed to every user but `alloy` |
| Turned off | The support bundle at `/-/support`, which would hand out the logs (`403`), and the anonymous usage report Alloy sends to Grafana |
| Logs | `loki.source.journal` reads the whole systemd journal of the machine, and `loki.write` pushes it to `http://192.168.0.202:3100/loki/api/v1/push`. Container logs are in it, since Docker logs to the journal ([Configure every LXC](#configure-every-lxc)). The journal of an LXC is its own: the host's Alloy does not see it. At its first start Alloy ships the last 7 hours; after that, it resumes from the position it saved. While Loki is unreachable, Alloy retries each batch for a few minutes and then drops it; the lines stay in the local journal |
| Log labels | `instance`, the LXC's name or `host`, the same values as in [Prometheus](monitoring.md#scrape-targets); `unit`, the systemd unit, such as `deploy-agent.service` (`docker.service` for container logs); and `container`, the container name, only on container logs |
| Journal access | `alloy` is in the `systemd-journal` group. It is never in the `docker` group: the Docker socket is the same as root ([ADR-0047](../decisions/0047-monitoring-stack.md)). The run fails if `alloy` can write to `/var/run/docker.sock` |
| Flags | `CUSTOM_ARGS` in `/etc/default/alloy`, and `ALLOY_INSTANCE`, the `instance` label of the logs, which `config.alloy` reads. The rest of that file stays as the package ships it |

A component writes its metrics to a temporary file in the directory and renames it to `<name>.prom`, so Alloy never reads half a file:

```bash
printf 'deploy_last_success_timestamp_seconds %s\n' "$(date +%s)" > /var/lib/alloy/textfile/.deploy.prom.tmp
mv /var/lib/alloy/textfile/.deploy.prom.tmp /var/lib/alloy/textfile/deploy.prom
```

### Container state

Every LXC publishes the state of its Docker containers in `containers.prom`, in the [textfile directory](#grafana-alloy), so Alloy serves it without access to the Docker socket ([ADR-0049](../decisions/0049-container-state-as-a-textfile-metric.md)). `container-metrics.timer` runs `container-metrics.service` every minute, as `root`; the service runs `/usr/local/sbin/container-metrics`, which reads `docker ps -a` and `docker inspect`. A stopped container is seen within a minute plus the scrape interval.

| Metric | Value, per container, labelled `name` with its name |
|--------|------------------------------------------------------|
| `container_running` | `1` while it runs; `0` when it is stopped, restarting, paused or only created |
| `container_restart_count` | The times Docker restarted it since it was created; recreating it starts again at `0` |
| `container_healthy` | `1` while its health check passes; `0` while it is `starting` or `unhealthy`. Only for a container whose image, or Compose file, defines a health check |

| Case | Result |
|------|--------|
| No containers | An empty `containers.prom`, and the service succeeds |
| Docker cannot be read | `containers.prom` is removed, so no old state is served, and the service fails with `container-metrics: cannot read the containers from Docker; /var/lib/alloy/textfile/containers.prom removed` |
| The file cannot be written | `container-metrics: cannot write /var/lib/alloy/textfile/containers.prom`, and the service fails |

A container that was never created is not in the file: a deploy that cannot create it already fails ([ADR-0043](../decisions/0043-health-check-of-changed-containers.md)). There is no CPU or memory per container; the LXC's own metrics cover them. Monitoring alerts on a container that stops or keeps restarting ([Container alerts](monitoring.md#container-alerts)).

### Configure every LXC

Run after [Configure the host](#configure-the-host), whose first run records the host key in the `homelab-ssh` volume, and after `tofu apply` has created the containers. Run it again whenever the role changes, from the repository root, with Docker running. The same command works in bash and PowerShell:

```bash
docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "${PWD}:/repo" -v homelab-ssh:/root/.ssh -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq ansible-core python3-paramiko; ansible-galaxy collection install -r platform/requirements.yaml; set -a; . ./.env; set +a; shopt -s nullglob; inventories=(); for f in */lxc.yaml; do inventories+=(-i $f); done; ansible-playbook ${inventories[@]} platform/base.yaml'
```

The run ends with a `PLAY RECAP` line for every LXC. Running it a second time shows `changed=0` for each.

### Check the acceptance criteria

With one container created and configured, `2NN` being its VMID, check that Docker Compose applies CPU and memory limits. On the host, as `root`:

```bash
pct enter 2NN
```

Then, inside the container:

```bash
mkdir /tmp/limits && cd /tmp/limits
cat > compose.yaml <<'EOF'
services:
  limits:
    image: busybox:1.37
    command: sh -c 'cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max'
    deploy:
      resources:
        limits:
          cpus: "0.5"
          memory: 64M
EOF
docker compose run --rm limits   # 50000 100000, then 67108864: half a CPU and 64 MiB
docker compose down
cd / && rm -r /tmp/limits
exit
```

Check that container logs reach the journal and `docker logs`. On the host, as `root`:

```bash
pct exec 2NN -- docker info --format '{{.LoggingDriver}}'   # journald
pct exec 2NN -- docker run --name journald-check busybox:1.37 echo journald-check
pct exec 2NN -- journalctl CONTAINER_NAME=journald-check -o cat   # journald-check
pct exec 2NN -- docker logs journald-check                     # journald-check
pct exec 2NN -- docker rm journald-check
```

Check that Alloy serves system metrics, and a file dropped in the textfile directory. On the host, as `root`:

```bash
url=http://192.168.0.2NN:12345/api/v0/component/prometheus.exporter.unix.system/metrics
curl -fs "$url" | grep '^node_load1'   # node_load1 and a value

pct exec 2NN -- sh -c 'echo "homelab_check 1" > /var/lib/alloy/textfile/check.prom'
curl -fs "$url" | grep '^homelab_check'   # homelab_check 1
pct exec 2NN -- rm /var/lib/alloy/textfile/check.prom
```

Check the [container state](#container-state). On the host, as `root`, with `url` set as above:

```bash
pct exec 2NN -- systemctl is-active container-metrics.timer   # active
pct exec 2NN -- systemctl start container-metrics.service      # no output: an LXC with no containers succeeds too

pct exec 2NN -- docker run -d --name state-check --health-cmd true --health-interval 2s busybox:1.37 sleep 600
sleep 70
curl -fs "$url" | grep 'name="state-check"'
# container_healthy{name="state-check"} 1
# container_restart_count{name="state-check"} 0
# container_running{name="state-check"} 1

pct exec 2NN -- docker stop state-check
sleep 70
curl -fs "$url" | grep '^container_running{name="state-check"}'   # container_running{name="state-check"} 0
pct exec 2NN -- docker rm state-check
```

## Domain services

Every domain deploys its Docker Compose services the same way, with one playbook, [`platform/services.yaml`](../../platform/services.yaml) ([ADR-0097](../decisions/0097-one-playbook-deploys-every-domain-compose-project.md), [ADR-0050](../decisions/0050-services-recreated-by-folder-compose-every-run-removed-files-deleted.md)). The deploy agent runs it after `platform/base.yaml`, with every `<domain>/lxc.yaml` as inventory ([release apply](control.md#release-apply)). It reaches each LXC as the base role does, through the host with `pct exec`, and, as `platform/base.yaml`, runs each LXC at its own pace and ends with the task that tells the deploy agent it is done ([Deploy progress](control.md#deploy-progress)). Adding a service is adding files; no Ansible is written.

```text
monitoring/
├── lxc.yaml                # defines the LXC "monitoring"
└── monitoring/             # its services: named after the LXC's host in lxc.yaml
    ├── compose.yaml
    └── prometheus/         # the files of the service "prometheus" in compose.yaml
        └── prometheus.yaml.j2
```

| Rule | Value |
|------|-------|
| Folder | `<domain>/<lxc>/`, next to the `lxc.yaml` that defines the LXC, with a `compose.yaml` at its root. An LXC without that folder, or whose folder has no `compose.yaml` or `compose.yaml.j2` at its root, runs no services and is skipped: `ai/smith/` holds the code of smith's daemon and work container, not services |
| Files of a service | In `<domain>/<lxc>/<service>/`, the folder named after the service in `compose.yaml`. Every folder at the root must match a service: one that matches none fails the run with `no such service: <folder>`, on every run until it is renamed or removed. Files at the root, `compose.yaml` included, belong to no service. The run also fails if the folder has a file named `.deployed` or `.recreate` at its root, which are the playbook's own, or a file and a template that render to the same path, such as `a.txt` and `a.txt.j2` |
| Restart policy | Every service sets `restart: unless-stopped`, so it comes back on its own after a Docker restart, a reboot of its LXC or the host, and a crash; one stopped by hand with `docker stop` stays stopped until the next deploy ([ADR-0052](../decisions/0052-every-compose-service-restarts-unless-stopped.md)). Before Compose runs, the playbook reads the project with `docker compose config --format json` and fails the LXC when a service sets another value or none, naming the services: `<lxc> has services that do not set restart: unless-stopped: <services>`. Nothing of that project is started or recreated, and the services whose folder changed are still recreated by the run after the fix. Not checked in a `--check` run. The `Compose restart policy` check fails the pull request first ([CI checks](../repository.md#ci-checks), [ADR-0053](../decisions/0053-ci-checks-the-compose-restart-policy.md)) |
| In the LXC | The folder is copied to `/opt/services/`, keeping its tree. The Compose project is named `services`, so its containers are `services-<service>-1` and its named volumes `services_<volume>` |
| Templates | A file ending in `.j2` is rendered with the inventory and loses the extension. Every `<domain>/lxc.yaml` is loaded, so a template can list every LXC with `groups['all']` and read their variables with `hostvars`, as below. Every other file is copied as it is |
| File modes | Kept from the agent's clone: `0644`, or `0755` for a file committed as executable. Directories get `0755`. Everything is owned by `root` |
| When Compose runs | `docker compose up -d --remove-orphans` on every run, so a failed one is retried by the next. Compose recreates only the containers whose image or `compose.yaml` settings changed, and starts any that is missing or stopped; the others keep running. The task reports a change only when Compose created, recreated, started or removed something. Not in a `--check` run |
| A changed service folder | When a file in `<service>/` is added, changed or deleted, `docker compose up -d --force-recreate --no-deps <service>` runs after the project's `up`, so the service reads the new files. Only that service restarts. A service whose folder lost its last file is still recreated while `compose.yaml` defines it; one removed with its folder is not. The services to recreate are kept in `/opt/services/.recreate` until it succeeds, so a failed recreate is retried by the next run |
| Removed service | Removed from `compose.yaml`, it loses its container through `--remove-orphans`. Its named volumes are kept, and so is its data |
| Removed file | Deleted from `/opt/services/`, and so is a directory it leaves empty. Only files the playbook copied are deleted: it lists them in `/opt/services/.deployed`. A file a service writes in its folder is never in that list, and is kept. Only files are deleted, never a directory with its contents: a path in the list that is empty, absolute, or has an empty, `.` or `..` component is skipped, and one that names a directory fails the run with `Is a directory` until it is removed from the list |
| Secrets | Read by the Compose project with `env_file` from `/opt/services/.secrets`, which holds only the keys the LXC declares ([Secrets of an LXC](#secrets-of-an-lxc)). Never in `<domain>/<lxc>/`, where a file named `.secrets` at the root fails the run |

A template that lists every LXC, for example the targets Prometheus scrapes:

```jinja
{% for lxc in groups['all'] %}
- {{ hostvars[lxc].ip }}:12345
{% endfor %}
```

Why a service folder is recreated: Compose compares the `compose.yaml` settings, not the contents of the files a container mounts. A file mounted on its own is worse: the playbook replaces a file by writing a new one and renaming it over the old, and the mount keeps the old file, so the container reads the old contents even if the service reloads. Recreating the container mounts the new file ([ADR-0050](../decisions/0050-services-recreated-by-folder-compose-every-run-removed-files-deleted.md)). On the first deploy of a service, its container is created, then recreated once, since all its files are new.

### Secrets of an LXC

An LXC lists the `.env` keys it needs as `secrets` in its `lxc.yaml` ([Define an LXC](#define-an-lxc)), and receives those keys and no other ([ADR-0034](../decisions/0034-per-lxc-secrets.md)). A new secret goes in the `.env`, in `.env.example`, and in the inventory of every LXC that uses it.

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

To check it, with an existing LXC `2NN` and not committed: add `secrets: [PROXMOX_DISK_SERIAL, PROXMOX_NIC_MAC]` to its host in `lxc.yaml`, two keys of the `.env` that are not secrets, and [deploy the services by hand](#deploy-the-services-by-hand). On the host, as `root`:

```bash
pct exec 2NN -- stat -c '%a %U %n' /opt/services/.secrets   # 600 root /opt/services/.secrets
pct exec 2NN -- cut -d= -f1 /opt/services/.secrets          # PROXMOX_DISK_SERIAL and PROXMOX_NIC_MAC, nothing else
```

Then remove `secrets` from `lxc.yaml` and deploy again: `/opt/services/.secrets` is gone.

### Deploy the services by hand

The agent deploys them with every release. To run it from the laptop, after [Configure every LXC](#configure-every-lxc), with Docker running, from the repository root; the same command works in bash and PowerShell:

```bash
docker run --rm -e DEBIAN_FRONTEND=noninteractive -v "${PWD}:/repo" -v homelab-ssh:/root/.ssh -w /repo debian:trixie bash -c 'set -e; apt-get update -qq; apt-get install -y -qq ansible-core python3-paramiko; ansible-galaxy collection install -r platform/requirements.yaml; set -a; . ./.env; set +a; shopt -s nullglob; inventories=(); for f in */lxc.yaml; do inventories+=(-i $f); done; ansible-playbook ${inventories[@]} platform/services.yaml'
```

The run ends with a `PLAY RECAP` line for every LXC that has services. Running it a second time shows `changed=0` for each.

### Check the acceptance criteria

With a test folder `<domain>/<lxc>/` for an existing LXC, `2NN` being its VMID, and not committed. Its `compose.yaml` has two services: `first`, with a named volume, mounts on its own a template that lists every LXC, and `second` mounts its whole folder:

```yaml
services:
  first:
    image: busybox:1.37
    command: sleep infinity
    restart: unless-stopped
    volumes:
      - first-data:/data
      - ./first/conf.txt:/conf.txt:ro
  second:
    image: busybox:1.37
    command: sleep infinity
    restart: unless-stopped
    volumes:
      - ./second:/second
volumes:
  first-data:
```

```jinja
{# first/conf.txt.j2 #}
v1 {% for lxc in groups['all'] %}{{ lxc }}={{ hostvars[lxc].ip }} {% endfor %}
```

Plus `second/old.txt`, `second/sub/x.txt` and `notes.txt`, with any contents.

1. [Deploy the services by hand](#deploy-the-services-by-hand), once with `--check` added: it changes nothing. Then without it. On the host, as `root`:

   ```bash
   pct exec 2NN -- docker ps --format '{{.ID}} {{.Names}} {{.Status}}'   # services-first-1 and services-second-1, Up
   pct exec 2NN -- docker exec services-first-1 cat /conf.txt          # v1, and every LXC of every inventory with its address
   pct exec 2NN -- cat /opt/services/.deployed                         # the five files, without the .j2 extension
   ```

2. Deploy again: `changed=0`, and the same container IDs.

3. Change `v1` to `v2` in `first/conf.txt.j2` and deploy: only `services-first-1` gets a new ID, and it reads `v2`.

4. Write a file as the service would, then delete `second/old.txt`, `second/sub/` and `notes.txt`, and deploy:

   ```bash
   pct exec 2NN -- docker exec services-second-1 sh -c 'echo data > /second/data.txt'   # before deploying
   pct exec 2NN -- find /opt/services                                                  # after: no old.txt, sub or notes.txt; data.txt kept
   ```

   Only `services-second-1` gets a new ID. Deploying again shows `changed=0`.

5. Remove a container by hand, `pct exec 2NN -- docker rm -f services-first-1`, and deploy with no file changed: the run reports a change and `services-first-1` is up again.

6. Change `v2` to `v3` in `first/conf.txt.j2` and set the image of `first` to a tag that does not exist, such as `busybox:0.0.0`, and deploy: the run fails, and `pct exec 2NN -- cat /opt/services/.recreate` shows `first`. Deploy again with no change: it fails again. Restore the tag and deploy: `services-first-1` gets a new ID and reads `v3`, `/opt/services/.recreate` is gone, and the next deploy shows `changed=0`.

7. Add `ghost/a.txt` and deploy: the run fails with `no such service: ghost`. Deploy again with no change: it fails again. Remove `ghost/` and deploy: it passes, and `/opt/services/ghost` is gone.

8. Restart Docker in the LXC, `pct exec 2NN -- systemctl restart docker`, and do not deploy: after a few seconds, `pct exec 2NN -- docker ps --format '{{.Names}} {{.Status}}'` shows `services-first-1` and `services-second-1` Up again.

9. Change `v3` to `v4` in `first/conf.txt.j2`, delete the `restart` line of `first`, set `restart: always` on `second`, and deploy: the run fails with `<lxc> has services that do not set restart: unless-stopped: first, second (ADR-0052)`, both containers keep their IDs, and `first` still reads `v3`. Restore both lines and deploy: only `services-first-1` gets a new ID, and it reads `v4`.

10. Remove `second` from `compose.yaml`, and its folder, and deploy: `services-second-1` is gone, `services_first-data` is still listed by `docker volume ls`, and `/opt/services/second/data.txt` is kept.

Remove the test project from the LXC, then the folder from the repository:

```bash
pct exec 2NN -- docker compose --project-directory /opt/services down --remove-orphans --volumes
pct exec 2NN -- rm -r /opt/services
```
