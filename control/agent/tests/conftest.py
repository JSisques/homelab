import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from test_config import VALID_ENV, write_env

from deploy_agent import deploy, health, release
from deploy_agent.__main__ import main

FAKE_TOOL = Path(__file__).with_name("fake_tool.py")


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


class FakeTools:
    """tofu, ansible-galaxy and ansible-playbook, platform/health.yaml included, replaced by
    fake_tool.py."""

    def __init__(self, directory: Path, lock_file: Path):
        self.directory = directory
        self.lock_file = lock_file
        directory.mkdir()
        self.behave()

    def behave(self, changes=None, exit=None, show=None, health=None, sigterm=None):
        behaviour = {"changes": changes or [], "exit": exit or {}}
        if sigterm is not None:
            behaviour["sigterm"] = sigterm
        if show is not None:
            behaviour["show"] = show
        if health is not None:
            behaviour["health"] = health
        (self.directory / "behaviour.json").write_text(json.dumps(behaviour), encoding="utf-8")

    def calls(self) -> list[dict]:
        log = self.directory / "calls.jsonl"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

    def steps(self) -> list[str]:
        return [call["step"] for call in self.calls()]


@pytest.fixture
def tools(tmp_path, monkeypatch):
    fake = FakeTools(tmp_path / "tools", tmp_path / "run" / "deploy.lock")
    for name in ("TOFU", "ANSIBLE_GALAXY", "ANSIBLE_PLAYBOOK"):
        tool = name.lower().replace("_", "-")
        monkeypatch.setattr(deploy, name, [sys.executable, str(FAKE_TOOL), tool])
    monkeypatch.setattr(
        health, "ANSIBLE_PLAYBOOK", [sys.executable, str(FAKE_TOOL), "ansible-playbook"]
    )
    monkeypatch.setattr(health, "POLL_INTERVAL_SECONDS", 0)
    monkeypatch.setenv("FAKE_TOOLS_DIR", str(fake.directory))
    monkeypatch.setenv("FAKE_LOCK_FILE", str(fake.lock_file))
    # The textfile directory of the textfile_dir fixture.
    monkeypatch.setenv("FAKE_PROGRESS_FILE", str(tmp_path / "textfile" / "deploy-progress.prom"))

    # os.execv would replace pytest: run the agent of the release in this process
    # instead, as the new process would, and end the old one as exec does.
    def relaunch(argv: list[str]):
        fake.relaunches.append(
            {
                "argv": list(argv),
                "lock": fake.lock_file.read_text(encoding="utf-8"),
                "steps": fake.steps(),
            }
        )
        raise SystemExit(main(argv))

    fake.relaunches = []
    monkeypatch.setattr(deploy, "relaunch", relaunch)
    return fake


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
    On a loose branch: v0.3.0 and v2.0.0. Every tag holds two domain inventories,
    `control/lxc.yaml` and `web/lxc.yaml`.
    """
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "--quiet", "-b", "main")
    for domain in ("web", "control"):
        (origin / domain).mkdir()
        (origin / domain / "lxc.yaml").write_text("all: {}\n", encoding="utf-8")
    git(origin, "add", ".")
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
def textfile_dir(tmp_path):
    """The Alloy textfile directory, which the platform role creates (ADR-0005)."""
    directory = tmp_path / "textfile"
    directory.mkdir()
    return directory


@pytest.fixture
def run(tmp_path, repo, tools, textfile_dir, capsys):
    """Run the agent with a valid .env, the clone, the fake tools, and optional records."""
    state_dir = tmp_path / "state"

    def run_agent(
        deployed: str | None = None,
        max_major: int | str = 0,
        failed: str | None = None,
        extra: tuple[str, ...] = (),
    ):
        env_file = write_env(
            tmp_path, VALID_ENV.replace("DEPLOY_MAX_MAJOR=0", f"DEPLOY_MAX_MAJOR={max_major}")
        )
        if deployed is not None:
            state_dir.mkdir(exist_ok=True)
            (state_dir / "deployed-version").write_text(deployed, encoding="utf-8")
        if failed is not None:
            state_dir.mkdir(exist_ok=True)
            (state_dir / "failed-versions").write_text(failed, encoding="utf-8")
        tools.agent_args = [
            "--env-file",
            str(env_file),
            "--repo-dir",
            str(repo),
            "--state-dir",
            str(state_dir),
            "--lock-file",
            str(tools.lock_file),
            "--textfile-dir",
            str(textfile_dir),
        ]
        try:
            status = main([*tools.agent_args, *extra])
        except SystemExit as exit:
            # The agent of the release ended the run (see the tools fixture).
            status = exit.code
        captured = capsys.readouterr()
        return status, captured.out, captured.err

    return run_agent
