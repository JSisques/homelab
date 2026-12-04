"""Publish the progress of a deploy while it runs, through the Alloy textfile directory
(ADR-0079, ADR-0087).

The steps are kept in the state directory, so the agent of the release (ADR-0055) carries
on the run that the agent before it started. Progress never stops a deploy: a file that
cannot be read counts as absent, and one that cannot be written is reported and skipped.
"""

import os
import re
import sys
from collections.abc import Callable, Iterable, Mapping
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

# The state of each LXC of the running playbook (ADR-0088), in the order they are published.
HOST_STATES = ("pending", "running", "done", "failed")

# The tag of the last task of the LXC plays of platform/base.yaml and platform/services.yaml:
# an LXC that reaches it is done.
DONE_TAG = "deploy_progress_done"

# The Ansible callback, platform/base.yaml and platform/services.yaml run with (ADR-0088).
CALLBACK = "deploy_progress"
CALLBACK_DIR = Path(__file__).with_name("callback_plugins")

# What the callback reads to publish: the agent sets them for the playbooks it runs.
STATE_DIR_ENV = "DEPLOY_PROGRESS_STATE_DIR"
TEXTFILE_DIR_ENV = "DEPLOY_PROGRESS_TEXTFILE_DIR"
VERSION_ENV = "DEPLOY_PROGRESS_VERSION"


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


def _label(value: str) -> str:
    """`value` as a label value of the Prometheus text format."""
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render(
    version: Version | None,
    steps: list[tuple[int, str]],
    last_steps: list[tuple[int, str]],
    hosts: dict[str, str] | None = None,
) -> str:
    running = version is not None and bool(steps)
    hosts = (hosts or {}) if running else {}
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
        *gauge(
            "deploy_in_progress_hosts",
            "How many LXC of the running playbook are in each state.",
            [
                f'deploy_in_progress_hosts{{state="{state}"}} '
                f"{sum(value == state for value in hosts.values())}"
                for state in HOST_STATES
            ]
            if hosts
            else [],
        ),
        *gauge(
            "deploy_in_progress_host_info",
            "Each LXC of the running playbook, and its state.",
            [
                f'deploy_in_progress_host_info{{host="{_label(host)}",state="{state}"}} 1'
                for host, state in sorted(hosts.items())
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


def hosts(state_dir: Path, textfile_dir: Path, version: Version, states: dict[str, str]) -> None:
    """Publish the state of each LXC of the running playbook, with the current step.

    Called by the callback, while the agent waits for the playbook; the next step the agent
    publishes leaves them out.
    """
    steps = _steps(state_dir, version)
    _publish(textfile_dir, render(version, steps, _last_steps(state_dir), states))


def ansible_env(state_dir: Path, textfile_dir: Path, version: Version) -> dict[str, str]:
    """The environment that makes a playbook run the callback, for the deploy of `version`."""
    source = str(Path(__file__).resolve().parents[1])
    path = os.environ.get("PYTHONPATH")
    return {
        "ANSIBLE_CALLBACK_PLUGINS": str(CALLBACK_DIR.resolve()),
        "ANSIBLE_CALLBACKS_ENABLED": CALLBACK,
        # The callback imports this module from the agent's own code.
        "PYTHONPATH": f"{source}{os.pathsep}{path}" if path else source,
        STATE_DIR_ENV: str(state_dir),
        TEXTFILE_DIR_ENV: str(textfile_dir),
        VERSION_ENV: str(version),
    }


def settings_from(env: Mapping[str, str]) -> tuple[Path, Path, Version] | None:
    """The state directory, textfile directory and version `ansible_env` set, or None."""
    version = Version.parse(env.get(VERSION_ENV, ""))
    state_dir, textfile_dir = env.get(STATE_DIR_ENV), env.get(TEXTFILE_DIR_ENV)
    if version is None or not state_dir or not textfile_dir:
        return None
    return Path(state_dir), Path(textfile_dir), version


class HostStates:
    """The state of each LXC of a playbook, from the callback's events.

    An LXC is pending until its first task starts, running until it reaches the task tagged
    DONE_TAG, and failed when a task fails on it and is not ignored, or it is unreachable.
    A task that starts after a failure, in a rescue or always section, runs it again. The
    end of the playbook settles each one from Ansible's own count. Hosts `play` was not
    given, such as the implicit localhost the callback leaves out, are ignored.
    """

    def __init__(self, publish: Callable[[dict[str, str]], None]):
        self.states: dict[str, str] = {}
        self._publish = publish

    def _set(self, changes: dict[str, str]) -> None:
        changes = {host: state for host, state in changes.items() if host in self.states}
        if all(self.states[host] == state for host, state in changes.items()):
            return
        self.states.update(changes)
        self._publish(self.states)

    def play(self, hosts: Iterable[str]) -> None:
        new = [host for host in hosts if host not in self.states]
        if new:
            self.states.update(dict.fromkeys(new, "pending"))
            self._publish(self.states)

    def started(self, host: str) -> None:
        if self.states.get(host) != "done":
            self._set({host: "running"})

    def done(self, host: str) -> None:
        self._set({host: "done"})

    def failed(self, host: str, ignored: bool) -> None:
        if not ignored:
            self._set({host: "failed"})

    def unreachable(self, host: str) -> None:
        self._set({host: "failed"})

    def finished(self, failed: Mapping[str, bool]) -> None:
        """Settle each LXC: `failed` maps each host Ansible ran to whether it failed."""
        self._set({host: "failed" if bad else "done" for host, bad in failed.items()})
