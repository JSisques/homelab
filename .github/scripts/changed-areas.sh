#!/bin/bash
# Which of the slow CI jobs a pull request needs (ADR-0089). Prints one
# `<area>=true` or `<area>=false` line per job, for $GITHUB_OUTPUT, and the
# changed files on stderr. Run in the checkout of the pull request's merge
# commit, with EVENT set to github.event_name.
#
# A pull request is checked out as its merge commit, whose first parent is
# the base: their diff is what the pull request changes. Anything else, a
# push to main or a commit that is not a merge, runs every job, as does a
# change under .github/, which holds the workflows and this script.
set -eu

changed=$(mktemp)
trap 'rm -f "$changed"' EXIT
all=false
if [ "${EVENT:-}" = pull_request ] && git rev-parse -q --verify 'HEAD^2' >/dev/null; then
  # No rename detection, so a file moved out of a folder counts for the
  # folder too. NUL-separated, so no name is quoted and every name matches
  # the patterns. No pipe, so a failed diff fails the script.
  git diff -z --name-only --no-renames 'HEAD^1' HEAD > "$changed"
  tr '\0' '\n' < "$changed" >&2
else
  echo "${EVENT:-no event}, not a pull request's merge commit: every job runs" >&2
  all=true
fi

area() {
  if [ "$all" = true ] || grep -qzE "^\.github/|$2" "$changed"; then
    echo "$1=true"
  else
    echo "$1=false"
  fi
}

# What each job reads: its build context, the roles, inventories and scripts
# it applies, and the files it checks.
area smith '^ai/smith/work-container/'
area engram '^(ai/engram/|ai/backup-bucket/|platform/roles/engram_backup/|ai/smith/work-container/)'
area squid '^(platform/|network/|ai/lxc\.yaml$|ai/smith/work-container/Dockerfile$)'
area backup '^(platform/roles/service_backup/|storage/|monitoring/monitoring/prometheus/rules/service-backup\.yaml$|[^/]+/lxc\.yaml$)'
area hermes '^ai/hermes/image/'
