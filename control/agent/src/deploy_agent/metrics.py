"""Publish the result of each run through the Alloy textfile directory (ADR-0005, ADR-0044)."""

import time
from pathlib import Path

from deploy_agent.release import (
    ReleaseError,
    Version,
    deployed_version,
    latest_version,
    pending_version,
)

# Alloy serves every *.prom file of this directory on its endpoint (platform.md).
METRICS_FILE = "deploy.prom"

# In the state directory: the Unix time of the last run that exited 0.
# Absent until the first one.
LAST_SUCCESS_FILE = "last-success"


class MetricsError(Exception):
    """The metrics or the last success time cannot be read or written."""


def now() -> int:
    return int(time.time())


def last_success(state_dir: Path) -> int | None:
    path = state_dir / LAST_SUCCESS_FILE
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise MetricsError(f"cannot read {path}: {error.strerror}") from error
    if not (text.isascii() and text.isdecimal()):
        raise MetricsError(f"{path} does not hold a Unix time: {text!r}")
    return int(text)


def write_atomically(path: Path, text: str) -> None:
    """Write through a temporary file, so no reader ever sees half of it."""
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def gauge(name: str, help_text: str, samples: list[str]) -> list[str]:
    return [f"# HELP {name} {help_text}", f"# TYPE {name} gauge", *samples]


def render(
    deployed: Version | None,
    pending: Version | None,
    latest: Version | None,
    exit_code: int,
    success: int | None,
) -> str:
    lines = [
        *gauge(
            "deploy_deployed_version_info",
            "The release the agent last deployed.",
            [f'deploy_deployed_version_info{{version="{deployed}"}} 1'] if deployed else [],
        ),
        *gauge(
            "deploy_pending_version_info",
            "The release held above DEPLOY_MAX_MAJOR.",
            [f'deploy_pending_version_info{{version="{pending}"}} 1'] if pending else [],
        ),
        *gauge(
            "deploy_latest_version_info",
            "The latest release the agent read from GitHub.",
            [f'deploy_latest_version_info{{version="{latest}"}} 1'] if latest else [],
        ),
        *gauge(
            "deploy_last_exit_code",
            "The exit status of the last run.",
            [f"deploy_last_exit_code {exit_code}"],
        ),
        *gauge(
            "deploy_last_success_timestamp_seconds",
            "When the last run that exited 0 ended, in Unix seconds.",
            [] if success is None else [f"deploy_last_success_timestamp_seconds {success}"],
        ),
    ]
    return "\n".join(lines) + "\n"


def publish(state_dir: Path, textfile_dir: Path, exit_code: int) -> None:
    """Write deploy.prom for a run that ended with exit_code.

    An unreadable deployed-version, pending-version or latest-version leaves its
    metric out: the run already reported it, and its exit code says it failed.
    """
    if exit_code == 0:
        success = now()
        path = state_dir / LAST_SUCCESS_FILE
        try:
            state_dir.mkdir(parents=True, exist_ok=True)
            write_atomically(path, f"{success}\n")
        except OSError as error:
            raise MetricsError(f"cannot record {path}: {error.strerror}") from error
    else:
        success = last_success(state_dir)

    try:
        deployed = deployed_version(state_dir)
    except ReleaseError:
        deployed = None
    try:
        pending = pending_version(state_dir)
    except ReleaseError:
        pending = None
    try:
        latest = latest_version(state_dir)
    except ReleaseError:
        latest = None

    try:
        write_atomically(
            textfile_dir / METRICS_FILE, render(deployed, pending, latest, exit_code, success)
        )
    except OSError as error:
        raise MetricsError(
            f"cannot write the metrics to {textfile_dir}: {error.strerror}"
        ) from error
