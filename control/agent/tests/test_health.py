import time

import pytest

from deploy_agent import health

HEALTH = "ansible-playbook health"


def container(
    id_: str,
    name: str,
    status: str = "running",
    health_status: str | None = None,
    restarts: int = 0,
) -> dict:
    """A container as `docker inspect` describes it."""
    state = {"Status": status, "Restarting": status == "restarting"}
    if health_status is not None:
        state["Health"] = {"Status": health_status}
    return {"Id": id_, "Name": f"/{name}", "State": state, "RestartCount": restarts}


OLD = container("old", "web-db-1")
NEW = container("new", "web-app-1")


def read(tmp_path, name: str) -> str:
    path = tmp_path / "state" / name
    return path.read_text(encoding="utf-8") if path.exists() else ""


def health_rounds(tools) -> int:
    return tools.steps().count(HEALTH)


def test_healthy_deploy_is_ok_without_waiting_for_the_timeout(github, run, tools, monkeypatch):
    # A real interval: a second round would show in the elapsed time.
    monkeypatch.setattr(health, "POLL_INTERVAL_SECONDS", 5)
    tools.behave(health=[{"web": [OLD]}, {"web": [OLD, NEW]}])
    github.latest("v0.2.0")

    started = time.monotonic()
    status, out, err = run(deployed="v0.1.0\n")

    assert time.monotonic() - started < 5
    assert status == 0
    assert out == (
        "deploy-agent: deploying v0.2.0 (deployed: v0.1.0)\n"
        "deploy-agent: starting the agent of v0.2.0\n"
        "deploy-agent: changed containers healthy: web/web-app-1\n"
        "deploy-agent: v0.2.0 deployed\n"
    )
    assert err == ""
    # The snapshot before the deploy, then a single round.
    assert health_rounds(tools) == 2
    assert tools.steps()[0] == HEALTH


def test_health_playbook_reads_every_lxc_inventory(github, run, tools):
    github.latest("v0.2.0")

    run(deployed="v0.1.0\n")

    rounds = [call["args"] for call in tools.calls() if call["step"] == HEALTH]
    for args in rounds:
        assert args[:4] == ["-i", "control/lxc.yaml", "-i", "web/lxc.yaml"]
        assert args[4] == "-e"
        assert args[5].startswith("health_dir=")
        assert args[6:] == ["platform/health.yaml"]
    assert all(call["locked"] for call in tools.calls())


def test_deploy_waits_until_a_changed_container_is_healthy(github, run, tools, tmp_path):
    tools.behave(
        health=[
            {"web": [OLD]},
            {"web": [OLD, container("new", "web-app-1", "created")]},
            {"web": [OLD, container("new", "web-app-1", health_status="starting")]},
            {"web": [OLD, container("new", "web-app-1", health_status="healthy")]},
        ]
    )
    github.latest("v0.2.0")

    status, out, _ = run(deployed="v0.1.0\n")

    assert status == 0
    assert "changed containers healthy: web/web-app-1\n" in out
    assert health_rounds(tools) == 4
    assert read(tmp_path, "deployed-version") == "v0.2.0\n"


def test_restart_loop_marks_the_version_as_failed_at_once(github, run, tools, tmp_path):
    tools.behave(
        health=[
            {"web": [OLD]},
            {"web": [OLD, container("new", "web-app-1", "restarting", restarts=1)]},
            {"web": [OLD, container("new", "web-app-1", "restarting", restarts=3)]},
        ]
    )
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert (
        out == "deploy-agent: deploying v0.2.0 (deployed: v0.1.0)\n"
        "deploy-agent: starting the agent of v0.2.0\n"
    )
    assert err == (
        "deploy-agent: release v0.2.0 failed its health check: "
        "web/web-app-1 is in a restart loop (3 restarts); marked as failed\n"
    )
    # Failed at the third round, long before the 10-minute timeout.
    assert health_rounds(tools) == 3
    assert read(tmp_path, "failed-versions") == "v0.2.0\n"
    assert read(tmp_path, "deployed-version") == "v0.1.0\n"
    assert not tools.lock_file.exists()

    # The next run does not retry it.
    status, _, err = run()
    assert status == 0
    assert err == "deploy-agent: v0.2.0 failed before and is not retried, nothing to do\n"
    assert health_rounds(tools) == 3


