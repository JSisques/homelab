import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from conftest import git

from deploy_agent import release


def deploy_output(version: str, previous: str) -> str:
    """What the agent prints when it applies a release."""
    return (
        f"deploy-agent: deploying {version} (deployed: {previous})\n"
        f"deploy-agent: starting the agent of {version}\n"
        "deploy-agent: no container changed\n"
        f"deploy-agent: {version} deployed\n"
    )


def test_same_version_takes_no_action(github, run):
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.2.0\n")

    assert status == 0
    assert out == "deploy-agent: v0.2.0 is already deployed, nothing to do\n"
    assert err == ""


def test_newer_version_is_deployed(github, run):
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 0
    assert out == deploy_output("v0.2.0", "v0.1.0")
    assert err == ""


def test_versions_compare_as_numbers_not_text(github, run):
    github.latest("v0.10.0")

    status, out, _ = run(deployed="v0.9.0\n")

    assert status == 0
    assert out == deploy_output("v0.10.0", "v0.9.0")


def test_any_release_is_deployed_when_nothing_is_deployed(github, run):
    github.latest("v0.1.0")

    status, out, err = run()

    assert status == 0
    assert out == deploy_output("v0.1.0", "none")
    assert err == ""


def test_older_latest_release_takes_no_action(github, run):
    github.latest("v0.1.0")

    status, out, err = run(deployed="v0.2.0\n")

    assert status == 0
    assert out == ""
    assert err == (
        "deploy-agent: the latest release v0.1.0 is older than the deployed v0.2.0, nothing to do\n"
    )


def test_github_unreachable_takes_no_action_and_reports(monkeypatch, run):
    # A port nothing listens on: the connection is refused.
    with ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as server:
        port = server.server_port
    monkeypatch.setattr(release, "LATEST_RELEASE_URL", f"http://127.0.0.1:{port}/latest")

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert out == ""
    assert err.startswith("deploy-agent: cannot read the latest release from GitHub: ")
    assert "Traceback" not in err


def test_github_error_status_takes_no_action_and_reports(github, run):
    github.status = 500
    github.body = b"{}"

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert out == ""
    assert err.startswith("deploy-agent: cannot read the latest release from GitHub: ")
    assert "500" in err


@pytest.mark.parametrize(
    "payload",
    [
        # Not HTTP at all, as from a misbehaving proxy.
        b"HELLO\r\n\r\n",
        # The body is cut off before its announced length.
        b'HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n{"tag_name"',
    ],
)
def test_malformed_http_response_is_reported_without_crash(monkeypatch, run, payload):
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()

        def reply():
            connection, _ = server.accept()
            with connection:
                connection.recv(4096)
                connection.sendall(payload)

        threading.Thread(target=reply, daemon=True).start()
        url = f"http://127.0.0.1:{server.getsockname()[1]}/latest"
        monkeypatch.setattr(release, "LATEST_RELEASE_URL", url)

        status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert out == ""
    assert err.startswith("deploy-agent: cannot read the latest release from GitHub: ")


def test_no_published_release_takes_no_action(github, run):
    github.status = 404
    github.body = b'{"message": "Not Found"}'

    status, out, err = run()

    assert status == 0
    assert out == "deploy-agent: no release published yet, nothing to do\n"
    assert err == ""


@pytest.mark.parametrize("body", [b"not json", b'{"name": "no tag"}', b'["a list"]'])
def test_unexpected_github_response_is_reported(github, run, body):
    github.body = body

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert out == ""
    assert err.startswith("deploy-agent: cannot read the latest release from GitHub: ")


@pytest.mark.parametrize("tag", ["latest", "0.2.0", "v0.2", "v0.2.0-rc.1", "v0.2.0;rm"])
def test_tag_that_is_not_a_release_version_is_reported(github, run, tag):
    github.latest(tag)

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert out == ""
    assert err == (
        f"deploy-agent: the latest release tag {tag!r} is not a vMAJOR.MINOR.PATCH version\n"
    )


def test_release_not_on_main_is_not_deployed_and_is_reported(github, run):
    github.latest("v0.3.0")

    status, out, err = run(deployed="v0.2.0\n")

    assert status == 1
    assert out == ""
    assert err == (
        "deploy-agent: release v0.3.0 is not deployed: its commit is not on origin/main\n"
    )


def test_tag_moved_off_main_on_the_remote_is_not_deployed(github, run, repo):
    origin = repo.parent / "origin"
    # The clone holds v0.2.0 on main; then the remote moves it to the loose branch.
    git(repo, "fetch", "--quiet", "--tags", "origin")
    git(origin, "tag", "-f", "v0.2.0", "loose")
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert out == ""
    assert err == (
        "deploy-agent: release v0.2.0 is not deployed: its commit is not on origin/main\n"
    )


