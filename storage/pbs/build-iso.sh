#!/usr/bin/env bash
# Builds the Proxmox Backup Server ISO that installs the VM pbs unattended
# (ADR-0092), as platform/host/build-iso.sh builds the host's (ADR-0015).
#
# Usage: storage/pbs/build-iso.sh SOURCE_ISO
#
# Renders answer.toml from answer.toml.tpl with the values in the repository
# .env, validates it, and embeds it into a copy of SOURCE_ISO. The new ISO is
# written next to SOURCE_ISO by proxmox-auto-install-assistant, with
# "-auto-from-iso" added to its name.
#
# Needs proxmox-auto-install-assistant, xorriso and openssl, as on Debian 13
# with the Proxmox repository; docs/operations/backups.md shows how to run it in
# a container.

set -euo pipefail
# Bash 5.2 replaces "&" in ${var//pattern/replacement} with the match.
shopt -u patsub_replacement 2>/dev/null || true

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo_root=$(cd "$script_dir/../.." && pwd)
template="$script_dir/answer.toml.tpl"
answer="$script_dir/answer.toml"

fail() {
  echo "build-iso: $*" >&2
  exit 1
}

[ "$#" -eq 1 ] || fail "usage: $0 SOURCE_ISO"
source_iso=$1
[ -f "$source_iso" ] || fail "source ISO not found: $source_iso"

for tool in proxmox-auto-install-assistant xorriso openssl; do
  command -v "$tool" >/dev/null || fail "$tool is not installed"
done

# Values already in the environment win when there is no .env.
if [ -f "$repo_root/.env" ]; then
  set -a
  # shellcheck source=/dev/null
  . "$repo_root/.env"
  set +a
fi

for key in PBS_ROOT_PASSWORD PROXMOX_ROOT_EMAIL; do
  [ -n "${!key:-}" ] || fail "$key is empty; set it in the .env"
done

# The email lands inside a TOML string, so reject anything that could end it.
[[ $PROXMOX_ROOT_EMAIL =~ ^[^[:space:]\"\\@]+@[^[:space:]\"\\@]+$ ]] ||
  fail "PROXMOX_ROOT_EMAIL is not an email address"

# Only the SHA-512 crypt hash reaches the ISO, never the password itself.
password_hash=$(openssl passwd -6 -stdin <<<"$PBS_ROOT_PASSWORD")

content=$(<"$template")
content=${content//@PROXMOX_ROOT_EMAIL@/$PROXMOX_ROOT_EMAIL}
content=${content//@ROOT_PASSWORD_HASH@/$password_hash}

umask 077
# umask only applies to new files, so never reuse an older, wider one.
rm -f "$answer"
printf '%s\n' "$content" >"$answer"
echo "build-iso: wrote $answer"

proxmox-auto-install-assistant validate-answer "$answer"
proxmox-auto-install-assistant prepare-iso "$source_iso" --fetch-from iso --answer-file "$answer"
