"""platform/host/files/maintenance-reboot.sh: the host reboot window (ADR-0016, ADR-0046, ADR-0048).

The script runs with pct and systemctl replaced by fakes that log their arguments. The fake
`pct exec` runs its command on this machine, so the deploy lock is a temporary path, like the
host's textfile directory, and nothing reaches the server or reboots anything.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

HOST = Path(__file__).resolve().parents[3] / "platform" / "host"
SCRIPT = HOST / "files" / "maintenance-reboot.sh"
# The fakes need bash; the script runs with dash, the /bin/sh of the host, when available.
BASH = shutil.which("bash")
SH = shutil.which("dash") or BASH

FAKE_PCT = """#!/usr/bin/env bash
printf '%s\\n' "pct ${*//$'\\n'/ }" >>"$FAKE_LOG"
case $1 in
  status)
    [ -n "${FAKE_CT_STATUS:-}" ] || { echo "CT $2 does not exist" >&2; exit 2; }
    echo "status: $FAKE_CT_STATUS" ;;
  exec)
    [ -n "${FAKE_EXEC_FAIL:-}" ] && [[ "$*" == *"$FAKE_EXEC_FAIL"* ]] && exit 255
    shift 3
    exec "$@" ;;
esac
"""

FAKE_SYSTEMCTL = """#!/usr/bin/env bash
printf '%s\\n' "systemctl $*" >>"$FAKE_LOG"
case $1 in
  show) echo "${FAKE_SERVICE_STATE:-inactive}" ;;
  # As systemd answers it: only active and reloading count.
  is-active) [[ "${FAKE_SERVICE_STATE:-inactive}" =~ ^(active|reloading)$ ]] ;;
  *) [ "${FAKE_FAIL:-}" != "systemctl $1" ] ;;
