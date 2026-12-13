"""The deterministic rules of ADR-0030: who applied the label, the three
sections, later edits, and whose comments reach the work prompt. Pure
functions, so a model never decides any of them (ADR-0058)."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from smith_daemon.model import (
    CheckRun,
    Comment,
    Event,
    Issue,
    PullRequest,
    Review,
    ReviewComment,
    SmithPullRequest,
)

LABEL = "smith"
WORKING = "smith:working"
BLOCKED = "smith:blocked"
SECTIONS = ("Goal", "Acceptance criteria", "Out of scope")

# Claude Code's usage-limit messages, matched case-insensitive (S5). An
# assumption until a real limit is seen, so they stay together in one constant;
# transient errors like `overloaded` are never a quota.
QUOTA_PATTERNS = ("usage limit", "limit reached")

# What GitHub writes in an issue form section left empty.
_NO_RESPONSE = "_No response_"
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_CHANGES = {"edited": "edited", "renamed": "renamed"}
_ATTEMPT = re.compile(
    r"^smith pushed [0-9a-f]+: CI attempt \d+ of 3\.(?: Feedback read at (\S+)\.)?$"
)
# The head of smith's work: `<type>/<n>-<slug>` (ADR-0074), or `smith/<n>`
# of earlier releases, whose pull requests are still worked.
_ISSUE_HEAD = re.compile(r"^[a-z]+/(\d+)(?:-[a-z0-9]+(?:-[a-z0-9]+)*)?$")
_CONVENTIONAL = re.compile(r"^(?P<type>[A-Za-z]+)(?:\([^)]*\))?!?:\s*(?P<description>.+)$")
_SLUG_LENGTH = 48


@dataclass(frozen=True)
class Verdict:
    """`accepted`, or why not: `block_reason` blocks the issue and is told to
    the owner; `ignore_reason` leaves it untouched and is only logged."""

    accepted: bool
    block_reason: str | None = None
    ignore_reason: str | None = None


def last_labelled(events: Iterable[Event], label: str) -> Event | None:
    """The last time `label` was applied, or None."""
    applied = [e for e in events if e.kind == "labeled" and e.label == label]
    return max(applied, key=lambda e: e.at, default=None)


def missing_sections(body: str) -> list[str]:
    """The required sections the body lacks or leaves empty, in their order.
    A section is a Markdown heading of any level, matched without case or a
    trailing colon. It ends at the next required section, or at the next heading
    of the same or a higher level: a subheading stays inside it."""
    required = {s.lower() for s in SECTIONS}
    found: dict[str, bool] = {}
    current: tuple[str, int] | None = None
    content: list[str] = []

    def close() -> None:
        if current is not None:
            text = "\n".join(content).strip()
            found[current[0]] = found.get(current[0], False) or text not in ("", _NO_RESPONSE)

    fence = ""
    for line in body.splitlines():
        # A heading inside a code block is text, not a section.
        marker = line.lstrip()[:3]
        if marker in ("```", "~~~") and (not fence or marker == fence):
            fence = "" if fence else marker
            content.append(line)
            continue
        match = None if fence else _HEADING.match(line)
        name = match.group(2).rstrip(":").strip().lower() if match else ""
        level = len(match.group(1)) if match else 0
        if match and (current is None or name in required or level <= current[1]):
            close()
            current, content = (name, level), []
        else:
            content.append(line)
    close()
    return [s for s in SECTIONS if not found.get(s.lower(), False)]


def foreign_change(events: Iterable[Event], owner: str, since: Event) -> Event | None:
    """The first edit or rename by anyone but the owner after `since`, or in
    the same second: GitHub's times have one-second resolution, so a tie
    blocks instead of approving."""
    changes = [e for e in events if e.kind in _CHANGES and e.actor != owner and e.at >= since.at]
    return min(changes, key=lambda e: e.at, default=None)


def change_reason(events: list[Event], owner: str) -> str | None:
    """Why the issue changed since the owner last applied the label, if it
    did: an edit or rename by anyone else replaces the text the owner approved."""
    applied = last_labelled(events, LABEL)
    change = foreign_change(events, owner, applied) if applied else None
    if change is None:
        return None
    return (
        f"@{change.actor} {_CHANGES[change.kind]} the issue after @{owner} applied "
        f"`{LABEL}`. Apply `{LABEL}` again to accept the new text."
    )


def owner_approved(issue: Issue, events: list[Event], owner: str) -> bool:
    """Whether the issue carries `smith`, last applied by the owner, and not
    blocked since. Checked again for the issue in progress: `smith:working`
    alone proves nothing, since smith's own app can apply it."""
    applied = last_labelled(events, LABEL)
    if LABEL not in issue.labels or applied is None or applied.actor != owner:
        return False
    blocked = last_labelled(events, BLOCKED)
    return BLOCKED not in issue.labels or blocked is None or blocked.at < applied.at


