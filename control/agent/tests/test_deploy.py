import json
import os
import shutil
import signal
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from conftest import git

from deploy_agent import deploy
from deploy_agent.release import Version

PLAYBOOK_STEPS = [
    "ansible-galaxy",
    "ansible-playbook --check",
    "ansible-playbook",
    "ansible-playbook --check",
    "ansible-playbook",
    "ansible-playbook --check",
    "ansible-playbook services",
    "ansible-playbook --check",
    "ansible-playbook pbs",
]
TOFU_STEPS = ["tofu init", "tofu plan", "tofu show", "tofu apply"]
# platform/health.yaml: the snapshot before the deploy, then one round per poll.
HEALTH = "ansible-playbook health"
DEPLOY_STEPS = [HEALTH, *TOFU_STEPS, *PLAYBOOK_STEPS, HEALTH]
# Saved before the tools fixture replaces it.
REAL_RELAUNCH = deploy.relaunch


def change(address: str, *actions: str) -> dict:
    return {"address": address, "change": {"actions": list(actions)}}


def failed_versions(tmp_path) -> str:
    path = tmp_path / "state" / "failed-versions"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def test_release_is_applied_in_order_with_its_saved_plan(github, run, tools, repo, tmp_path):
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 0
    assert out == (
        "deploy-agent: deploying v0.2.0 (deployed: v0.1.0)\n"
        "deploy-agent: starting the agent of v0.2.0\n"
        "deploy-agent: no container changed\n"
        "deploy-agent: v0.2.0 deployed\n"
    )
    assert err == ""
    assert tools.steps() == DEPLOY_STEPS
    assert git(repo, "describe", "--tags", "--exact-match", "HEAD") == "v0.2.0"
    assert (tmp_path / "state" / "deployed-version").read_text(encoding="utf-8") == "v0.2.0\n"

    calls = {call["step"]: call for call in tools.calls()}
    plan = str((tmp_path / "state" / "release.tfplan").resolve())
    assert calls["tofu plan"]["args"] == ["plan", "-input=false", f"-out={plan}"]
    assert calls["tofu show"]["args"] == ["show", "-json", plan]
    assert calls["tofu apply"]["args"] == ["apply", "-input=false", plan]
    assert not (tmp_path / "state" / "release.tfplan").exists()

    playbooks = [call["args"] for call in tools.calls() if call["step"].startswith("ansible-")][
        1:-1
    ]
    assert playbooks == [
        ["collection", "install", "-r", "platform/requirements.yaml"],
        ["-i", "platform/host/inventory.yaml", "platform/host/host.yaml", "--check", "--diff"],
        ["-i", "platform/host/inventory.yaml", "platform/host/host.yaml"],
        ["-i", "control/lxc.yaml", "-i", "web/lxc.yaml", "platform/base.yaml", "--check", "--diff"],
        ["-i", "control/lxc.yaml", "-i", "web/lxc.yaml", "platform/base.yaml"],
        [
            *("-i", "control/lxc.yaml", "-i", "web/lxc.yaml"),
            *("platform/services.yaml", "--check", "--diff"),
        ],
        ["-i", "control/lxc.yaml", "-i", "web/lxc.yaml", "platform/services.yaml"],
        ["-i", "storage/pbs/inventory.yaml", "storage/pbs/pbs.yaml", "--check", "--diff"],
        ["-i", "storage/pbs/inventory.yaml", "storage/pbs/pbs.yaml"],
    ]
    # Every tool runs in the clone, with the settings of the .env.
    for call in tools.calls():
        assert call["cwd"] == str(repo)
        assert call["tf_encryption"].startswith('key_provider "pbkdf2"')


def test_lock_exists_only_while_the_deploy_runs(github, run, tools):
    github.latest("v0.2.0")

    status, _, _ = run(deployed="v0.1.0\n")

    assert status == 0
    assert all(call["locked"] for call in tools.calls())
    assert not tools.lock_file.exists()