esac
"""

STOP_TIMER = "pct exec 201 -- systemctl stop deploy-agent.timer"
START_TIMER = "pct exec 201 -- systemctl start deploy-agent.timer"
REBOOT = "systemctl reboot"

pytestmark = pytest.mark.skipif(BASH is None, reason="bash is not installed")


@pytest.fixture
def host(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("pct", FAKE_PCT), ("systemctl", FAKE_SYSTEMCTL)):
        fake = bin_dir / name
        fake.write_text(body, encoding="utf-8", newline="\n")
        fake.chmod(0o755)
    (tmp_path / "textfile").mkdir()
    (tmp_path / "run").mkdir()
    return tmp_path


def window(host: Path, mode: str = "reboot", **env: str) -> subprocess.CompletedProcess:
    environment = {
        **os.environ,
        "PATH": f"{host / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "FAKE_LOG": str(host / "calls.log"),
        "FAKE_CT_STATUS": "running",
        "REBOOT_REQUIRED_FILE": str(host / "run" / "reboot-required"),
        "DEPLOY_LOCK": str(host / "run" / "deploy.lock"),
        "TEXTFILE_DIR": str(host / "textfile"),
        **env,
    }
    return subprocess.run(
        [SH, str(SCRIPT), mode],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def require_reboot(host: Path) -> None:
    run = host / "run"
    (run / "reboot-required").write_text("*** System restart required ***\n", encoding="utf-8")
    (run / "reboot-required.pkgs").write_text("proxmox-kernel-7.0.15-1-pve\n", encoding="utf-8")


def calls(host: Path) -> list[str]:
    log = host / "calls.log"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def metric(host: Path) -> str:
    return (host / "textfile" / "host.prom").read_text(encoding="utf-8")


@pytest.mark.parametrize(("flag", "value"), [(False, "0"), (True, "1")])
def test_publishes_whether_a_reboot_is_required(host, flag, value):
    if flag:
        require_reboot(host)

    result = window(host, "metric")

    assert result.returncode == 0, result.stderr
    assert metric(host).splitlines()[-1] == f"host_reboot_required {value}"
    assert "# TYPE host_reboot_required gauge" in metric(host)
    assert sorted(path.name for path in (host / "textfile").iterdir()) == ["host.prom"]
    # Written to the host's own textfile directory, never through the control LXC.
    assert calls(host) == []


# The metric no longer depends on CT 201: it is updated while the control LXC is stopped.
def test_the_metric_is_published_while_the_control_lxc_is_stopped(host):
    require_reboot(host)

    result = window(host, "metric", FAKE_CT_STATUS="stopped", FAKE_EXEC_FAIL="pct")

    assert result.returncode == 0, result.stderr
    assert metric(host).splitlines()[-1] == "host_reboot_required 1"
    assert calls(host) == []


def test_a_metric_that_cannot_be_written_fails(host):
    missing = host / "missing"

    result = window(host, "metric", TEXTFILE_DIR=str(missing))

    assert result.returncode == 1
    assert result.stderr.endswith(f"maintenance-reboot: cannot write {missing}/host.prom\n")
    assert not missing.exists()
    # Nothing written to the real directory either.
    assert list((host / "textfile").iterdir()) == []


def test_a_metric_that_cannot_be_written_does_not_stop_the_window(host):
    require_reboot(host)
    missing = host / "missing"

    result = window(host, TEXTFILE_DIR=str(missing))

    assert result.returncode == 0, result.stderr
    assert f"maintenance-reboot: cannot write {missing}/host.prom\n" in result.stderr
    assert REBOOT in calls(host)


def test_no_reboot_when_none_is_required(host):
    result = window(host)

    assert result.returncode == 0, result.stderr
    assert result.stdout == "maintenance-reboot: no reboot required\n"
    assert REBOOT not in calls(host)
    # The agent is not even paused.
    assert STOP_TIMER not in calls(host)
    assert metric(host).splitlines()[-1] == "host_reboot_required 0"


def test_no_reboot_while_the_deploy_lock_is_held(host):
    require_reboot(host)
    (host / "run" / "deploy.lock").write_text("v0.2.0\n", encoding="utf-8")

    result = window(host)

    assert result.returncode == 0, result.stderr
    assert "reboot required but skipped: a deploy is running (locked)" in result.stdout
    assert REBOOT not in calls(host)
    # Paused for the check only, then running again.
    log = calls(host)
    assert log.index(STOP_TIMER) < log.index(START_TIMER)
    assert (host / "run" / "deploy.lock").exists()


# A oneshot run is `activating` while it runs, which `systemctl is-active` does not count.
@pytest.mark.parametrize("state", ["activating", "deactivating", "active", "reloading"])
def test_no_reboot_while_a_run_has_not_taken_the_lock_yet(host, state):
    require_reboot(host)

    result = window(host, FAKE_SERVICE_STATE=state)

    assert result.returncode == 0, result.stderr
    assert "a deploy is running (running)" in result.stdout
    assert REBOOT not in calls(host)
    assert START_TIMER in calls(host)


@pytest.mark.parametrize("state", ["inactive", "failed"])
def test_reboots_when_required_and_no_deploy_runs(host, state):
    require_reboot(host)

    result = window(host, FAKE_SERVICE_STATE=state)

    assert result.returncode == 0, result.stderr
    assert result.stdout == "maintenance-reboot: rebooting: proxmox-kernel-7.0.15-1-pve \n"
    log = calls(host)
    # The timer is stopped before the lock is read, so no deploy starts in between, and it
    # is not started again: it starts at the next boot.
    check = next(i for i, call in enumerate(log) if "ActiveState" in call)
    assert log.index(STOP_TIMER) < check < log.index(REBOOT)
    assert START_TIMER not in log
    assert metric(host).splitlines()[-1] == "host_reboot_required 1"


def test_reboots_quietly_without_the_list_of_packages(host):
    require_reboot(host)
    (host / "run" / "reboot-required.pkgs").unlink()

    result = window(host)

    assert result.returncode == 0
    assert result.stdout == "maintenance-reboot: rebooting: \n"
    assert result.stderr == ""
    assert REBOOT in calls(host)


def test_reboots_when_the_control_lxc_is_stopped(host):
    require_reboot(host)

    result = window(host, FAKE_CT_STATUS="stopped")

    assert result.returncode == 0, result.stderr
    assert REBOOT in calls(host)
    assert STOP_TIMER not in calls(host)


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"FAKE_CT_STATUS": ""}, "cannot read the status of CT 201"),
        ({"FAKE_EXEC_FAIL": "systemctl stop"}, "cannot stop deploy-agent.timer in CT 201"),
        ({"FAKE_EXEC_FAIL": "ActiveState"}, "cannot check the deploy lock in CT 201"),
    ],
)
def test_no_reboot_when_the_deploy_cannot_be_checked(host, env, message):
    require_reboot(host)

    result = window(host, **env)

    assert result.returncode == 1
    assert f"maintenance-reboot: reboot required but not done: {message}\n" in result.stderr
    assert REBOOT not in calls(host)
    if STOP_TIMER in calls(host):
        assert START_TIMER in calls(host)


def test_a_failed_reboot_starts_the_agent_again(host):
    require_reboot(host)

    result = window(host, FAKE_FAIL="systemctl reboot")

    assert result.returncode == 1
    assert "maintenance-reboot: systemctl reboot failed\n" in result.stderr
    assert START_TIMER in calls(host)


def test_an_unknown_mode_is_refused(host):
    result = window(host, "now")

    assert result.returncode == 2
    assert result.stderr == "maintenance-reboot: usage: maintenance-reboot metric|reboot\n"
    assert calls(host) == []


def directives(name: str) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for raw in (HOST / "files" / name).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith(("#", ";", "[")):
            key, _, value = line.partition("=")
            values.setdefault(key.strip(), []).append(value.strip())
    return values


def test_the_window_opens_only_on_saturday_at_04_00():
    timer = directives("maintenance-reboot.timer")

    assert timer["OnCalendar"] == ["Sat *-*-* 04:00:00"]
    # A missed window is not caught up at boot, at whatever time that is.
    assert "Persistent" not in timer
    assert timer["Unit"] == ["maintenance-reboot.service"]
    assert directives("maintenance-reboot.service")["ExecStart"] == [
        "/usr/local/sbin/maintenance-reboot reboot"
    ]


def test_the_metric_is_published_every_15_minutes():
    assert directives("host-reboot-required.timer")["OnCalendar"] == ["*:0/15"]
    assert directives("host-reboot-required.service")["ExecStart"] == [
        "/usr/local/sbin/maintenance-reboot metric"
    ]


def test_the_playbook_installs_the_script_and_starts_only_the_timers():
    playbook = (HOST / "host.yaml").read_text(encoding="utf-8")
    start = playbook.split("- name: Start the maintenance reboot timers", 1)[1]

    assert "src: files/maintenance-reboot.sh" in playbook
    assert "dest: /usr/local/sbin/maintenance-reboot\n" in playbook
    for unit in ("host-reboot-required", "maintenance-reboot"):
        assert f"- {unit}.service\n" in playbook
        assert f"- {unit}.timer\n" in start
        assert f"- {unit}.service" not in start


def test_the_playbook_installs_alloy_before_the_metric_timer_starts():
    playbook = (HOST / "host.yaml").read_text(encoding="utf-8")

    # The same role as every LXC, so the textfile directory exists before the first metric.
    assert "name: ../roles/alloy\n" in playbook
    assert playbook.index("name: ../roles/alloy\n") < playbook.index(
        "- name: Start the maintenance reboot timers"
    )


def test_the_playbook_removes_the_old_metric_from_the_control_lxc():
    playbook = (HOST / "host.yaml").read_text(encoding="utf-8")
    removal = playbook.split("- name: Remove host.prom from the control LXC", 1)[1]

    # Only after the new script is installed, so the old one cannot write it again.
    assert playbook.index("src: files/maintenance-reboot.sh") < playbook.index(
        "- name: Remove host.prom from the control LXC"
    )
    assert "/var/lib/alloy/textfile/host.prom" in removal.split("- name:", 1)[0]
