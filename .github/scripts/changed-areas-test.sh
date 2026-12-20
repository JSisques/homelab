#!/bin/bash
# Tests changed-areas.sh on pull requests built in scratch repositories, each
# merged with --no-ff as GitHub checks a pull request out: one merge commit
# whose first parent is the base. A missed path skips a check, so each case
# names the areas it must select (ADR-0089).
set -eu

script=$(cd "$(dirname "$0")" && pwd)/changed-areas.sh
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
failures=0
count=0

git() { command git -c user.name=ci -c user.email=ci@example.com -c init.defaultBranch=main "$@"; }

# A repository whose base holds a file in the work container folder, the
# one the move cases move.
new_repo() {
  count=$((count + 1))
  repo=$scratch/$count
  git init -q "$repo"
  mkdir -p "$repo/ai/smith/work-container"
  printf '1\n2\n3\n4\n' > "$repo/ai/smith/work-container/helper.sh"
  git -C "$repo" add -A
  git -C "$repo" commit -qm base
}

# A pull request whose one commit is what "$@" does in the repository,
# merged after another commit on main.
pull_request() {
  git -C "$repo" switch -qc pr
  (cd "$repo" && "$@")
  git -C "$repo" add -A
  git -C "$repo" commit -qm change
  git -C "$repo" switch -q main
  echo other > "$repo/other.txt"
  git -C "$repo" add -A
  git -C "$repo" commit -qm other
  git -C "$repo" merge -q --no-ff pr -m merge
}

change() { mkdir -p "$(dirname "$1")" && echo change >> "$1"; }
move() { mkdir -p "$(dirname "$1")" && git mv ai/smith/work-container/helper.sh "$1"; }

# <case> <event> <smith engram squid backup hermes, or "fails">. The keys are
# the outputs the workflow reads, so they are compared too, in order.
expect() {
  local out got want smith engram squid backup hermes
  if out=$(cd "$repo" && EVENT=$2 bash "$script" 2>/dev/null); then
    got=$(printf '%s\n' "$out" | xargs)
  else
    got=fails
  fi
  want=$3
  if [ "$want" != fails ]; then
    read -r smith engram squid backup hermes <<< "$want"
    want="smith=$smith engram=$engram squid=$squid backup=$backup hermes=$hermes"
  fi
  if [ "$got" = "$want" ]; then
    echo "ok: $1: $got"
  else
    echo "FAIL: $1: $got, not $want"
    failures=$((failures + 1))
  fi
}

# <path> <smith engram squid backup hermes>: a pull request that changes one file.
changes() {
  new_repo
  pull_request change "$1"
  expect "a change to $1" pull_request "$2"
}

changes monitoring/prometheus/rules.yaml "false false false false false"
changes docs/operations/ai.md "false false false false false"
changes ai/smith/daemon/src/smith_daemon/daemon.py "false false false false false"
changes ai/lxc.yamlx "false false false false false"
changes ai/smith/work-container/Dockerfile "true true true false false"
changes ai/smith/work-container/entrypoint.sh "true true false false false"
changes ai/engram/compose.yaml "false true false false false"
changes ai/backup-bucket/iam-policy.json "false true false false false"
changes platform/roles/engram_backup/files/engram-backup.sh "false true true false false"
changes platform/roles/grafana/tasks/main.yaml "false false true false false"
changes platform/base.yaml "false false true false false"
changes network/lxc.yaml "false false true true false"
changes ai/lxc.yaml "false false true true false"
changes platform/roles/service_backup/files/service-backup.sh "false false true true false"
changes storage/pbs/service-backup.yaml "false false false true false"
changes storage/backup-bucket/iam-policy.json "false false false true false"
changes monitoring/monitoring/prometheus/rules/service-backup.yaml "false false false true false"
changes ai/hermes/image/Dockerfile "false false false false true"
changes monitoring/monitoring/prometheus/rules/backup.yaml "false false false false false"
changes .github/workflows/ci.yml "true true true true true"
changes .github/scripts/changed-areas.sh "true true true true true"
# Names git quotes without -z.
changes "ai/smith/work-container/ñandú.sh" "true true false false false"
changes "network/a b.txt" "false false true false false"
changes 'ai/smith/work-container/a"b\c.sh' "true true false false false"
changes "$(printf 'ai/smith/work-container/a\tb')" "true true false false false"

# A file moved out of a folder counts for the folder it left.
new_repo
pull_request move scripts/helper.sh
expect "a move out of the work container folder" pull_request "true true false false false"
new_repo
pull_request move network/helper.sh
expect "a move from the work container folder to network/" pull_request "true true true false false"

# Anything other than a pull request's merge commit runs every job.
new_repo
pull_request change monitoring/x
expect "a push" push "true true true true true"
new_repo
change "$repo/monitoring/x"
git -C "$repo" add -A
git -C "$repo" commit -qm change
expect "a commit that is not a merge" pull_request "true true true true true"

# A failed diff fails the script, so the job fails and every check runs.
new_repo
pull_request change monitoring/x
mkdir "$scratch/bin"
# Expanded by the wrapper, not here.
# shellcheck disable=SC2016
printf '#!/bin/sh\nfor a; do [ "$a" = diff ] && { echo "fatal: bad object" >&2; exit 128; }; done\nexec %s "$@"\n' \
  "$(type -P git)" > "$scratch/bin/git"
chmod +x "$scratch/bin/git"
PATH=$scratch/bin:$PATH expect "a failed diff" pull_request fails

echo "$failures failures"
[ "$failures" = 0 ]
