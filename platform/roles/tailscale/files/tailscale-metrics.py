#!/usr/bin/env python3
"""Publishes Tailscale's connection state as textfile metrics.

Runs `tailscale status --json` and writes both gauges to tailscale.prom, so
Alloy can scrape them and the alert (#207) can fire when the node is not
Running or has not reached the control plane for 15 minutes:

    tailscale_backend_running                     1 when BackendState is
                                                  "Running", else 0
    tailscale_control_last_contact_timestamp_seconds
                                                  the epoch of the last run
                                                  that saw BackendState
                                                  "Running" and Self.Online,
                                                  kept otherwise, 0 = never

`tailscale status --json` has no last-contact time for the node itself, so
the timestamp is the time of the last successful run, not of an actual
contact: it only moves forward while the node stays Running and Online.

When tailscaled is stopped the command fails, is missing, hangs or prints
invalid JSON: the collector reports 0, keeps the previous timestamp, says one
line on stderr, still writes the file and exits 0, so the timer keeps running
and the alert fires because running is 0. The paths and the timeout can be
changed through the environment, for the tests: TAILSCALE_BIN, TEXTFILE_DIR
and TAILSCALE_STATUS_TIMEOUT, in seconds; a value that is not more than 0
and at most 3600 falls back to 30.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

TAILSCALE_BIN = os.environ.get("TAILSCALE_BIN", "tailscale")
TEXTFILE_DIR = Path(os.environ.get("TEXTFILE_DIR", "/var/lib/alloy/textfile"))
OUTPUT = TEXTFILE_DIR / "tailscale.prom"
DEFAULT_TIMEOUT_SECONDS = 30


def status_timeout():
    """The timeout of `tailscale status`, the default unless it is 0 to 3600 seconds."""
    try:
        value = float(os.environ.get("TAILSCALE_STATUS_TIMEOUT", DEFAULT_TIMEOUT_SECONDS))
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS
    # At most an hour: NaN, infinity and huge values fall back too.
    return value if 0 < value <= 3600 else DEFAULT_TIMEOUT_SECONDS


TIMEOUT_SECONDS = status_timeout()

RUNNING = "tailscale_backend_running"
LAST_CONTACT = "tailscale_control_last_contact_timestamp_seconds"
RUNNING_HELP = "Whether `tailscale status --json` reports BackendState Running."
CONTACT_HELP = "The time of the last run that saw BackendState Running and Self.Online."


def previous_timestamp():
    """The timestamp already in the file, 0 when there is none."""
    try:
        lines = OUTPUT.read_text().splitlines()
    except OSError:
        return 0
    for line in lines:
        if line.startswith(LAST_CONTACT + " "):
            try:
                return int(line.partition(" ")[2])
            except ValueError:
                return 0
    return 0


def status():
    """Run `tailscale status --json`. Returns (status, error message)."""
    try:
        result = subprocess.run(
            [TAILSCALE_BIN, "status", "--json"],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return None, f"`{TAILSCALE_BIN} status --json` timed out after {TIMEOUT_SECONDS:g}s"
    except OSError as exc:
        return None, f"cannot run `{TAILSCALE_BIN} status --json`: {exc}"
    if result.returncode != 0:
        return None, f"`{TAILSCALE_BIN} status --json` exited {result.returncode}"
    try:
        return json.loads(result.stdout), None
    except json.JSONDecodeError:
        return None, "`tailscale status --json` did not print valid JSON"


def write(running, timestamp):
    # Written to a temporary file and renamed, so Alloy never reads half a
    # file; mode 0644 because Alloy reads it as another user.
    temporary = TEXTFILE_DIR / ".tailscale.prom.tmp"
    text = (
        f"# HELP {RUNNING} {RUNNING_HELP}\n"
        f"# TYPE {RUNNING} gauge\n"
        f"{RUNNING} {running}\n"
        f"# HELP {LAST_CONTACT} {CONTACT_HELP}\n"
        f"# TYPE {LAST_CONTACT} gauge\n"
        f"{LAST_CONTACT} {timestamp}\n"
    )
    try:
        temporary.write_text(text)
        temporary.chmod(0o644)
        temporary.replace(OUTPUT)
    except OSError as exc:
        print(f"tailscale-metrics: cannot write {OUTPUT}: {exc}", file=sys.stderr)
        sys.exit(1)


def main():
    running = 0
    timestamp = previous_timestamp()
    state, error = status()
    if error:
        print(
            f"tailscale-metrics: {error}; reporting 0 and keeping the previous timestamp",
            file=sys.stderr,
        )
    else:
        running = 1 if state.get("BackendState") == "Running" else 0
        self_ = state.get("Self")
        if running and isinstance(self_, dict) and self_.get("Online") is True:
            timestamp = int(time.time())
    write(running, timestamp)


if __name__ == "__main__":
    main()
