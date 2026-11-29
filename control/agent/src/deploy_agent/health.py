"""Watch the containers a deploy changed until they are healthy (ADR-0021, ADR-0043).

platform/health.yaml reads every container of every LXC. A snapshot is taken before the
deploy; afterwards, a container whose ID was not in it is one the deploy changed, since
Docker Compose recreates a container whenever its image or configuration changes.
"""

import json
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

# Replaced by the tests, like the commands in deploy.py.
ANSIBLE_PLAYBOOK = ["ansible-playbook"]
HEALTH_PLAYBOOK = "platform/health.yaml"

TIMEOUT_SECONDS = 600
POLL_INTERVAL_SECONDS = 10
# Docker restarted the container this many times: it is in a restart loop.
RESTART_LOOP = 3


class HealthError(Exception):
    """The containers cannot be read at all, such as ansible-playbook not installed."""


class Unhealthy(Exception):
    """A changed container did not become healthy: the version failed (ADR-0009)."""


@dataclass(frozen=True)
class Container:
    lxc: str
    id: str
    name: str
    status: str
    restarting: bool
    restart_count: int
    # None when the image defines no HEALTHCHECK.
    health: str | None

    def __str__(self) -> str:
        return f"{self.lxc}/{self.name}"

    @property
    def healthy(self) -> bool:
        return self.status == "running" and not self.restarting and self.health in (None, "healthy")

    def state(self) -> str:
        if self.status != "running" or self.restarting:
            return "restarting" if self.restarting else self.status
        return self.health or self.status


# A snapshot maps each LXC to its containers by ID; None for an LXC that was not read.
Snapshot = dict[str, dict[str, Container] | None]


def _container(lxc: str, raw: dict) -> Container:
    state = raw["State"]
    health = state.get("Health")
    return Container(
        lxc=lxc,
        id=raw["Id"],
        name=raw["Name"].lstrip("/"),
        status=state["Status"],
        restarting=bool(state.get("Restarting")),
        restart_count=int(raw.get("RestartCount") or 0),
        health=health["Status"] if health else None,
    )


def read_containers(repo_dir: Path, env: dict[str, str], inventories: list[str]) -> Snapshot | None:
    """Run platform/health.yaml once; None if it did not get as far as listing the LXC."""
    command = [*ANSIBLE_PLAYBOOK, *(arg for path in inventories for arg in ("-i", path))]
    with tempfile.TemporaryDirectory(prefix="deploy-agent-health-") as directory:
        output = Path(directory)
        (output / "lxc").mkdir()
        try:
            # Its output is left out: it would repeat every few seconds for minutes.
            subprocess.run(
                [*command, "-e", f"health_dir={output}", HEALTH_PLAYBOOK],
                cwd=repo_dir,
                env=env,
                check=False,
                capture_output=True,
            )
        except OSError as error:
            raise HealthError(f"cannot run ansible-playbook: {error.strerror or error}") from error

        try:
            names = json.loads((output / "lxc.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        snapshot: Snapshot = {}
        for name in names:
            try:
                raw = json.loads((output / "lxc" / f"{name}.json").read_text(encoding="utf-8"))
                snapshot[name] = (
                    None if raw is None else {c.id: c for c in (_container(name, r) for r in raw)}
                )
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                snapshot[name] = None
        return snapshot


def _changed(before: Snapshot, after: Snapshot) -> list[Container]:
    changed = []
    for lxc, containers in after.items():
        known = before.get(lxc) or {}
        changed.extend(c for id_, c in (containers or {}).items() if id_ not in known)
    return changed


def wait_healthy(
    repo_dir: Path, env: dict[str, str], inventories: list[str], before: Snapshot
) -> list[Container]:
    """Return the changed containers once all are healthy; raise Unhealthy otherwise.

    An LXC that was not read before the deploy counts as empty, so all its containers
    are checked. A round in which any LXC is not read decides nothing.
    """
    deadline = time.monotonic() + TIMEOUT_SECONDS
    # Every changed container seen so far, so one that disappears is not forgotten.
    watched: dict[str, Container] = {}
    while True:
        after = read_containers(repo_dir, env, inventories)
        complete = after is not None and all(c is not None for c in after.values())
        if complete:
            current = {c.id: c for c in _changed(before, after)}
            watched.update(current)
            for container in current.values():
                if container.restart_count >= RESTART_LOOP:
                    raise Unhealthy(
                        f"{container} is in a restart loop ({container.restart_count} restarts)"
                    )
            if all(id_ in current and current[id_].healthy for id_ in watched):
                return sorted(watched.values(), key=str)

        if time.monotonic() >= deadline:
            raise Unhealthy(_timeout_reason(watched, after if complete else None))
        sys.stdout.flush()
        time.sleep(POLL_INTERVAL_SECONDS)


def _timeout_reason(watched: dict[str, Container], after: Snapshot | None) -> str:
    minutes = TIMEOUT_SECONDS / 60
    if after is None:
        return f"the containers could not be read in every LXC within {minutes:g} minutes"
    current = {id_: c for containers in after.values() for id_, c in (containers or {}).items()}
    unhealthy = []
    for id_, container in sorted(watched.items(), key=lambda item: str(item[1])):
        if id_ not in current:
            unhealthy.append(f"{container} is gone")
        elif not current[id_].healthy:
            unhealthy.append(f"{container} is {current[id_].state()}")
    return f"not healthy after {minutes:g} minutes: {', '.join(unhealthy)}"
