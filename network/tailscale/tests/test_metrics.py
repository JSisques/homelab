"""Tests for the Tailscale textfile collector (#207).

The collector is run as a subprocess, like a systemd timer would run it, with a
fake tailscale binary passed through TAILSCALE_BIN, so the tests exercise the
script exactly as deployed: env overrides, atomic write, exit status and the
contents of tailscale.prom.

The tests that keep the previous timestamp seed tailscale.prom with a fixed
old one, so a collector that wrongly wrote the current time would fail them.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "platform/roles/tailscale/files/tailscale-metrics.py"

RUNNING_ONLINE = json.dumps({"BackendState": "Running", "Self": {"Online": True}})
RUNNING_OFFLINE = json.dumps({"BackendState": "Running", "Self": {"Online": False}})
NOT_RUNNING = json.dumps({"BackendState": "Stopped", "Self": {"Online": False}})
RUNNING_SELF_NULL = json.dumps({"BackendState": "Running", "Self": None})

# A contact long ago, far from the time of any test run.
PREVIOUS = "1000"


def textfile(tmp_path, previous=None):
    """The textfile directory, with a tailscale.prom holding `previous`."""
    textfile_dir = tmp_path / "textfile"
    textfile_dir.mkdir()
    if previous is not None:
        (textfile_dir / "tailscale.prom").write_text(
            "tailscale_backend_running 1\n"
            f"tailscale_control_last_contact_timestamp_seconds {previous}\n"
        )
    return textfile_dir


def stub(tmp_path, body):
    """A fake tailscale binary that runs `body`."""
    path = tmp_path / "tailscale-stub.sh"
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)
    return path


def run_metrics(textfile_dir, tailscale_bin, **env):
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "TAILSCALE_BIN": str(tailscale_bin),
            "TEXTFILE_DIR": str(textfile_dir),
            **env,
        },
    )


def read_metrics(textfile_dir):
    text = (textfile_dir / "tailscale.prom").read_text()
    metrics = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        name, _, value = line.partition(" ")
        metrics[name] = value
    return metrics


def assert_kept(result, textfile_dir, running):
    assert result.returncode == 0, result.stderr
    metrics = read_metrics(textfile_dir)
    assert metrics["tailscale_backend_running"] == running
    assert metrics["tailscale_control_last_contact_timestamp_seconds"] == PREVIOUS


def assert_failed(result, textfile_dir):
    """A failed status: one stderr line, running 0, the previous timestamp."""
    assert result.stdout == ""
    assert len(result.stderr.strip().splitlines()) == 1
    assert_kept(result, textfile_dir, "0")


def test_running_and_online_reports_one_and_the_current_time(tmp_path):
    textfile_dir = textfile(tmp_path, PREVIOUS)
    result = run_metrics(textfile_dir, stub(tmp_path, f"printf '%s' '{RUNNING_ONLINE}'"))
    assert result.returncode == 0, result.stderr
    metrics = read_metrics(textfile_dir)
    assert metrics["tailscale_backend_running"] == "1"
    timestamp = int(metrics["tailscale_control_last_contact_timestamp_seconds"])
    assert str(timestamp) == metrics["tailscale_control_last_contact_timestamp_seconds"]
    assert abs(timestamp - int(time.time())) <= 120
    assert oct((textfile_dir / "tailscale.prom").stat().st_mode & 0o777) == "0o644"


def test_running_but_offline_keeps_the_previous_timestamp(tmp_path):
    textfile_dir = textfile(tmp_path, PREVIOUS)
    result = run_metrics(textfile_dir, stub(tmp_path, f"printf '%s' '{RUNNING_OFFLINE}'"))
    assert_kept(result, textfile_dir, "1")


def test_not_running_keeps_the_previous_timestamp(tmp_path):
    textfile_dir = textfile(tmp_path, PREVIOUS)
    result = run_metrics(textfile_dir, stub(tmp_path, f"printf '%s' '{NOT_RUNNING}'"))
    assert_kept(result, textfile_dir, "0")


def test_self_null_keeps_the_previous_timestamp(tmp_path):
    textfile_dir = textfile(tmp_path, PREVIOUS)
    result = run_metrics(textfile_dir, stub(tmp_path, f"printf '%s' '{RUNNING_SELF_NULL}'"))
    assert_kept(result, textfile_dir, "1")


def test_a_failing_command_keeps_the_previous_timestamp(tmp_path):
    textfile_dir = textfile(tmp_path, PREVIOUS)
    result = run_metrics(textfile_dir, stub(tmp_path, "exit 1"))
    assert_failed(result, textfile_dir)


def test_a_missing_binary_keeps_the_previous_timestamp(tmp_path):
    textfile_dir = textfile(tmp_path, PREVIOUS)
    result = run_metrics(textfile_dir, tmp_path / "no-such-tailscale")
    assert_failed(result, textfile_dir)


def test_invalid_json_keeps_the_previous_timestamp(tmp_path):
    textfile_dir = textfile(tmp_path, PREVIOUS)
    result = run_metrics(textfile_dir, stub(tmp_path, "printf 'not json'"))
    assert_failed(result, textfile_dir)


def test_a_hung_command_times_out_and_keeps_the_previous_timestamp(tmp_path):
    textfile_dir = textfile(tmp_path, PREVIOUS)
    hung = stub(tmp_path, "exec sleep 10")
    result = run_metrics(textfile_dir, hung, TAILSCALE_STATUS_TIMEOUT="1")
    assert_failed(result, textfile_dir)
    assert "timed out" in result.stderr


def test_an_invalid_timeout_falls_back_to_the_default(tmp_path):
    textfile_dir = textfile(tmp_path, PREVIOUS)
    online = stub(tmp_path, f"printf '%s' '{RUNNING_ONLINE}'")
    for value in ("", "abc", "0", "-1", "nan", "inf", "1e300"):
        result = run_metrics(textfile_dir, online, TAILSCALE_STATUS_TIMEOUT=value)
        assert result.returncode == 0, result.stderr
        assert read_metrics(textfile_dir)["tailscale_backend_running"] == "1"


def test_never_online_reports_zero(tmp_path):
    textfile_dir = textfile(tmp_path)
    result = run_metrics(textfile_dir, stub(tmp_path, "exit 1"))
    assert result.returncode == 0, result.stderr
    metrics = read_metrics(textfile_dir)
    assert metrics["tailscale_backend_running"] == "0"
    assert metrics["tailscale_control_last_contact_timestamp_seconds"] == "0"
