"""What the daemon reads from GitHub, already reduced to what the rules use."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Issue:
    repo: str
    number: int
    title: str
    body: str
    labels: frozenset[str]
    created_at: datetime


@dataclass(frozen=True)
class Event:
    """Something that happened to an issue: `labeled` (with its label),
    `renamed` (the title changed) or `edited` (the body changed)."""

    kind: str
    actor: str
    at: datetime
    label: str = ""


@dataclass(frozen=True)
class Comment:
    author: str
    body: str
    at: datetime | None = None
    editor: str | None = None


@dataclass(frozen=True)
class CheckRun:
    name: str
    conclusion: str


@dataclass(frozen=True)
class Review:
    author: str
    body: str
    at: datetime
    editor: str | None = None


@dataclass(frozen=True)
class ReviewComment:
    author: str
    body: str
    path: str
    line: int
    at: datetime
    editor: str | None = None


@dataclass(frozen=True)
class PullRequest:
    repo: str
    number: int
    head: str
    author: str
    created_at: datetime
    mergeable: bool | None
    base: str
    labels: frozenset[str]
    events: tuple[Event, ...] = ()
    comments: tuple[Comment, ...] = ()
    reviews: tuple[Review, ...] = ()
    review_comments: tuple[ReviewComment, ...] = ()
    checks: tuple[CheckRun, ...] = ()