@pytest.mark.parametrize(
    ("after", "reason"),
    [
        ([OLD, container("new", "web-app-1", "exited")], "web/web-app-1 is exited"),
        (
            [OLD, container("new", "web-app-1", health_status="unhealthy")],
            "web/web-app-1 is unhealthy",
        ),
        (
            [OLD, container("new", "web-app-1", health_status="starting")],
            "web/web-app-1 is starting",
        ),
        (
            [OLD, container("new", "web-app-1", "restarting", restarts=2)],
            "web/web-app-1 is restarting",
        ),
    ],
    ids=["exited", "unhealthy", "starting", "restarting"],
)
def test_timeout_marks_the_version_as_failed(
    github, run, tools, tmp_path, monkeypatch, after, reason
):
    monkeypatch.setattr(health, "TIMEOUT_SECONDS", 0)
    tools.behave(health=[{"web": [OLD]}, {"web": after}])
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert err == (
        "deploy-agent: release v0.2.0 failed its health check: "
        f"not healthy after 0 minutes: {reason}; marked as failed\n"
    )
    assert read(tmp_path, "failed-versions") == "v0.2.0\n"
    assert read(tmp_path, "deployed-version") == "v0.1.0\n"
    assert not tools.lock_file.exists()


def test_unchanged_containers_are_not_checked(github, run, tools):
    broken = container("old", "web-db-1", "exited")
    tools.behave(health=[{"web": [broken]}, {"web": [broken]}])
    github.latest("v0.2.0")

    status, out, _ = run(deployed="v0.1.0\n")

    assert status == 0
    assert "deploy-agent: no container changed\n" in out


def test_changed_container_that_disappears_is_not_healthy(github, run, tools, monkeypatch):
    monkeypatch.setattr(health, "TIMEOUT_SECONDS", 0.5)
    tools.behave(
        health=[
            {"web": [OLD]},
            {"web": [OLD, container("new", "web-app-1", health_status="starting")]},
            {"web": [OLD]},
        ]
    )
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert "web/web-app-1 is gone; marked as failed\n" in err


def test_round_that_misses_an_lxc_decides_nothing(github, run, tools):
    tools.behave(
        health=[
            {"web": [OLD], "data": []},
            # Not every LXC was read, or the playbook stopped before listing them.
            {"web": [OLD, NEW], "data": None},
            None,
            {"web": [OLD, NEW], "data": [container("db", "data-db-1", "exited")]},
            {"web": [OLD, NEW], "data": [container("db", "data-db-1")]},
        ]
    )
    github.latest("v0.2.0")

    status, out, _ = run(deployed="v0.1.0\n")

    assert status == 0
    assert "changed containers healthy: data/data-db-1, web/web-app-1\n" in out
    assert health_rounds(tools) == 5


def test_lxc_not_read_before_the_deploy_has_every_container_checked(github, run, tools):
    # A new LXC, which OpenTofu creates during the deploy.
    tools.behave(
        health=[
            {"web": [OLD], "data": None},
            {"web": [OLD], "data": [container("db", "data-db-1", health_status="healthy")]},
        ]
    )
    github.latest("v0.2.0")

    status, out, _ = run(deployed="v0.1.0\n")

    assert status == 0
    assert "changed containers healthy: data/data-db-1\n" in out


def test_timeout_without_reading_every_lxc_marks_the_version_as_failed(
    github, run, tools, monkeypatch
):
    monkeypatch.setattr(health, "TIMEOUT_SECONDS", 0)
    tools.behave(health=[{"web": [OLD]}, {"web": None}])
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert err == (
        "deploy-agent: release v0.2.0 failed its health check: "
        "the containers could not be read in every LXC within 0 minutes; marked as failed\n"
    )


def test_missing_ansible_playbook_is_a_deploy_failure_not_a_failed_version(
    github, run, tools, monkeypatch, tmp_path
):
    monkeypatch.setattr(health, "ANSIBLE_PLAYBOOK", [str(tmp_path / "no-such-ansible")])
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert err.startswith(
        "deploy-agent: release v0.2.0 is not deployed: cannot run ansible-playbook: "
    )
    assert tools.steps() == []
    assert read(tmp_path, "failed-versions") == ""
    assert not tools.lock_file.exists()
