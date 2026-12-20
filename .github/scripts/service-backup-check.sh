#!/bin/bash
# The Service backup CI check (ADR-0099), also run by hand from the repository
# root, with Docker. It starts, on a network of its own:
#
#   - pbs: a Proxmox Backup Server in a Debian 13 container, configured by
#     storage/pbs/service-backup.yaml, the tasks pbs.yaml runs on the VM
#   - s3: S3Mock, the local S3 of the Engram config check
#   - client: a Debian 13 container with the packages of the service_backup
#     role, which runs its script, as an LXC would
#
# and fails, with a GitHub annotation on the file to blame, when the user or
# its ACL are not set as Git says, a second run is not idempotent, a changed
# password or a fingerprint that differs from Git is not handled, a copy does
# not reach its store encrypted, a copy cannot be restored with the keys of
# the .env, a failure publishes a metric, or the LXC holds what decrypts its
# S3 copy. Everything it starts is removed when it ends.
set -euo pipefail

S3MOCK_IMAGE=adobe/s3mock:5.2.3
DEBIAN_IMAGE=debian:trixie
BUCKET=service-backup
DATA=/srv/backup-test
SCRIPT=platform/roles/service_backup/files/service-backup.sh
TASKS=storage/pbs/service-backup.yaml
# How long each Proxmox Backup Server daemon has to answer once started.
PBS_START_SECONDS=60

run_id=service-backup-$$
network=$run_id
# The repository as the Docker daemon sees it, mounted read-only in the
# containers: the working directory, unless this runs in a container itself.
repo=${REPO_MOUNT:-$(pwd)}
scratch=$(mktemp -d)

fail() {
  echo "::error file=$1::$2"
  exit 1
}

cleanup() {
  docker rm -f "$run_id-pbs" "$run_id-s3" "$run_id-client" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
  rm -rf "$scratch"
}
trap cleanup EXIT

pbs() { docker exec "$run_id-pbs" "$@"; }
client() { docker exec "$run_id-client" "$@"; }

docker network create "$network" >/dev/null
docker run -d --name "$run_id-s3" --network "$network" --network-alias s3 "$S3MOCK_IMAGE" >/dev/null
# The server's daemons need /run on a tmpfs, and the proxy runs as the backup
# user, as systemd starts them on the VM.
docker run -d --name "$run_id-pbs" --network "$network" --network-alias pbs --tmpfs /run \
  -v "$repo:/repo:ro" "$DEBIAN_IMAGE" sleep infinity >/dev/null
docker run -d --name "$run_id-client" --network "$network" \
  -v "$repo:/repo:ro" "$DEBIAN_IMAGE" sleep infinity >/dev/null

# The Proxmox repository, with the key and checksum of the service_backup
# role, in both containers: the server from pbs-no-subscription, as on the VM,
# and the client from pbs-client, as in an LXC.
repository() {
  docker exec -e COMPONENT="$2" -e URI="$3" "$1" bash -euc '
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq && apt-get install -y -qq curl ca-certificates >/dev/null
    checksum=$(sed -n "s/^ *checksum: sha256://p" /repo/platform/roles/service_backup/tasks/main.yaml)
    curl -fsSL -o /usr/share/keyrings/proxmox.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg
    echo "$checksum  /usr/share/keyrings/proxmox.gpg" | sha256sum --check --quiet
    printf "Types: deb\nURIs: %s\nSuites: trixie\nComponents: %s\nSigned-By: /usr/share/keyrings/proxmox.gpg\n" \
      "$URI" "$COMPONENT" > /etc/apt/sources.list.d/proxmox.sources
    apt-get update -qq'
}
repository "$run_id-pbs" pbs-no-subscription http://download.proxmox.com/debian/pbs ||
  fail platform/roles/service_backup/tasks/main.yaml "the Proxmox key does not match its checksum, or its repository is unreachable"
