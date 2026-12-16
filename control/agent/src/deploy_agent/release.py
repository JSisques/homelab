"""Find the latest GitHub release and decide whether to deploy it (ADR-0004, ADR-0027)."""

import http.client
import json
import re
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

# Unauthenticated: 12 requests per hour at a 5-minute interval, far below the
# 60 GitHub allows (ADR-0021). Drafts and pre-releases are never returned.
LATEST_RELEASE_URL = "https://api.github.com/repos/JSisques/homelab/releases/latest"
REQUEST_TIMEOUT_SECONDS = 30

# release-please tags every release as vMAJOR.MINOR.PATCH (ADR-0008, ADR-0013).
# Anything else is rejected before it reaches a git command line.
TAG_PATTERN = re.compile(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")

# Written by the agent after a deploy; absent until the first one.
DEPLOYED_VERSION_FILE = "deployed-version"

# The latest release the agent read from GitHub, for the drift alert (ADR-0054):
# written on every read, removed when no release is published, and kept as it
# was when GitHub cannot be read.
LATEST_VERSION_FILE = "latest-version"

# Written while the latest release is held above DEPLOY_MAX_MAJOR (ADR-0008);
# removed once it is not.
PENDING_VERSION_FILE = "pending-version"

# One tag per line, appended when a deploy fails its health check (ADR-0009)
# or its plan destroys or replaces a resource (ADR-0024) or shrinks the disk of an
# LXC or a VM (ADR-0051, ADR-0092).
# Absent until the first failure.
FAILED_VERSIONS_FILE = "failed-versions"


class ReleaseError(Exception):
    """The latest release, the deployed version, or the repository cannot be read."""


@dataclass(frozen=True, order=True)
class Version:
    major: int
    minor: int
    patch: int

    @classmethod
    def parse(cls, tag: str) -> "Version | None":
        match = TAG_PATTERN.fullmatch(tag)
        if match is None:
            return None
        return cls(*(int(part) for part in match.groups()))

    def __str__(self) -> str:
        return f"v{self.major}.{self.minor}.{self.patch}"


def latest_release() -> Version | None:
    """Return the latest published release, or None if none was published yet."""
    request = urllib.request.Request(
        LATEST_RELEASE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "deploy-agent",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    prefix = "cannot read the latest release from GitHub"
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            body = response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise ReleaseError(f"{prefix}: HTTP {error.code} {error.reason}") from error
    # HTTPException covers replies that are not HTTP, or bodies cut off mid-transfer.
    except (urllib.error.URLError, OSError, http.client.HTTPException) as error:
        reason = getattr(error, "reason", error)
        raise ReleaseError(f"{prefix}: {reason}") from error

    try:
        tag = json.loads(body)["tag_name"]
    except (ValueError, TypeError, KeyError) as error:
        raise ReleaseError(f"{prefix}: the response has no tag_name") from error
    if not isinstance(tag, str):
        raise ReleaseError(f"{prefix}: the response has no tag_name")

    version = Version.parse(tag)
    if version is None:
        raise ReleaseError(f"the latest release tag {tag!r} is not a vMAJOR.MINOR.PATCH version")
    return version


def deployed_version(state_dir: Path) -> Version | None:
    """Return the deployed version, or None if nothing was deployed yet."""
    path = state_dir / DEPLOYED_VERSION_FILE
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ReleaseError(f"cannot read {path}: {error.strerror}") from error

    version = Version.parse(text)
    if version is None:
        raise ReleaseError(f"{path} does not hold a vMAJOR.MINOR.PATCH version: {text!r}")
    return version


def record_deployed(state_dir: Path, version: Version) -> None:
    """Record the version just applied; a crash leaves the old record whole (ADR-0039)."""
    path = state_dir / DEPLOYED_VERSION_FILE
    temporary = path.with_name(f".{DEPLOYED_VERSION_FILE}.tmp")
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        temporary.write_text(f"{version}\n", encoding="utf-8")
        temporary.replace(path)
    except OSError as error:
        raise ReleaseError(f"cannot record {path}: {error.strerror}") from error


def latest_version(state_dir: Path) -> Version | None:
    """Return the latest release last read, or None if none was recorded."""
    path = state_dir / LATEST_VERSION_FILE
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ReleaseError(f"cannot read {path}: {error.strerror}") from error

    version = Version.parse(text)
    if version is None:
        raise ReleaseError(f"{path} does not hold a vMAJOR.MINOR.PATCH version: {text!r}")
    return version


def record_latest(state_dir: Path, version: Version | None) -> None:
    """Record the latest release just read, or remove the record when none is published."""
    path = state_dir / LATEST_VERSION_FILE
    temporary = path.with_name(f".{LATEST_VERSION_FILE}.tmp")
    try:
        if version is None:
            path.unlink(missing_ok=True)
        else:
            state_dir.mkdir(parents=True, exist_ok=True)
            temporary.write_text(f"{version}\n", encoding="utf-8")
            temporary.replace(path)
    except OSError as error:
        raise ReleaseError(f"cannot record {path}: {error.strerror}") from error


def pending_version(state_dir: Path) -> Version | None:
    """Return the held release, or None if no release is held."""
    path = state_dir / PENDING_VERSION_FILE
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ReleaseError(f"cannot read {path}: {error.strerror}") from error

    version = Version.parse(text)
    if version is None:
        raise ReleaseError(f"{path} does not hold a vMAJOR.MINOR.PATCH version: {text!r}")
    return version


def record_pending(state_dir: Path, version: Version | None) -> None:
    """Record the held release, or remove the record when version is None."""
    path = state_dir / PENDING_VERSION_FILE
    try:
        if version is None:
            path.unlink(missing_ok=True)
        else:
            state_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{version}\n", encoding="utf-8")
    except OSError as error:
        raise ReleaseError(f"cannot record {path}: {error.strerror}") from error


def failed_versions(state_dir: Path) -> set[Version]:
    """Return every version marked as failed; blank lines are ignored."""
    path = state_dir / FAILED_VERSIONS_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return set()
    except OSError as error:
        raise ReleaseError(f"cannot read {path}: {error.strerror}") from error

    versions = set()
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        version = Version.parse(line)
        if version is None:
            raise ReleaseError(f"{path}, line {number}: not a vMAJOR.MINOR.PATCH version: {line!r}")
        versions.add(version)
    return versions


def mark_failed(state_dir: Path, version: Version) -> None:
    """Record a version as failed, so no later run deploys it again (ADR-0009)."""
    if version in failed_versions(state_dir):
        return
    path = state_dir / FAILED_VERSIONS_FILE
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        with path.open("a+", encoding="utf-8") as file:
            # A file edited by hand may lack its final newline.
            file.seek(0)
            text = file.read()
            separator = "\n" if text and not text.endswith("\n") else ""
            file.write(f"{separator}{version}\n")
    except OSError as error:
        raise ReleaseError(
            f"cannot record {version} as failed in {path}: {error.strerror}"
        ) from error


def is_on_main(repo_dir: Path, version: Version) -> bool:
    """Fetch origin and check that the release tag's commit is an ancestor of origin/main.

    A release on a loose branch, or one created by hand, fails this check (ADR-0027).
    """
    prefix = f"cannot check that {version} is on origin/main"
    fetch = ["git", "-C", str(repo_dir), "fetch", "--quiet", "--force", "--tags", "origin"]
    ancestor = [
        "git",
        "-C",
        str(repo_dir),
        "merge-base",
        "--is-ancestor",
        f"refs/tags/{version}",
        "refs/remotes/origin/main",
    ]
    try:
        fetched = subprocess.run(fetch, capture_output=True, text=True, check=False)
        if fetched.returncode != 0:
            raise ReleaseError(f"{prefix}: git fetch failed: {fetched.stderr.strip()}")
        checked = subprocess.run(ancestor, capture_output=True, text=True, check=False)
    except OSError as error:
        raise ReleaseError(f"{prefix}: cannot run git: {error}") from error

    # merge-base --is-ancestor exits 0 for an ancestor, 1 for not, anything else on error.
    if checked.returncode == 0:
        return True
    if checked.returncode == 1:
        return False
    raise ReleaseError(f"{prefix}: {checked.stderr.strip()}")
