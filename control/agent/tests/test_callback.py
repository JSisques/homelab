"""The callback with a real ansible-playbook (#226, ADR-0088).

Run only when DEPLOY_PROGRESS_CALLBACK_TESTS is 1, as the `Deploy progress callback` CI job
sets it, with the ansible-core of Debian 13, the one the deploy agent runs (ADR-0045).
Another Ansible, such as the one GitHub's runners ship, runs on another Python and is not
the one these tests are about.
"""

import os
import subprocess

import pytest
from test_hosts import REPO, V, counts_of, hosts_of
from test_progress import START, problems, step_of

from deploy_agent import progress

pytestmark = pytest.mark.skipif(
    os.environ.get("DEPLOY_PROGRESS_CALLBACK_TESTS") != "1",
    reason="run by the Deploy progress callback check, with Debian 13's ansible-core",
)


def inventory(*hosts: str) -> str:
    return (
        "all:\n"
        "  vars:\n"
        "    ansible_connection: local\n"
        '    ansible_python_interpreter: "{{ ansible_playbook_python }}"\n'
        "  hosts:\n" + "".join(f"    {host}:\n" for host in hosts)
    )


def marker() -> str:
    """The post_tasks of platform/base.yaml: the marker the agent's playbooks end with."""
    text = (REPO / "platform" / "base.yaml").read_text(encoding="utf-8")
    return text[text.index("  post_tasks:\n") :]


def skip_without_services(host: str) -> str:
    """The tasks of platform/services.yaml that end an LXC without services, for `host`."""
    text = (REPO / "platform" / "services.yaml").read_text(encoding="utf-8")
    start = text.index("    # end_host ends the LXC")
    end = text.index("\n\n", text.index("ansible.builtin.meta: end_host"))
    tasks = text[start:end] + "\n"
    return tasks.replace("services_entries | length == 0", f"inventory_hostname == '{host}'")


def lxc_play(tasks: str) -> str:
    return (
        "- name: Configure every LXC\n"
        "  hosts: all\n"
        "  gather_facts: false\n"
        "  strategy: free\n"
        "  tasks:\n" + tasks + marker()
    )


# As platform/services.yaml: a play that reads the repository on localhost, then the LXC.
READ_REPOSITORY = """\
- name: Read the repository
  hosts: localhost
  connection: local
  gather_facts: false
  tasks:
    - name: Say so
      ansible.builtin.debug:
        msg: read

"""

# `slow` goes on only once the progress shows the others finished, so it proves each LXC is
# published as it finishes, while the playbook still runs.
TASKS = """\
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
        - 'host="empty",state="done"'
      when: inventory_hostname == 'slow'
"""


@pytest.fixture
def dirs(tmp_path):
    state, textfile = tmp_path / "state", tmp_path / "textfile"
    state.mkdir()
    textfile.mkdir()
    (state / progress.STEPS_FILE).write_text(f"{V}\n{START} base.yaml\n", encoding="utf-8")
    return state, textfile


def run_playbook(directory, hosts, playbook, *args, env=None):
    (directory / "inventory.yaml").write_text(inventory(*hosts), encoding="utf-8")
    (directory / "playbook.yaml").write_text(playbook, encoding="utf-8")
    return subprocess.run(
        ["ansible-playbook", "-i", "inventory.yaml", *args, "playbook.yaml"],
        cwd=directory,
        env={**os.environ, **(env or {})},
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )


def test_each_lxc_is_published_as_it_finishes_or_fails(tmp_path, dirs):
    state, textfile = dirs
    progress_file = textfile / progress.PROGRESS_FILE

    result = run_playbook(
        tmp_path,
        ["fast", "slow", "broken", "empty"],
        READ_REPOSITORY + lxc_play(skip_without_services("empty") + TASKS),
        "-e",
        f"progress_file={progress_file}",
        env=progress.ansible_env(state, textfile, V),
    )

    # A failed LXC fails the playbook, as it does today.
    assert result.returncode == 2, result.stdout + result.stderr
    # The output is Ansible's own, the callback adds none.
    assert "TASK [Break one LXC]" in result.stdout
    assert "PLAY RECAP" in result.stdout
    assert "deploy_progress" not in result.stdout + result.stderr
    text = progress_file.read_text(encoding="utf-8")
    assert step_of(text) == "base.yaml"
    assert hosts_of(text) == {"fast": "done", "slow": "done", "broken": "failed", "empty": "done"}
    assert counts_of(text) == {"pending": "0", "running": "0", "done": "3", "failed": "1"}
    assert problems(text) == []


UNREACHABLE = """\
    - name: Reach a closed port
      ansible.builtin.ping:
      vars:
        ansible_connection: ssh
        ansible_host: 127.0.0.1
        ansible_port: 1
        ansible_timeout: 2
      when: inventory_hostname == 'b'
"""


@pytest.mark.parametrize(
    ("tasks", "args", "status", "states"),
    [
        (
            "    - name: Fail and go on\n"
            "      ansible.builtin.fail:\n"
            "        msg: ignored\n"
            "      ignore_errors: true\n",
            [],
            0,
            {"a": "done", "b": "done"},
        ),
        (UNREACHABLE, [], 4, {"a": "done", "b": "failed"}),
        (
            "    - name: Change nothing\n      ansible.builtin.debug:\n        msg: check\n",
            ["--check", "--diff"],
            0,
            {"a": "done", "b": "done"},
        ),
    ],
    ids=["ignored", "unreachable", "check"],
)
def test_each_lxc_ends_as_ansible_counts_it(tmp_path, dirs, tasks, args, status, states):
    state, textfile = dirs

    result = run_playbook(
        tmp_path, ["a", "b"], lxc_play(tasks), *args, env=progress.ansible_env(state, textfile, V)
    )

    assert result.returncode == status, result.stdout + result.stderr
    text = (textfile / progress.PROGRESS_FILE).read_text(encoding="utf-8")
    assert hosts_of(text) == states


def test_unwritable_progress_does_not_change_the_playbook(tmp_path, dirs):
    state, _ = dirs

    result = run_playbook(
        tmp_path,
        ["a", "b"],
        lxc_play("    - name: Work\n      ansible.builtin.debug:\n        msg: work\n"),
        env=progress.ansible_env(state, tmp_path / "missing", V),
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert f"deploy-agent: cannot write the progress to {tmp_path / 'missing'}: " in result.stderr


@pytest.mark.parametrize("without", ["deploy", "agent-code"])
def test_callback_without_a_deploy_or_the_agent_code_leaves_the_playbook_alone(tmp_path, without):
    env = progress.ansible_env(tmp_path / "state", tmp_path / "textfile", V)
    if without == "deploy":
        del env[progress.STATE_DIR_ENV], env[progress.TEXTFILE_DIR_ENV]
    else:
        # The callback cannot import deploy_agent; Ansible would stop if it failed to load.
        env["PYTHONPATH"] = str(tmp_path)

    result = run_playbook(tmp_path, ["a"], READ_REPOSITORY, env=env)

    assert result.returncode == 0, result.stdout + result.stderr
    # During a deploy, a callback without the agent's code says so; outside one, nothing.
    warned = "deploy_progress: cannot import the deploy agent's code" in result.stderr
    assert warned == (without == "agent-code"), result.stderr
    assert sorted(path.name for path in tmp_path.iterdir()) == ["inventory.yaml", "playbook.yaml"]
