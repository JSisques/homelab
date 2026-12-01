"""The deterministic rules of ADR-0030: who applied the label, the three
sections, later edits, and whose comments reach the work prompt. Pure
functions, so a model never decides any of them (ADR-0058)."""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from smith_daemon.model import Comment, Event, Issue

LABEL = "smith"
WORKING = "smith:working"
BLOCKED = "smith:blocked"
SECTIONS = ("Goal", "Acceptance criteria", "Out of scope")

# What GitHub writes in an issue form section left empty.
_NO_RESPONSE = "_No response_"
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_CHANGES = {"edited": "edited", "renamed": "renamed"}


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


def judge(issue: Issue, events: list[Event], owner: str) -> Verdict:
    """Whether smith may take `issue`, from its labels, events and body."""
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


def owner_comments(comments: Iterable[Comment], owner: str) -> list[Comment]:
    """Only the owner's comments: anyone else's never reach the model."""
    return [c for c in comments if c.author == owner]


def work_prompt(issue: Issue, comments: Iterable[Comment], owner: str) -> str:
    """The text the work container receives: the issue, approved by the
    owner's label, and the owner's comments. Nobody else's words."""
    parts = [f"# {issue.title}", "", issue.body.strip()]
    for comment in owner_comments(comments, owner):
        parts += ["", f"## Comment from @{owner}", "", comment.body.strip()]
    return "\n".join(parts) + "\n"