def test_failing_tofu_apply_stops_before_ansible_and_reports(github, run, tools, tmp_path):
    tools.behave(exit={"tofu apply": 1})
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert (
        out == "deploy-agent: deploying v0.2.0 (deployed: v0.1.0)\n"
        "deploy-agent: starting the agent of v0.2.0\n"
    )
    assert (
        err
        == "deploy-agent: release v0.2.0 is not deployed: tofu apply failed with exit status 1\n"
    )
    assert tools.steps() == [HEALTH, *TOFU_STEPS]
    assert (tmp_path / "state" / "deployed-version").read_text(encoding="utf-8") == "v0.1.0\n"
    # A failed apply is retried on the next run: it is not marked as failed.
    assert failed_versions(tmp_path) == ""
    assert not (tmp_path / "state" / "release.tfplan").exists()


@pytest.mark.parametrize(
    ("failing", "message", "ran"),
    [
        ("tofu init", "tofu init failed with exit status 3", ["tofu init"]),
        ("tofu plan", "tofu plan failed with exit status 3", ["tofu init", "tofu plan"]),
        ("tofu show", "tofu show failed with exit status 3", TOFU_STEPS[:3]),
        (
            "ansible-galaxy",
            "ansible-galaxy failed with exit status 3",
            TOFU_STEPS + PLAYBOOK_STEPS[:1],
        ),
        (
            "ansible-playbook",
            "ansible-playbook platform/host/host.yaml failed with exit status 3",
            TOFU_STEPS + PLAYBOOK_STEPS[:3],
        ),
        (
            "ansible-playbook services",
            "ansible-playbook platform/services.yaml failed with exit status 3",
            TOFU_STEPS + PLAYBOOK_STEPS[:7],
        ),
        # Proxmox Backup Server, such as a NAS share not set up yet, fails the release too.
        (
            "ansible-playbook pbs",
            "ansible-playbook storage/pbs/pbs.yaml failed with exit status 3",
            TOFU_STEPS + PLAYBOOK_STEPS,
        ),
    ],
)
def test_lock_is_released_after_a_failure(github, run, tools, tmp_path, failing, message, ran):
    tools.behave(exit={failing: 3})
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert err == f"deploy-agent: release v0.2.0 is not deployed: {message}\n"
    assert tools.steps() == [HEALTH, *ran]
    assert all(call["locked"] for call in tools.calls())
    assert not tools.lock_file.exists()
    assert (tmp_path / "state" / "deployed-version").read_text(encoding="utf-8") == "v0.1.0\n"
    # Retried on the next run (ADR-0042).
    assert failed_versions(tmp_path) == ""


def test_missing_tool_is_reported_and_releases_the_lock(github, run, tools, monkeypatch, tmp_path):
    monkeypatch.setattr(deploy, "TOFU", [str(tmp_path / "no-such-tofu")])
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert err.startswith("deploy-agent: release v0.2.0 is not deployed: cannot run tofu init: ")
    assert not tools.lock_file.exists()


def test_running_deploy_lock_stops_a_second_deploy(github, run, tools):
    tools.lock_file.parent.mkdir()
    tools.lock_file.write_text("v0.2.0\n", encoding="utf-8")
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert err == (
        "deploy-agent: release v0.2.0 is not deployed: "
        f"a deploy is already running: {tools.lock_file} exists\n"
    )
    assert tools.steps() == []
    # The lock belongs to the deploy that is running: it is left in place.
    assert tools.lock_file.read_text(encoding="utf-8") == "v0.2.0\n"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no SIGTERM handlers")
def test_sigterm_during_a_deploy_releases_the_lock(tmp_path):
    lock = tmp_path / "run" / "deploy.lock"
    holder = textwrap.dedent(
        f"""
        import pathlib, time
        from deploy_agent.deploy import deploy_lock, exit_on_sigterm
        from deploy_agent.release import Version
        exit_on_sigterm()
        with deploy_lock(pathlib.Path({str(lock)!r}), Version(0, 2, 0)):
            print("locked", flush=True)
            time.sleep(60)
        """
    )
    source = Path(deploy.__file__).parents[1]
    with subprocess.Popen(
        [sys.executable, "-c", holder],
        stdout=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": str(source)},
    ) as process:
        assert process.stdout.readline() == "locked\n"
        assert lock.exists()
        # What systemd sends when it stops the agent.
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=10) == 128 + signal.SIGTERM

    assert not lock.exists()


