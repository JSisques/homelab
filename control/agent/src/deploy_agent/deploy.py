"""Apply a release: check out its tag, start the agent of that tag, which runs OpenTofu and
Ansible behind the plan guard.

The order and the guard follow ADR-0024; the lock and the playbooks follow ADR-0042 and
ADR-0097; the agent of the tag follows ADR-0055.
"""

import json
import os
import signal
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NoReturn

from deploy_agent import health
from deploy_agent.release import Version

# Commands as argument lists, so the tests can stand in for them.
TOFU = ["tofu"]
ANSIBLE_GALAXY = ["ansible-galaxy"]
ANSIBLE_PLAYBOOK = ["ansible-playbook"]

# Paths inside the clone, at the release tag.
COLLECTIONS = "platform/requirements.yaml"
HOST_INVENTORY = "platform/host/inventory.yaml"
HOST_PLAYBOOK = "platform/host/host.yaml"
BASE_PLAYBOOK = "platform/base.yaml"
# The Compose project of every LXC that has one (ADR-0097).
SERVICES_PLAYBOOK = "platform/services.yaml"
# Proxmox Backup Server, the VM pbs, reached over SSH as the host is (ADR-0092). The
# playbook ends without a change while the VM does not answer, before it is installed.
PBS_INVENTORY = "storage/pbs/inventory.yaml"
PBS_PLAYBOOK = "storage/pbs/pbs.yaml"
# Every domain inventory; platform/lxc/tests holds fixtures one level deeper.
LXC_INVENTORIES = "*/lxc.yaml"

# The resource types of an LXC and a VM, whose disks the plan guard checks
# (ADR-0051, ADR-0092).
CONTAINER = "proxmox_virtual_environment_container"
VM = "proxmox_virtual_environment_vm"

# Saved in the state directory, and removed once applied or refused.
PLAN_FILE = "release.tfplan"


class DeployError(Exception):
    """A deploy step failed; no later step ran."""


class PlanRefused(DeployError):
    """The plan destroys or replaces resources, or shrinks the disk of an LXC or a VM, so it
    is not applied (ADR-0024)."""

    def __init__(self, destroyed: list[str], shrunk: list[str]):
        reasons = []
        if destroyed:
            reasons.append(f"destroys or replaces {', '.join(destroyed)}")
        if shrunk:
            reasons.append(f"shrinks the disk of {', '.join(shrunk)}")
        super().__init__(f"the plan {' and '.join(reasons)}")
        self.destroyed = destroyed
        self.shrunk = shrunk


@contextmanager
def deploy_lock(path: Path, version: Version) -> Iterator[None]:
    """Hold the deploy lock: a file that exists only while a deploy runs (ADR-0016)."""
    cannot_create = f"cannot create the deploy lock {path}"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise DeployError(f"{cannot_create}: {error.strerror}") from error
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError as error:
        raise DeployError(f"a deploy is already running: {path} exists") from error
    except OSError as error:
        raise DeployError(f"{cannot_create}: {error.strerror}") from error
    try:
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                file.write(f"{version}\n")
        except OSError as error:
            raise DeployError(f"{cannot_create}: {error.strerror}") from error
        yield
    finally:
        path.unlink(missing_ok=True)


def exit_on_sigterm() -> None:
    """Turn SIGTERM, which systemd sends to stop the agent, into a normal exit.

    Python's default handler ends the process without running `finally` blocks, which
    would leave the deploy lock behind; SystemExit runs them.
    """
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(128 + signum))


def destructive_changes(plan_json: str) -> list[str]:
    """Return the address of every resource the plan deletes, alone or to replace it."""
    try:
        changes = json.loads(plan_json).get("resource_changes") or []
        # A set: a deposed object and a replace of the same resource share one address.
        return sorted(
            {change["address"] for change in changes if "delete" in change["change"]["actions"]}
        )
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        raise DeployError("tofu show -json did not return a readable plan") from error


def _disk_sizes(values) -> dict[str, int | float]:
    """Return the known size of every disk, by its interface; by position when it has none.

    An LXC has one root disk, with no interface. A VM names each disk by its interface,
    so a disk added or removed before the system disk does not pair it with another.
    """
    try:
        disks = values["disk"]
    except (TypeError, KeyError):
        return {}
    sizes = {}
    for position, disk in enumerate(disks if isinstance(disks, list) else []):
        if not isinstance(disk, dict):
            continue
        size = disk.get("size")
        if isinstance(size, int | float) and not isinstance(size, bool):
            sizes[disk.get("interface") or str(position)] = size
    return sizes


def shrunk_disks(plan_json: str) -> list[str]:
    """Return the address of every LXC or VM with a disk the plan makes smaller.

    The provider plans it as an update in place, but Proxmox cannot shrink a disk, so
    `tofu apply` would fail partway through the release.
    """
    try:
        changes = json.loads(plan_json).get("resource_changes") or []
        shrunk = set()
        for change in changes:
            if change.get("type") not in (CONTAINER, VM):
                continue
            before = _disk_sizes(change["change"].get("before"))
            after = _disk_sizes(change["change"].get("after"))
            # A new disk has no size before; an unknown size cannot be compared.
            if any(disk in before and after[disk] < before[disk] for disk in after):
                shrunk.add(change["address"])
        return sorted(shrunk)
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        raise DeployError("tofu show -json did not return a readable plan") from error


def _execute(command: list[str], repo_dir: Path, env: dict[str, str], name: str, **options):
    # The tools write to the same stdout as the agent; keep the lines in order.
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        return subprocess.run(command, cwd=repo_dir, env=env, check=False, **options)
    except OSError as error:
        raise DeployError(f"cannot run {name}: {error.strerror or error}") from error


