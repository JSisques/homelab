"""The LXC of the running playbook in the progress (#226, ADR-0088)."""

import re
from pathlib import Path

import pytest
from test_progress import START, parse, problems, samples, step_of

from deploy_agent import progress
from deploy_agent.release import Version

V = Version.parse("v0.4.0")
REPO = Path(__file__).resolve().parents[3]


@pytest.fixture
def dirs(tmp_path):
    state, textfile = tmp_path / "state", tmp_path / "textfile"
    state.mkdir()
    textfile.mkdir()
    (state / progress.STEPS_FILE).write_text(
        f"{V}\n{START} checkout\n{START + 600} base.yaml\n", encoding="utf-8"
    )
    return state, textfile


def hosts_of(text: str) -> dict[str, str]:
    """Each LXC the progress names, and its state."""
    found = {}
    for name in parse(text):
        match = re.fullmatch(r'deploy_in_progress_host_info\{host="(.*)",state="(.*)"\}', name)
        if match:
            found[match.group(1)] = match.group(2)
    return found


def counts_of(text: str) -> dict[str, str]:
    samples = parse(text)
    return {
        state: samples[f'deploy_in_progress_hosts{{state="{state}"}}']
        for state in progress.HOST_STATES
        if f'deploy_in_progress_hosts{{state="{state}"}}' in samples
    }


def test_hosts_are_published_with_the_current_step(dirs):
    state, textfile = dirs

    progress.hosts(
        state, textfile, V, {"adguard": "done", "grafana": "running", "smith": "pending"}
    )

    text = (textfile / progress.PROGRESS_FILE).read_text(encoding="utf-8")
    assert step_of(text) == "base.yaml"
    assert samples(textfile)["deploy_in_progress_start_timestamp_seconds"] == str(START)
    assert hosts_of(text) == {"adguard": "done", "grafana": "running", "smith": "pending"}
    # The total is the sum of the four.
    assert counts_of(text) == {"pending": "1", "running": "1", "done": "1", "failed": "0"}
    assert problems(text) == []


def test_next_step_drops_the_hosts_of_the_playbook_before(dirs):
    state, textfile = dirs
    progress.hosts(state, textfile, V, {"adguard": "done"})

    progress.step(state, textfile, V, "services.yaml check")

    text = (textfile / progress.PROGRESS_FILE).read_text(encoding="utf-8")
    assert step_of(text) == "services.yaml check"
    assert hosts_of(text) == {}
    assert counts_of(text) == {}


def test_end_of_the_run_drops_the_hosts(dirs):
    state, textfile = dirs
    progress.hosts(state, textfile, V, {"adguard": "failed"})

    progress.end(state, textfile)

    assert samples(textfile) == {"deploy_in_progress": "0"}


def test_hosts_of_no_deploy_in_progress_are_not_published(dirs):
    state, textfile = dirs
    (state / progress.STEPS_FILE).unlink()

    progress.hosts(state, textfile, V, {"adguard": "running"})

    assert samples(textfile) == {"deploy_in_progress": "0"}


def test_host_name_that_breaks_the_text_format_is_escaped(dirs):
    state, textfile = dirs

    progress.hosts(state, textfile, V, {'a"b\\c\nd': "running"})

    text = (textfile / progress.PROGRESS_FILE).read_text(encoding="utf-8")
    assert 'deploy_in_progress_host_info{host="a\\"b\\\\c\\nd",state="running"} 1' in text
    assert problems(text) == []


def test_unwritable_hosts_are_reported_and_skipped(dirs, capsys):
    state, textfile = dirs
    (textfile / progress.PROGRESS_FILE).mkdir()

    progress.hosts(state, textfile, V, {"adguard": "running"})

    assert capsys.readouterr().err.startswith(
        f"deploy-agent: cannot write the progress to {textfile}: "
    )


class Published:
    """Stands in for progress.hosts: keeps every state map published."""

    def __init__(self):
        self.maps = []

    def __call__(self, states):
        self.maps.append(dict(states))

    @property
    def last(self):
        return self.maps[-1]


@pytest.fixture
def lxc():
    published = Published()
    return progress.HostStates(published), published


def test_hosts_of_a_play_start_pending(lxc):
    states, published = lxc

    states.play(["adguard", "grafana"])

    assert published.maps == [{"adguard": "pending", "grafana": "pending"}]


def test_each_lxc_runs_then_finishes_at_the_marker(lxc):
    states, published = lxc
    states.play(["adguard", "grafana"])

    states.started("adguard")
    states.started("adguard")
    states.started("grafana")
    states.done("adguard")

    assert published.maps[1:] == [
        {"adguard": "running", "grafana": "pending"},
        {"adguard": "running", "grafana": "running"},
        {"adguard": "done", "grafana": "running"},
    ]


def test_failed_task_marks_its_lxc_failed_and_others_go_on(lxc):
    states, published = lxc
    states.play(["adguard", "grafana"])
    states.started("adguard")
    states.started("grafana")

    states.failed("adguard", ignored=False)
    states.done("grafana")

    assert published.last == {"adguard": "failed", "grafana": "done"}