def redo_allowed(pull_request: SmithPullRequest, events: list[Event], owner: str) -> bool:
    """Whether the owner closed `pull_request` without merging and applied
    `smith` again after the close (ADR-0080): only then may the issue be
    taken again."""
    if pull_request.state != "closed" or pull_request.closed_by != owner:
        return False
    if pull_request.closed_at is None:
        return False
    applied = last_labelled(events, LABEL)
    return applied is not None and applied.actor == owner and applied.at > pull_request.closed_at


def judge(
    issue: Issue,
    events: list[Event],
    owner: str,
    smith_pull_request: SmithPullRequest | None = None,
) -> Verdict:
    """Whether smith may take `issue`, from its labels, events, body and the
    newest pull request of smith for it (ADR-0080). An open or merged pull
    request, or one closed by anyone but the owner, or closed by the owner
    without `smith` applied again after the close, is not taken again."""
    if smith_pull_request is not None and not redo_allowed(smith_pull_request, events, owner):
        pr = smith_pull_request
        if pr.state == "open":
            reason = f"a pull request of smith for #{issue.number} already exists"
        elif pr.state == "merged":
            reason = f"pull request #{pr.number} of smith for #{issue.number} was merged"
        elif not pr.closed_by:
            reason = (
                f"pull request #{pr.number} of smith for #{issue.number} was closed, "
                f"but who closed it is unknown"
            )
        elif pr.closed_by != owner:
            reason = (
                f"pull request #{pr.number} of smith for #{issue.number} was closed "
                f"by @{pr.closed_by}, not by @{owner}"
            )
        else:
            reason = (
                f"pull request #{pr.number} of smith for #{issue.number} was closed "
                f"by @{owner}; apply `{LABEL}` again to redo it"
            )
        return Verdict(False, ignore_reason=reason)
    applied = last_labelled(events, LABEL)
    if applied is None or applied.actor != owner:
        who = applied.actor if applied else "nobody"
        return Verdict(False, ignore_reason=f"`{LABEL}` was not applied by @{owner} but by {who}")

    if BLOCKED in issue.labels:
        blocked = last_labelled(events, BLOCKED)
        if blocked is not None and blocked.at >= applied.at:
            return Verdict(False, ignore_reason=f"blocked until @{owner} applies `{LABEL}` again")

    reason = change_reason(events, owner)
    if reason is not None:
        return Verdict(False, block_reason=reason)

    missing = missing_sections(issue.body)
    if missing:
        return Verdict(
            False, block_reason=f"The issue is missing these sections: {', '.join(missing)}."
        )
    return Verdict(True)


def owners_words(text: Comment | Review | ReviewComment, owner: str) -> bool:
    """Whether the owner wrote it and nobody else edited it since (S7)."""
    return text.author == owner and (text.editor is None or text.editor == owner)


def owner_comments(comments: Iterable[Comment], owner: str) -> list[Comment]:
    """Only the owner's comments that the owner last edited (S7): anyone
    else's words never reach the model, and an edit by someone else re-opens
    the comment to them."""
    return [c for c in comments if owners_words(c, owner)]


def work_prompt(issue: Issue, comments: Iterable[Comment], owner: str) -> str:
    """The text the work container receives: the issue, approved by the
    owner's label, and the owner's comments. Nobody else's words."""
    parts = [f"# {issue.title}", "", issue.body.strip()]
    for comment in owner_comments(comments, owner):
        parts += ["", f"## Comment from @{owner}", "", comment.body.strip()]
    return "\n".join(parts) + "\n"


# Claude Code prints its usage limit where the run stops: only the last lines
# are read, so a file the run printed earlier cannot pause smith.
QUOTA_TAIL_LINES = 20


def quota_exhausted(output: str) -> bool:
    """Whether the end of the run's output carries a usage-limit message (S5)."""
    tail = "\n".join(output.splitlines()[-QUOTA_TAIL_LINES:]).lower()
    return any(pattern in tail for pattern in QUOTA_PATTERNS)


def issue_number(head: str) -> int | None:
    """The issue a head ref names: `<type>/<n>`, `<type>/<n>-<slug>` or
    `smith/<n>`. None for any other ref."""
    match = _ISSUE_HEAD.match(head)
    return int(match.group(1)) if match else None


def branch_name(number: int, subject: str) -> str:
    """The branch of issue `number` (ADR-0074): `<type>/<n>-<slug>`, from the
    subject of the run's first commit, which is also the pull request's title.
    A subject that is not a Conventional Commit is a `chore`."""
    match = _CONVENTIONAL.match(subject.strip())
    kind = match.group("type").lower() if match else "chore"
    description = match.group("description") if match else subject
    ascii_text = unicodedata.normalize("NFKD", description).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    if len(slug) > _SLUG_LENGTH:
        cut = slug[: _SLUG_LENGTH + 1]
        slug = cut[: cut.rfind("-")] if "-" in cut else slug[:_SLUG_LENGTH]
        slug = slug.strip("-")
    return f"{kind}/{number}-{slug}" if slug else f"{kind}/{number}"


