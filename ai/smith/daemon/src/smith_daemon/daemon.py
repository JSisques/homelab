"""The daemon's loop: which work comes next, and the labels that mark it.

One issue at a time, marked `smith:working`. Work order (ADR-0030): the
current issue, then the review queue, then the next issue, the oldest
labelled one across the repositories. It polls every interval while idle, and
at once after finishing work.

Running the work container and the review queue's contents come with #153,
and the Telegram message with #154. Until then the worker leaves the issue
`smith:working`, the review queue is empty, and a notification is a log line.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from smith_daemon.github import GitHubError
from smith_daemon.model import Comment, Event, Issue
from smith_daemon.rules import (
    BLOCKED,
    LABEL,
    WORKING,
    change_reason,
    judge,
    owner_approved,
    work_prompt,
)

log = logging.getLogger("smith_daemon")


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


class Worker(Protocol):
    def run(self, issue: Issue, prompt: str) -> bool:
        """Works on the issue; True once its work is finished."""
        ...


class ReviewQueue(Protocol):
    def pending(self) -> list[Job]: ...
    def review(self, job: Job) -> bool: ...


class Notifier(Protocol):
    def notify(self, message: str) -> None: ...


class PendingWorker:
    """Until the work container runs (#153): the issue stays `smith:working`."""

    def run(self, issue: Issue, prompt: str) -> bool:
        log.info("work pending %s#%s: the work container comes with #153", issue.repo, issue.number)
        return False


class EmptyReviewQueue:
    """Until the review queue is filled (#153)."""

    def pending(self) -> list[Job]:
        return []

    def review(self, job: Job) -> bool:
        return False


class LogNotifier:
    """Until the Telegram bot sends (#154)."""

    def notify(self, message: str) -> None:
        log.info("notify %s", message)


def _ref(issue: Issue) -> str:
    return f"{issue.repo}#{issue.number}"


class Daemon:
    def __init__(
        self,
        github: GitHubPort,
        owner: str,
        worker: Worker,
        review_queue: ReviewQueue,
        notifier: Notifier,
    ) -> None:
        self.github = github
        self.owner = owner
        self.worker = worker
        self.review_queue = review_queue
        self.notifier = notifier

    def run_once(self) -> bool:
        """Does the next piece of work. True when work was finished, so the
        next poll starts at once."""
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
                    continue
                reason = change_reason(events, self.owner)
                if reason is None:
                    return issue
                self._block(issue, reason)
        return None

    def _take_next(self, repos: list[str]) -> Issue | None:
        # None is `smith:working`: _current took or blocked any that was.
        candidates = sorted(
            (issue for repo in repos for issue in self.github.labelled_issues(repo, LABEL)),
            key=lambda issue: issue.created_at,
        )
        for issue in candidates:
            verdict = judge(issue, self.github.issue_events(issue.repo, issue.number), self.owner)
            if verdict.accepted:
                if BLOCKED in issue.labels:
                    self.github.remove_label(issue.repo, issue.number, BLOCKED)
                self.github.add_label(issue.repo, issue.number, WORKING)
                log.info("taken %s", _ref(issue))
                return issue
            if verdict.block_reason is not None:
                self._block(issue, verdict.block_reason)
            else:
                log.info("skipped %s: %s", _ref(issue), verdict.ignore_reason)
        return None

    def _block(self, issue: Issue, reason: str) -> None:
        # The owner is told first: if a label write fails afterwards, the
        # next poll blocks it again, at worst with a second comment, never
        # with none.
        self.github.comment(issue.repo, issue.number, f"smith is blocked: {reason}")
        self.notifier.notify(f"{_ref(issue)} blocked: {reason}")
        if WORKING in issue.labels:
            self.github.remove_label(issue.repo, issue.number, WORKING)
        # Applied again even if present, so it is newer than the owner's
        # `smith`, and the issue waits for the owner instead of being blocked
        # again on every poll.
        if BLOCKED in issue.labels:
            self.github.remove_label(issue.repo, issue.number, BLOCKED)
        self.github.add_label(issue.repo, issue.number, BLOCKED)
        log.info("blocked %s: %s", _ref(issue), reason)

    def _work(self, issue: Issue) -> bool:
        prompt = work_prompt(issue, self.github.comments(issue.repo, issue.number), self.owner)
        return self.worker.run(issue, prompt)
