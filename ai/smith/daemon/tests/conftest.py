"""A fake GitHub for the daemon's tests: issues, their events and comments,
and a record of every label and comment the daemon writes."""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta

import pytest

from smith_daemon.model import Comment, Event, Issue, SmithPullRequest

OWNER = "JSisques"
STRANGER = "mallory"
BOT = "jsisques-smith[bot]"
START = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

COMPLETE_BODY = """### Goal

Add a greeting.

### Acceptance criteria

- [ ] The page says hello

### Out of scope

Everything else.
"""


def at(minutes: int) -> datetime:
    return START + timedelta(minutes=minutes)


@dataclass
class FakeGitHub:
    issues: dict[tuple[str, int], Issue] = field(default_factory=dict)
    events: dict[tuple[str, int], list[Event]] = field(default_factory=dict)
    comments_of: dict[tuple[str, int], list[Comment]] = field(default_factory=dict)
    repos: list[str] = field(default_factory=lambda: ["JSisques/skills"])
    writes: list[tuple] = field(default_factory=list)
    clock: int = 1000
    # (repo, issue number) of the issues with a `smith/<n>` pull request.
    smith_pull_requests_of: set[tuple[str, int]] = field(default_factory=set)
    # Explicit newest pull requests of smith, by (repo, issue number).
    pull_request_of: dict[tuple[str, int], SmithPullRequest] = field(default_factory=dict)

    def smith_pull_request(self, repo: str, number: int) -> SmithPullRequest | None:
        explicit = self.pull_request_of.get((repo, number))
        if explicit is not None:
            return explicit
        if (repo, number) in self.smith_pull_requests_of:
            return SmithPullRequest(number=0, head=f"smith/{number}", state="open")
        return None

    def add_issue(
        self,
        number: int,
        *,
        repo: str = "JSisques/skills",
        body: str = COMPLETE_BODY,
        labelled_by: str = OWNER,
        labelled_at: int = 1,
        created_at: int = 0,
        labels: tuple[str, ...] = (),
    ) -> Issue:
        issue = Issue(
            repo=repo,
            number=number,
            title=f"Issue {number}",
            body=body,
            labels=frozenset({"smith", *labels}),
            created_at=at(created_at),
        )
        self.issues[(repo, number)] = issue
        self.events[(repo, number)] = [
            Event(kind="labeled", actor=labelled_by, at=at(labelled_at), label="smith")
        ]
        return issue

    def add_event(self, repo: str, number: int, event: Event) -> None:
        self.events[(repo, number)].append(event)

    def repositories(self) -> list[str]:
        return list(self.repos)

    def labelled_issues(self, repo: str, label: str) -> list[Issue]:
        found = [i for (r, _), i in self.issues.items() if r == repo and label in i.labels]
        return sorted(found, key=lambda i: i.created_at)

    def issue_events(self, repo: str, number: int) -> list[Event]:
        return list(self.events[(repo, number)])

    def comments(self, repo: str, number: int) -> list[Comment]:
        return list(self.comments_of.get((repo, number), []))

    def _relabel(self, repo: str, number: int, labels: frozenset[str]) -> None:
        self.issues[(repo, number)] = replace(self.issues[(repo, number)], labels=labels)

    def add_label(self, repo: str, number: int, label: str) -> None:
        self.writes.append(("add_label", repo, number, label))
        issue = self.issues[(repo, number)]
        self._relabel(repo, number, issue.labels | {label})
        self.clock += 1
        self.events[(repo, number)].append(
            Event(kind="labeled", actor=BOT, at=at(self.clock), label=label)
        )

    def remove_label(self, repo: str, number: int, label: str) -> None:
        self.writes.append(("remove_label", repo, number, label))
        issue = self.issues[(repo, number)]
        self._relabel(repo, number, issue.labels - {label})

    def comment(self, repo: str, number: int, body: str) -> None:
        self.writes.append(("comment", repo, number, body))


class EmptyReviewQueue:
    """A review queue with no work, for tests of the issue path."""

    def pending(self) -> list:
        return []

    def review(self, job) -> bool:
        return False


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()
