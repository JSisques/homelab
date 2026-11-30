#!/bin/sh
# Publishes the state of every Docker container of the LXC as a textfile
# metric (ADR-0049), so Alloy serves it without access to the Docker socket.
# Installed by the platform base role as /usr/local/sbin/container-metrics and
# run every minute by container-metrics.timer, as root.
#
# Per container, labelled with its name:
#
#   container_running         1 while it runs; 0 when stopped, restarting,
#                             paused or created
#   container_restart_count   the times Docker restarted it since it was created
#   container_healthy         1 while its health check passes, 0 otherwise; only
#                             for an image that defines a health check
#
# An LXC with no containers gets an empty file. When Docker cannot be read,
# the file is removed, so no old state is served, and the run fails. The
# textfile directory can be changed through the environment, for the tests.
set -u

textfile_dir=${TEXTFILE_DIR:-/var/lib/alloy/textfile}
file=$textfile_dir/containers.prom
temporary=$textfile_dir/.containers.prom.tmp

fail() { echo "container-metrics: $*" >&2; }

# One line per container: /name status restart-count [health].
read_containers() {
  ids=$(docker ps -aq) || return 1
  [ -n "$ids" ] || return 0
  # shellcheck disable=SC2086 # one argument per ID
  docker inspect --format \
    '{{.Name}} {{.State.Status}} {{.RestartCount}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' \
    $ids
}

# Every sample of a metric goes together, after its HELP and TYPE, as the
# text format requires. A metric with no samples is left out.
render() {
  awk '
    NF >= 3 {
      n++
      name[n] = substr($1, 2)
      running[n] = ($2 == "running") ? 1 : 0
      restarts[n] = $3 + 0
      health[n] = $4
    }
    END {
      if (n == 0) exit
      print "# HELP container_running Whether the container is running."
      print "# TYPE container_running gauge"
      for (i = 1; i <= n; i++) printf "container_running{name=\"%s\"} %d\n", name[i], running[i]
      print "# HELP container_restart_count The times Docker restarted the container since it was created."
      print "# TYPE container_restart_count gauge"
      for (i = 1; i <= n; i++) printf "container_restart_count{name=\"%s\"} %d\n", name[i], restarts[i]
      header = 0
      for (i = 1; i <= n; i++) {
        if (health[i] == "") continue
        if (!header) {
          print "# HELP container_healthy Whether the health check of the container passes."
          print "# TYPE container_healthy gauge"
          header = 1
        }
        printf "container_healthy{name=\"%s\"} %d\n", name[i], (health[i] == "healthy") ? 1 : 0
      }
    }'
}

containers=$(read_containers) || {
  rm -f "$file"
  fail "cannot read the containers from Docker; $file removed"
  exit 1
}

# Written to a temporary file and renamed, so Alloy never reads half a file.
if ! { printf '%s\n' "$containers" | render >"$temporary" && mv "$temporary" "$file"; }; then
  fail "cannot write $file"
  exit 1
fi
