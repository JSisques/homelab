#!/bin/bash
# Backs up the data an LXC declares to one copy (ADR-0099):
#
#   service-backup pbs   to Proxmox Backup Server, encrypted by its client
#                        with the key of the .env, as the backup host/<LXC>,
#                        one archive per path
#   service-backup s3    to S3, as one tar encrypted with age for the public
#                        recipient of the LXC, <LXC>/<UTC date and time>.tar.age
#
# Installed by the service_backup role as /usr/local/sbin/service-backup and
# run every day by service-backup@<copy>.timer, as root. The LXC holds only
# the recipient of age, so it cannot decrypt its own copies in S3.
#
# Once the copy succeeds, and only then, the time is published as
#
#   service_backup_last_success_timestamp_seconds{copy="<copy>"}
#
# in service-backup-<copy>.prom of the textfile directory of Alloy, where the
# ServiceBackupStale alert reads it. A failed run keeps the previous value,
# exits 1 and logs why to the journal.
#
# Read from the environment, set by service-backup@.service:
#
#   SERVICE_BACKUP_NAME       the LXC, which names its backups
#   SERVICE_BACKUP_PATHS      the absolute paths to back up, space-separated
#   SERVICE_BACKUP_RECIPIENT  the public age key, age1... (s3)
#   SERVICE_BACKUP_BUCKET     the bucket (s3)
#   AWS_DEFAULT_REGION        the bucket's region (s3)
#   PBS_REPOSITORY            user@host:datastore (pbs)
#   PBS_FINGERPRINT           the server's certificate fingerprint (pbs)
#
# The keys are read from the credentials file the role writes, and only the
# ones the copy needs. The credentials file, textfile directory and temporary
# directory can be changed through the environment, and the S3 endpoint with
# AWS_ENDPOINT_URL, for the tests.
set -euo pipefail

credentials_file=${CREDENTIALS_FILE:-/etc/service-backup/credentials}
textfile_dir=${TEXTFILE_DIR:-/var/lib/alloy/textfile}

fail() {
  echo "service-backup: $*" >&2
  exit 1
}

# The value of one key of the credentials file, KEY=value lines.
secret() {
  local value
  value=$(sed -n "s/^$1=//p" "$credentials_file" | tail -n 1)
  [ -n "$value" ] || fail "$1 is missing or empty in $credentials_file"
  printf '%s' "$value"
}

copy=${1:-}
case $copy in
  pbs | s3) ;;
  *) fail "usage: service-backup pbs|s3" ;;
esac

: "${SERVICE_BACKUP_NAME:?is not set}"
: "${SERVICE_BACKUP_PATHS:?is not set}"
[ -r "$credentials_file" ] || fail "cannot read $credentials_file"

read -r -a paths <<<"$SERVICE_BACKUP_PATHS"
for path in "${paths[@]}"; do
  [[ $path == /* ]] || fail "$path is not an absolute path"
  [ -d "$path" ] || fail "$path is not a directory"
done

umask 077
work=$(mktemp -d "${TMPDIR:-/var/tmp}/service-backup.XXXXXX")
trap 'rm -rf "$work"' EXIT

case $copy in
  pbs)
    : "${PBS_REPOSITORY:?is not set}"
    : "${PBS_FINGERPRINT:?is not set}"
    PBS_PASSWORD=$(secret PBS_SERVICE_BACKUP_PASSWORD)
    export PBS_PASSWORD PBS_REPOSITORY PBS_FINGERPRINT
    # The .env holds the base64 of the key file, which the client reads from
    # a file only. It lives in the temporary directory, mode 0600, for the run.
    secret PBS_ENCRYPTION_KEY | base64 --decode >"$work/key.json" ||
      fail "PBS_ENCRYPTION_KEY is not base64"
    # One archive per path, named after it: /var/lib/hermes is
    # var-lib-hermes.pxar.
    archives=()
    for path in "${paths[@]}"; do
      name=${path#/}
      archives+=("${name//\//-}.pxar:$path")
    done
    proxmox-backup-client backup "${archives[@]}" \
      --backup-type host --backup-id "$SERVICE_BACKUP_NAME" \
      --keyfile "$work/key.json" --crypt-mode encrypt ||
      fail "cannot back up ${paths[*]} to $PBS_REPOSITORY"
    echo "service-backup: backed up ${paths[*]} to $PBS_REPOSITORY as host/$SERVICE_BACKUP_NAME"
    ;;
  s3)
    : "${SERVICE_BACKUP_RECIPIENT:?is not set}"
    : "${SERVICE_BACKUP_BUCKET:?is not set}"
    AWS_ACCESS_KEY_ID=$(secret SERVICE_BACKUP_AWS_ACCESS_KEY_ID)
    AWS_SECRET_ACCESS_KEY=$(secret SERVICE_BACKUP_AWS_SECRET_ACCESS_KEY)
    export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY
    encrypted=$work/backup.tar.age
    key=$SERVICE_BACKUP_NAME/$(date -u +%Y-%m-%dT%H%M%SZ).tar.age
    # The tar goes straight into age: the plain archive never touches the
    # disk. pipefail: a tar that fails halfway fails the run, even though age
    # encrypts whatever it received. The paths are stored relative to /.
    tar --create --file - --directory / -- "${paths[@]#/}" |
      age --encrypt --recipient "$SERVICE_BACKUP_RECIPIENT" --output "$encrypted" ||
      fail "cannot archive and encrypt ${paths[*]}"
    aws s3 cp --no-progress --only-show-errors "$encrypted" "s3://$SERVICE_BACKUP_BUCKET/$key" ||
      fail "cannot upload s3://$SERVICE_BACKUP_BUCKET/$key"
    echo "service-backup: uploaded s3://$SERVICE_BACKUP_BUCKET/$key, $(stat -c %s "$encrypted") bytes"
    ;;
esac

# Written to a temporary file and renamed, so Alloy never reads half a file.
metric_file=$textfile_dir/service-backup-$copy.prom
temporary=$textfile_dir/.service-backup-$copy.prom.tmp
if ! {
  {
    echo "# HELP service_backup_last_success_timestamp_seconds When the data of the LXC was last backed up to the copy."
    echo "# TYPE service_backup_last_success_timestamp_seconds gauge"
    echo "service_backup_last_success_timestamp_seconds{copy=\"$copy\"} $(date +%s)"
  } >"$temporary" && chmod 0644 "$temporary" && mv "$temporary" "$metric_file"
}; then
  fail "backed up to $copy, but cannot write $metric_file"
fi
