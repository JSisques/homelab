import itertools
import re
import sys

import pytest
from test_health import OLD, container

from deploy_agent import metrics, progress

START = 1_700_000_000
TICK = 10
STEPS = [
    "checkout",
    "agent",
    "snapshot",
    "tofu init",
    "tofu plan",
    "plan guard",
    "tofu apply",
    "collections",
    "host.yaml check",
    "host.yaml",
    "base.yaml check",
    "base.yaml",
    "services.yaml check",
    "services.yaml",
    "pbs.yaml check",
    "pbs.yaml",
    "health check",
]
# The step each tool call of a deploy runs in.
TOOL_STEPS = [
    ("ansible-playbook health", "snapshot"),
    ("tofu init", "tofu init"),
    ("tofu plan", "tofu plan"),
    ("tofu show", "plan guard"),
    ("tofu apply", "tofu apply"),
    ("ansible-galaxy", "collections"),
    ("ansible-playbook --check", "host.yaml check"),
    ("ansible-playbook", "host.yaml"),
    ("ansible-playbook --check", "base.yaml check"),
    ("ansible-playbook", "base.yaml"),
    ("ansible-playbook --check", "services.yaml check"),
    ("ansible-playbook services", "services.yaml"),
    ("ansible-playbook --check", "pbs.yaml check"),
    ("ansible-playbook pbs", "pbs.yaml"),
    ("ansible-playbook health", "health check"),
]


@pytest.fixture
def clock(monkeypatch):
    """Every reading of the time is TICK seconds after the one before, from START."""
    monkeypatch.setattr(metrics, "now", itertools.count(START, TICK).__next__)


@pytest.fixture
def writes(monkeypatch):
    """Every text the agent writes to its progress file, in order."""
    written = []
    real = progress.write_atomically

    def spy(path, text):
        if path.name == progress.PROGRESS_FILE:
            written.append(text)
        real(path, text)

    monkeypatch.setattr(progress, "write_atomically", spy)
    return written


def parse(text: str) -> dict[str, str]:
    result = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            name, value = line.rsplit(" ", 1)
            result[name] = value
    return result


def samples(textfile_dir) -> dict[str, str]:
    return parse((textfile_dir / progress.PROGRESS_FILE).read_text(encoding="utf-8"))


def step_of(text: str) -> str:
    """The step a progress file shows, or "idle"."""
    found = [
        name.split('"')[1]
        for name in parse(text)
        if name.startswith("deploy_in_progress_step_info{")
    ]
    return found[0] if found else "idle"


def durations(seconds: int = TICK) -> dict[str, str]:
    return {
        "deploy_last_deploy_duration_seconds": str(seconds * len(STEPS)),
        **{
            f'deploy_last_deploy_step_duration_seconds{{step="{step}"}}': str(seconds)
            for step in STEPS
        },
    }


def test_every_step_of_a_deploy_is_published_in_order(github, run, writes, clock):
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 0
    assert err == ""
    # One write per step, then idle once the agent of the release ends, and again
    # once the agent that started it does.
    assert [step_of(text) for text in writes] == [*STEPS, "idle", "idle"]


def test_each_tool_runs_while_its_step_is_published(github, run, tools, clock):
    github.latest("v0.2.0")

    run(deployed="v0.1.0\n")

    assert [(call["step"], call["progress"]) for call in tools.calls()] == TOOL_STEPS


def test_agent_of_the_release_starts_while_its_step_is_published(github, run, tools, writes):
    github.latest("v0.2.0")

    run(deployed="v0.1.0\n")

    assert step_of(writes[1]) == "agent"
    # Written before the new process starts: nothing it writes is in between.
    assert len(tools.relaunches) == 1
    assert step_of(writes[2]) == "snapshot"


def test_progress_names_the_version_the_start_and_the_current_step(
    github, run, tools, writes, clock
):
    github.latest("v0.2.0")

    run(deployed="v0.1.0\n")

    apply = parse(writes[STEPS.index("tofu apply")])
    assert apply == {
        "deploy_in_progress": "1",
        'deploy_in_progress_version_info{version="v0.2.0"}': "1",
        # The start of the run is that of its checkout, before the agent of the release.
        "deploy_in_progress_start_timestamp_seconds": str(START),
        'deploy_in_progress_step_info{step="tofu apply"}': "1",
        "deploy_in_progress_step_start_timestamp_seconds": str(
            START + TICK * STEPS.index("tofu apply")
        ),
    }


def test_successful_deploy_ends_idle_with_the_duration_of_each_step(
    github, run, textfile_dir, clock
):
    github.latest("v0.2.0")

    status, _, _ = run(deployed="v0.1.0\n")

    assert status == 0
    assert samples(textfile_dir) == {"deploy_in_progress": "0", **durations()}