def test_release_is_applied_by_the_agent_of_its_tag(github, run, tools, repo):
    github.latest("v0.2.0")

    status, _, _ = run(deployed="v0.1.0\n")

    assert status == 0
    # One new process, started after the checkout and before any tool, under the lock.
    assert tools.relaunches == [
        {"argv": [*tools.agent_args, "--deploy", "v0.2.0"], "lock": "v0.2.0\n", "steps": []}
    ]
    assert git(repo, "describe", "--tags", "--exact-match", "HEAD") == "v0.2.0"
    assert tools.steps() == DEPLOY_STEPS
    assert not tools.lock_file.exists()


@pytest.mark.skipif(
    sys.platform == "win32", reason="os.execv does not replace a process on Windows"
)
def test_relaunch_runs_the_code_on_disk_with_the_same_interpreter(tmp_path):
    source = tmp_path / "src"
    shutil.copytree(Path(deploy.__file__).parent, source / "deploy_agent")
    argv_file = tmp_path / "argv.json"
    # What the checkout of a release does: new code under the running process.
    new_main = (
        "import json, pathlib, sys\n"
        "argv = json.dumps([sys.executable, *sys.argv[1:]])\n"
        f"pathlib.Path({str(argv_file)!r}).write_text(argv)\n"
    )
    script = textwrap.dedent(
        f"""
        import pathlib
        from deploy_agent import deploy
        pathlib.Path({str(source / "deploy_agent" / "__main__.py")!r}).write_text({new_main!r})
        deploy.relaunch(["--deploy", "v0.2.0"])
        """
    )

    result = subprocess.run(
        [sys.executable, "-c", script],
        env={**os.environ, "PYTHONPATH": str(source)},
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(argv_file.read_text()) == [sys.executable, "--deploy", "v0.2.0"]


def test_agent_of_the_release_that_cannot_start_releases_the_lock(
    github, run, tools, monkeypatch, tmp_path
):
    monkeypatch.setattr(deploy, "relaunch", REAL_RELAUNCH)

    def execv(path, argv):
        raise FileNotFoundError(2, "No such file or directory")

    monkeypatch.setattr(os, "execv", execv)
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert out == (
        "deploy-agent: deploying v0.2.0 (deployed: v0.1.0)\n"
        "deploy-agent: starting the agent of v0.2.0\n"
    )
    assert err == (
        "deploy-agent: release v0.2.0 is not deployed: "
        "cannot start the agent of v0.2.0: No such file or directory\n"
    )
    assert tools.steps() == []
    assert not tools.lock_file.exists()
    assert (tmp_path / "state" / "deployed-version").read_text(encoding="utf-8") == "v0.1.0\n"
    # Retried on the next run, like any failed step (ADR-0042).
    assert failed_versions(tmp_path) == ""


@pytest.mark.parametrize("lock", [None, "v0.3.1\n"])
def test_deploy_option_runs_nothing_without_a_lock_that_holds_its_tag(
    github, run, tools, tmp_path, textfile_dir, lock
):
    if lock is not None:
        tools.lock_file.parent.mkdir()
        tools.lock_file.write_text(lock, encoding="utf-8")
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n", extra=("--deploy", "v0.2.0"))

    assert status == 1
    assert out == ""
    assert err == (
        "deploy-agent: release v0.2.0 is not deployed: "
        f"the deploy lock {tools.lock_file} does not hold v0.2.0\n"
    )
    assert tools.steps() == []
    assert github.requests == 0
    # Whatever deploy owns the lock keeps it.
    assert (tools.lock_file.read_text(encoding="utf-8") if lock else None) == lock
    assert (tmp_path / "state" / "deployed-version").read_text(encoding="utf-8") == "v0.1.0\n"
    # Like every run, it ends with its metrics (ADR-0005).
    metrics = (textfile_dir / "deploy.prom").read_text(encoding="utf-8")
    assert "deploy_last_exit_code 1\n" in metrics


def test_agent_of_the_release_that_cannot_read_the_env_releases_the_lock(
    github, run, tools, tmp_path
):
    tools.lock_file.parent.mkdir()
    tools.lock_file.write_text("v0.2.0\n", encoding="utf-8")
    missing = tmp_path / "missing.env"

    status, out, err = run(
        deployed="v0.1.0\n", extra=("--env-file", str(missing), "--deploy", "v0.2.0")
    )

    assert status == 1
    assert out == ""
    assert err.startswith(
        f"deploy-agent: release v0.2.0 is not deployed: cannot read the env file {missing}: "
    )
    assert tools.steps() == []
    assert not tools.lock_file.exists()
    # Retried on the next run, once the .env is fixed.
    assert failed_versions(tmp_path) == ""


def test_lock_that_cannot_be_created_is_not_reported_as_a_running_deploy(tmp_path):
    # A file where the lock's directory should be.
    (tmp_path / "run").write_text("", encoding="utf-8")
    lock = tmp_path / "run" / "deploy.lock"

    with pytest.raises(deploy.DeployError) as error, deploy.deploy_lock(lock, Version(0, 2, 0)):
        pass

    assert str(error.value).startswith(f"cannot create the deploy lock {lock}: ")


def test_resource_deposed_and_replaced_is_named_once():
    plan = (
        '{"resource_changes": ['
        '{"address": "a.b", "change": {"actions": ["delete", "create"]}},'
        '{"address": "a.b", "deposed": "1", "change": {"actions": ["delete"]}}]}'
    )

    assert deploy.destructive_changes(plan) == ["a.b"]


@pytest.mark.parametrize(
    "actions",
    [("delete",), ("delete", "create"), ("create", "delete")],
    ids=["destroy", "replace", "create-before-destroy"],
)
def test_plan_that_destroys_or_replaces_is_not_applied(github, run, tools, tmp_path, actions):
    tools.behave(
        changes=[
            change('module.lxc["web"].proxmox_virtual_environment_container.this', *actions),
            change('module.lxc["control"].proxmox_virtual_environment_container.this', "update"),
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
        "deploy-agent: release v0.2.0 is not applied: the plan destroys or replaces "
        'module.lxc["web"].proxmox_virtual_environment_container.this; marked as failed\n'
    )
    assert tools.steps() == [HEALTH, "tofu init", "tofu plan", "tofu show"]
    assert failed_versions(tmp_path) == "v0.2.0\n"
    assert (tmp_path / "state" / "deployed-version").read_text(encoding="utf-8") == "v0.1.0\n"
    assert not (tmp_path / "state" / "release.tfplan").exists()
    assert not tools.lock_file.exists()

    # The next run skips it instead of planning again.
    status, _, err = run()
    assert status == 0
    assert err == "deploy-agent: v0.2.0 failed before and is not retried, nothing to do\n"
    assert tools.steps() == [HEALTH, "tofu init", "tofu plan", "tofu show"]


def test_refused_plan_names_every_destroyed_resource(github, run, tools):
    tools.behave(changes=[change("b.second", "delete"), change("a.first", "delete", "create")])
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert "the plan destroys or replaces a.first, b.second; marked as failed" in err


@pytest.mark.parametrize("actions", [("create",), ("update",), ("no-op",), ("read",), ("forget",)])
def test_plan_without_destroy_or_replace_is_applied(github, run, tools, tmp_path, actions):
    tools.behave(changes=[change('module.lxc["web"].this', *actions)])
    github.latest("v0.2.0")

    status, _, _ = run(deployed="v0.1.0\n")

    assert status == 0
    assert "tofu apply" in tools.steps()
    assert failed_versions(tmp_path) == ""


WEB_LXC = 'module.lxc["web"].proxmox_virtual_environment_container.this'
CONTROL_LXC = 'module.lxc["control"].proxmox_virtual_environment_container.this'


def container(address: str, before: int | None, after: int, *actions: str) -> dict:
    """A change of an LXC whose root disk goes from `before` GB to `after` GB."""
    return {
        "address": address,
        "type": "proxmox_virtual_environment_container",
        "change": {
            "actions": list(actions or ("update",)),
            "before": None if before is None else {"disk": [{"size": before}]},
            "after": {"disk": [{"size": after}]},
        },
    }


def test_plan_that_shrinks_a_disk_is_not_applied(github, run, tools, tmp_path):
    tools.behave(changes=[container(WEB_LXC, 8, 4), container(CONTROL_LXC, 8, 16)])
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert (
        out == "deploy-agent: deploying v0.2.0 (deployed: v0.1.0)\n"
        "deploy-agent: starting the agent of v0.2.0\n"
    )
    assert err == (
        "deploy-agent: release v0.2.0 is not applied: the plan shrinks the disk of "
        f"{WEB_LXC}; marked as failed\n"
    )
    assert tools.steps() == [HEALTH, "tofu init", "tofu plan", "tofu show"]
    assert failed_versions(tmp_path) == "v0.2.0\n"
    assert (tmp_path / "state" / "deployed-version").read_text(encoding="utf-8") == "v0.1.0\n"
    assert not (tmp_path / "state" / "release.tfplan").exists()
    assert not tools.lock_file.exists()


def test_refused_plan_names_destroyed_resources_and_shrunk_disks(github, run, tools):
    tools.behave(changes=[change("a.first", "delete"), container(WEB_LXC, 8, 4)])
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert (
        f"the plan destroys or replaces a.first and shrinks the disk of {WEB_LXC}; marked as failed"
        in err
    )


def test_disk_size_unknown_until_apply_or_of_another_type_is_not_a_shrink():
    unknown = container(WEB_LXC, 8, 4)
    unknown["change"]["after"] = {"disk": [{"size": None}]}
    other = container("a.volume", 8, 4)
    other["type"] = "proxmox_virtual_environment_file"
    plan = json.dumps({"resource_changes": [unknown, other]})

    assert deploy.shrunk_disks(plan) == []


PBS_VM = 'module.vm["pbs"].proxmox_virtual_environment_vm.this'


def vm(address: str, before: list[dict] | None, after: list[dict], *actions: str) -> dict:
    """A change of a VM whose disks go from `before` to `after`."""
    return {
        "address": address,
        "type": "proxmox_virtual_environment_vm",
        "change": {
            "actions": list(actions or ("update",)),
            "before": None if before is None else {"disk": before},
            "after": {"disk": after},
        },
    }


def test_plan_that_shrinks_a_vm_disk_is_not_applied(github, run, tools, tmp_path):
    tools.behave(
        changes=[
            vm(PBS_VM, [{"interface": "scsi0", "size": 32}], [{"interface": "scsi0", "size": 16}])
        ]
    )
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert err == (
        "deploy-agent: release v0.2.0 is not applied: the plan shrinks the disk of "
        f"{PBS_VM}; marked as failed\n"
    )
    assert tools.steps() == [HEALTH, "tofu init", "tofu plan", "tofu show"]
    assert failed_versions(tmp_path) == "v0.2.0\n"


def test_vm_disks_are_compared_by_interface():
    # A VM lists its disks by interface: a new disk before the system disk, or a
    # removed one, moves the others in the list but shrinks none of them.
    added = vm(
        PBS_VM,
        [{"interface": "scsi0", "size": 32}],
        [{"interface": "sata0", "size": 8}, {"interface": "scsi0", "size": 32}],
    )
    removed = vm(
        'module.vm["other"].proxmox_virtual_environment_vm.this',
        [{"interface": "sata0", "size": 8}, {"interface": "scsi0", "size": 32}],
        [{"interface": "scsi0", "size": 32}],
    )
    shrunk_second = vm(
        'module.vm["third"].proxmox_virtual_environment_vm.this',
        [{"interface": "scsi0", "size": 32}, {"interface": "scsi1", "size": 100}],
        [{"interface": "scsi0", "size": 32}, {"interface": "scsi1", "size": 50}],
    )
    plan = json.dumps({"resource_changes": [added, removed, shrunk_second]})

    assert deploy.shrunk_disks(plan) == ['module.vm["third"].proxmox_virtual_environment_vm.this']


@pytest.mark.parametrize(
    ("before", "after", "actions"),
    [(32, 64, ("update",)), (32, 32, ("no-op",)), (None, 32, ("create",))],
    ids=["grow", "no-op", "create"],
)
def test_plan_that_grows_keeps_or_creates_a_vm_disk_is_applied(
    github, run, tools, before, after, actions
):
    disks_before = None if before is None else [{"interface": "scsi0", "size": before}]
    tools.behave(
        changes=[vm(PBS_VM, disks_before, [{"interface": "scsi0", "size": after}], *actions)]
    )
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 0
    assert err == ""
    assert tools.steps() == DEPLOY_STEPS


@pytest.mark.parametrize(
    ("before", "after", "actions"),
    [(8, 16, ("update",)), (8, 8, ("update",)), (8, 8, ("no-op",)), (None, 4, ("create",))],
    ids=["grow", "unchanged", "no-op", "create"],
)
def test_plan_that_grows_keeps_or_creates_a_disk_is_applied(
    github, run, tools, tmp_path, before, after, actions
):
    tools.behave(changes=[container(WEB_LXC, before, after, *actions)])
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 0
    assert err == ""
    assert tools.steps() == DEPLOY_STEPS
    assert failed_versions(tmp_path) == ""


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ([{"interface": "scsi0", "size": 32}], [{"interface": "scsi0"}]),
        ([{"interface": "scsi0", "size": 32}], [{"interface": "scsi0", "size": True}]),
        ([{"interface": "scsi0", "size": 32}], []),
        (
            [{"interface": "scsi0", "size": 32}, {"interface": "scsi1", "size": 100}],
            [{"interface": "scsi1", "size": 100}, {"interface": "scsi0", "size": 32}],
        ),
    ],
    ids=["unknown-after", "bool-size", "disk-removed", "reordered"],
)
def test_vm_disk_changes_that_are_not_a_shrink(before, after):
    plan = json.dumps({"resource_changes": [vm(PBS_VM, before, after)]})

    assert deploy.shrunk_disks(plan) == []