def failing_checks(checks: Iterable[CheckRun]) -> list[str]:
    """The names of the check runs concluded `failure` or `timed_out`, never their output."""
    return [c.name for c in checks if c.conclusion in ("failure", "timed_out")]


def _reset_point(pr: PullRequest, owner: str) -> datetime:
    """The first owner comment or review newer than the last `smith:blocked`,
    or the pull request's creation: the attempt counter starts there."""
    blocked = last_labelled(pr.events, BLOCKED)
    since = blocked.at if blocked is not None else None
    times = [
        c.at
        for c in pr.comments
        if c.author == owner and c.at is not None and (since is None or c.at > since)
    ]
    times += [r.at for r in pr.reviews if r.author == owner and (since is None or r.at > since)]
    return min(times, default=pr.created_at)


def attempt_number(pr: PullRequest, bot: str, owner: str) -> int:
    """The next CI attempt to post: one plus the bot's attempt comments,
    `smith pushed <sha>: CI attempt <k> of 3.`, after the reset point."""
    reset = _reset_point(pr, owner)
    count = sum(
        1
        for c in pr.comments
        if c.author == bot and c.at is not None and c.at > reset and _ATTEMPT.match(c.body)
    )
    return count + 1


def last_push(pr: PullRequest, bot: str) -> datetime:
    """Until when smith has worked the owner's feedback: the time its latest
    attempt comment says the feedback was read, before the run, so feedback
    written during a run is still new; the comment's own time when it says
    none; or the pull request's creation if smith posted none."""
    times = []
    for c in pr.comments:
        match = _ATTEMPT.match(c.body)
        if c.author != bot or c.at is None or not match:
            continue
        read = _read_time(match.group(1))
        times.append(read if read is not None and read <= c.at else c.at)
    return max(times, default=pr.created_at)


def _read_time(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def blocked_on_owner(pr: PullRequest, owner: str) -> bool:
    """Whether `smith:blocked` is applied and no owner comment or review came
    after it: the pull request is not worked until the owner speaks."""
    if BLOCKED not in pr.labels:
        return False
    blocked = last_labelled(pr.events, BLOCKED)
    if blocked is None:
        return True
    newer = [
        c.at for c in pr.comments if c.author == owner and c.at is not None and c.at > blocked.at
    ]
    newer += [r.at for r in pr.reviews if r.author == owner and r.at > blocked.at]
    return not newer


@dataclass(frozen=True)
class ReviewJob:
    """One pull request's pending work: a run handles it all together (D4)."""

    pr: PullRequest
    conflict: bool
    failing: tuple[str, ...]
    comments: tuple[Comment, ...]
    reviews: tuple[Review, ...]
    review_comments: tuple[ReviewComment, ...]


def pending(prs: Iterable[PullRequest], bot: str, owner: str) -> list[ReviewJob]:
    """The review queue (D4): the smith pull requests, oldest first, that have
    work: a merge conflict, red CI on the head, or owner feedback newer than
    the last push. A `mergeable` of None is unknown, skipped this poll."""
    jobs: list[ReviewJob] = []
    for pr in sorted(prs, key=lambda p: p.created_at):
        if pr.author != bot or issue_number(pr.head) is None:
            continue
        if pr.mergeable is None or blocked_on_owner(pr, owner):
            continue
        pushed_at = last_push(pr, bot)
        comments = tuple(
            c for c in owner_comments(pr.comments, owner) if c.at is not None and c.at > pushed_at
        )
        reviews = tuple(
            r for r in pr.reviews if owners_words(r, owner) and r.body.strip() and r.at > pushed_at
        )
        review_comments = tuple(
            c for c in pr.review_comments if owners_words(c, owner) and c.at > pushed_at
        )
        conflict = pr.mergeable is False
        failing = tuple(failing_checks(pr.checks))
        if not (conflict or failing or comments or reviews or review_comments):
            continue
        jobs.append(ReviewJob(pr, conflict, failing, comments, reviews, review_comments))
    return jobs


def review_section(job: ReviewJob) -> str:
    """The `## Review work` section of a review prompt: the conflict, the
    failing check names (never their output), and the owner's feedback."""
    parts = ["## Review work", ""]
    if job.conflict:
        parts.append(f"- Merge `origin/{job.pr.base}` and resolve the conflict.")
    if job.failing:
        parts.append(f"- CI is failing: {', '.join(job.failing)}.")
    for c in job.comments:
        parts.append(f"- Feedback from @{c.author}: {c.body}")
    for r in job.reviews:
        parts.append(f"- Review from @{r.author}: {r.body}")
    for c in job.review_comments:
        parts.append(f"- Feedback from @{c.author} at {c.path}:{c.line}: {c.body}")
    return "\n".join(parts) + "\n"
