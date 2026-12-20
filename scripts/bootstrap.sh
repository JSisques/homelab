#!/usr/bin/env bash
# Creates the control LXC and installs the deploy agent in it: the only manual
# step of a rebuild (ADR-0011).
#
# Usage: scripts/bootstrap.sh
#
# Run it once from a laptop, after the host is configured, with the .env
# restored at the repository root. OpenTofu creates only module.lxc["control"]
# with the same code and remote state as the agent; Ansible, in a Debian 13
# container, then configures that LXC and installs the agent, whose timer
# manages everything else. A second run changes nothing.
#
# Needs bash, tofu and Docker. On Windows, run it from Git Bash;
# docs/features/deploy-agent/operations.md shows how.

set -euo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo_root=$(cd "$script_dir/.." && pwd)
cd "$repo_root"

fail() {
  echo "bootstrap: $*" >&2
  exit 1
}

# The agent reads its own copy of this file, so it must exist (ADR-0045).
[ -f .env ] || fail ".env not found; restore it from the locked note"

for tool in tofu docker; do
  command -v "$tool" >/dev/null || fail "$tool is not installed"
done

set -a
# shellcheck source=/dev/null
. ./.env
set +a

# What tofu needs, and what the agent refuses to start without.
missing=()
for key in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY TF_ENCRYPTION PROXMOX_VE_API_TOKEN \
  TAILSCALE_OAUTH_CLIENT_ID TAILSCALE_OAUTH_CLIENT_SECRET PROXMOX_ROOT_PASSWORD DEPLOY_MAX_MAJOR; do
  [ -n "${!key:-}" ] || missing+=("$key")
done
[ "${#missing[@]}" -eq 0 ] || fail "missing settings in .env: ${missing[*]}"

echo "bootstrap: creating the control LXC"
tofu init -input=false -lockfile=readonly
# Asks before any change and shows the plan; with nothing to change it only
# reports "No changes". A change that replaces the control LXC is applied
# here, never by the agent (ADR-0011).
tofu apply -input=true -target='module.lxc["control"]'

echo "bootstrap: installing the deploy agent"
# The same container as the other Ansible commands in the docs: the
# homelab-ssh volume keeps the host key recorded by their first run.
# Git Bash would rewrite the container paths, and gives a Windows path with -W.
repo_mount=$(pwd -W 2>/dev/null || pwd)
MSYS_NO_PATHCONV=1 docker run --rm -e DEBIAN_FRONTEND=noninteractive \
  -v "$repo_mount:/repo" -v homelab-ssh:/root/.ssh -w /repo debian:trixie bash -c '
    set -e
    apt-get update -qq
    apt-get install -y -qq ansible-core python3-paramiko sshpass
    ansible-galaxy collection install -r platform/requirements.yaml
    set -a; . ./.env; set +a
    ansible-playbook -i control/lxc.yaml platform/base.yaml
    ansible-playbook -i platform/host/inventory.yaml -i control/lxc.yaml control/agent.yaml
  '

echo "bootstrap: the deploy agent timer is active; the agent applies the latest release within 5 minutes"