repository "$run_id-client" main http://download.proxmox.com/debian/pbs-client ||
  fail platform/roles/service_backup/tasks/main.yaml "the Proxmox key does not match its checksum, or its repository is unreachable"

pbs bash -euc '
  export DEBIAN_FRONTEND=noninteractive
  apt-get install -y -qq proxmox-backup-server ansible-core >/dev/null 2>&1' ||
  fail .github/scripts/service-backup-check.sh "proxmox-backup-server does not install on Debian 13"
# The API creates its keys on its first start, and the proxy panics without
# them: the proxy starts once the API has its key and answers. A daemon that
# exits, or does not answer within PBS_START_SECONDS, fails the check with
# both logs.
# Expanded in the container, not here.
# shellcheck disable=SC2016
docker exec -e WAIT="$PBS_START_SECONDS" "$run_id-pbs" bash -euc '
  daemons=/usr/lib/x86_64-linux-gnu/proxmox-backup
  down() {
    echo "$1" >&2
    for log in /var/log/api.log /var/log/proxy.log; do
      echo "--- $log" >&2
      cat "$log" >&2 || true
    done
    exit 1
  }
  # Returns once the check passes; fails as soon as the daemon exits, or once
  # WAIT seconds have gone by: at most one check and one second later, since
  # the deadline is read between checks.
  up() {
    local name=$1 pid=$2 check=$3 deadline=$((SECONDS + WAIT))
    until "$check"; do
      kill -0 "$pid" 2>/dev/null || down "$name exited before it answered"
      ((SECONDS < deadline)) || down "$name did not answer within $WAIT seconds"
      sleep 1
    done
  }
  api() { [ -s /etc/proxmox-backup/authkey.key ] && curl -s --max-time 1 -o /dev/null http://127.0.0.1:82/; }
  proxy() { curl -sk --max-time 1 -o /dev/null https://127.0.0.1:8007/; }
  mkdir -p /run/proxmox-backup && chown backup:backup /run/proxmox-backup
  nohup "$daemons/proxmox-backup-api" >/var/log/api.log 2>&1 &
  up "proxmox-backup-api, on 127.0.0.1:82," $! api
  nohup setpriv --reuid=backup --regid=backup --init-groups "$daemons/proxmox-backup-proxy" >/var/log/proxy.log 2>&1 &
  up "proxmox-backup-proxy, on 127.0.0.1:8007," $! proxy' ||
  fail .github/scripts/service-backup-check.sh "Proxmox Backup Server did not start; the logs of its API and proxy are above"
pbs bash -euc '
  mkdir -p /data && chown backup:backup /data
  proxmox-backup-manager datastore create nas /data/datastore >/dev/null' ||
  fail .github/scripts/service-backup-check.sh "the datastore of the test server cannot be created"
client bash -euc '
  export DEBIAN_FRONTEND=noninteractive
  apt-get install -y -qq age awscli proxmox-backup-client >/dev/null 2>&1' ||
  fail platform/roles/service_backup/tasks/main.yaml "the packages of the role do not install on Debian 13"

fingerprint=$(pbs openssl x509 -in /etc/proxmox-backup/proxy.pem -noout -fingerprint -sha256 | sed 's/.*=//' | tr 'A-F' 'a-f')

# The tasks of storage/pbs/service-backup.yaml, on the server, with the
# variables pbs.yaml gives them. Prints the recap line of the run.
configure() {
  docker exec -e PBS_SERVICE_BACKUP_PASSWORD="$1" -e FINGERPRINT="$2" "$run_id-pbs" bash -euo pipefail -c '
    cd /tmp
    cat > play.yaml <<EOF
- hosts: localhost
  connection: local
  gather_facts: false
  vars:
    pbs_datastore: nas
    pbs_service_backup_password: "{{ lookup(\"ansible.builtin.env\", \"PBS_SERVICE_BACKUP_PASSWORD\") }}"
  tasks:
    - ansible.builtin.include_vars: /repo/platform/roles/service_backup/defaults/main.yaml
    # Over the empty one of the defaults; include_vars wins over task vars.
    - ansible.builtin.set_fact:
        service_backup_pbs_fingerprint: "{{ lookup(\"ansible.builtin.env\", \"FINGERPRINT\") }}"
    - ansible.builtin.include_tasks: /repo/storage/pbs/service-backup.yaml
EOF
    ansible-playbook -i localhost, play.yaml 2>&1 | tee /tmp/play.log | grep -E "^localhost +:" || { tail -n 20 /tmp/play.log >&2; exit 1; }'
}
changed() { sed -n 's/.* changed=\([0-9]*\) .*/\1/p' <<<"$1"; }

password=$(openssl rand -hex 16)
recap=$(configure "$password" "$fingerprint") || fail "$TASKS" "the tasks failed on a new server"
[ "$(changed "$recap")" != 0 ] || fail "$TASKS" "the first run changed nothing: $recap"
recap=$(configure "$password" "$fingerprint") || fail "$TASKS" "the second run failed"
[ "$(changed "$recap")" = 0 ] || fail "$TASKS" "a second run is not idempotent: $recap"
acl=$(pbs proxmox-backup-manager acl list --output-format json)
[ "$(jq -c '[.[] | select(.ugid == "service-backup@pbs") | [.path, .roleid]]' <<<"$acl")" = '[["/datastore/nas","DatastoreBackup"]]' ] ||
  fail "$TASKS" "service-backup@pbs does not have exactly DatastoreBackup on /datastore/nas: $acl"
# No fingerprint in Git yet, as before the server is installed: the tasks
# print it instead of failing the deploy.
configure "$password" "" >/dev/null 2>&1 || fail "$TASKS" "an empty fingerprint in Git failed the tasks"
pbs grep -qF "to $fingerprint, so the LXC" /tmp/play.log || fail "$TASKS" "an empty fingerprint in Git does not print the server's"
other_fingerprint=$(printf '%s' "$fingerprint" | tr '0-9a-f' '1-9a-f0')
if recap=$(configure "$password" "$other_fingerprint" 2>&1); then
  pbs tail -n 30 /tmp/play.log
  fail "$TASKS" "a fingerprint in Git that differs from the server's did not fail: $recap"
fi

# The keys of the .env, as the role writes them, and the data of the service.
age-keygen -o "$scratch/identity" 2>/dev/null
age-keygen -o "$scratch/other-identity" 2>/dev/null
recipient=$(age-keygen -y "$scratch/identity")
client proxmox-backup-client key create /tmp/pbs-key.json --kdf none >/dev/null 2>&1
pbs_key=$(client base64 --wrap 0 /tmp/pbs-key.json)
client rm /tmp/pbs-key.json
canary="Data of the test service: $(openssl rand -hex 8)"
write_credentials() {
  printf '%s\n' "PBS_SERVICE_BACKUP_PASSWORD=$1" "PBS_ENCRYPTION_KEY=$pbs_key" \
    SERVICE_BACKUP_AWS_ACCESS_KEY_ID=ci SERVICE_BACKUP_AWS_SECRET_ACCESS_KEY=ci |
    docker exec -i "$run_id-client" sh -c 'mkdir -p /etc/service-backup && umask 077 && cat > /etc/service-backup/credentials'
}
write_credentials "$password"
client sh -c "mkdir -p $DATA/nested /var/lib/alloy/textfile && echo '$canary' > $DATA/nested/canary"
docker run --rm --network "$network" -e AWS_ACCESS_KEY_ID=ci -e AWS_SECRET_ACCESS_KEY=ci \
  -e AWS_DEFAULT_REGION=eu-south-2 amazon/aws-cli:2.23.6 --endpoint-url http://s3:9090 s3 mb "s3://$BUCKET" >/dev/null

# The script, as service-backup@<copy>.service runs it.
backup() {
  docker exec -e SERVICE_BACKUP_NAME=backup-test -e SERVICE_BACKUP_PATHS="$DATA" \
    -e SERVICE_BACKUP_RECIPIENT="$recipient" -e SERVICE_BACKUP_BUCKET="$BUCKET" \
    -e AWS_DEFAULT_REGION=eu-south-2 -e AWS_ENDPOINT_URL="${ENDPOINT:-http://s3:9090}" \
    -e PBS_REPOSITORY=service-backup@pbs@pbs:nas -e PBS_FINGERPRINT="$fingerprint" \
    "$run_id-client" bash "/repo/$SCRIPT" "$@"
}
metric() { client sed -n "s/^service_backup_last_success_timestamp_seconds{copy=\"$1\"} //p" "/var/lib/alloy/textfile/service-backup-$1.prom" 2>/dev/null; }
pbs_client() {
  docker exec -e PBS_PASSWORD="$password" -e PBS_FINGERPRINT="$fingerprint" \
    -e PBS_REPOSITORY=service-backup@pbs@pbs:nas "$run_id-client" proxmox-backup-client "$@"
}
objects() {
  docker run --rm --network "$network" -e AWS_ACCESS_KEY_ID=ci -e AWS_SECRET_ACCESS_KEY=ci \
    -e AWS_DEFAULT_REGION=eu-south-2 amazon/aws-cli:2.23.6 --endpoint-url http://s3:9090 \
    s3api list-objects-v2 --bucket "$BUCKET" --query 'Contents[].Key' --output text
}

# A failed copy fails the run and publishes nothing: a wrong password, a
# missing path, an S3 that does not answer.
write_credentials wrong-password
! backup pbs 2>/dev/null || fail "$SCRIPT" "a wrong password did not fail the copy to Proxmox Backup Server"
write_credentials "$password"
! docker exec -e SERVICE_BACKUP_NAME=backup-test -e SERVICE_BACKUP_PATHS="$DATA /srv/missing" \
  "$run_id-client" bash "/repo/$SCRIPT" s3 2>/dev/null || fail "$SCRIPT" "a missing path did not fail the backup"
! ENDPOINT=http://127.0.0.1:1 backup s3 2>/dev/null || fail "$SCRIPT" "a failed upload did not fail the copy to S3"
[ -z "$(metric pbs)$(metric s3)" ] || fail "$SCRIPT" "a failed copy published a last success"
[ "$(objects)" = None ] || fail "$SCRIPT" "a failed copy left an object in the bucket: $(objects)"

backup pbs || fail "$SCRIPT" "the copy to Proxmox Backup Server failed"
backup s3 || fail "$SCRIPT" "the copy to S3 failed"
for copy in pbs s3; do
  value=$(metric "$copy")
  if ! [[ $value =~ ^[0-9]+$ ]] || (($(date +%s) - value >= 300)); then
    fail "$SCRIPT" "service-backup-$copy.prom has no recent last success: '$value'"
  fi
done

# Proxmox Backup Server: one snapshot of host/backup-test, every archive
# encrypted, restored with the key of the .env, and unreadable without it.
snapshots=$(pbs_client snapshot list --output-format json)
[ "$(jq -r '[.[] | "\(.["backup-type"])/\(.["backup-id"])"] | unique | join(",")' <<<"$snapshots")" = host/backup-test ] ||
  fail "$SCRIPT" "the server holds other backups than host/backup-test: $snapshots"
[ "$(jq -r '[.[].files[] | select(.filename | endswith(".didx")) | .["crypt-mode"]] | unique | join(",")' <<<"$snapshots")" = encrypt ] ||
  fail "$SCRIPT" "an archive on the server is not encrypted: $snapshots"
snapshot=$(jq -r '.[0] | "host/\(.["backup-id"])/\(.["backup-time"] | todate)"' <<<"$snapshots")
printf '%s' "$pbs_key" | docker exec -i "$run_id-client" sh -c 'base64 --decode > /tmp/key.json'
pbs_client restore "$snapshot" srv-backup-test.pxar /tmp/restored-pbs --keyfile /tmp/key.json >/dev/null 2>&1 ||
  fail docs/operations/backups.md "the copy on the server cannot be restored with PBS_ENCRYPTION_KEY"
[ "$(client cat /tmp/restored-pbs/nested/canary)" = "$canary" ] ||
  fail "$SCRIPT" "the copy restored from the server differs from the data"
! pbs_client restore "$snapshot" srv-backup-test.pxar /tmp/restored-nokey >/dev/null 2>&1 ||
  fail "$SCRIPT" "the copy on the server is restored without the key"
! pbs grep -raqF "$canary" /data/datastore ||
  fail "$SCRIPT" "the data is readable in the datastore"

# S3: one object, an age file without the data in it, which only the identity
# of the .env decrypts. The LXC holds no identity at all.
key=$(objects)
[[ $key =~ ^backup-test/[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{6}Z\.tar\.age$ ]] ||
  fail "$SCRIPT" "the bucket holds '$key', not one backup-test/<date>.tar.age"
docker run --rm --network "$network" -e AWS_ACCESS_KEY_ID=ci -e AWS_SECRET_ACCESS_KEY=ci \
  -e AWS_DEFAULT_REGION=eu-south-2 amazon/aws-cli:2.23.6 --endpoint-url http://s3:9090 \
  s3 cp --only-show-errors "s3://$BUCKET/$key" - > "$scratch/backup.tar.age"
[ "$(head -c 21 "$scratch/backup.tar.age")" = age-encryption.org/v1 ] || fail "$SCRIPT" "the object is not an age file"
! grep -aqF "$canary" "$scratch/backup.tar.age" || fail "$SCRIPT" "the data is readable in the object"
! age --decrypt --identity "$scratch/other-identity" "$scratch/backup.tar.age" >/dev/null 2>&1 ||
  fail "$SCRIPT" "another age identity decrypts the object"
mkdir "$scratch/restored"
age --decrypt --identity "$scratch/identity" "$scratch/backup.tar.age" | tar --extract --directory "$scratch/restored" ||
  fail docs/operations/backups.md "the copy in S3 cannot be restored with the identity of the .env"
[ "$(cat "$scratch/restored$DATA/nested/canary")" = "$canary" ] || fail "$SCRIPT" "the copy restored from S3 differs from the data"
! client grep -rqs AGE-SECRET-KEY- /etc /opt /var/lib /usr/local ||
  fail platform/roles/service_backup/tasks/main.yaml "the LXC holds an age identity, which would decrypt its copies in S3"

# A copy that cannot publish its metric fails, so it is retried and alerts.
! docker exec -e TEXTFILE_DIR=/nonexistent -e SERVICE_BACKUP_NAME=backup-test -e SERVICE_BACKUP_PATHS="$DATA" \
  -e SERVICE_BACKUP_RECIPIENT="$recipient" -e SERVICE_BACKUP_BUCKET="$BUCKET" -e AWS_DEFAULT_REGION=eu-south-2 \
  -e AWS_ENDPOINT_URL=http://s3:9090 "$run_id-client" bash "/repo/$SCRIPT" s3 >/dev/null 2>&1 ||
  fail "$SCRIPT" "an unwritable textfile directory did not fail the copy"

# A password changed in the .env: the next run sets it on the server, and the
# backups made with the old one are still the user's.
password=$(openssl rand -hex 16)
configure "$password" "$fingerprint" >/dev/null || fail "$TASKS" "a changed password failed the tasks"
write_credentials "$password"
backup pbs >/dev/null || fail "$TASKS" "the copy failed after the password changed"
[ "$(pbs_client snapshot list --output-format json | jq length)" = 2 ] ||
  fail "$TASKS" "the user does not see both backups after its password changed"

echo "service-backup-check: every check passed"