def test_release_tag_missing_from_the_repository_is_reported(github, run):
    github.latest("v0.5.0")

    status, out, err = run(deployed="v0.2.0\n")

    assert status == 1
    assert out == ""
    assert err.startswith("deploy-agent: cannot check that v0.5.0 is on origin/main: ")


def test_unreadable_deployed_version_is_reported(github, run, tmp_path):
    github.latest("v0.2.0")

    status, out, err = run(deployed="garbage\n")

    assert status == 1
    assert out == ""
    assert err == (
        f"deploy-agent: {tmp_path / 'state' / 'deployed-version'} does not hold a "
        "vMAJOR.MINOR.PATCH version: 'garbage'\n"
    )


def test_failed_version_is_not_retried_on_any_later_run(github, run):
    github.latest("v0.3.0")

    for _ in range(2):
        status, out, err = run(deployed="v0.2.0\n", failed="v0.3.0\n")

        # v0.3.0 is not on origin/main: reaching that check would exit 1.
        assert status == 0
        assert out == ""
        assert err == "deploy-agent: v0.3.0 failed before and is not retried, nothing to do\n"


def test_failed_latest_release_clears_a_pending_record(github, run, tmp_path):
    pending = tmp_path / "state" / "pending-version"
    pending.parent.mkdir()
    pending.write_text("v1.0.0\n", encoding="utf-8")
    github.latest("v0.3.0")

    status, _, err = run(deployed="v0.2.0\n", failed="v0.3.0\n")

    assert status == 0
    assert err == "deploy-agent: v0.3.0 failed before and is not retried, nothing to do\n"
    assert not pending.exists()


def test_release_after_a_failed_version_is_deployed_normally(github, run):
    github.latest("v0.3.1")

    status, out, err = run(deployed="v0.2.0\n", failed="v0.3.0\n")

    assert status == 0
    assert out == deploy_output("v0.3.1", "v0.2.0")
    assert err == ""


def test_marked_failed_versions_are_remembered(github, run, tmp_path):
    state_dir = tmp_path / "state"
    # The state directory does not exist yet; marking creates it.
    release.mark_failed(state_dir, release.Version(0, 3, 0))
    release.mark_failed(state_dir, release.Version(0, 9, 0))
    release.mark_failed(state_dir, release.Version(0, 3, 0))

    assert (state_dir / "failed-versions").read_text(encoding="utf-8") == "v0.3.0\nv0.9.0\n"
    assert release.failed_versions(state_dir) == {
        release.Version(0, 3, 0),
        release.Version(0, 9, 0),
    }

    for tag in ("v0.3.0", "v0.9.0"):
        github.latest(tag)
        status, _, err = run(deployed="v0.2.0\n")
        assert status == 0
        assert err == f"deploy-agent: {tag} failed before and is not retried, nothing to do\n"


def test_marking_keeps_a_hand_edited_file_without_final_newline(tmp_path):
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    (state_dir / "failed-versions").write_text("v0.3.0", encoding="utf-8")

    release.mark_failed(state_dir, release.Version(0, 9, 0))

    assert (state_dir / "failed-versions").read_text(encoding="utf-8") == "v0.3.0\nv0.9.0\n"


def test_unreadable_failed_versions_are_reported(github, run, tmp_path):
    github.latest("v0.3.1")

    status, out, err = run(deployed="v0.2.0\n", failed="v0.3.0\n\ngarbage\n")

    assert status == 1
    assert out == ""
    assert err == (
        f"deploy-agent: {tmp_path / 'state' / 'failed-versions'}, line 3: "
        "not a vMAJOR.MINOR.PATCH version: 'garbage'\n"
    )


def test_invalid_configuration_stops_before_github_is_contacted(github, run):
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n", max_major="")

    assert status == 1
    assert github.requests == 0
    assert "DEPLOY_MAX_MAJOR" in err


HELD_V1 = (
    "deploy-agent: release v1.0.0 is held: its major version is above DEPLOY_MAX_MAJOR=0, "
    "recorded as pending\n"
)


def test_release_within_max_major_is_deployed(github, run, tmp_path):
    github.latest("v0.4.0")

    status, out, err = run(deployed="v0.2.0\n", max_major=0)

    assert status == 0
    assert out == deploy_output("v0.4.0", "v0.2.0")
    assert err == ""
    assert not (tmp_path / "state" / "pending-version").exists()


def test_release_above_max_major_is_held_as_pending(github, run, tmp_path):
    github.latest("v1.0.0")

    status, out, err = run(deployed="v0.4.0\n", max_major=0)

    assert status == 0
    assert out == ""
    assert err == HELD_V1
    assert (tmp_path / "state" / "pending-version").read_text(encoding="utf-8") == "v1.0.0\n"
    assert (tmp_path / "state" / "deployed-version").read_text(encoding="utf-8") == "v0.4.0\n"


