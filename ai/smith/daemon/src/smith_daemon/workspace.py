"""The clones of a run (ADR-0070): `work/`, which the work container gets at
/workspace, and `push.git`, a bare clone the container never sees.

The installation token reaches git only through the environment of each
command (GIT_CONFIG_*), never argv, a URL or a file, so nothing in `work/`
holds it. After the run, `smith/<n>` is fetched from `work/` into `push.git`
over file://, which runs only git's upload-pack in `work/`, and pushed from
`push.git`: no hook or configuration the container wrote runs in the daemon.
"""

import base64
import logging
import os
import shutil
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("smith_daemon")

# Runs `argv` in `cwd` with `env` added, and returns its stdout; raises
# GitError when it fails.
Command = Callable[[list[str], Mapping[str, str], Path | None], str]


class GitError(Exception):
    """A git command that failed."""


def run_git(argv: list[str], env: Mapping[str, str], cwd: Path | None) -> str:
    log.info("git %s", " ".join(argv[1:3]))
    done = subprocess.run(
        argv,
        cwd=cwd,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **env},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    if done.returncode != 0:
        raise GitError(f"{' '.join(argv[1:3])} exited {done.returncode}: {done.stderr.strip()}")
    return done.stdout


@dataclass(frozen=True)
class Run:
    repo: str
    number: int
    root: Path
    base: str
    # The commit the new work starts from: the default branch for an issue,
    # the head of `smith/<n>` for review work.
    start: str

    @property
    def work(self) -> Path:
        return self.root / "work"

    @property
    def push(self) -> Path:
        return self.root / "push.git"

    @property
    def branch(self) -> str:
        return f"smith/{self.number}"


def _auth(token: str) -> dict[str, str]:
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "http.https://github.com/.extraHeader",
        "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
    }


class Workspace:
    def __init__(
        self,
        state: Path,
        git: Command = run_git,
        remote: str = "https://github.com",
    ) -> None:
        self._runs = state / "runs"
        self._git = git
        self._remote = remote.rstrip("/")

    def prepare(
        self,
        repo: str,
        number: int,
        token: str,
        base: str,
        identity: tuple[str, str],
        existing: bool,
    ) -> Run:
        """Clones `repo` twice and checks out `smith/<number>` in `work/`: new
        from `base`, or the branch already on GitHub for review work."""
        root = self._runs / repo.replace("/", "__") / str(number)
        self.remove_path(root)
        root.mkdir(parents=True)
        url = f"{self._remote}/{repo}.git"
        auth = _auth(token)
        git = self._git
        git(["git", "clone", "--quiet", "--no-tags", url, str(root / "work")], auth, None)
        git(
            ["git", "clone", "--quiet", "--bare", "--no-tags", url, str(root / "push.git")],
            auth,
            None,
        )
        work = root / "work"
        branch = f"smith/{number}"
        if existing:
            git(["git", "checkout", "--quiet", "-B", branch, f"origin/{branch}"], {}, work)
        else:
            git(["git", "checkout", "--quiet", "-b", branch, f"origin/{base}"], {}, work)
        git(["git", "config", "user.name", identity[0]], {}, work)
        git(["git", "config", "user.email", identity[1]], {}, work)
        start = git(["git", "rev-parse", "HEAD"], {}, work).strip()
        return Run(repo=repo, number=number, root=root, base=base, start=start)

    def collect(self, run: Run) -> list[str]:
        """Fetches `smith/<n>` from `work/` into `push.git` and returns the
        subjects of its new commits, oldest first. None when the branch does
        not descend from where the run started, as a rewrite would not."""
        git = self._git
        # A `.git` file in work/ would send the fetch to any repository it
        # names: only the directory the clone made is read.
        if not (run.work / ".git").is_dir() or (run.work / ".git").is_symlink():
            log.warning("work/.git of %s#%s is not the clone's directory", run.repo, run.number)
            return []
        source = f"file://{run.work}"
        git(
            [
                "git",
                "-c",
                "protocol.file.allow=always",
                "fetch",
                "--quiet",
                "--no-tags",
                source,
                f"+refs/heads/{run.branch}:refs/smith/candidate",
            ],
            {},
            run.push,
        )
        try:
            git(
                ["git", "merge-base", "--is-ancestor", run.start, "refs/smith/candidate"],
                {},
                run.push,
            )
        except GitError:
            return []
        subjects = git(
            ["git", "log", "--reverse", "--format=%s", f"{run.start}..refs/smith/candidate"],
            {},
            run.push,
        )
        return [line for line in subjects.splitlines() if line.strip()]

    def push(self, run: Run, token: str) -> str:
        """Pushes the fetched commits to `smith/<n>`, fast-forward only, and
        returns the new head."""
        git = self._git
        head = git(["git", "rev-parse", "refs/smith/candidate"], {}, run.push).strip()
        git(
            ["git", "push", "--quiet", "origin", f"refs/smith/candidate:refs/heads/{run.branch}"],
            _auth(token),
            run.push,
        )
        return head

    def remove(self, run: Run) -> None:
        self.remove_path(run.root)

    @staticmethod
    def remove_path(path: Path) -> None:
        if path.exists():
            shutil.rmtree(path)
