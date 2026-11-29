# Proxmox VE automated installation answer file (ADR-0015).
#
# build-iso.sh fills the @...@ placeholders from the .env and writes
# answer.toml next to this file. That file holds the root password hash, so it
# is gitignored and never committed. Format reference:
# https://pve.proxmox.com/wiki/Automated_Installation#Answer_File_Format_2

[global]
keyboard = "es"
country = "es"
# home.arpa is reserved for home networks (RFC 8375). The internal domain for
# services is still an open question.
fqdn = "pve.home.arpa"
mailto = "@PROXMOX_ROOT_EMAIL@"
timezone = "Europe/Madrid"
root-password-hashed = "@ROOT_PASSWORD_HASH@"
# Power off instead of rebooting: a server that boots the USB stick again
# would start a second installation. Remove the stick before powering on.
reboot-mode = "power-off"

# Static address of the host (ADR-0022).
[network]
source = "from-answer"
cidr = "192.168.0.200/24"
gateway = "192.168.0.1"
dns = "192.168.0.1"
# ID_NET_NAME_MAC is "enx" followed by the MAC address without colons.
filter.ID_NET_NAME_MAC = "*@PROXMOX_NIC_MAC@"

# The installer wipes this disk. It is selected by its exact serial number so
# no other disk can match.
[disk-setup]
filesystem = "ext4"
filter.ID_SERIAL_SHORT = "@PROXMOX_DISK_SERIAL@"
