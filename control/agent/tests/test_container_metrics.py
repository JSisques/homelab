"""platform/roles/base/files/container-metrics.sh: container state as a textfile metric (ADR-0049).

The script runs against a fake docker, which answers `ps -aq` and `inspect` from
FAKE_CONTAINERS, one container per line: id name status restart-count [health].
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parents[3] / "platform" / "roles" / "base"
SCRIPT = BASE / "files" / "container-metrics.sh"
# The fake needs bash; the script runs with dash, the /bin/sh of Debian, when available.
BASH = shutil.which("bash")
SH = shutil.which("dash") or BASH

FAKE_DOCKER = """#!/usr/bin/env bash
[ "${FAKE_FAIL:-}" = "$1" ] && { echo "Cannot connect to the Docker daemon" >&2; exit 1; }
case $1 in
  ps)
    if [ -n "${FAKE_CONTAINERS:-}" ]; then
      printf '%s\\n' "$FAKE_CONTAINERS" | cut -d' ' -f1
    fi ;;
  inspect)
    shift 3  # inspect --format <template>
    for id in "$@"; do
      line=$(printf '%s\\n' "$FAKE_CONTAINERS" | grep "^$id ")
      read -r _ name status restarts health <<<"$line"
      echo "/$name $status $restarts $health"
    done ;;
esac
"""

pytestmark = pytest.mark.skipif(BASH is None, reason="bash is not installed")


@pytest.fixture
def lxc(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "docker"
    fake.write_text(FAKE_DOCKER, encoding="utf-8", newline="\n")
    fake.chmod(0o755)
    (tmp_path / "textfile").mkdir()
    return tmp_path


def publish(lxc: Path, *containers: str, **env: str) -> subprocess.CompletedProcess:
    environment = {
        **os.environ,
        "PATH": f"{lxc / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "FAKE_CONTAINERS": "\n".join(containers),
        "TEXTFILE_DIR": str(lxc / "textfile"),
        **env,
    }
    return subprocess.run(
        [SH, str(SCRIPT)], env=environment, capture_output=True, text=True, check=False
    )


def samples(lxc: Path) -> list[str]:
    text = (lxc / "textfile" / "containers.prom").read_text(encoding="utf-8")
    return [line for line in text.splitlines() if not line.startswith("#")]


def test_publishes_the_three_metrics_of_each_container(lxc):
    result = publish(lxc, "a1 grafana running 0 healthy", "b2 loki running 2")

    assert result.returncode == 0, result.stderr
    assert samples(lxc) == [
        'container_running{name="grafana"} 1',
        'container_running{name="loki"} 1',
        'container_restart_count{name="grafana"} 0',
        'container_restart_count{name="loki"} 2',
        'container_healthy{name="grafana"} 1',
    ]


@pytest.mark.parametrize("status", ["exited", "restarting", "paused", "created", "dead"])
def test_a_container_that_does_not_run_is_0(lxc, status):
    assert publish(lxc, f"a1 grafana {status} 3").returncode == 0

    assert 'container_running{name="grafana"} 0' in samples(lxc)
    assert 'container_restart_count{name="grafana"} 3' in samples(lxc)


@pytest.mark.parametrize(("health", "value"), [("healthy", 1), ("unhealthy", 0), ("starting", 0)])
def test_health_is_1_only_while_the_check_passes(lxc, health, value):
    assert publish(lxc, f"a1 grafana running 0 {health}").returncode == 0

    assert f'container_healthy{{name="grafana"}} {value}' in samples(lxc)


def test_no_health_metric_without_a_health_check(lxc):
    assert publish(lxc, "a1 loki running 0").returncode == 0

    assert not any(line.startswith("container_healthy") for line in samples(lxc))
    text = (lxc / "textfile" / "containers.prom").read_text(encoding="utf-8")
    assert "# TYPE container_healthy" not in text


def test_every_metric_has_its_type_before_its_samples(lxc):
    assert publish(lxc, "a1 grafana running 0 healthy").returncode == 0

    lines = (lxc / "textfile" / "containers.prom").read_text(encoding="utf-8").splitlines()
    for metric in ("container_running", "container_restart_count", "container_healthy"):
        assert lines.index(f"# TYPE {metric} gauge") < lines.index(
            f'{metric}{{name="grafana"}} {1 if metric != "container_restart_count" else 0}'
        )


def test_no_containers_is_an_empty_file(lxc):
    result = publish(lxc)

    assert result.returncode == 0, result.stderr
    assert (lxc / "textfile" / "containers.prom").read_text(encoding="utf-8") == ""


def test_a_stopped_container_replaces_the_previous_state(lxc):
    publish(lxc, "a1 grafana running 0")
    publish(lxc, "a1 grafana exited 0")

    assert 'container_running{name="grafana"} 0' in samples(lxc)
    assert sorted(p.name for p in (lxc / "textfile").iterdir()) == ["containers.prom"]


@pytest.mark.parametrize("command", ["ps", "inspect"])
def test_docker_that_cannot_be_read_removes_the_file_and_fails(lxc, command):
    publish(lxc, "a1 grafana running 0")

    result = publish(lxc, "a1 grafana running 0", FAKE_FAIL=command)

    assert result.returncode == 1
    assert "container-metrics: cannot read the containers from Docker" in result.stderr
    assert not (lxc / "textfile" / "containers.prom").exists()


def test_a_file_that_cannot_be_written_fails(lxc):
    result = publish(lxc, "a1 grafana running 0", TEXTFILE_DIR=str(lxc / "missing"))

    assert result.returncode == 1
    assert "container-metrics: cannot write" in result.stderr


def directives(name: str) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for raw in (BASE / "files" / name).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith(("#", ";", "[")):
            key, _, value = line.partition("=")
            values.setdefault(key.strip(), []).append(value.strip())
    return values


def test_the_metrics_are_published_every_minute():
    timer = directives("container-metrics.timer")

    assert timer["OnCalendar"] == ["minutely"]
    # The default of one minute would let a run start up to a minute late.
    assert timer["AccuracySec"] == ["1s"]
    assert timer["Unit"] == ["container-metrics.service"]
    service = directives("container-metrics.service")
    assert service["ExecStart"] == ["/usr/local/sbin/container-metrics"]
    # As root: the only user besides alloy that can write the textfile directory.
    assert "User" not in service


def test_the_role_installs_the_script_after_alloy_and_starts_only_the_timer():
    role = (BASE / "tasks" / "main.yaml").read_text(encoding="utf-8")
    start = role.split("- name: Start the container metrics timer", 1)[1].split("- name:", 1)[0]

    # Alloy creates the textfile directory the script writes to.
    assert role.index("name: alloy\n") < role.index("- name: Install the container metrics script")
    assert "dest: /usr/local/sbin/container-metrics\n" in role
    assert "- container-metrics.service\n" in role
    assert "name: container-metrics.timer\n" in start
    assert "container-metrics.service" not in start
