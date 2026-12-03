"""smith's log lines (ADR-0071): one JSON object per line on stderr, which
systemd sends to the journal and Grafana Alloy to Loki.

Every line has `level` and `msg`. While the daemon works on an issue, or on
the pull request of the branch that names it, it also has `issue`
(`owner/repo#n`), so one LogQL query finds every action and the quota of an
issue: `{unit="smith-daemon.service"} | json | issue="JSisques/homelab#154"`.
"""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_context: ContextVar[dict[str, str] | None] = ContextVar("smith_daemon_context", default=None)


@contextmanager
def about(issue: str, pull_request: str | None = None) -> Iterator[None]:
    """Names the issue, and the pull request, on every line logged inside."""
    context = {"issue": issue}
    if pull_request is not None:
        context["pull_request"] = pull_request
    token = _context.set(context)
    try:
        yield
    finally:
        _context.reset(token)


def fields(**values: object) -> dict[str, dict[str, object]]:
    """Fields of a line, passed as `extra=fields(event="usage", ...)`."""
    return {"fields": values}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # The fields first: none of them can replace the level, the message
        # or the issue.
        entry: dict[str, object] = dict(getattr(record, "fields", {}))
        entry["level"] = record.levelname
        entry["msg"] = record.getMessage()
        for key in ("issue", "pull_request"):
            entry.pop(key, None)
        entry.update(_context.get() or {})
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)
