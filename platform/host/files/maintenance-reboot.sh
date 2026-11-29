#!/bin/sh
# The host reboot maintenance window (ADR-0016, ADR-0046). Installed by
# host.yaml as /usr/local/sbin/maintenance-reboot and run by two timers:
#
#   maintenance-reboot metric   every 15 minutes: publishes host_reboot_required
#   maintenance-reboot reboot   Saturday at 04:00: also reboots the host, only
#                               if a reboot is required and no deploy runs
#
# A reboot is required while /run/reboot-required exists. Proxmox's
# proxmox-kernel-helper writes it after installing a kernel other than the
# running one, and /run is emptied at every boot.
#
# The deploy runs in the control LXC, so its lock and the metrics file are
# reached with `pct exec`. Every path can be changed through the environment,
# for the tests.
set -u

control_vmid=${CONTROL_VMID:-201}
reboot_required_file=${REBOOT_REQUIRED_FILE:-/run/reboot-required}
deploy_lock=${DEPLOY_LOCK:-/run/deploy-agent/deploy.lock}
textfile_dir=${TEXTFILE_DIR:-/var/lib/alloy/textfile}

say() { echo "maintenance-reboot: $*"; }
fail() { echo "maintenance-reboot: $*" >&2; }

required() {
  if [ -e "$reboot_required_file" ]; then echo 1; else echo 0; fi
}

# Written to a temporary file and renamed, so Alloy never reads half a file.
# shellcheck disable=SC2016 # the quoted $1 expands in the container, not here
publish() {
  printf '%s\n' \
    '# HELP host_reboot_required Whether the Proxmox host needs a reboot to finish an update.' \
    '# TYPE host_reboot_required gauge' \
    "host_reboot_required $1" |
    pct exec "$control_vmid" -- sh -c 'cat > "$1/.host.prom.tmp" && mv "$1/.host.prom.tmp" "$1/host.prom"' sh "$textfile_dir"
}

# Prints free, locked or running. The service counts too: a run that has not
# created the lock yet may still start a deploy. A oneshot run is
# `activating`, not `active`, while it runs, so only inactive and failed are
# free; `systemctl is-active` would miss it.
deploy_state() {
  # shellcheck disable=SC2016 # $1 expands in the container, not here
  pct exec "$control_vmid" -- sh -c '
    state=$(systemctl show -P ActiveState deploy-agent.service) || exit 1
    if [ -e "$1" ]; then echo locked; exit 0; fi
    case $state in
      inactive | failed) echo free ;;
      "") exit 1 ;;
      *) echo running ;;
    esac' sh "$deploy_lock"
}

timer_stopped=no
restart_timer() {
  if [ "$timer_stopped" = yes ]; then
    pct exec "$control_vmid" -- systemctl start deploy-agent.timer ||
      fail "cannot start deploy-agent.timer again in CT $control_vmid"
  fi
}

reboot_window() {
  if [ "$(required)" = 0 ]; then
    say "no reboot required"
    return 0
  fi

  status=$(pct status "$control_vmid") || {
    fail "reboot required but not done: cannot read the status of CT $control_vmid"
    return 1
  }
  if [ "$status" = "status: running" ]; then
    # Stopped first, so no deploy can start between the check and the reboot.
    # Not disabled: it starts again at the next boot. A failed stop may still
    # have stopped it, so it is started again then too.
    timer_stopped=yes
    pct exec "$control_vmid" -- systemctl stop deploy-agent.timer || {
      fail "reboot required but not done: cannot stop deploy-agent.timer in CT $control_vmid"
      restart_timer
      return 1
    }
    state=$(deploy_state)
    case $state in
      free) ;;
      locked | running)
        say "reboot required but skipped: a deploy is running ($state); next window next Saturday"
        restart_timer
        return 0
        ;;
      *)
        fail "reboot required but not done: cannot check the deploy lock in CT $control_vmid"
        restart_timer
        return 1
        ;;
    esac
  fi

  # The error is silenced first, so a missing .pkgs file prints nothing.
  say "rebooting: $(tr '\n' ' ' 2>/dev/null <"$reboot_required_file.pkgs")"
  systemctl reboot || {
    fail "systemctl reboot failed"
    restart_timer
    return 1
  }
}

case ${1:-} in
  metric)
    publish "$(required)" || {
      fail "cannot write host.prom in CT $control_vmid"
      exit 1
    }
    ;;
  reboot)
    # A failed metric is reported but does not stop the window.
    publish "$(required)" || fail "cannot write host.prom in CT $control_vmid"
    reboot_window
    ;;
  *)
    fail "usage: maintenance-reboot metric|reboot"
    exit 2
    ;;
esac
