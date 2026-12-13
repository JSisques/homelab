"""The daemon's loop: which work comes next, and the labels that mark it.

One issue at a time, marked `smith:working`. Work order (ADR-0030): the
current issue, then the review queue, then the next issue, the oldest
labelled one across the repositories. It polls every interval while idle, and
at once after finishing work. While a quota is exhausted, nothing runs
(ADR-0033, ADR-0070). Every line logged while an issue is handled names it
(ADR-0071).
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

from smith_daemon.github import GitHubError
from smith_daemon.logs import about, fields
from smith_daemon.model import Comment, Event, Issue, SmithPullRequest
from smith_daemon.rules import (
    BLOCKED,
    LABEL,
    WORKING,
    change_reason,
    judge,
    owner_approved,
    redo_allowed,
    work_prompt,
)

log = logging.getLogger("smith_daemon")

# Where the links of a notification point.
WEB_URL = "https://github.com"


@dataclass(frozen=True)
class Job:
    kind: str
    repo: str
    number: int


class GitHubPort(Protocol):
    def repositories(self) -> list[str]: ...
    def labelled_issues(self, repo: str, label: str) -> list[Issue]: ...
    def issue_events(self, repo: str, number: int) -> list[Event]: ...
    def comments(self, repo: str, number: int) -> list[Comment]: ...
    def add_label(self, repo: str, number: int, label: str) -> None: ...
    def remove_label(self, repo: str, number: int, label: str) -> None: ...
    def comment(self, repo: str, number: int, body: str) -> None: ...
    def smith_pull_request(self, repo: str, number: int) -> SmithPullRequest | None: ...


class Worker(Protocol):
    def run(self, issue: Issue, prompt: str) -> bool:
        """Works on the issue; True once its work is finished."""
        ...


class ReviewQueue(Protocol):
    def pending(self) -> list[Job]: ...
    def review(self, job: Job) -> bool: ...


class Notifier(Protocol):
    def notify(self, message: str) -> None: ...


class LogNotifier:
    """Only logs: for tests, and for a daemon with no Telegram bot."""

    def notify(self, message: str) -> None:
        log.info("notify %s", message, extra=fields(event="notify"))


class QuotaPause:
    """No container starts while a quota is exhausted (D3): for `wait` after
    a run reported it, then the same work is tried again, on the same models.
    The time is kept in a file, so a restart does not end the pause."""

    def __init__(self, path: Path, notifier: Notifier, wait: timedelta = timedelta(hours=1)):
        self._path = path
        self._notifier = notifier
        self._wait = wait

    def until(self) -> datetime | None:
        try:
            until = datetime.fromisoformat(self._path.read_text().strip())
        except (OSError, ValueError):
            return None
        # A time written by hand without a zone is read as UTC.
        return until if until.tzinfo else until.replace(tzinfo=UTC)

    def active(self, now: datetime) -> bool:
        until = self.until()
        return until is not None and now < until

    def start(self, now: datetime, where: str) -> None:
        if self.active(now):
            return
        until = now + self._wait
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(until.isoformat())
        log.info(
            "quota exhausted on %s, paused until %s",
            where,
            until.isoformat(),
            extra=fields(event="quota_exhausted", paused_until=until.isoformat()),
        )
        self._notifier.notify(
            f"{where}: a quota is exhausted. smith stops and tries again at "
            f"{until.strftime('%H:%M')} UTC, on the same models."
        )


def _ref(issue: Issue) -> str:
    return f"{issue.repo}#{issue.number}"


def link(repo: str, kind: str, number: int) -> str:
    """The page of an issue (`issues`) or a pull request (`pull`)."""
    return f"{WEB_URL}/{repo}/{kind}/{number}"


def block(github: GitHubPort, notifier: Notifier, issue: Issue, reason: str) -> None:
    """Blocks an issue: the reason on the issue first, then the labels."""
    # The owner is told first: if a label write fails afterwards, the next
    # poll blocks it again, at worst with a second comment, never with none.
    github.comment(issue.repo, issue.number, f"smith is blocked: {reason}")
    notifier.notify(f"{_ref(issue)} blocked: {reason} {link(issue.repo, 'issues', issue.number)}")
    if WORKING in issue.labels:
        github.remove_label(issue.repo, issue.number, WORKING)
    # Applied again even if present, so it is newer than the owner's `smith`,
    # and the issue waits for the owner instead of being blocked again on
    # every poll.
    if BLOCKED in issue.labels:
        github.remove_label(issue.repo, issue.number, BLOCKED)
    github.add_label(issue.repo, issue.number, BLOCKED)
    log.info("blocked %s: %s", _ref(issue), reason)


class Daemon:
    def __init__(
        self,
        github: GitHubPort,
        owner: str,
        worker: Worker,
        review_queue: ReviewQueue,
        notifier: Notifier,
        pause: QuotaPause | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        beat: Callable[[], None] = lambda: None,
    ) -> None:
        self.github = github
        self.owner = owner
        self.worker = worker
        self.review_queue = review_queue
        self.notifier = notifier
        self.pause = pause
        self.clock = clock
        self.beat = beat

    def run_once(self) -> bool:
        """Does the next piece of work. True when work was finished, so the
        next poll starts at once."""
        if self.pause is not None and self.pause.active(self.clock()):
            log.info("paused until %s: a quota is exhausted", self.pause.until())
            return False
        repos = self.github.repositories()
        issue = self._current(repos)
        if issue is not None:
            return self._work(issue)
        reviews = self.review_queue.pending()
        if reviews:
            log.info("review %s %s#%s", reviews[0].kind, reviews[0].repo, reviews[0].number)
            return self.review_queue.review(reviews[0])
        issue = self._take_next(repos)
        if issue is not None:
            return self._work(issue)
        log.info("idle")
        return False

    def serve(
        self,
        interval: float,
        sleep: Callable[[float], None],
        cycles: int | None = None,
    ) -> None:
        done = 0
        while cycles is None or done < cycles:
            done += 1
            try:
                finished = self.run_once()
                # Only a poll that ended (ADR-0072): one that fails, such as
                # GitHub or the proxy down, lets the heartbeat age.
                self.beat()
            except GitHubError as error:
                log.warning("cycle failed: %s", error)
                finished = False
            except Exception:
                # An answer the code does not expect: logged with its trace,
                # and retried after the interval instead of a restart loop.
                log.exception("cycle failed")
                finished = False
            if not finished:
                sleep(interval)

    def _current(self, repos: list[str]) -> Issue | None:
        """The issue in progress, unless the owner did not approve it, which
        drops its `smith:working`, or someone else changed it since, which
        stops and blocks it."""
        for repo in repos:
            for issue in self.github.labelled_issues(repo, WORKING):
                with about(_ref(issue)):
                    if self._still_current(issue):
                        return issue
        return None

    def _still_current(self, issue: Issue) -> bool:
        repo = issue.repo
        events = self.github.issue_events(repo, issue.number)
        if not owner_approved(issue, events, self.owner):
            self.github.remove_label(repo, issue.number, WORKING)
            log.info(
                "dropped %s: `%s` without `%s` from @%s",
                _ref(issue),
                WORKING,
                LABEL,
                self.owner,
            )
            return False
        # The pull request was opened, and a write after it failed: its work
        # is done, never run again. A pull request the owner closed and
        # relabelled is a redo, not done work (ADR-0080).
        pull_request = self.github.smith_pull_request(repo, issue.number)
        if pull_request is not None and not redo_allowed(pull_request, events, self.owner):
            self.github.remove_label(repo, issue.number, WORKING)
            log.info("done %s: it has a pull request of smith", _ref(issue))
            return False
        reason = change_reason(events, self.owner)
        if reason is None:
            return True
        self._block(issue, reason)
        return False

    def _take_next(self, repos: list[str]) -> Issue | None:
        # None is `smith:working`: _current took or blocked any that was.
        candidates = sorted(
            (issue for repo in repos for issue in self.github.labelled_issues(repo, LABEL)),
            key=lambda issue: issue.created_at,
        )
        for issue in candidates:
            with about(_ref(issue)):
                if self._take(issue):
                    return issue
        return None

    def _take(self, issue: Issue) -> bool:
        verdict = judge(
            issue,
            self.github.issue_events(issue.repo, issue.number),
            self.owner,
            smith_pull_request=self.github.smith_pull_request(issue.repo, issue.number),
        )
        if verdict.accepted:
            if BLOCKED in issue.labels:
                self.github.remove_label(issue.repo, issue.number, BLOCKED)
            self.github.add_label(issue.repo, issue.number, WORKING)
            log.info("taken %s", _ref(issue))
            return True
        if verdict.block_reason is not None:
            self._block(issue, verdict.block_reason)
        else:
            log.info("skipped %s: %s", _ref(issue), verdict.ignore_reason)
        return False

    def _block(self, issue: Issue, reason: str) -> None:
        block(self.github, self.notifier, issue, reason)

    def _work(self, issue: Issue) -> bool:
        with about(_ref(issue)):
            prompt = work_prompt(issue, self.github.comments(issue.repo, issue.number), self.owner)
            return self.worker.run(issue, prompt)
