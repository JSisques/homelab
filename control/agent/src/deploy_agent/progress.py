"""Publish the progress of a deploy while it runs, through the Alloy textfile directory
(ADR-0079, ADR-0087).

The steps are kept in the state directory, so the agent of the release (ADR-0055) carries
on the run that the agent before it started. Progress never stops a deploy: a file that
cannot be read counts as absent, and one that cannot be written is reported and skipped.
"""

import re
import sys
from pathlib import Path

from deploy_agent import metrics
from deploy_agent.metrics import gauge, write_atomically
from deploy_agent.release import Version

# Next to deploy.prom, which keeps the values of the last finished run (ADR-0044).
PROGRESS_FILE = "deploy-progress.prom"

# In the state directory, only while a deploy runs: its version, then one line per step,
# `<Unix start> <step>`.
STEPS_FILE = "deploy-steps"

# In the state directory, once a deploy succeeded: one line per step of the last one,
# `<seconds> <step>`.
LAST_STEPS_FILE = "last-deploy-steps"

# Every step name the agent writes, such as `tofu init` or `base.yaml check`.
STEP_NAME = re.compile(r"[a-z.]+( [a-z.]+)*")


def _report(path: Path, error: OSError) -> None:
    print(
        f"deploy-agent: cannot write the progress to {path.parent}: {error.strerror or error}",
        file=sys.stderr,
    )


def _read_lines(path: Path) -> list[str] | None:
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None


def _parse(lines: list[str]) -> list[tuple[int, str]] | None:
    """Lines of `<integer> <step>`, each step once, or None when they are not.

    A step name becomes a label value, so a hand-edited one that would break the
    Prometheus text format, such as one with a quote, is refused.
    """
    result = []
    for line in lines:
        number, _, step = line.partition(" ")
        if not (number.isascii() and number.isdecimal() and STEP_NAME.fullmatch(step)):
            return None
        result.append((int(number), step))
    if len({step for _, step in result}) != len(result):
        return None
    return result


def _steps(state_dir: Path, version: Version) -> list[tuple[int, str]]:
    """The steps so far of the deploy of `version`; none for another or an unreadable one."""
    lines = _read_lines(state_dir / STEPS_FILE)
    if not lines or lines[0] != str(version):
        return []
    return _parse(lines[1:]) or []


def _last_steps(state_dir: Path) -> list[tuple[int, str]]:
    return _parse(_read_lines(state_dir / LAST_STEPS_FILE) or []) or []


def render(
    version: Version | None,
    steps: list[tuple[int, str]],
    last_steps: list[tuple[int, str]],
) -> str:
    running = version is not None and bool(steps)
    lines = [
        *gauge(
            "deploy_in_progress",
            "1 while the agent applies a release, 0 otherwise.",
            [f"deploy_in_progress {int(running)}"],
        ),
        *gauge(
            "deploy_in_progress_version_info",
            "The release the agent applies.",
            [f'deploy_in_progress_version_info{{version="{version}"}} 1'] if running else [],
        ),
        *gauge(
            "deploy_in_progress_start_timestamp_seconds",
            "When the deploy in progress started, in Unix seconds.",
            [f"deploy_in_progress_start_timestamp_seconds {steps[0][0]}"] if running else [],
        ),
        *gauge(
            "deploy_in_progress_step_info",
            "The step of the deploy in progress.",
            [f'deploy_in_progress_step_info{{step="{steps[-1][1]}"}} 1'] if running else [],
        ),
        *gauge(
            "deploy_in_progress_step_start_timestamp_seconds",
            "When the current step started, in Unix seconds.",
            [f"deploy_in_progress_step_start_timestamp_seconds {steps[-1][0]}"] if running else [],
        ),
        *gauge(
            "deploy_last_deploy_duration_seconds",
            "How long the last successful deploy took, from its checkout to its health check.",
            [f"deploy_last_deploy_duration_seconds {sum(s for s, _ in last_steps)}"]
            if last_steps
            else [],
        ),
        *gauge(
            "deploy_last_deploy_step_duration_seconds",
            "How long each step of the last successful deploy took.",
            [
                f'deploy_last_deploy_step_duration_seconds{{step="{step}"}} {seconds}'
                for seconds, step in last_steps
            ],
        ),
    ]
    return "\n".join(lines) + "\n"


def _publish(textfile_dir: Path, text: str) -> None:
    path = textfile_dir / PROGRESS_FILE
    try:
        write_atomically(path, text)
    except OSError as error:
        _report(path, error)


def step(state_dir: Path, textfile_dir: Path, version: Version, name: str) -> None:
    """Record that the deploy of `version` starts step `name`, and publish it.

    The first step of a deploy starts its run, as does a step of a version other than the
    recorded one.
    """
    steps = [*_steps(state_dir, version), (metrics.now(), name)]
    path = state_dir / STEPS_FILE
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        write_atomically(path, "".join([f"{version}\n", *(f"{t} {s}\n" for t, s in steps)]))
    except OSError as error:
        _report(path, error)
    _publish(textfile_dir, render(version, steps, _last_steps(state_dir)))


def first_step(state_dir: Path, textfile_dir: Path, version: Version, name: str) -> None:
    """Start the run of a deploy of `version` with step `name`, whatever was recorded."""
    try:
        (state_dir / STEPS_FILE).unlink(missing_ok=True)
    except OSError as error:
        _report(state_dir / STEPS_FILE, error)
    step(state_dir, textfile_dir, version, name)


def deployed(state_dir: Path, version: Version) -> None:
    """Keep the duration of each step of the deploy of `version`, which just succeeded."""
    steps = _steps(state_dir, version)
    if not steps:
        return
    ends = [start for start, _ in steps[1:]] + [metrics.now()]
    # A clock set back during the deploy gives 0, not a negative duration.
    lines = [
        f"{max(end - start, 0)} {name}\n" for (start, name), end in zip(steps, ends, strict=True)
    ]
    path = state_dir / LAST_STEPS_FILE
    try:
        write_atomically(path, "".join(lines))
    except OSError as error:
        _report(path, error)


def end(state_dir: Path, textfile_dir: Path) -> None:
    """Publish that no deploy runs, with the durations of the last successful one."""
    try:
        (state_dir / STEPS_FILE).unlink(missing_ok=True)
    except OSError as error:
        _report(state_dir / STEPS_FILE, error)
    _publish(textfile_dir, render(None, [], _last_steps(state_dir)))
