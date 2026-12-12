#!/usr/bin/env python3
"""Publishes the latest non-owner update of the pilot repositories (ADR-0086).

Reads the public GitHub Events API of the three pilot repositories (skills,
portfolio, agent-radar), without a token, and writes both gauges to
pilot-merges.prom, so Alloy can scrape them and the alert of ADR-0086 (#235)
can fire when a merge to main was made by someone other than the owner, or
when the check itself has not run for a while:

    pilot_merges_non_owner_push_timestamp_seconds
        the epoch of the latest PushEvent on refs/heads/main whose actor is
        not the owner, per repository and actor; a smith merge shows as
        jsisques-smith[bot]
    pilot_merges_last_success_timestamp_seconds
        the epoch of the last run that read every repository

Any HTTP, network or JSON error for any repository: one line on stderr and
exit 1, keeping the previous file untouched, so the staleness alert fires
instead of the check failing silently. The API and the textfile directory can
be changed through the environment, for the tests: PILOT_MERGES_API_URL and
TEXTFILE_DIR.
"""

import json
import os
import sys
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

API_URL = os.environ.get("PILOT_MERGES_API_URL", "https://api.github.com")
TEXTFILE_DIR = Path(os.environ.get("TEXTFILE_DIR", "/var/lib/alloy/textfile"))
OUTPUT = TEXTFILE_DIR / "pilot-merges.prom"
TIMEOUT_SECONDS = 20
OWNER = "JSisques"
REPOSITORIES = ("skills", "portfolio", "agent-radar")

PUSH = "pilot_merges_non_owner_push_timestamp_seconds"
LAST_SUCCESS = "pilot_merges_last_success_timestamp_seconds"
PUSH_HELP = "The latest push to main of a pilot repository by anyone but the owner."
LAST_SUCCESS_HELP = "The time of the last run that read every pilot repository."


def fetch_events(repository):
    """The events of one repository, as the list the API prints."""
    url = f"{API_URL}/repos/{OWNER}/{repository}/events?per_page=100"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "pilot-merges-metrics",
        },
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def unix_seconds(created_at):
    """The epoch of an ISO 8601 `created_at` like 2026-12-09T08:41:03Z."""
    moment = datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    return int(moment.timestamp())


def collect():
    """The latest epoch of every (repository, actor) that pushed to main."""
    pairs = {}
    for repository in REPOSITORIES:
        try:
            for event in fetch_events(repository):
                if event["type"] != "PushEvent":
                    continue
                if event["payload"]["ref"] != "refs/heads/main":
                    continue
                actor = event["actor"]["login"]
                if actor == OWNER:
                    continue
                timestamp = unix_seconds(event["created_at"])
                key = (repository, actor)
                if key not in pairs or timestamp > pairs[key]:
                    pairs[key] = timestamp
        # OSError covers the HTTP errors and the network failures of urlopen;
        # KeyError, TypeError and ValueError a malformed event or timestamp.
        except (OSError, KeyError, TypeError, ValueError) as exc:
            print(
                f"pilot-merges-metrics: cannot read the events of {repository}: {exc}",
                file=sys.stderr,
            )
            sys.exit(1)
    return pairs


def escape(value):
    """A label value, with the characters Prometheus escapes."""
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def write(pairs):
    # Written to a temporary file and renamed, so Alloy never reads half a
    # file; mode 0644 because Alloy reads it as another user.
    temporary = TEXTFILE_DIR / ".pilot-merges.prom.tmp"
    lines = [f"# HELP {PUSH} {PUSH_HELP}", f"# TYPE {PUSH} gauge"]
    for (repository, actor), timestamp in sorted(pairs.items()):
        labels = f'repository="{escape(repository)}",actor="{escape(actor)}"'
        lines.append(f"{PUSH}{{{labels}}} {timestamp}")
    lines += [
        f"# HELP {LAST_SUCCESS} {LAST_SUCCESS_HELP}",
        f"# TYPE {LAST_SUCCESS} gauge",
        f"{LAST_SUCCESS} {int(time.time())}",
    ]
    try:
        temporary.write_text("\n".join(lines) + "\n")
        temporary.chmod(0o644)
        temporary.replace(OUTPUT)
    except OSError as exc:
        print(f"pilot-merges-metrics: cannot write {OUTPUT}: {exc}", file=sys.stderr)
        sys.exit(1)


def main():
    write(collect())


if __name__ == "__main__":
    main()
