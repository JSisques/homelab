"""Tests for the Tailscale textfile collector (odd/tasks/tailscale-down-alert, T1).

The collector is run as a subprocess, like a systemd timer would run it, with a
fake tailscale binary passed through TAILSCALE_BIN, so the tests exercise the
script exactly as deployed: env overrides, atomic write, exit status and the
contents of tailscale.prom.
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


def run_metrics(tmp_path, stub_body):
    """Run the collector with a fake tailscale binary, return the result."""
    stub = tmp_path / "tailscale-stub.sh"
    stub.write_text(f"#!/bin/sh\n{stub_body}\n")
    stub.chmod(0o755)
    textfile_dir = tmp_path / "textfile"
    textfile_dir.mkdir(exist_ok=True)
    env = {
        **os.environ,
        "TAILSCALE_BIN": str(stub),
        "TEXTFILE_DIR": str(textfile_dir),
    }
    return subprocess.run(
        [sys.executable, str(SCRIPT)], capture_output=True, text=True, env=env
    ), textfile_dir


def read_metrics(textfile_dir):
    text = (textfile_dir / "tailscale.prom").read_text()
    metrics = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        name, _, value = line.partition(" ")
        metrics[name] = value
    return metrics


def test_running_and_online_reports_one_and_the_current_time(tmp_path):
    result, textfile_dir = run_metrics(tmp_path, f"printf '%s' '{RUNNING_ONLINE}'")
    assert result.returncode == 0, result.stderr
    metrics = read_metrics(textfile_dir)
    assert metrics["tailscale_backend_running"] == "1"
    timestamp = int(metrics["tailscale_control_last_contact_timestamp_seconds"])
    assert str(timestamp) == metrics["tailscale_control_last_contact_timestamp_seconds"]
    assert abs(timestamp - int(time.time())) <= 120
    assert oct((textfile_dir / "tailscale.prom").stat().st_mode & 0o777) == "0o644"


def test_running_but_offline_keeps_the_previous_timestamp(tmp_path):
    result, textfile_dir = run_metrics(tmp_path, f"printf '%s' '{RUNNING_ONLINE}'")
    assert result.returncode == 0, result.stderr
    previous = read_metrics(textfile_dir)["tailscale_control_last_contact_timestamp_seconds"]
    result, _ = run_metrics(tmp_path, f"printf '%s' '{RUNNING_OFFLINE}'")
    assert result.returncode == 0, result.stderr
    metrics = read_metrics(textfile_dir)
    assert metrics["tailscale_backend_running"] == "1"
    assert metrics["tailscale_control_last_contact_timestamp_seconds"] == previous


def test_not_running_keeps_the_previous_timestamp(tmp_path):
    result, textfile_dir = run_metrics(tmp_path, f"printf '%s' '{RUNNING_ONLINE}'")
    assert result.returncode == 0, result.stderr
    previous = read_metrics(textfile_dir)["tailscale_control_last_contact_timestamp_seconds"]
    result, _ = run_metrics(tmp_path, f"printf '%s' '{NOT_RUNNING}'")
    assert result.returncode == 0, result.stderr
    metrics = read_metrics(textfile_dir)
    assert metrics["tailscale_backend_running"] == "0"
    assert metrics["tailscale_control_last_contact_timestamp_seconds"] == previous


def test_a_failing_command_keeps_the_previous_timestamp(tmp_path):
    result, textfile_dir = run_metrics(tmp_path, f"printf '%s' '{RUNNING_ONLINE}'")
    assert result.returncode == 0, result.stderr
    previous = read_metrics(textfile_dir)["tailscale_control_last_contact_timestamp_seconds"]
    result, _ = run_metrics(tmp_path, "exit 1")
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert len(result.stderr.strip().splitlines()) == 1
    metrics = read_metrics(textfile_dir)
    assert metrics["tailscale_backend_running"] == "0"
    assert metrics["tailscale_control_last_contact_timestamp_seconds"] == previous


def test_never_online_reports_zero(tmp_path):
    result, textfile_dir = run_metrics(tmp_path, "exit 1")
    assert result.returncode == 0, result.stderr
    metrics = read_metrics(textfile_dir)
    assert metrics["tailscale_backend_running"] == "0"
    assert metrics["tailscale_control_last_contact_timestamp_seconds"] == "0"


def test_self_null_keeps_the_previous_timestamp(tmp_path):
    result, textfile_dir = run_metrics(tmp_path, f"printf '%s' '{RUNNING_ONLINE}'")
    assert result.returncode == 0, result.stderr
    previous = read_metrics(textfile_dir)["tailscale_control_last_contact_timestamp_seconds"]
    result, _ = run_metrics(tmp_path, f"printf '%s' '{RUNNING_SELF_NULL}'")
    assert result.returncode == 0, result.stderr
    metrics = read_metrics(textfile_dir)
    assert metrics["tailscale_backend_running"] == "1"
    assert metrics["tailscale_control_last_contact_timestamp_seconds"] == previous
