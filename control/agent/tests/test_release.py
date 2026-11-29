import json
import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from test_config import VALID_ENV, write_env

from deploy_agent import release
from deploy_agent.__main__ import main


class FakeGitHub:
    """A local HTTP server standing in for the latest-release endpoint."""

    def __init__(self):
        self.status = 200
        self.body = b""
        self.requests = 0
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                fake.requests += 1
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(fake.body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/releases/latest"
        threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        ).start()

    def latest(self, tag):
        self.status = 200
        self.body = json.dumps({"tag_name": tag, "draft": False}).encode()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def github(monkeypatch):
    fake = FakeGitHub()
    monkeypatch.setattr(release, "LATEST_RELEASE_URL", fake.url)
    yield fake
    fake.close()


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def commit(repo: Path, message: str) -> None:
    git(repo, "commit", "--allow-empty", "--quiet", "-m", message)


@pytest.fixture
def repo(tmp_path):
    """A clone of a remote whose release tags appear after cloning.

    On `main`: v0.1.0, v0.2.0, v0.3.1, v0.4.0, v0.9.0, v0.10.0 and v1.0.0.
    On a loose branch: v0.3.0 and v2.0.0.
    """
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "--quiet", "-b", "main")
    commit(origin, "feat: first")
    git(origin, "tag", "-a", "v0.1.0", "-m", "v0.1.0")

    clone = tmp_path / "clone"
    git(tmp_path, "clone", "--quiet", str(origin), str(clone))

    for tag in ("v0.2.0", "v0.3.1", "v0.4.0", "v0.9.0", "v0.10.0", "v1.0.0"):
        commit(origin, f"feat: {tag}")
        git(origin, "tag", "-a", tag, "-m", tag)
    git(origin, "switch", "--quiet", "-c", "loose")
    commit(origin, "feat: not merged")
    git(origin, "tag", "v0.3.0")
    git(origin, "tag", "v2.0.0")
    git(origin, "switch", "--quiet", "main")
    return clone


@pytest.fixture
def run(tmp_path, repo, capsys):
    """Run the agent with a valid .env, the clone, and an optional deployed version."""
    state_dir = tmp_path / "state"

    def run_agent(deployed: str | None = None, max_major: int | str = 0, failed: str | None = None):
        env_file = write_env(
            tmp_path, VALID_ENV.replace("DEPLOY_MAX_MAJOR=0", f"DEPLOY_MAX_MAJOR={max_major}")
        )
        if deployed is not None:
            state_dir.mkdir(exist_ok=True)
            (state_dir / "deployed-version").write_text(deployed, encoding="utf-8")
        if failed is not None:
            state_dir.mkdir(exist_ok=True)
            (state_dir / "failed-versions").write_text(failed, encoding="utf-8")
        status = main(
            [
                "--env-file",
                str(env_file),
                "--repo-dir",
                str(repo),
                "--state-dir",
                str(state_dir),
            ]
        )
        captured = capsys.readouterr()
        return status, captured.out, captured.err

    return run_agent


def test_same_version_takes_no_action(github, run):
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.2.0\n")

    assert status == 0
    assert out == "deploy-agent: v0.2.0 is already deployed, nothing to do\n"
    assert err == ""


def test_newer_version_is_selected_for_deployment(github, run):
    github.latest("v0.2.0")

    status, out, err = run(deployed="v0.1.0\n")

    assert status == 0
    assert out == "deploy-agent: v0.2.0 selected for deployment (deployed: v0.1.0)\n"
    assert err == ""


def test_versions_compare_as_numbers_not_text(github, run):
    github.latest("v0.10.0")

    status, out, _ = run(deployed="v0.9.0\n")

    assert status == 0
    assert out == "deploy-agent: v0.10.0 selected for deployment (deployed: v0.9.0)\n"


def test_any_release_is_selected_when_nothing_is_deployed(github, run):
    github.latest("v0.1.0")

    status, out, err = run()

    assert status == 0
    assert out == "deploy-agent: v0.1.0 selected for deployment (deployed: none)\n"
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


def test_release_after_a_failed_version_is_selected_normally(github, run):
    github.latest("v0.3.1")

    status, out, err = run(deployed="v0.2.0\n", failed="v0.3.0\n")

    assert status == 0
    assert out == "deploy-agent: v0.3.1 selected for deployment (deployed: v0.2.0)\n"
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


def test_release_within_max_major_is_selected(github, run, tmp_path):
    github.latest("v0.4.0")

    status, out, err = run(deployed="v0.2.0\n", max_major=0)

    assert status == 0
    assert out == "deploy-agent: v0.4.0 selected for deployment (deployed: v0.2.0)\n"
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
    assert out == "deploy-agent: v1.0.0 selected for deployment (deployed: v0.4.0)\n"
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
