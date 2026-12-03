"""smith's work (ADR-0070): an issue becomes a pull request, and each smith
pull request is worked until it is merged or closed, within 3 CI attempts.

A run prepares the clones, starts the work container, and then, outside the
container, pushes and writes to GitHub. What a comment says is decided here,
never copied from the run's output, which can carry text from the repository.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

from smith_daemon.daemon import (
    BLOCKED,
    WORKING,
    GitHubPort,
    Job,
    Notifier,
    QuotaPause,
    block,
    link,
)
from smith_daemon.logs import about, fields
from smith_daemon.model import Issue, PullRequest
from smith_daemon.rules import (
    ReviewJob,
    attempt_number,
    branch_name,
    change_reason,
    issue_number,
    pending,
    review_section,
    work_prompt,
)
from smith_daemon.runner import Outcome
from smith_daemon.workspace import GitError, Run

log = logging.getLogger("smith_daemon")

ATTEMPTS = 3
DELIVERY = """
## How to deliver

Commit your work on the current branch with Conventional Commits messages. Do
not push, open pull requests or call the GitHub API: smith does that after you
finish.
"""


class SmithGitHub(GitHubPort, Protocol):
    def bot_login(self) -> str: ...
    def identity(self, repo: str, login: str) -> tuple[str, str]: ...
    def git_token(self, repo: str) -> str: ...
    def default_branch(self, repo: str) -> str: ...
    def issue_branch(self, repo: str, number: int) -> str | None: ...
    def issue_events(self, repo: str, number: int) -> list: ...
    def issue(self, repo: str, number: int) -> Issue: ...
    def smith_pull_requests(self, repo: str) -> list[PullRequest]: ...
    def create_pull_request(
        self, repo: str, head: str, base: str, title: str, body: str
    ) -> int: ...
    def request_review(self, repo: str, number: int, login: str) -> None: ...


class Clones(Protocol):
    def prepare(
        self,
        repo: str,
        number: int,
        token: str,
        base: str,
        identity: tuple[str, str],
        head: str | None,
    ) -> Run: ...
    def collect(self, run: Run) -> list[str]: ...
    def push(self, run: Run, token: str, head: str) -> str: ...
    def remove(self, run: Run) -> None: ...


class Container(Protocol):
    def run(self, name: str, work, project: str, prompt: str) -> Outcome: ...


def attempt_comment(sha: str, attempt: int, read_at: datetime | None = None) -> str:
    """The comment after every push. `read_at` is when the feedback this run
    worked on was read: anything newer is still to be worked."""
    text = f"smith pushed {sha}: CI attempt {attempt} of {ATTEMPTS}."
    if read_at is not None:
        text += f" Feedback read at {read_at.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}."
    return text


class Smith:
    def __init__(
        self,
        github: SmithGitHub,
        owner: str,
        clones: Clones,
        container: Container,
        notifier: Notifier,
        pause: QuotaPause,
        clock: Callable[[], datetime],
    ) -> None:
        self.github = github
        self.owner = owner
        self.clones = clones
        self.container = container
        self.notifier = notifier
        self.pause = pause
        self.clock = clock
        self._jobs: dict[tuple[str, int], ReviewJob] = {}
        self._read_at: datetime | None = None

    # An issue (Worker)

    def run(self, issue: Issue, prompt: str) -> bool:
        repo, number = issue.repo, issue.number
        ref = f"{repo}#{number}"
        # A branch without a pull request: an earlier run pushed, then a
        # write to GitHub failed, or someone started the issue by hand. The
        # owner decides, instead of a run every poll.
        existing = self.github.issue_branch(repo, number)
        if existing is not None:
            block(
                self.github,
                self.notifier,
                issue,
                f"`{existing}` already exists without a pull request. Open one from it, "
                f"or delete the branch and apply `smith` again.",
            )
            return True
        base = self.github.default_branch(repo)
        outcome, commits, run = self._run(repo, number, base, prompt + DELIVERY, head=None)
        try:
            if outcome.quota:
                self.pause.start(self.clock(), ref)
                return False
            reason = _failure(outcome, commits)
            if reason:
                block(self.github, self.notifier, issue, reason)
                return True
            token = self.github.git_token(repo)
            # Named after the first commit, which is also the title (ADR-0074).
            head = branch_name(number, commits[0])
            try:
                sha = self.clones.push(run, token, head)
            except GitError as error:
                log.warning("push refused %s: %s", ref, error)
                block(self.github, self.notifier, issue, _refused(head))
                return True
            body = f"Closes #{number}\n\n" + "\n".join(f"- {subject}" for subject in commits)
            # No feedback can be older than the pull request itself.
            opened_at = self.clock()
            pr = self.github.create_pull_request(repo, head, base, commits[0], body)
            self.github.request_review(repo, pr, self.owner)
            self.github.comment(repo, pr, attempt_comment(sha, 1, opened_at))
            self.github.comment(repo, number, f"smith opened #{pr} for this issue.")
            self.github.remove_label(repo, number, WORKING)
            self.notifier.notify(
                f"{ref}: pull request #{pr} is ready for review: {link(repo, 'pull', pr)}"
            )
            log.info("opened %s#%s for %s", repo, pr, ref)
            return True
        finally:
            self.clones.remove(run)

    # The review queue (ReviewQueue)

    def pending(self) -> list[Job]:
        # Feedback is read from here on: what arrives later is worked by the
        # next run, even while this one lasts.
        self._read_at = self.clock()
        bot = self.github.bot_login()
        prs = [
            pr
            for repo in self.github.repositories()
            for pr in self.github.smith_pull_requests(repo)
        ]
        jobs = pending(prs, bot, self.owner)
        self._jobs = {(job.pr.repo, job.pr.number): job for job in jobs}
        return [Job("review", job.pr.repo, job.pr.number) for job in jobs]

    def review(self, job: Job) -> bool:
        review = self._jobs.get((job.repo, job.number))
        if review is None:
            return False
        pr = review.pr
        number = issue_number(pr.head)
        assert number is not None
        # Logged under the issue of its branch: the quota of an issue adds
        # its review work.
        with about(f"{pr.repo}#{number}", pull_request=f"{pr.repo}#{pr.number}"):
            return self._review(review, number)

    def _review(self, review: ReviewJob, number: int) -> bool:
        pr = review.pr
        ref = f"{pr.repo}#{pr.number}"
        made = attempt_number(pr, self.github.bot_login(), self.owner) - 1
        feedback = review.comments or review.reviews or review.review_comments
        if made >= ATTEMPTS and not feedback:
            # Every push is an attempt, a conflict's included; only the owner's
            # words move a pull request past the third.
            stuck = (
                f"CI is still failing after {ATTEMPTS} attempts: {', '.join(review.failing)}."
                if review.failing
                else f"The merge conflict remains after {ATTEMPTS} attempts."
            )
            self._block_pull_request(
                pr,
                f"{stuck} The pull request stays open; comment on it to have smith try again.",
            )
            return True
        # The issue's text reaches this prompt again: an edit by anyone but
        # the owner since the label stops it, as it stops an issue (ADR-0030).
        reason = change_reason(self.github.issue_events(pr.repo, number), self.owner)
        if reason:
            self._block_pull_request(
                pr, f"{reason} Then comment on this pull request to have smith continue."
            )
            return True
        if BLOCKED in pr.labels:
            # The owner commented after the block: that comment reset the counter.
            self.github.remove_label(pr.repo, pr.number, BLOCKED)
        issue = self.github.issue(pr.repo, number)
        prompt = (
            work_prompt(issue, self.github.comments(pr.repo, number), self.owner)
            + "\n"
            + review_section(review)
            + DELIVERY
        )
        outcome, commits, run = self._run(pr.repo, number, pr.base, prompt, head=pr.head)
        try:
            if outcome.quota:
                self.pause.start(self.clock(), ref)
                return False
            reason = _failure(outcome, commits)
            if reason:
                self._block_pull_request(pr, reason)
                return True
            try:
                sha = self.clones.push(run, self.github.git_token(pr.repo), pr.head)
            except GitError as error:
                log.warning("push refused %s: %s", ref, error)
                self._block_pull_request(pr, _refused(pr.head))
                return True
            self.github.comment(pr.repo, pr.number, attempt_comment(sha, made + 1, self._read_at))
            self.notifier.notify(
                f"{ref}: smith pushed review work: {link(pr.repo, 'pull', pr.number)}"
            )
            return True
        finally:
            self.clones.remove(run)

    # Shared

    def _run(
        self, repo: str, number: int, base: str, prompt: str, head: str | None
    ) -> tuple[Outcome, list[str], Run]:
        token = self.github.git_token(repo)
        # The commits carry the owner as author and committer; the app still
        # pushes and opens the pull request (ADR-0074).
        identity = self.github.identity(repo, self.owner)
        run = self.clones.prepare(repo, number, token, base, identity, head)
        name = f"smith-run-{repo.split('/', 1)[1]}-{number}"
        try:
            outcome = self.container.run(name, run.work, repo.split("/", 1)[1], prompt)
            _log_usage(name, outcome)
            commits = [] if outcome.quota or outcome.status else self.clones.collect(run)
        except (GitError, OSError):
            self.clones.remove(run)
            raise
        return outcome, commits, run

    def _block_pull_request(self, pr: PullRequest, reason: str) -> None:
        self.github.comment(pr.repo, pr.number, f"smith is blocked: {reason}")
        self.notifier.notify(
            f"{pr.repo}#{pr.number} blocked: {reason} {link(pr.repo, 'pull', pr.number)}"
        )
        # Applied again even if present, so the owner's next comment is newer.
        if BLOCKED in pr.labels:
            self.github.remove_label(pr.repo, pr.number, BLOCKED)
        self.github.add_label(pr.repo, pr.number, BLOCKED)
        log.info("blocked %s#%s: %s", pr.repo, pr.number, reason)


def _log_usage(name: str, outcome: Outcome) -> None:
    """The Claude quota a run used, in tokens, under the issue being worked
    (ADR-0033, ADR-0071). Loki adds the runs of an issue up."""
    if outcome.usage is None:
        log.warning("usage of %s unknown", name, extra=fields(event="usage_unknown"))
        return
    log.info(
        "usage of %s: %s tokens",
        name,
        outcome.usage["total"],
        extra=fields(event="usage", **outcome.usage),
    )


def _refused(head: str) -> str:
    """Why a push GitHub refused stops the work: the same run would be refused
    again. Git's own message stays in the journal."""
    return (
        f"GitHub refused the push to `{head}`. The work app cannot change "
        f"`.github/workflows/`, and `{head}` only moves forward."
    )


def _failure(outcome: Outcome, commits: list[str]) -> str | None:
    """Why a finished run produced nothing to push, or None."""
    if outcome.timed_out:
        return "the run reached its 2-hour limit and was stopped."
    if outcome.status != 0:
        return f"the run failed with exit status {outcome.status}."
    if not commits:
        return "the run made no new commit on its branch."
    return None
