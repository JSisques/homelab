import pytest

from deploy_agent import metrics


@pytest.fixture
def clock(monkeypatch):
    """Sets the Unix time the agent reads when a run ends."""

    def set_time(seconds: int) -> None:
        monkeypatch.setattr(metrics, "now", lambda: seconds)

    set_time(1_700_000_000)
    return set_time


def samples(textfile_dir) -> dict[str, str]:
    """Every sample of deploy.prom, keyed by metric name and labels."""
    text = (textfile_dir / "deploy.prom").read_text(encoding="utf-8")
    result = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            name, value = line.rsplit(" ", 1)
            result[name] = value
    return result


def test_successful_deploy_publishes_every_metric(github, run, textfile_dir, clock):
    github.latest("v0.2.0")

    status, _, _ = run(deployed="v0.1.0\n")

    assert status == 0
    assert samples(textfile_dir) == {
        'deploy_deployed_version_info{version="v0.2.0"}': "1",
        'deploy_latest_version_info{version="v0.2.0"}': "1",
        "deploy_last_exit_code": "0",
        "deploy_last_success_timestamp_seconds": "1700000000",
    }


def test_held_release_publishes_the_pending_version(github, run, textfile_dir, clock):
    github.latest("v1.0.0")

    status, _, _ = run(deployed="v0.4.0\n")

    assert status == 0
    assert samples(textfile_dir) == {
        'deploy_deployed_version_info{version="v0.4.0"}': "1",
        'deploy_pending_version_info{version="v1.0.0"}': "1",
        'deploy_latest_version_info{version="v1.0.0"}': "1",
        "deploy_last_exit_code": "0",
        "deploy_last_success_timestamp_seconds": "1700000000",
    }


def test_failed_run_keeps_the_last_success_timestamp(github, run, tools, textfile_dir, clock):
    github.latest("v0.2.0")
    run(deployed="v0.2.0\n")

    github.latest("v0.4.0")
    tools.behave(exit={"tofu apply": 1})
    clock(1_700_000_300)
    status, _, _ = run()

    assert status == 1
    assert samples(textfile_dir) == {
        'deploy_deployed_version_info{version="v0.2.0"}': "1",
        'deploy_latest_version_info{version="v0.4.0"}': "1",
        "deploy_last_exit_code": "1",
        "deploy_last_success_timestamp_seconds": "1700000000",
    }


def test_failed_first_run_publishes_the_latest_release(github, run, tools, textfile_dir, clock):
    github.latest("v0.2.0")
    tools.behave(exit={"tofu apply": 1})

    status, _, _ = run()

    assert status == 1
    assert samples(textfile_dir) == {
        'deploy_latest_version_info{version="v0.2.0"}': "1",
        "deploy_last_exit_code": "1",
    }


def test_unreadable_github_keeps_the_last_latest_release(github, run, textfile_dir, clock):
    github.latest("v0.2.0")
    run(deployed="v0.2.0\n")

    github.status = 500
    github.body = b"{}"
    status, _, _ = run()

    assert status == 1
    assert samples(textfile_dir) == {
        'deploy_deployed_version_info{version="v0.2.0"}': "1",
        'deploy_latest_version_info{version="v0.2.0"}': "1",
        "deploy_last_exit_code": "1",
        "deploy_last_success_timestamp_seconds": "1700000000",
    }


def test_no_published_release_publishes_no_latest_release(github, run, textfile_dir, clock):
    github.latest("v0.2.0")
    run(deployed="v0.2.0\n")

    github.status = 404
    github.body = b'{"message": "Not Found"}'
    status, _, _ = run()

    assert status == 0
    assert samples(textfile_dir) == {
        'deploy_deployed_version_info{version="v0.2.0"}': "1",
        "deploy_last_exit_code": "0",
        "deploy_last_success_timestamp_seconds": "1700000000",
    }


def test_unreadable_latest_version_is_left_out(github, run, tmp_path, textfile_dir, clock):
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "latest-version").write_text("garbage\n", encoding="utf-8")
    github.status = 500
    github.body = b"{}"

    status, _, _ = run()

    assert status == 1
    assert samples(textfile_dir) == {"deploy_last_exit_code": "1"}


def test_invalid_configuration_publishes_the_exit_code(run, textfile_dir, clock):
    status, _, _ = run(max_major="one")

    assert status == 1
    assert samples(textfile_dir) == {"deploy_last_exit_code": "1"}


def test_unreadable_last_success_fails_the_run(github, run, tools, tmp_path, textfile_dir, clock):
    github.latest("v0.2.0")
    tools.behave(exit={"tofu apply": 1})
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "last-success").write_text("yesterday\n", encoding="utf-8")

    status, _, err = run()

    assert status == 1
    assert err.endswith(
        f"deploy-agent: {tmp_path / 'state' / 'last-success'} does not hold a Unix time: "
        "'yesterday'\n"
    )
    assert not (textfile_dir / "deploy.prom").exists()


def test_metrics_are_in_the_prometheus_text_format(github, run, textfile_dir, clock):
    github.latest("v0.2.0")

    run(deployed="v0.2.0\n")

    assert (textfile_dir / "deploy.prom").read_text(encoding="utf-8") == (
        "# HELP deploy_deployed_version_info The release the agent last deployed.\n"
        "# TYPE deploy_deployed_version_info gauge\n"
        'deploy_deployed_version_info{version="v0.2.0"} 1\n'
        "# HELP deploy_pending_version_info The release held above DEPLOY_MAX_MAJOR.\n"
        "# TYPE deploy_pending_version_info gauge\n"
        "# HELP deploy_latest_version_info The latest release the agent read from GitHub.\n"
        "# TYPE deploy_latest_version_info gauge\n"
        'deploy_latest_version_info{version="v0.2.0"} 1\n'
        "# HELP deploy_last_exit_code The exit status of the last run.\n"
        "# TYPE deploy_last_exit_code gauge\n"
        "deploy_last_exit_code 0\n"
        "# HELP deploy_last_success_timestamp_seconds "
        "When the last run that exited 0 ended, in Unix seconds.\n"
        "# TYPE deploy_last_success_timestamp_seconds gauge\n"
        "deploy_last_success_timestamp_seconds 1700000000\n"
    )
    # The progress of a deploy is in its own file (ADR-0087).
    assert sorted(path.name for path in textfile_dir.iterdir()) == [
        "deploy-progress.prom",
        "deploy.prom",
    ]


def test_unwritable_textfile_directory_fails_the_run(github, run, textfile_dir, clock):
    github.latest("v0.2.0")
    textfile_dir.rmdir()
    textfile_dir.write_text("not a directory", encoding="utf-8")

    status, out, err = run(deployed="v0.2.0\n")

    assert status == 1
    assert out == "deploy-agent: v0.2.0 is already deployed, nothing to do\n"
    progress_error, metrics_error = err.splitlines()
    # The progress does not fail the run (ADR-0087); the metrics do.
    assert progress_error.startswith(f"deploy-agent: cannot write the progress to {textfile_dir}: ")
    assert metrics_error.startswith(f"deploy-agent: cannot write the metrics to {textfile_dir}: ")
