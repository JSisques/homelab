#!/bin/bash
# Dumps the Engram database, encrypts the dump with age for one public
# recipient, and uploads it to S3 (ADR-0057, ADR-0064). Installed by the
# engram_backup role as /usr/local/sbin/engram-backup and run every day by
# engram-backup.timer, as root.
#
# The dump comes from pg_dump in the postgres container of the Compose
# project, so its version always matches the server's, and goes straight into
# age: the plain dump never touches the disk. The encrypted file is uploaded
# only once complete, as engram/<UTC date and time>.dump.age, so a failed
# dump leaves nothing in the bucket.
#
# Once the upload succeeds, and only then, the time is published as
#
#   engram_backup_last_success_timestamp_seconds
#
# in the textfile directory of Alloy, where the EngramBackupStale alert reads
# it. A failed run keeps the previous value, exits 1 and logs why to the
# journal.
#
# Read from the environment, set by engram-backup.service:
#
#   ENGRAM_BACKUP_BUCKET     the bucket
#   ENGRAM_BACKUP_RECIPIENT  the public age key, age1...
#   AWS_DEFAULT_REGION       the bucket's region
#
# The access key of the bucket's IAM user is read from the secrets of the LXC,
# and only those two keys. The Compose project, secrets file and textfile
# directory can be changed through the environment, and the S3 endpoint with
# AWS_ENDPOINT_URL, for the tests.
set -euo pipefail

compose_dir=${COMPOSE_DIR:-/opt/services}
secrets_file=${SECRETS_FILE:-$compose_dir/.secrets}
textfile_dir=${TEXTFILE_DIR:-/var/lib/alloy/textfile}
metric_file=$textfile_dir/engram-backup.prom

fail() {
  echo "engram-backup: $*" >&2
  exit 1
}

# The value of one key of the secrets file, which platform/services.yaml
# writes as KEY=value lines (ADR-0034).
secret() {
  local value
  value=$(sed -n "s/^$1=//p" "$secrets_file" | tail -n 1)
  [ -n "$value" ] || fail "$1 is missing or empty in $secrets_file"
  printf '%s' "$value"
}

: "${ENGRAM_BACKUP_BUCKET:?is not set}"
: "${ENGRAM_BACKUP_RECIPIENT:?is not set}"
[ -r "$secrets_file" ] || fail "cannot read $secrets_file"

AWS_ACCESS_KEY_ID=$(secret ENGRAM_BACKUP_AWS_ACCESS_KEY_ID)
AWS_SECRET_ACCESS_KEY=$(secret ENGRAM_BACKUP_AWS_SECRET_ACCESS_KEY)
export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
encrypted=$work/engram.dump.age
key=engram/$(date -u +%Y-%m-%dT%H%M%SZ).dump.age

# pipefail: a pg_dump that fails halfway fails the run, even though age
# encrypts whatever it received.
docker compose --project-directory "$compose_dir" exec -T postgres \
  pg_dump --username engram --dbname engram --format custom |
  age --encrypt --recipient "$ENGRAM_BACKUP_RECIPIENT" --output "$encrypted" ||
  fail "cannot dump and encrypt the engram database"

aws s3 cp --no-progress --only-show-errors "$encrypted" "s3://$ENGRAM_BACKUP_BUCKET/$key" ||
  fail "cannot upload s3://$ENGRAM_BACKUP_BUCKET/$key"

echo "engram-backup: uploaded s3://$ENGRAM_BACKUP_BUCKET/$key, $(stat -c %s "$encrypted") bytes"

# Written to a temporary file and renamed, so Alloy never reads half a file.
temporary=$textfile_dir/.engram-backup.prom.tmp
if ! {
  {
    echo "# HELP engram_backup_last_success_timestamp_seconds When the last backup of the Engram database was uploaded."
    echo "# TYPE engram_backup_last_success_timestamp_seconds gauge"
    echo "engram_backup_last_success_timestamp_seconds $(date +%s)"
  } >"$temporary" && mv "$temporary" "$metric_file"
}; then
  fail "uploaded s3://$ENGRAM_BACKUP_BUCKET/$key, but cannot write $metric_file"
fi
