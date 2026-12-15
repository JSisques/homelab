"""Read-only tasks whose output a later task parses also run with --check (issue #296).

A command task is skipped in check mode, so its registered result stays empty and the task
that parses it fails the dry run. `check_mode: false` on the read-only task keeps its output
available, as platform/host/network.yaml does. The playbooks are checked as text, as
test_maintenance_reboot.py does: the control agent has no YAML dependency.
"""

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HOST_PLAYBOOK = REPO / "platform" / "host" / "host.yaml"
BASE_ROLE_TASKS = REPO / "platform" / "roles" / "base" / "tasks" / "main.yaml"


def task_block(playbook: Path, task_name: str) -> str:
    """One task's text, from its `- name:` line up to the next `- name:`."""
    text = playbook.read_text(encoding="utf-8")
    return text.split(f"- name: {task_name}\n", 1)[1].split("- name:", 1)[0]


def test_the_firewall_options_read_runs_in_check_mode():
    block = task_block(HOST_PLAYBOOK, "Read the datacenter and host firewall options")

    assert "check_mode: false" in block


def test_the_nas_storage_check_runs_in_check_mode():
    block = task_block(HOST_PLAYBOOK, "Check whether the NAS storage exists")

    assert "check_mode: false" in block


def test_the_lsmod_read_runs_in_check_mode():
    block = task_block(HOST_PLAYBOOK, "Read the loaded kernel modules")

    assert "check_mode: false" in block


def test_the_egress_proxy_read_runs_in_check_mode():
    block = task_block(BASE_ROLE_TASKS, "Read the egress proxy the Docker daemon uses")

    assert "check_mode: false" in block


def test_the_registry_rule_read_runs_in_check_mode():
    block = task_block(BASE_ROLE_TASKS, "Read the rule that keeps containers off the registry port")

    assert "check_mode: false" in block
