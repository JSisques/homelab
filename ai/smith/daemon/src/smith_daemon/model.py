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
