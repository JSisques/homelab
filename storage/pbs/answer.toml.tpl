# Proxmox Backup Server automated installation answer file (ADR-0092), as the
# host's (ADR-0015).
#
# build-iso.sh fills the @...@ placeholders from the .env and writes
# answer.toml next to this file. That file holds the root password hash, so it
# is gitignored and never committed. Format reference:
# https://pve.proxmox.com/wiki/Automated_Installation#Answer_File_Format_2

[global]
keyboard = "es"
country = "es"
fqdn = "pbs.home.arpa"
mailto = "@PROXMOX_ROOT_EMAIL@"
timezone = "Europe/Madrid"
root-password-hashed = "@ROOT_PASSWORD_HASH@"
# Power off instead of rebooting: the VM would boot the ISO again and start a
# second installation. The runbook detaches the ISO before starting it.
reboot-mode = "power-off"

# Static address of the VM, from storage/vm.yaml (ADR-0022).
[network]
source = "from-answer"
cidr = "192.168.0.211/24"
gateway = "192.168.0.1"
dns = "192.168.0.1"
# The VM has a single network card, created by OpenTofu.
filter.ID_NET_NAME_MAC = "*"

# The VM has a single disk, the 32 GB system disk on virtio-scsi, seen as sda.
[disk-setup]
filesystem = "ext4"
disk-list = ["sda"]
