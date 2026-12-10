"""Runs the work container, one at a time (ADR-0058, ADR-0069, ADR-0070).

Only two credentials reach it, through the environment of the docker CLI and
`-e NAME`, never argv: the Claude Code token and the Engram token. Every run
container carries the label smith.run=1 and is removed when the run ends,
whatever happened, and any left from a crash is removed at start (S6, AC3).
After every run the images of the repository the daemon runs, other than the
tag it runs, are removed, never forced, so the image of a run in progress
stays (ADR-0077, #221).
"""

import json
import logging
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from smith_daemon.rules import quota_exhausted

log = logging.getLogger("smith_daemon")

LABEL = "smith.run=1"
# The label of the work container image itself, set in its Dockerfile
# (ADR-0077, #221): the daemon removes the dangling images with it, so an
# image whose tag moved does not stay. Images built before the label existed
# are not caught.
WORK_CONTAINER_LABEL = "net.jsisques.homelab.smith.work-container"
# The daemon's names, from the secrets of the LXC, and the names the tools in
# the container read (ADR-0067).
TOKENS = {
    "CLAUDE_CODE_OAUTH_TOKEN": "SMITH_CLAUDE_CODE_OAUTH_TOKEN",
    "ENGRAM_CLOUD_TOKEN": "SMITH_ENGRAM_TOKEN",
}
_PROXY_NAMES = ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")


@dataclass(frozen=True)
class Finished:
    """What a command did: its exit status, its output, and whether it was
    stopped at the timeout."""

    status: int
    output: str
    timed_out: bool = False


Beat = Callable[[], None]

# How often a command with a heartbeat beats while it runs (ADR-0072): well
# within the 15 minutes of SmithHeartbeatStale.
BEAT_SECONDS: float = 60


class Execute(Protocol):
    """Runs `argv` with `env` as its whole environment; stops it at `timeout`,
    and calls `beat` every BEAT_SECONDS while it waits."""

    def __call__(
        self,
        argv: list[str],
        env: Mapping[str, str],
        timeout: float | None,
        beat: Beat | None = None,
    ) -> Finished: ...


