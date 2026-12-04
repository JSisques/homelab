"""The callback with a real ansible-playbook (#226, ADR-0088).

Skipped where Ansible is not installed; the `Deploy progress callback` CI job runs it with
the ansible-core of Debian 13, the one the deploy agent runs (ADR-0045).
"""

import os
import shutil
import subprocess

import pytest
from test_hosts import REPO, V, counts_of, hosts_of
from test_progress import START, problems, step_of

from deploy_agent import progress

pytestmark = pytest.mark.skipif(
    shutil.which("ansible-playbook") is None, reason="ansible-playbook is not installed"
)

INVENTORY = """\
all:
  vars:
    ansible_connection: local
    ansible_python_interpreter: "{{ ansible_playbook_python }}"
  hosts:
    fast:
    slow:
    broken:
"""

# As platform/services.yaml: a play that reads the repository on localhost, then the LXC.
# `slow` goes on only once the progress shows the others finished, so it proves each LXC
# is published as it finishes, while the playbook still runs.
PLAYBOOK = """\
- name: Read the repository
  hosts: localhost
  connection: local
  gather_facts: false
  tasks:
    - name: Say so
      ansible.builtin.debug:
        msg: read

- name: Configure every LXC
  hosts: all
  gather_facts: false
  strategy: free
  tasks:
    - name: Break one LXC
      ansible.builtin.fail:
        msg: broken on purpose
      when: inventory_hostname == 'broken'
    - name: Wait for the progress of the others
      ansible.builtin.wait_for:
        path: "{{ progress_file }}"
        search_regex: "{{ item }}"
        timeout: 60
      loop:
        - 'host="slow",state="running"'
        - 'host="fast",state="done"'
        - 'host="broken",state="failed"'
      when: inventory_hostname == 'slow'
"""


def marker() -> str:
    """The post_tasks of platform/base.yaml: the marker the agent's playbooks end with."""
    text = (REPO / "platform" / "base.yaml").read_text(encoding="utf-8")
    return text[text.index("  post_tasks:\n") :]


def test_each_lxc_is_published_as_it_finishes_or_fails(tmp_path):
    state, textfile = tmp_path / "state", tmp_path / "textfile"
    state.mkdir()
    textfile.mkdir()
    (state / progress.STEPS_FILE).write_text(f"{V}\n{START} base.yaml\n", encoding="utf-8")
    (tmp_path / "inventory.yaml").write_text(INVENTORY, encoding="utf-8")
    (tmp_path / "playbook.yaml").write_text(PLAYBOOK + marker(), encoding="utf-8")
    progress_file = textfile / progress.PROGRESS_FILE

    result = subprocess.run(
        [
            "ansible-playbook",
            "-i",
            "inventory.yaml",
            "-e",
            f"progress_file={progress_file}",
            "playbook.yaml",
        ],
        cwd=tmp_path,
        env={**os.environ, **progress.ansible_env(state, textfile, V)},
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )

    # A failed LXC fails the playbook, as it does today.
    assert result.returncode == 2, result.stdout + result.stderr
    # The output is Ansible's own, the callback adds none.
    assert "TASK [Break one LXC]" in result.stdout
    assert "PLAY RECAP" in result.stdout
    assert "deploy_progress" not in result.stdout + result.stderr
    text = progress_file.read_text(encoding="utf-8")
    assert step_of(text) == "base.yaml"
    assert hosts_of(text) == {"fast": "done", "slow": "done", "broken": "failed"}
    assert counts_of(text) == {"pending": "0", "running": "0", "done": "2", "failed": "1"}
    assert problems(text) == []


@pytest.mark.parametrize("without", ["deploy", "agent-code"])
def test_callback_without_a_deploy_or_the_agent_code_leaves_the_playbook_alone(tmp_path, without):
    (tmp_path / "inventory.yaml").write_text(INVENTORY, encoding="utf-8")
    (tmp_path / "playbook.yaml").write_text(PLAYBOOK.split("\n\n")[0] + "\n", encoding="utf-8")
    env = progress.ansible_env(tmp_path / "state", tmp_path / "textfile", V)
    if without == "deploy":
        del env[progress.STATE_DIR_ENV], env[progress.TEXTFILE_DIR_ENV]
    else:
        # The callback cannot import deploy_agent; Ansible would stop if it failed to load.
        env["PYTHONPATH"] = str(tmp_path)

    result = subprocess.run(
        ["ansible-playbook", "-i", "inventory.yaml", "playbook.yaml"],
        cwd=tmp_path,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "deploy_progress" not in result.stderr
    assert sorted(path.name for path in tmp_path.iterdir()) == ["inventory.yaml", "playbook.yaml"]