def test_vm_shrink_is_reported_with_a_replace_and_beside_an_lxc():
    shrunk_vm = vm(
        PBS_VM,
        [{"interface": "scsi0", "size": 32}],
        [{"interface": "scsi0", "size": 16}],
        "delete",
        "create",
    )
    plan = json.dumps({"resource_changes": [shrunk_vm, container(WEB_LXC, 16, 8)]})

    assert deploy.shrunk_disks(plan) == sorted([PBS_VM, WEB_LXC])


@pytest.mark.parametrize("show", ["not json", '["a list"]', '{"resource_changes": [{}]}'])
def test_unreadable_plan_is_not_applied(github, run, tools, tmp_path, show):
    tools.behave(show=show)
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert err == (
        "deploy-agent: release v0.2.0 is not deployed: "
        "tofu show -json did not return a readable plan\n"
    )
    assert "tofu apply" not in tools.steps()
    assert failed_versions(tmp_path) == ""


def test_failed_ansible_check_does_not_block_the_real_run(github, run, tools):
    tools.behave(exit={"ansible-playbook --check": 2})
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 0
    assert out.endswith("deploy-agent: v0.2.0 deployed\n")
    assert err == "".join(
        f"deploy-agent: ansible-playbook --check --diff {playbook} exited with status 2; "
        "it does not block, running it for real\n"
        for playbook in (
            "platform/host/host.yaml",
            "platform/base.yaml",
            "platform/services.yaml",
            "storage/pbs/pbs.yaml",
        )
    )
    assert tools.steps() == DEPLOY_STEPS


@pytest.mark.parametrize(
    ("latest", "records"),
    [
        ("v0.2.0", {"deployed": "v0.2.0\n"}),
        ("v0.1.0", {"deployed": "v0.2.0\n"}),
        ("v0.3.0", {"deployed": "v0.2.0\n", "failed": "v0.3.0\n"}),
        ("v1.0.0", {"deployed": "v0.4.0\n"}),
        ("v2.0.0", {"deployed": "v0.4.0\n", "max_major": 2}),
    ],
    ids=["already-deployed", "older", "failed-before", "held", "not-on-main"],
)
def test_release_that_is_not_deployed_runs_no_tool(github, run, tools, latest, records):
    github.latest(latest)

    run(**records)

    assert tools.steps() == []
    assert not tools.lock_file.exists()
