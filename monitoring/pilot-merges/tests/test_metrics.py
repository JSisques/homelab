"""Tests for the pilot merge textfile collector (ADR-0086, #235).

The collector is run as a subprocess, like a systemd timer would run it,
against a local HTTP server that answers the GitHub Events API per path, so
the tests exercise the script exactly as deployed: env overrides, atomic
write, exit status and the contents of pilot-merges.prom.

The test that keeps the previous file seeds pilot-merges.prom with fixed
content, so a collector that wrongly wrote on failure would fail it.
"""

import json
import os
import subprocess
import sys
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[3]
    / "platform/roles/pilot_merges/files/pilot-merges-metrics.py"
)

REPOSITORIES = ("skills", "portfolio", "agent-radar")
OWNER = "JSisques"
METRIC = "pilot_merges_non_owner_push_timestamp_seconds"
LAST_SUCCESS = "pilot_merges_last_success_timestamp_seconds"

# A smith push long ago and later, far from the time of any test run.
EARLY = "2026-12-09T08:41:03Z"
LATE = "2026-12-10T09:15:22Z"
LATE_SECONDS = int(datetime(2026, 12, 10, 9, 15, 22, tzinfo=UTC).timestamp())


class Handler(BaseHTTPRequestHandler):
    """Serves one JSON body or status per events path, and records the requests."""

    responses: dict[str, tuple[int, bytes]] = {}
    requested: list[str] = []

    def do_GET(self):
        type(self).requested.append(self.path)
        status, body = type(self).responses.get(self.path.split("?")[0], (404, b"[]"))
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


@contextmanager
def fake_api(responses):
    """A local GitHub API answering `responses` (path -> (status, body bytes))."""
    Handler.responses = dict(responses)
    Handler.requested = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def events_path(repository):
    return f"/repos/{OWNER}/{repository}/events"


def event(event_type, actor, ref=None, created_at=EARLY):
    """One event of the GitHub Events API."""
    payload = {"ref": ref} if ref is not None else {}
    return {
        "type": event_type,
        "actor": {"login": actor},
        "created_at": created_at,
        "payload": payload,
    }


def run_metrics(api_url, textfile_dir):
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "PILOT_MERGES_API_URL": api_url,
            "TEXTFILE_DIR": str(textfile_dir),
        },
    )


def samples(textfile_dir):
    """The sample lines of pilot-merges.prom, without HELP and TYPE."""
    text = (textfile_dir / "pilot-merges.prom").read_text()
    return [line for line in text.splitlines() if line and not line.startswith("#")]


def test_owner_pushes_and_other_events_are_not_reported(tmp_path):
    textfile_dir = tmp_path / "textfile"
    textfile_dir.mkdir()
    events = [
        event("PushEvent", OWNER, "refs/heads/main"),
        event("PushEvent", "some-contributor", "refs/heads/feat-x"),
        event("PullRequestEvent", "jsisques-smith[bot]"),
    ]
    responses = {events_path(repo): (200, json.dumps(events).encode()) for repo in REPOSITORIES}
    with fake_api(responses) as api:
        result = run_metrics(api, textfile_dir)
    assert result.returncode == 0, result.stderr
    lines = samples(textfile_dir)
    assert not [line for line in lines if line.startswith(METRIC)]
    assert [line for line in lines if line.startswith(LAST_SUCCESS)]


def test_a_smith_push_reports_one_sample_with_the_latest_timestamp(tmp_path):
    textfile_dir = tmp_path / "textfile"
    textfile_dir.mkdir()
    responses = {
        events_path("skills"): (
            200,
            json.dumps(
                [
                    event("PushEvent", "jsisques-smith[bot]", "refs/heads/main", EARLY),
                    event("PushEvent", "jsisques-smith[bot]", "refs/heads/main", LATE),
                ]
            ).encode(),
        ),
        events_path("portfolio"): (200, b"[]"),
        events_path("agent-radar"): (200, b"[]"),
    }
    with fake_api(responses) as api:
        result = run_metrics(api, textfile_dir)
    assert result.returncode == 0, result.stderr
    lines = [line for line in samples(textfile_dir) if line.startswith(METRIC)]
    assert lines == [f'{METRIC}{{repository="skills",actor="jsisques-smith[bot]"}} {LATE_SECONDS}']


def test_a_human_collaborator_push_to_main_is_reported(tmp_path):
    textfile_dir = tmp_path / "textfile"
    textfile_dir.mkdir()
    responses = {
        events_path("skills"): (200, b"[]"),
        events_path("portfolio"): (200, b"[]"),
        events_path("agent-radar"): (
            200,
            json.dumps([event("PushEvent", "monikaja", "refs/heads/main", LATE)]).encode(),
        ),
    }
    with fake_api(responses) as api:
        result = run_metrics(api, textfile_dir)
    assert result.returncode == 0, result.stderr
    lines = [line for line in samples(textfile_dir) if line.startswith(METRIC)]
    assert lines == [f'{METRIC}{{repository="agent-radar",actor="monikaja"}} {LATE_SECONDS}']


def test_a_repository_failing_with_500_keeps_the_previous_file(tmp_path):
    textfile_dir = tmp_path / "textfile"
    textfile_dir.mkdir()
    previous = f"{LAST_SUCCESS} 1000\n"
    output = textfile_dir / "pilot-merges.prom"
    output.write_text(previous)
    responses = {
        events_path("skills"): (200, b"[]"),
        events_path("portfolio"): (500, b"Server Error"),
        events_path("agent-radar"): (200, b"[]"),
    }
    with fake_api(responses) as api:
        result = run_metrics(api, textfile_dir)
    assert result.returncode != 0
    assert result.stderr.strip()
    assert output.read_text() == previous
    assert not (textfile_dir / ".pilot-merges.prom.tmp").exists()


def test_a_non_list_answer_fails_and_keeps_the_previous_file(tmp_path):
    textfile_dir = tmp_path / "textfile"
    textfile_dir.mkdir()
    previous = f"{LAST_SUCCESS} 1000\n"
    output = textfile_dir / "pilot-merges.prom"
    output.write_text(previous)
    responses = {
        events_path("skills"): (
            200,
            json.dumps({"message": "API rate limit exceeded"}).encode(),
        ),
        events_path("portfolio"): (200, b"[]"),
        events_path("agent-radar"): (200, b"[]"),
    }
    with fake_api(responses) as api:
        result = run_metrics(api, textfile_dir)
    assert result.returncode != 0
    assert result.stderr.strip()
    assert output.read_text() == previous
    assert not (textfile_dir / ".pilot-merges.prom.tmp").exists()


def test_the_script_reads_the_events_of_the_three_repositories(tmp_path):
    textfile_dir = tmp_path / "textfile"
    textfile_dir.mkdir()
    responses = {events_path(repo): (200, b"[]") for repo in REPOSITORIES}
    with fake_api(responses) as api:
        result = run_metrics(api, textfile_dir)
    assert result.returncode == 0, result.stderr
    expected = sorted(f"{events_path(repo)}?per_page=100" for repo in REPOSITORIES)
    assert sorted(Handler.requested) == expected