def test_held_release_is_recorded_when_nothing_is_deployed(github, run, tmp_path):
    github.latest("v1.0.0")

    status, _, err = run(max_major=0)

    assert status == 0
    assert err == HELD_V1
    assert (tmp_path / "state" / "pending-version").read_text(encoding="utf-8") == "v1.0.0\n"


def test_raising_max_major_applies_the_held_release(github, run, tmp_path):
    github.latest("v1.0.0")
    run(deployed="v0.4.0\n", max_major=0)

    status, out, err = run(max_major=1)

    assert status == 0
    assert out == deploy_output("v1.0.0", "v0.4.0")
    assert err == ""
    assert not (tmp_path / "state" / "pending-version").exists()


def test_release_above_max_major_not_on_main_is_not_recorded(github, run, tmp_path):
    github.latest("v2.0.0")

    status, out, err = run(deployed="v0.4.0\n", max_major=0)

    assert status == 1
    assert out == ""
    assert err == (
        "deploy-agent: release v2.0.0 is not deployed: its commit is not on origin/main\n"
    )
    assert not (tmp_path / "state" / "pending-version").exists()


def test_pending_version_that_cannot_be_written_is_reported(github, run, tmp_path):
    github.latest("v1.0.0")
    # A directory where the pending-version file should be.
    (tmp_path / "state" / "pending-version").mkdir(parents=True)

    status, out, err = run(max_major=0)

    assert status == 1
    assert out == ""
    pending = tmp_path / "state" / "pending-version"
    assert err.startswith(f"deploy-agent: cannot record {pending}: ")


# The latest release read from GitHub, for the drift alert (ADR-0054).


def test_latest_release_read_is_recorded(github, run, tmp_path):
    github.latest("v0.2.0")

    status, _, _ = run(deployed="v0.2.0\n")

    assert status == 0
    assert (tmp_path / "state" / "latest-version").read_text(encoding="utf-8") == "v0.2.0\n"
    assert sorted(path.name for path in (tmp_path / "state").iterdir()) == [
        "deployed-version",
        "last-success",
        "latest-version",
    ]


def test_latest_release_is_recorded_by_a_run_that_fails_later(github, run, tmp_path):
    github.latest("v0.3.0")

    status, _, err = run(deployed="v0.2.0\n")

    assert status == 1
    assert err == (
        "deploy-agent: release v0.3.0 is not deployed: its commit is not on origin/main\n"
    )
    assert (tmp_path / "state" / "latest-version").read_text(encoding="utf-8") == "v0.3.0\n"


def test_latest_release_record_follows_each_read(github, run, tmp_path):
    github.latest("v0.2.0")
    run(deployed="v0.2.0\n")

    github.latest("v0.1.0")
    status, _, _ = run()

    assert status == 0
    assert (tmp_path / "state" / "latest-version").read_text(encoding="utf-8") == "v0.1.0\n"


def test_no_published_release_removes_the_latest_release_record(github, run, tmp_path):
    latest = tmp_path / "state" / "latest-version"
    latest.parent.mkdir()
    latest.write_text("v0.2.0\n", encoding="utf-8")
    github.status = 404
    github.body = b'{"message": "Not Found"}'

    status, out, _ = run()

    assert status == 0
    assert out == "deploy-agent: no release published yet, nothing to do\n"
    assert not latest.exists()


def unreachable(monkeypatch, github):
    # A port nothing listens on: the connection is refused.
    with ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as server:
        port = server.server_port
    monkeypatch.setattr(release, "LATEST_RELEASE_URL", f"http://127.0.0.1:{port}/latest")


def http_error(monkeypatch, github):
    github.status = 500
    github.body = b"{}"


def no_tag_name(monkeypatch, github):
    github.body = b'{"name": "no tag"}'


def invalid_tag(monkeypatch, github):
    github.latest("v0.2.0-rc.1")


@pytest.mark.parametrize("failure", [unreachable, http_error, no_tag_name, invalid_tag])
def test_unreadable_latest_release_keeps_the_record(github, run, tmp_path, monkeypatch, failure):
    latest = tmp_path / "state" / "latest-version"
    latest.parent.mkdir()
    latest.write_text("v0.2.0\n", encoding="utf-8")
    failure(monkeypatch, github)

    status, _, _ = run(deployed="v0.1.0\n")

    assert status == 1
    assert latest.read_text(encoding="utf-8") == "v0.2.0\n"


def test_latest_version_that_cannot_be_written_is_reported(github, run, tmp_path):
    github.latest("v0.2.0")
    # A directory where the latest-version file should be.
    latest = tmp_path / "state" / "latest-version"
    latest.mkdir(parents=True)

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 1
    assert out == ""
    assert err.startswith(f"deploy-agent: cannot record {latest}: ")
