#!/bin/sh
# Publishes smith's heartbeat as a textfile metric (ADR-0072): the
# modification time of the file the daemon moves forward after every poll and
# every minute while a run lasts. The daemon cannot write the textfile
# directory, which only root can (ADR-0049). Installed by the smith_daemon
# role as /usr/local/sbin/smith-heartbeat and run every minute by
# smith-heartbeat.timer, as root.
#
#   smith_heartbeat_timestamp_seconds   the time of the last beat, in seconds
#                                       since the epoch
#
# Before the first beat, the file is removed, so SmithHeartbeatStale fires on
# a missing metric. The paths can be changed through the environment, for the
# tests.
set -u

heartbeat=${SMITH_HEARTBEAT:-/var/lib/smith-daemon/heartbeat}
textfile_dir=${TEXTFILE_DIR:-/var/lib/alloy/textfile}
file=$textfile_dir/smith.prom
temporary=$textfile_dir/.smith.prom.tmp

if ! beat=$(stat -c %Y "$heartbeat" 2>/dev/null); then
  rm -f "$file"
  echo "smith-heartbeat: no heartbeat yet at $heartbeat; $file removed" >&2
  exit 0
fi

# Written to a temporary file and renamed, so Alloy never reads half a file.
if ! {
  printf '%s\n' \
    "# HELP smith_heartbeat_timestamp_seconds The time of smith's last poll, or of the last minute of a run." \
    "# TYPE smith_heartbeat_timestamp_seconds gauge" \
    "smith_heartbeat_timestamp_seconds $beat" >"$temporary" && mv "$temporary" "$file"
}; then
  echo "smith-heartbeat: cannot write $file" >&2
  exit 1
fi
