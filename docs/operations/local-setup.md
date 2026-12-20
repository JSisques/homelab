---
title: Local setup
owner: TBD
sources:
  - control/**
  - platform/host/**
  - scripts/**
verified: b3b6b1b
status: current
---

# Local setup


The LXC where the deploy agent runs ([ADR-0004](../adr/0004-pull-based-deployment.md)). This document covers what is built so far.

## Control LXC

Defined in [`control/lxc.yaml`](../../control/lxc.yaml) and created, like every LXC, by the [LXC base module](../architecture/deployment.md#lxc-base-module) ([ADR-0025](../adr/0025-lxc-definitions-in-domain-inventories.md)).

| Setting | Value | Decided by |
|---------|-------|------------|
| Name | `control`, so its OpenTofu address is `module.lxc["control"]` | |
| Address, VMID | `192.168.0.201`, CT `201` | [ADR-0022](../adr/0022-ip-addressing-plan.md) |
| CPU, memory | 2 cores, 2048 MiB, for `tofu` and `ansible-playbook` runs of the agent | |
| Tags | `control`, `lxc` ([container settings](../architecture/deployment.md#container-settings)) | |

A change that recreates this container cannot be applied by the agent on itself; it is applied through the bootstrap ([ADR-0011](../adr/0011-greenfield-bootstrap.md)).

### Create only the control LXC

The [bootstrap](local-setup.md#bootstrap) creates the control LXC before any other, with the same code and state as the agent ([ADR-0011](../adr/0011-greenfield-bootstrap.md), [ADR-0026](../adr/0026-single-opentofu-state.md)). The same step by hand, after [Configure the host](local-setup.md#configure-the-host) and [Initialise](../architecture/deployment.md#initialise), with the `.env` loaded:

```bash
tofu plan -target='module.lxc["control"]'    # Plan: 1 to add, 0 to change, 0 to destroy; only module.lxc["control"]
tofu apply -target='module.lxc["control"]'
ssh root@192.168.0.200 'pct list; pct config 201'   # only CT 201, hostname control, net0 with ip=192.168.0.201/24, tags: control;lxc
```

OpenTofu warns that the resulting plan may be incomplete; that is expected with `-target`. The next plain `tofu plan` creates the other LXCs.

The `control_lxc` run of the `OpenTofu` CI check fails if `control/lxc.yaml` stops defining `control` at `192.168.0.201`, CT `201`.

## Run the checks locally

The tests stand in for `tofu`, `ansible-galaxy`, `ansible-playbook` and `docker`, so they change nothing on the server. `tests/test_bootstrap.py` also runs [`scripts/bootstrap.sh`](local-setup.md#bootstrap), and needs `bash`.

```bash
cd control/agent
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check && ruff format --check && pytest
```

A real run applies the latest release to the server, and checks its tag out in the clone it is given. Run it only from a separate clone, never from the one you work in:

```bash
git clone https://github.com/JSisques/homelab.git /tmp/homelab-agent
PYTHONPATH=src python -m deploy_agent --env-file ../../.env --repo-dir /tmp/homelab-agent --state-dir "$(mktemp -d)" --lock-file "$(mktemp -d)/deploy.lock" --textfile-dir "$(mktemp -d)"
# deploy-agent: no release published yet, nothing to do
# once a release exists: deploy-agent: deploying v0.1.0 (deployed: none), the tofu and ansible output, then: deploy-agent: v0.1.0 deployed
```

## Bootstrap

[`scripts/bootstrap.sh`](../../scripts/bootstrap.sh) is the only manual step of a rebuild ([ADR-0011](../adr/0011-greenfield-bootstrap.md)): it creates the control LXC and installs the agent, whose timer then applies the latest release and creates every other LXC. A second run changes nothing.

| Step | What runs |
|------|-----------|
| Checks | The `.env` exists at the repository root, `tofu` and `docker` are installed, and `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `TF_ENCRYPTION`, `PROXMOX_VE_API_TOKEN`, `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET`, `PROXMOX_ROOT_PASSWORD` and `DEPLOY_MAX_MAJOR` are set. Otherwise it stops before any change |
| Control LXC | `tofu init -input=false -lockfile=readonly`, then `tofu apply -target='module.lxc["control"]'` on the laptop, with the same code and remote state as the agent ([Create only the control LXC](local-setup.md#create-only-the-control-lxc)). It shows the plan and asks for `yes`; with nothing to change it prints `No changes` and asks nothing |
| Agent | In a `debian:trixie` container with the `homelab-ssh` volume, like the other Ansible commands: `platform/base.yaml` on the control LXC only, then [`control/agent.yaml`](../features/deploy-agent/operations.md#install-the-agent) |

The first step that fails stops the script with its exit status: a failing `tofu apply` installs nothing.

| Situation | Output | Exit status |
|-----------|--------|-------------|
| Every step succeeds | stdout ends with `bootstrap: the deploy agent timer is active; the agent applies the latest release within 5 minutes` | `0` |
| No `.env` | stderr: `bootstrap: .env not found; restore it from the locked note` | `1` |
| A setting is empty or missing | stderr: `bootstrap: missing settings in .env: TF_ENCRYPTION DEPLOY_MAX_MAJOR`, naming each one | `1` |
| `tofu` or `docker` is not on the `PATH` | stderr: `bootstrap: tofu is not installed` | `1` |
| `tofu` or `ansible-playbook` fails | Their own output | Theirs |

Run it after [Install the host](local-setup.md#install-the-host), [Configure the host](local-setup.md#configure-the-host), which downloads the LXC template and records the host key, and [Initialise](../architecture/deployment.md#initialise), with the `.env` restored at the repository root and Docker running. On Windows, run it from Git Bash, in a terminal, since `tofu apply` asks for confirmation:

```bash
scripts/bootstrap.sh
```

```powershell
& "C:\Program Files\Git\bin\bash.exe" scripts/bootstrap.sh
```

Then check the [agent's acceptance criteria](../features/deploy-agent/operations.md#install-the-agent) on the host. A change that recreates the control LXC is applied the same way: the plan shows `must be replaced`, and answering `yes` recreates it, and the rest of the run installs the agent in the new container.

## Proxmox host installation

The host is installed unattended from a USB stick: the Proxmox VE ISO with an `answer.toml` embedded by `proxmox-auto-install-assistant prepare-iso` ([ADR-0015](../adr/0015-automated-proxmox-host.md)).

| File | Contents |
|------|----------|
| [`platform/host/answer.toml.tpl`](../../platform/host/answer.toml.tpl) | The answer file, with `@...@` placeholders for the values in the `.env` |
| [`platform/host/build-iso.sh`](../../platform/host/build-iso.sh) | Renders `platform/host/answer.toml`, validates it with `validate-answer` and builds the ISO. The rendered file is gitignored |

| Setting | Value | Decided by |
|---------|-------|------------|
| Proxmox VE | `9.3-1`, the latest ISO on 2026-11-29. Not tracked by Renovate: a newer ISO means changing the version and checksum in this document | |
| FQDN | `pve.home.arpa`. `home.arpa` is reserved for home networks (RFC 8375); services are named under `homelab.jsisques.net` ([ADR-0056](../adr/0056-internal-domain-and-tls.md)) | Owner, 2026-11-29 |
| Locale | Keyboard `es`, country `es`, time zone `Europe/Madrid` | Owner, 2026-11-29 |
| Network | `192.168.0.200/24`, gateway and DNS `192.168.0.1`, on the network card whose MAC address is `PROXMOX_NIC_MAC` | [ADR-0022](../adr/0022-ip-addressing-plan.md) |
| Disk | `ext4` on LVM-thin, on the disk whose serial (`ID_SERIAL_SHORT`) is `PROXMOX_DISK_SERIAL`. No other disk can match, so no other disk is wiped | Owner, 2026-11-29 |
| Root password | Only its SHA-512 crypt hash (`root-password-hashed`) reaches the answer file and the ISO | [ADR-0006](../adr/0006-secrets-management.md) |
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

Ansible configures the installed host instead of the community `post-pve-install` script ([ADR-0015](../adr/0015-automated-proxmox-host.md)). No step asks a question, and a second run reports no changes.

| File | Contents |
|------|----------|
| [`platform/host/host.yaml`](../../platform/host/host.yaml) | The playbook |
| [`platform/host/inventory.yaml`](../../platform/host/inventory.yaml) | The host, reached as `root` with `PROXMOX_ROOT_PASSWORD` from the `.env` |
| [`platform/host/files/remove-subscription-notice.sh`](../../platform/host/files/remove-subscription-notice.sh) | Removes the subscription notice from the web and mobile interfaces |
| [`platform/host/files/maintenance-reboot.sh`](../../platform/host/files/maintenance-reboot.sh) and its units | The [host reboot window](deploy-and-rollback.md#host-reboot-window) |

| Change | How |
|--------|-----|
| Enterprise repositories disabled | `pve-enterprise.sources` and `ceph.sources` get `Enabled: false`. Without a subscription, `apt update` fails on them with `401 Unauthorized` |
| No-subscription repository enabled | `proxmox.sources`, with `pve-no-subscription` for Debian `trixie` |
| Subscription notice removed | The script is installed as `/usr/local/bin/remove-subscription-notice` and runs after every package change, through `/etc/apt/apt.conf.d/no-subscription-notice`, since an upgrade of the interface packages restores the notice. Reload the browser page without its cache to see the change |
| Package updates | `apt dist-upgrade`, keeping the current configuration files. The host never reboots here, only in the [maintenance window](deploy-and-rollback.md#host-reboot-window) ([ADR-0016](../adr/0016-host-reboot-maintenance-window.md)) |
| Grafana Alloy | The [Alloy role](../architecture/deployment.md#grafana-alloy), the same as every LXC: the host's system metrics on `http://192.168.0.200:12345/api/v0/component/prometheus.exporter.unix.system/metrics`, and its own textfile directory. The base role is not used, since it also installs Docker and is written for LXC ([ADR-0048](../adr/0048-alloy-on-the-host-serves-host-reboot-required.md)). The run fails unless the endpoint serves system metrics |
| Reboot window | The script and timers of the [host reboot window](deploy-and-rollback.md#host-reboot-window). Only the timers are started. The `host.prom` that ADR-0046 wrote in CT `201` is removed, when CT `201` is running |
| NAS mounted | The SMB share `homelab` on `192.168.0.111` ([ADR-0022](../adr/0022-ip-addressing-plan.md)) is added as the Proxmox storage `nas`, with content `backup`. Proxmox mounts it at `/mnt/pve/nas` and mounts it again after every boot. The password is kept in `/etc/pve/priv/storage/nas.pw`, readable only by `root`, and never in the repository |
| LXC template downloaded | `debian-13-standard_13.6-1_amd64.tar.zst` ([ADR-0028](../adr/0028-bpg-provider-and-debian-13.md)) is downloaded to the `local` storage with `pveam`, which checks it against the signed Proxmox index. It runs only while the template is missing. See [LXC base module](../architecture/deployment.md#lxc-base-module) |
| WireGuard module loaded | `/etc/modules-load.d/wireguard.conf` loads the `wireguard` kernel module at every boot, and the run loads it now if it is not loaded yet: the `wireguard` LXC needs it and, unprivileged, cannot load it itself ([WireGuard](network.md#wireguard), [ADR-0083](../adr/0083-admin-wireguard-vpn-configured-from-git.md)) |
| Datacenter firewall on | `pvesh set /cluster/firewall/options --enable 1 --policy_in ACCEPT --policy_out ACCEPT`, and the host's own firewall off, with `pvesh set /nodes/pve/firewall/options --enable 0`, each only when it differs. Only an LXC that declares a [firewall](../security/threat-model.md#lxc-firewall) is filtered ([ADR-0065](../adr/0065-smith-lxc-and-the-proxmox-firewall.md)) |

### `.env` keys

| Key | Value |
|-----|-------|
| `NAS_USERNAME`, `NAS_PASSWORD` | SMB user of the `homelab` share. The run stops before any change if either is empty |

The storage is only added when it does not exist yet, so changing `NAS_PASSWORD` later does not reach the host. Apply a new password on the host, as `root`:

```bash
pvesm set nas --password   # asks for the new password
```

### Configure the host

Run after [Install the host](local-setup.md#install-the-host), and again whenever the playbook changes, from the repository root, with Docker running. It runs in a Debian 13 container, since Ansible does not run on Windows. The `homelab-ssh` volume keeps the host key between runs: the first run records it, and a later run fails if it changes.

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

## Proxmox host network bridge

The bridge `vmbr0` is defined in [`platform/host/templates/interfaces.j2`](../../platform/host/templates/interfaces.j2) and written to `/etc/network/interfaces` by [`platform/host/network.yaml`](../../platform/host/network.yaml).

| Setting | Value | Decided by |
|---------|-------|------------|
| Bridge | `vmbr0`, `192.168.0.200/24`, gateway `192.168.0.1`, STP off, forward delay `0`, the same values the installer writes | [ADR-0022](../adr/0022-ip-addressing-plan.md) |
| Bridge port | The network card whose MAC address is `PROXMOX_NIC_MAC`, the key the ISO already uses. The run stops before any change unless exactly one physical card has it | |
| Who applies it | The owner, by hand, with console access. Changing the bridge cuts the network of the host and of every LXC, the deploy agent included, so `network.yaml` is not part of `host.yaml` | [ADR-0015](../adr/0015-automated-proxmox-host.md) |

The file is owned by the repository: a bridge change made in the web interface (**System > Network**) is overwritten by the next run. The web interface keeps unapplied changes in `/etc/network/interfaces.new` and applies them at the next boot, so the run stops before any change while that file exists. A change to `interfaces.j2` is a breaking change, `feat!:` ([ADR-0008](../adr/0008-release-versioning.md)).

### Apply a bridge change

Run it after [Configure the host](local-setup.md#configure-the-host) the first time, and again after every change to `interfaces.j2`. The first run only rewrites the installer's file with the same settings.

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