def test_next_deploy_is_published_with_the_durations_of_the_last_one(github, run, writes, clock):
    github.latest("v0.2.0")
    run(deployed="v0.1.0\n")
    writes.clear()

    github.latest("v0.4.0")
    run()

    assert durations().items() <= parse(writes[0]).items()
    assert parse(writes[0])["deploy_in_progress"] == "1"


@pytest.mark.parametrize(
    "behaviour",
    [
        {"exit": {"tofu apply": 1}},
        {"changes": [{"address": "module.lxc", "change": {"actions": ["delete"]}}]},
        {
            "health": [
                {"web": [OLD]},
                {"web": [OLD, container("new", "web-app-1", "restarting", restarts=3)]},
            ]
        },
    ],
    ids=["step-fails", "plan-refused", "unhealthy"],
)
def test_failed_deploy_ends_idle_and_keeps_the_last_durations(
    github, run, tools, tmp_path, textfile_dir, clock, behaviour
):
    github.latest("v0.2.0")
    run(deployed="v0.1.0\n")

    github.latest("v0.4.0")
    tools.behave(**behaviour)
    # The health rounds count from the first call of this run.
    (tools.directory / "calls.jsonl").unlink()
    status, _, _ = run()

    assert status == 1
    assert samples(textfile_dir) == {"deploy_in_progress": "0", **durations()}
    assert not (tmp_path / "state" / progress.STEPS_FILE).exists()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no SIGTERM handlers")
def test_deploy_stopped_by_systemd_ends_idle(github, run, tools, textfile_dir, tmp_path, clock):
    tools.behave(sigterm="tofu apply")
    github.latest("v0.2.0")

    status, _, _ = run(deployed="v0.1.0\n")

    assert status == 143
    assert not tools.lock_file.exists()
    assert samples(textfile_dir) == {"deploy_in_progress": "0"}
    assert not (tmp_path / "state" / progress.STEPS_FILE).exists()


def test_run_with_nothing_to_deploy_publishes_idle(github, run, textfile_dir, clock):
    github.latest("v0.2.0")

    status, _, _ = run(deployed="v0.2.0\n")

    assert status == 0
    assert samples(textfile_dir) == {"deploy_in_progress": "0"}


def test_run_while_another_deploy_runs_leaves_its_progress(github, run, tools, textfile_dir):
    tools.lock_file.parent.mkdir()
    tools.lock_file.write_text("v0.2.0\n", encoding="utf-8")
    (textfile_dir / progress.PROGRESS_FILE).write_text("deploy_in_progress 1\n", encoding="utf-8")
    github.latest("v0.2.0")

    status, _, _ = run(deployed="v0.1.0\n")

    assert status == 1
    assert (textfile_dir / progress.PROGRESS_FILE).read_text(encoding="utf-8") == (
        "deploy_in_progress 1\n"
    )


def test_agent_of_a_release_started_by_an_older_agent_starts_the_run_at_its_snapshot(
    github, run, tools, repo, writes, clock
):
    # An agent without progress checked out v0.2.0 and started its agent.
    tools.lock_file.parent.mkdir()
    tools.lock_file.write_text("v0.2.0\n", encoding="utf-8")

    status, _, _ = run(deployed="v0.1.0\n", extra=("--deploy", "v0.2.0"))

    assert status == 0
    assert [step_of(text) for text in writes] == [*STEPS[2:], "idle"]
    assert parse(writes[0])["deploy_in_progress_start_timestamp_seconds"] == str(START)


def test_unwritable_progress_does_not_stop_the_deploy(github, run, tmp_path, textfile_dir):
    # A directory where the file should be: every write of it fails.
    (textfile_dir / progress.PROGRESS_FILE).mkdir()
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert status == 0
    assert (tmp_path / "state" / "deployed-version").read_text(encoding="utf-8") == "v0.2.0\n"
    lines = err.splitlines()
    assert len(lines) == len(STEPS) + 2
    assert all(
        line.startswith(f"deploy-agent: cannot write the progress to {textfile_dir}: ")
        for line in lines
    )


LABEL = r'[a-z_]+="(?:[^"\\\n]|\\[\\"n])*"'
SAMPLE = re.compile(rf"^([a-z_]+)(\{{{LABEL}(?:,{LABEL})*\}})? -?[0-9]+$")


