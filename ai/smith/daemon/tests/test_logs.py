"""smith's log lines (#154, S3, AC3): one JSON object per line, with the
issue being worked, so Loki finds every action and the quota of an issue."""

import io
import json
import logging

import pytest

from smith_daemon.logs import JsonFormatter, about, fields


@pytest.fixture
def lines():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("smith_daemon.test_logs")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    def read() -> list[dict]:
        return [json.loads(line) for line in stream.getvalue().splitlines()]

    yield logger, read
    logger.removeHandler(handler)


def test_a_line_is_one_json_object_with_its_level_and_message(lines):
    logger, read = lines
    logger.info("taken %s", "JSisques/skills#1")
    assert read() == [{"level": "INFO", "msg": "taken JSisques/skills#1"}]


def test_a_line_written_while_an_issue_is_worked_names_it(lines):
    logger, read = lines
    with about("JSisques/skills#7"):
        logger.info("github attempt POST /x", extra=fields(event="github_attempt", method="POST"))
    logger.info("idle")
    first, second = read()
    assert first["issue"] == "JSisques/skills#7"
    assert first["event"] == "github_attempt" and first["method"] == "POST"
    assert "issue" not in second


def test_a_field_never_replaces_the_level_the_message_or_the_issue(lines):
    logger, read = lines
    with about("JSisques/skills#7"):
        logger.info("real", extra=fields(level="ERROR", msg="fake", issue="JSisques/other#1"))
    (line,) = read()
    assert (line["level"], line["msg"], line["issue"]) == ("INFO", "real", "JSisques/skills#7")


def test_a_message_with_line_breaks_stays_on_one_line(lines):
    logger, read = lines
    logger.info("run output n: %s", 'a\n{"level": "ERROR"}')
    (line,) = read()
    assert line["msg"] == 'run output n: a\n{"level": "ERROR"}'


def test_an_exception_is_kept_with_its_trace(lines):
    logger, read = lines
    try:
        raise ValueError("boom")
    except ValueError:
        logger.exception("cycle failed")
    (line,) = read()
    assert line["level"] == "ERROR" and "ValueError: boom" in line["exc"]