def execute(
    argv: list[str], env: Mapping[str, str], timeout: float | None, beat: Beat | None = None
) -> Finished:
    process = subprocess.Popen(
        argv, env=dict(env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    deadline = None if timeout is None else time.monotonic() + timeout
    while True:
        left = None if deadline is None else max(deadline - time.monotonic(), 0)
        wait = left if beat is None else BEAT_SECONDS if left is None else min(BEAT_SECONDS, left)
        try:
            # Waiting again after a TimeoutExpired loses no output.
            output, _ = process.communicate(timeout=wait)
            return Finished(process.returncode, output or "")
        except subprocess.TimeoutExpired:
            if deadline is not None and time.monotonic() >= deadline:
                break
            if beat is not None:
                beat()
    name = argv[argv.index("--name") + 1] if "--name" in argv else None
    if name:
        subprocess.run(["docker", "stop", "--time", "30", name], capture_output=True, check=False)
    output, _ = process.communicate()
    return Finished(process.returncode or -1, output or "", timed_out=True)


@dataclass(frozen=True)
class Outcome:
    status: int
    timed_out: bool
    quota: bool
    # The tokens the run used, from the entrypoint's usage line, or None.
    usage: dict[str, int] | None = None


# The entrypoint prints this line last, after `opencode run` ends: the JSON of
# `opencode stats --all --json`, every session of the run's new container,
# subagents included, or `unavailable` (ADR-0071).
USAGE_PREFIX = "smith-usage: "


def _count(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(value)
    return value


def read_usage(output: str) -> tuple[dict[str, int] | None, str]:
    """The usage of the run, from its last usage line, and the output without
    any usage line. The model's own output comes before the entrypoint's line,
    so only the last one counts."""
    lines = output.splitlines()
    rest = "\n".join(line for line in lines if not line.startswith(USAGE_PREFIX))
    last = next((line for line in reversed(lines) if line.startswith(USAGE_PREFIX)), None)
    if last is None:
        return None, rest
    try:
        stats = json.loads(last.removeprefix(USAGE_PREFIX))
        tokens = stats["tokens"]
        usage = {
            "input": _count(tokens["input"]),
            "output": _count(tokens["output"]),
            "reasoning": _count(tokens["reasoning"]),
            "cache_read": _count(tokens["cache"]["read"]),
            "cache_write": _count(tokens["cache"]["write"]),
        }
        usage["total"] = sum(usage.values())
        for key in ("steps", "sessions", "subagents"):
            usage[key] = _count(stats[key])
    except (ValueError, KeyError, TypeError):
        return None, rest
    return usage, rest


class Docker:
    def __init__(
        self,
        image: str,
        environ: Mapping[str, str],
        timeout: float = 7200,
        cpus: str = "2",
        memory: str = "3g",
        engram_ip: str | None = None,
        proxy: str | None = None,
        run: Execute = execute,
        beat: Beat | None = None,
    ) -> None:
        self._image = image
        self._beat = beat
        self._timeout = timeout
        self._cpus = cpus
        self._memory = memory
        self._engram_ip = engram_ip
        self._proxy = proxy
        self._run = run
        # Only what the docker CLI needs, and the two tokens under the names
        # the container reads. Every other secret of the daemon stays out.
        self._env = {name: environ[name] for name in ("PATH", "HOME") if name in environ}
        for inside, outside in TOKENS.items():
            self._env[inside] = environ.get(outside, "")

    def remove_leftovers(self) -> None:
        found = self._run(
            ["docker", "ps", "--all", "--quiet", "--filter", f"label={LABEL}"], self._env, 60
        )
        for container in found.output.split():
            self._run(["docker", "rm", "--force", container], self._env, 60)

    def _beat_heartbeat(self) -> None:
        if self._beat is not None:
            self._beat()

    def remove_old_images(self) -> None:
        """Removes the images of the work container's repository the daemon
        does not run (ADR-0077, #221): every run pulls its tag, and once the
        run's container is gone the older ones have no use. Never --force:
        docker refuses an image a container uses, so the image of a run in
        progress stays. Removes nothing unless the tag it runs is in the
        listing, and beats the heartbeat after the listing and after each
        removal (S10, S12). It also removes the dangling images with the
        work container's own label, by ID and never forced: an image whose
        tag moved keeps the label, and the listing of the repository no
        longer sees it (S11)."""
        # The tag is the part after the last `:` only when that `:` is after
        # the last `/`, or it is a registry port; with no tag, latest.
        colon, slash = self._image.rfind(":"), self._image.rfind("/")
        if colon > slash:
            repository, tag = self._image[:colon], self._image[colon + 1 :]
        else:
            repository, tag = self._image, "latest"
        try:
            found = self._run(
                ["docker", "image", "ls", "--format", "{{.Tag}} {{.ID}}", repository],
                self._env,
                60,
            )
            self._beat_heartbeat()
            if found.status != 0:
                log.warning("image ls of %s failed with status %s", repository, found.status)
                return
            listed = [
                parts
                for parts in (line.split(maxsplit=1) for line in found.output.splitlines())
                if len(parts) == 2
            ]
            current = next((image_id for line_tag, image_id in listed if line_tag == tag), None)
            if current is None:
                # The tag may not be pulled yet: with no image of it in the
                # listing, removing the others would leave the server with no
                # image at all (S10).
                log.warning(
                    "the image %s is not in the listing of %s, removing no old image",
                    self._image,
                    repository,
                )
                return
            removed_ids: set[str] = set()
            for line_tag, image_id in listed:
                if line_tag == tag or image_id == current:
                    continue
                ref = image_id if line_tag == "<none>" else f"{repository}:{line_tag}"
                removed_ids.add(image_id)
                removed = self._run(["docker", "image", "rm", ref], self._env, 60)
                self._beat_heartbeat()
                log.info("old image removed %s status=%s", ref, removed.status)
            # An image whose tag moved to another image keeps the label of
            # the work container and goes dangling: the listing of the
            # repository no longer sees it (S11). The daemon removes those
            # by ID, never forced, and never the current image nor one the
            # loop above already removed.
            dangling = self._run(
                [
                    "docker",
                    "image",
                    "ls",
                    "--quiet",
                    "--filter",
                    "dangling=true",
                    "--filter",
                    f"label={WORK_CONTAINER_LABEL}",
                ],
                self._env,
                60,
            )
            self._beat_heartbeat()
            if dangling.status != 0:
                log.warning(
                    "image ls of the dangling images with label %s failed with status %s",
                    WORK_CONTAINER_LABEL,
                    dangling.status,
                )
            else:
                for image_id in dict.fromkeys(dangling.output.split()):
                    if image_id == current or image_id in removed_ids:
                        continue
                    removed = self._run(["docker", "image", "rm", image_id], self._env, 60)
                    self._beat_heartbeat()
                    log.info("dangling image removed %s status=%s", image_id, removed.status)
        except Exception as error:
            log.warning("cannot remove the old images of %s: %s", repository, error)

    def run(self, name: str, work: Path, project: str, prompt: str) -> Outcome:
        argv = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--label",
            LABEL,
            "--cpus",
            self._cpus,
            "--memory",
            self._memory,
            "--pids-limit",
            "1024",
            "--volume",
            f"{work}:/workspace",
        ]
        if self._engram_ip:
            argv += ["--add-host", f"engram.homelab.jsisques.net:{self._engram_ip}"]
        if self._proxy:
            for proxy_name in _PROXY_NAMES:
                argv += ["--env", f"{proxy_name}={self._proxy}"]
            argv += ["--env", "NO_PROXY=engram.homelab.jsisques.net,localhost,127.0.0.1"]
        for inside in TOKENS:
            argv += ["--env", inside]
        argv += ["--env", f"ENGRAM_PROJECT={project}", self._image]
        # The entrypoint waits for Claude Code's models when the command starts
        # with `opencode run` (ADR-0069).
        argv += ["opencode", "run", "--agent", "gentle-orchestrator", "--auto", prompt]
        log.info("run start %s image=%s", name, self._image)
        try:
            # A run lasts up to its timeout, longer than SmithHeartbeatStale
            # allows: it beats while it waits, so a busy daemon is not a
            # stuck one (ADR-0072).
            finished = self._run(argv, self._env, self._timeout, self._beat)
        finally:
            self._run(["docker", "rm", "--force", name], self._env, 60)
        self.remove_old_images()
        # The output can carry text from the repository: it goes to the
        # journal, never to GitHub.
        for line in finished.output.splitlines():
            log.info("run output %s: %s", name, line)
        log.info("run end %s status=%s timed_out=%s", name, finished.status, finished.timed_out)
        usage, output = read_usage(finished.output)
        # A run stopped at its limit never reached the entrypoint's own usage
        # line: any there is the model's.
        if finished.timed_out:
            usage = None
        # A run that ends well is never a quota stop, whatever it printed: its
        # summary can name a limit the issue is about.
        return Outcome(
            status=finished.status,
            timed_out=finished.timed_out,
            quota=finished.status != 0 and quota_exhausted(output),
            usage=usage,
        )