def _run(command: list[str], repo_dir: Path, env: dict[str, str], name: str) -> None:
    result = _execute(command, repo_dir, env, name)
    if result.returncode != 0:
        raise DeployError(f"{name} failed with exit status {result.returncode}")


def _apply_infrastructure(
    repo_dir: Path, state_dir: Path, env: dict[str, str], step: Callable[[str], None]
) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    plan = (state_dir / PLAN_FILE).resolve()
    try:
        step("tofu init")
        _run([*TOFU, "init", "-input=false", "-lockfile=readonly"], repo_dir, env, "tofu init")
        step("tofu plan")
        _run([*TOFU, "plan", "-input=false", f"-out={plan}"], repo_dir, env, "tofu plan")
        step("plan guard")
        shown = _execute(
            [*TOFU, "show", "-json", str(plan)],
            repo_dir,
            env,
            "tofu show",
            capture_output=True,
            text=True,
        )
        if shown.returncode != 0:
            raise DeployError(f"tofu show failed with exit status {shown.returncode}")
        destroyed = destructive_changes(shown.stdout)
        shrunk = shrunk_disks(shown.stdout)
        if destroyed or shrunk:
            raise PlanRefused(destroyed, shrunk)
        # Only the saved plan: nothing that appeared after it was checked is applied.
        step("tofu apply")
        _run([*TOFU, "apply", "-input=false", str(plan)], repo_dir, env, "tofu apply")
    finally:
        plan.unlink(missing_ok=True)


def _lxc_inventories(repo_dir: Path) -> list[str]:
    return sorted(path.relative_to(repo_dir).as_posix() for path in repo_dir.glob(LXC_INVENTORIES))


def _configure(
    repo_dir: Path,
    env: dict[str, str],
    lxc_inventories: list[str],
    step: Callable[[str], None],
    playbook_env: dict[str, str],
) -> None:
    step("collections")
    _run(
        [*ANSIBLE_GALAXY, "collection", "install", "-r", COLLECTIONS],
        repo_dir,
        env,
        "ansible-galaxy",
    )
    # The callback that publishes the state of each LXC runs only with these (ADR-0088).
    playbook_env = {**env, **playbook_env}
    # network.yaml is left out: it cuts the network of the agent itself (ADR-0042).
    for playbook, inventories in (
        (HOST_PLAYBOOK, [HOST_INVENTORY]),
        (BASE_PLAYBOOK, lxc_inventories),
        (SERVICES_PLAYBOOK, lxc_inventories),
        (PBS_PLAYBOOK, [PBS_INVENTORY]),
    ):
        command = [
            *ANSIBLE_PLAYBOOK,
            *(arg for path in inventories for arg in ("-i", path)),
            playbook,
        ]
        name = Path(playbook).name
        # Informational only: a check run can report false differences (ADR-0024).
        step(f"{name} check")
        checked = _execute(
            [*command, "--check", "--diff"], repo_dir, playbook_env, "ansible-playbook"
        )
        if checked.returncode != 0:
            print(
                f"deploy-agent: ansible-playbook --check --diff {playbook} exited with status "
                f"{checked.returncode}; it does not block, running it for real",
                file=sys.stderr,
            )
        step(name)
        _run(command, repo_dir, playbook_env, f"ansible-playbook {playbook}")


def check_out(repo_dir: Path, version: Version) -> None:
    """Check out the release tag in the agent's clone, its own code included (ADR-0045)."""
    _run(
        ["git", "checkout", "--quiet", "--detach", f"refs/tags/{version}"],
        repo_dir,
        dict(os.environ),
        "git checkout",
    )


def relaunch(argv: list[str]) -> NoReturn:
    """Replace this process with `python -m deploy_agent <argv>`, which loads the code now
    on disk: the agent of the release just checked out (ADR-0055).

    The process keeps its PID, so systemd still tracks the run, and its environment, so
    PYTHONPATH still points at the clone. Raises OSError when it cannot start.
    """
    sys.stdout.flush()
    sys.stderr.flush()
    os.execv(sys.executable, [sys.executable, "-m", "deploy_agent", *argv])


@contextmanager
def adopt_lock(path: Path, version: Version) -> Iterator[None]:
    """Take over the deploy lock the agent that started this one created for `version`,
    and remove it when the deploy ends (ADR-0055)."""
    try:
        held = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        held = None
    except OSError as error:
        raise DeployError(f"cannot read the deploy lock {path}: {error.strerror}") from error
    if held != str(version):
        raise DeployError(f"the deploy lock {path} does not hold {version}")
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def _no_progress(name: str) -> None:
    pass


def apply_release(
    repo_dir: Path,
    state_dir: Path,
    settings: dict[str, str],
    step: Callable[[str], None] = _no_progress,
    playbook_env: dict[str, str] | None = None,
) -> list[health.Container]:
    """Apply the checked-out release: its OpenTofu plan, then its playbooks, then wait
    until the containers it changed are healthy, and return them.

    Calls `step` with the name of each step as it starts (ADR-0087), and adds
    `playbook_env`, which enables the callback of ADR-0088, to the playbooks. Raises
    health.Unhealthy when the containers are not healthy (ADR-0021).
    """
    env = {**os.environ, **settings}
    inventories = _lxc_inventories(repo_dir)
    try:
        step("snapshot")
        before = health.read_containers(repo_dir, env, inventories) or {}
        _apply_infrastructure(repo_dir, state_dir, env, step)
        _configure(repo_dir, env, inventories, step, playbook_env or {})
        step("health check")
        return health.wait_healthy(repo_dir, env, inventories, before)
    except health.HealthError as error:
        raise DeployError(str(error)) from error