def test_ignored_failure_leaves_its_lxc_running(lxc):
    states, published = lxc
    states.play(["adguard"])
    states.started("adguard")

    states.failed("adguard", ignored=True)

    assert published.last == {"adguard": "running"}


def test_task_after_a_failure_runs_its_lxc_again(lxc):
    # A rescue or always section: Ansible goes on with the LXC.
    states, published = lxc
    states.play(["adguard"])
    states.failed("adguard", ignored=False)

    states.started("adguard")

    assert published.last == {"adguard": "running"}


def test_unreachable_lxc_is_failed(lxc):
    states, published = lxc
    states.play(["adguard"])

    states.unreachable("adguard")

    assert published.last == {"adguard": "failed"}


def test_end_of_the_playbook_settles_every_lxc(lxc):
    states, published = lxc
    states.play(["adguard", "grafana", "smith"])
    states.started("adguard")

    states.finished({"adguard": False, "grafana": True, "smith": False, "localhost": False})

    assert published.last == {"adguard": "done", "grafana": "failed", "smith": "done"}


def test_hosts_outside_the_plays_are_ignored(lxc):
    # The implicit localhost of a play that reads the repository.
    states, published = lxc
    states.play(["adguard"])

    states.started("localhost")
    states.done("localhost")
    states.failed("localhost", ignored=False)

    assert published.maps == [{"adguard": "pending"}]


def test_later_play_adds_its_new_hosts_and_keeps_the_others(lxc):
    states, published = lxc
    states.play(["adguard"])
    states.done("adguard")

    states.play(["adguard", "grafana"])

    assert published.last == {"adguard": "done", "grafana": "pending"}


def test_nothing_changed_publishes_nothing(lxc):
    states, published = lxc
    states.play(["adguard"])
    states.play(["adguard"])
    states.play([])

    assert len(published.maps) == 1


def test_settings_come_from_the_environment(tmp_path):
    env = progress.ansible_env(tmp_path / "state", tmp_path / "textfile", V)

    assert progress.settings_from(env) == (tmp_path / "state", tmp_path / "textfile", V)
    assert env["ANSIBLE_CALLBACKS_ENABLED"] == "deploy_progress"
    assert (Path(env["ANSIBLE_CALLBACK_PLUGINS"]) / "deploy_progress.py").is_file()


@pytest.mark.parametrize(
    "env",
    [{}, {"DEPLOY_PROGRESS_STATE_DIR": "/s", "DEPLOY_PROGRESS_TEXTFILE_DIR": "/t"}],
    ids=["none", "no-version"],
)
def test_playbook_run_outside_a_deploy_has_no_settings(env):
    assert progress.settings_from({**env, "DEPLOY_PROGRESS_VERSION": "bad"}) is None


def test_playbooks_of_the_deploy_run_with_the_callback(github, run, tools):
    github.latest("v0.2.0")

    run(deployed="v0.1.0\n")

    callbacks = [(call["step"], call["callbacks"]) for call in tools.calls()]
    assert callbacks == [
        ("ansible-playbook health", ""),
        ("tofu init", ""),
        ("tofu plan", ""),
        ("tofu show", ""),
        ("tofu apply", ""),
        ("ansible-galaxy", ""),
        *[
            (step, "deploy_progress")
            for step in ["ansible-playbook --check", "ansible-playbook"] * 2
            + ["ansible-playbook --check", "ansible-playbook services"]
            + ["ansible-playbook --check", "ansible-playbook pbs"]
        ],
        ("ansible-playbook health", ""),
    ]


@pytest.mark.parametrize("playbook", ["platform/base.yaml", "platform/services.yaml"])
def test_lxc_play_runs_each_lxc_freely_and_ends_with_the_marker(playbook):
    text = (REPO / playbook).read_text(encoding="utf-8")
    play = text[text.index("  hosts: all\n") :]

    assert "\n  strategy: free\n" in play
    post_tasks = play[play.index("\n  post_tasks:\n") :]
    assert f"tags: [{progress.DONE_TAG}]" in post_tasks
    # Nothing after it: the marker is the last task of the LXC.
    assert post_tasks.rstrip().endswith(f"tags: [{progress.DONE_TAG}]")


@pytest.mark.parametrize("playbook", ["platform/base.yaml", "platform/services.yaml"])
def test_lxc_ended_early_is_reported_done_first(playbook):
    # end_host sends the callback no event: the task before it reports the LXC done.
    text = (REPO / playbook).read_text(encoding="utf-8")
    tasks = text.split("\n\n")
    for index, task in enumerate(tasks):
        if "ansible.builtin.meta: end_host" in task:
            before = tasks[index - 1]
            assert f"tags: [{progress.DONE_TAG}]" in before
            condition = task[task.index("when: ") :].splitlines()[0]
            assert condition in before