def problems(text: str) -> list[str]:
    """What breaks the Prometheus text format in `text`."""
    found, typed, seen = [], set(), set()
    for line in text.splitlines():
        if line.startswith("# TYPE "):
            typed.add(line.split(" ")[2])
            continue
        if line.startswith("# HELP "):
            continue
        match = SAMPLE.match(line)
        if not match:
            found.append(f"bad line: {line!r}")
            continue
        if match.group(1) not in typed:
            found.append(f"sample before its TYPE: {line!r}")
        series = line.rsplit(" ", 1)[0]
        if series in seen:
            found.append(f"duplicate series: {series!r}")
        seen.add(series)
    return found


@pytest.mark.parametrize(
    "content",
    [b"garbage\n", b"\xff\xfe", b"5 a\nx b\n", b"", b'5 tofu "init"\n', b"5 a\n5 a\n", b"5 a\\\n"],
    ids=["garbage", "binary", "bad-line", "empty", "quote", "duplicate", "backslash"],
)
def test_hand_edited_last_deploy_steps_keep_the_progress_valid(
    github, run, tmp_path, writes, content
):
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / progress.LAST_STEPS_FILE).write_bytes(content)
    github.latest("v0.2.0")

    status, _, err = run(deployed="v0.1.0\n")

    assert (status, err) == (0, "")
    # Before the deploy replaces the file, it counts as absent.
    assert problems(writes[0]) == []
    assert "deploy_last_deploy_duration_seconds" not in parse(writes[0])


@pytest.mark.parametrize(
    "content",
    [b"garbage\n", b"\xff\xfe\x00", b"v0.2.0\nnot a step\n", b"v0.2.0\n-5 checkout\n", b""],
    ids=["garbage", "binary", "bad-line", "negative", "empty"],
)
@pytest.mark.parametrize("started_by_older_agent", [False, True])
def test_corrupt_deploy_steps_do_not_change_the_deploy(
    github, run, tools, tmp_path, textfile_dir, writes, content, started_by_older_agent
):
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / progress.STEPS_FILE).write_bytes(content)
    github.latest("v0.2.0")
    extra = ()
    if started_by_older_agent:
        tools.lock_file.parent.mkdir()
        tools.lock_file.write_text("v0.2.0\n", encoding="utf-8")
        extra = ("--deploy", "v0.2.0")

    status, _, err = run(deployed="v0.1.0\n", extra=extra)

    assert (status, err) == (0, "")
    assert samples(textfile_dir)["deploy_in_progress"] == "0"
    assert all(problems(text) == [] for text in writes)


def test_clock_set_back_during_a_deploy_gives_no_negative_duration(
    github, run, textfile_dir, monkeypatch
):
    # Every reading is earlier than the one before.
    monkeypatch.setattr(metrics, "now", itertools.count(START, -TICK).__next__)
    github.latest("v0.2.0")

    run(deployed="v0.1.0\n")

    assert samples(textfile_dir) == {"deploy_in_progress": "0", **durations(0)}


def test_progress_is_in_the_prometheus_text_format(github, run, tools, textfile_dir, clock):
    github.latest("v0.2.0")

    run(deployed="v0.1.0\n")

    text = (textfile_dir / progress.PROGRESS_FILE).read_text(encoding="utf-8")
    assert text.startswith(
        "# HELP deploy_in_progress 1 while the agent applies a release, 0 otherwise.\n"
        "# TYPE deploy_in_progress gauge\n"
        "deploy_in_progress 0\n"
        "# HELP deploy_in_progress_version_info The release the agent applies.\n"
        "# TYPE deploy_in_progress_version_info gauge\n"
        "# HELP deploy_in_progress_start_timestamp_seconds "
        "When the deploy in progress started, in Unix seconds.\n"
        "# TYPE deploy_in_progress_start_timestamp_seconds gauge\n"
        "# HELP deploy_in_progress_step_info The step of the deploy in progress.\n"
        "# TYPE deploy_in_progress_step_info gauge\n"
        "# HELP deploy_in_progress_step_start_timestamp_seconds "
        "When the current step started, in Unix seconds.\n"
        "# TYPE deploy_in_progress_step_start_timestamp_seconds gauge\n"
        "# HELP deploy_last_deploy_duration_seconds "
        "How long the last successful deploy took, from its checkout to its health check.\n"
        "# TYPE deploy_last_deploy_duration_seconds gauge\n"
        f"deploy_last_deploy_duration_seconds {TICK * len(STEPS)}\n"
        "# HELP deploy_last_deploy_step_duration_seconds "
        "How long each step of the last successful deploy took.\n"
        "# TYPE deploy_last_deploy_step_duration_seconds gauge\n"
        'deploy_last_deploy_step_duration_seconds{step="checkout"} 10\n'
    )
    assert sorted(path.name for path in textfile_dir.iterdir()) == [
        "deploy-progress.prom",
        "deploy.prom",
    ]
