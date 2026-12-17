#!/bin/bash
# Dumps the Hindsight database of the hermes container into the Hermes data
# directory, so the daily service backups of /var/lib/hermes (ADR-0091) carry
# a restorable copy of the memory (ADR-0094, #289). Installed by the hermes
# role as /usr/local/sbin/hindsight-dump and run every night at 02:15 by
# hindsight-dump.timer, as root, before the backups of 02:30.
#
# The dump comes from pg_dump in the hermes container, so its version always
# matches the pg0 server's, and lands as
#
#   /var/lib/hermes/backups/hindsight.dump
#
# in custom format, streamed to a temporary file in the same directory and
# renamed into place, so a failed dump leaves the previous one untouched.
# The file is root-owned 0600, outside .pg0, where neither pg0 nor Hermes
# mistakes it for database data. The directory keeps whatever ownership it
# has: the hermes gateway creates backups/ hermes-owned for its own config
# snapshots, and a root-owned directory there would break those writes.
#
# The Hindsight daemon, and with it pg0, only runs while the container does,
# and never stops once Hermes started it. When pg0 is not running the data
# directory is quiescent — the plain copies of the service backups are
# consistent — and a stale dump would mislead a restore, so the script
# removes it, publishes the metric and exits 0.
#
# Once a dump succeeds, the time is published as
#
#   hermes_hindsight_dump_last_success_timestamp_seconds
#
# in the textfile directory of Alloy, where a staleness alert reads it. A
# failed run keeps the previous value, exits 1 and logs why to the journal.
#
# The Compose project, the data directory, the textfile directory and the
# pg0 instance can be changed through the environment, for the tests.
set -euo pipefail

compose_dir=${COMPOSE_DIR:-/opt/services}
hermes_data_dir=${HERMES_DATA_DIR:-/var/lib/hermes}
textfile_dir=${TEXTFILE_DIR:-/var/lib/alloy/textfile}
pg_instance=${PG_INSTANCE:-hindsight-embed-hermes}
backup_dir=$hermes_data_dir/backups
dump_file=$backup_dir/hindsight.dump
metric_file=$textfile_dir/hermes-hindsight-dump.prom

fail() {
  echo "hindsight-dump: $*" >&2
  exit 1
}

# The Compose project that runs the hermes container.
compose() {
  docker compose --project-directory "$compose_dir" "$@"
}

# Written to a temporary file and renamed, so Alloy never reads half a file,
# and 0644 like the textfile metrics of the other collectors.
publish_metric() {
  local temporary=$textfile_dir/.hermes-hindsight-dump.prom.tmp
  if ! {
    {
      echo "# HELP hermes_hindsight_dump_last_success_timestamp_seconds When the last consistent dump of the Hindsight database was written."
      echo "# TYPE hermes_hindsight_dump_last_success_timestamp_seconds gauge"
      echo "hermes_hindsight_dump_last_success_timestamp_seconds $(date +%s)"
    } >"$temporary" && chmod 0644 "$temporary" && mv "$temporary" "$metric_file"
  }; then
    fail "cannot write $metric_file"
  fi
}

# pg0 is not running: the data directory is quiescent, the copies of the
# service backups are consistent, and a stale dump would mislead a restore,
# so it goes. The metric still updates: the script ran over a directory
# without a dump, which is the state the backups must see. Terminal: the
# run ends here, it never reaches the pg0 check below.
quiescent() {
  echo "hindsight-dump: $1, the data directory is quiescent"
  if [ -e "$dump_file" ]; then
    rm -f "$dump_file"
    echo "hindsight-dump: removed the stale $dump_file"
  fi
  publish_metric
  exit 0
}

dump() {
  # The connection facts pg0 wrote when it started the instance, read from
  # the data directory the Compose project mounts as /opt/data: the paths
  # inside the file are the container's, and the dump runs inside it.
  local meta=$hermes_data_dir/.pg0/instances/$pg_instance/instance.json
  [ -r "$meta" ] || fail "cannot read $meta"
  local port username password database installation version
  port=$(sed -n 's/.*"port"[[:space:]]*:[[:space:]]*\([0-9][0-9]*\).*/\1/p' "$meta")
  username=$(sed -n 's/.*"username"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$meta")
  password=$(sed -n 's/.*"password"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$meta")
  database=$(sed -n 's/.*"database"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$meta")
  installation=$(sed -n 's/.*"installation_dir"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$meta")
  version=$(sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$meta")
  if [ -z "$port" ] || [ -z "$username" ] || [ -z "$database" ] ||
    [ -z "$installation" ] || [ -z "$version" ]; then
    fail "cannot read the connection facts from $meta"
  fi
  local pg_dump=$installation/$version/bin/pg_dump

  mkdir -p "$backup_dir"
  # mktemp makes the file 0600 root-owned, and the rename into place is
  # atomic within the directory, so a reader never sees half a dump.
  temporary=$(mktemp "$backup_dir/.hindsight.dump.XXXXXX")
  trap 'rm -f "$temporary"' EXIT
  # pipefail is not in play here, but a pg_dump that fails must fail the
  # run, as in engram-backup.sh: the temporary file goes with the trap. No
  # --file: pg_dump writes the custom archive to stdout, and "-" is a
  # literal filename to it, not a stream.
  compose exec -T -u hermes -e PGPASSWORD="$password" hermes \
    "$pg_dump" --host=127.0.0.1 --port="$port" --username="$username" \
    --dbname="$database" --format=custom --no-password >"$temporary" ||
    fail "cannot dump the Hindsight database from the hermes container"
  [ -s "$temporary" ] || fail "pg_dump wrote nothing"
  mv "$temporary" "$dump_file"
  echo "hindsight-dump: wrote $dump_file, $(stat -c %s "$dump_file") bytes"
  publish_metric
}

# The container of the hermes service, empty when the project has none. A
# Compose project that cannot be queried at all is a failure, not a database
# at rest: the state of the container is unknown.
container_id=$(compose ps -q hermes) ||
  fail "cannot query the Compose project in $compose_dir"

if [ -z "$container_id" ] ||
  [ "$(docker inspect -f '{{.State.Running}}' "$container_id" 2>/dev/null)" != true ]; then
  quiescent "the hermes container is not running"
fi

# pg0 runs inside the container as the hermes user. pg0 info is the daemon's
# own check and always answers with JSON, running true or false; a non-zero
# exit means the check itself could not run — the pg0 binary is gone or the
# container died mid-run — which is a failure, not a database at rest.
# shellcheck disable=SC2016 # $pg0 and $1 expand in the container's sh, not here
pg0_json=$(
  compose exec -T -u hermes hermes sh -c '
    for pg0 in /opt/hindsight/venv/lib/python*/site-packages/pg0/bin/pg0; do
      [ -x "$pg0" ] || continue
      "$pg0" info --name "$1" -o json
      exit $?
    done
    exit 127
  ' sh "$pg_instance"
) || fail "cannot ask pg0 in the hermes container whether its instance runs"

if printf '%s\n' "$pg0_json" | grep -q '"running"[[:space:]]*:[[:space:]]*true'; then
  dump
else
  quiescent "pg0 is not running"
fi