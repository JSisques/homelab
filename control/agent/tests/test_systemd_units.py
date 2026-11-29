"""The systemd units that run the agent every 5 minutes (ADR-0021, ADR-0045)."""

from pathlib import Path

import pytest

from deploy_agent.__main__ import main

UNITS = Path(__file__).resolve().parents[2] / "files"


def directives(name: str) -> dict[str, list[str]]:
    """Every `Key=value` of a unit file, by key, in order, ignoring sections."""
    values: dict[str, list[str]] = {}
    for raw in (UNITS / name).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";", "[")):
            continue
        key, _, value = line.partition("=")
        values.setdefault(key.strip(), []).append(value.strip())
    return values


def default_lock_file(monkeypatch) -> Path:
    captured = {}

    def run(args):
        captured["lock_file"] = args.lock_file
        return 0

    monkeypatch.setattr("deploy_agent.__main__.run", run)
    monkeypatch.setattr("deploy_agent.__main__.publish", lambda *args: None)
    main([])
    return captured["lock_file"]


def test_systemd_removes_the_deploy_lock_with_the_runtime_directory(monkeypatch):
    service = directives("deploy-agent.service")

    assert service["RuntimeDirectory"] == ["deploy-agent"]
    # Any value but the default `no` would keep the lock after a SIGKILL (ADR-0042).
    assert "RuntimeDirectoryPreserve" not in service
    assert default_lock_file(monkeypatch).parent == Path("/run/deploy-agent")


def test_a_run_is_a_oneshot_service_so_two_runs_never_overlap():
    service = directives("deploy-agent.service")

    # A oneshot unit stays active until its run ends; the timer cannot start it again.
    assert service["Type"] == ["oneshot"]
    assert "--repo-dir" in service["ExecStart"][0]
    assert "--env-file" in service["ExecStart"][0]


def test_the_agent_runs_as_root_to_write_the_textfile_directory():
    # Only root can write /var/lib/alloy/textfile (ADR-0044).
    assert directives("deploy-agent.service")["User"] == ["root"]


def test_a_stuck_run_is_stopped_after_an_hour():
    # SIGTERM, after which the agent removes the deploy lock as it exits.
    assert directives("deploy-agent.service")["TimeoutStartSec"] == ["1h"]


def test_the_agent_runs_from_its_clone_with_its_state_directory():
    service = directives("deploy-agent.service")

    assert "PYTHONPATH=/opt/homelab/control/agent/src" in service["Environment"]
    assert service["StateDirectory"] == ["deploy-agent"]
    assert "--repo-dir /opt/homelab" in service["ExecStart"][0]


def test_the_playbook_never_prints_the_env():
    playbook = (UNITS.parent / "agent.yaml").read_text(encoding="utf-8")
    task = playbook.split("- name: Copy the .env", 1)[1].split("- name:", 1)[0]

    assert "diff: false" in task
    assert 'mode: "0600"' in task


def test_the_timer_starts_the_agent_every_5_minutes():
    timer = directives("deploy-agent.timer")

    assert timer["OnCalendar"] == ["*:0/5"]
    assert timer["Unit"] == ["deploy-agent.service"]
    assert timer["WantedBy"] == ["timers.target"]


@pytest.mark.parametrize("name", ["deploy-agent.service", "deploy-agent.timer"])
def test_the_playbook_installs_each_unit(name):
    playbook = (UNITS.parent / "agent.yaml").read_text(encoding="utf-8")

    assert f"- {name}\n" in playbook
