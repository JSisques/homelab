"""Probes of the independent verifier of #152, by spec item (S3-S8)."""

import base64
import json
import logging
from email.message import Message
from io import BytesIO
from urllib.error import HTTPError, URLError

import pytest
from conftest import BOT, COMPLETE_BODY, OWNER, STRANGER, EmptyReviewQueue, at

from smith_daemon.daemon import Daemon, LogNotifier
from smith_daemon.github import GitHub, GitHubError
from smith_daemon.model import Comment, Event, Issue
from smith_daemon.rules import judge, missing_sections, work_prompt


class Rec:
    def __init__(self):
        self.runs = []

    def run(self, issue, prompt):
        self.runs.append((issue, prompt))
        return False


def daemon(gh, w=None):
    return Daemon(gh, OWNER, w or Rec(), EmptyReviewQueue(), LogNotifier())


# --- S3 ---------------------------------------------------------------
def test_s3_working_label_without_owner_smith_is_not_taken(github):
    # Someone (or the app itself, ADR-0030 line 89) applies smith:working to an
    # issue the owner never labelled smith.
    github.add_issue(7, labelled_by=STRANGER, labels=("smith:working",))
    github.add_event("JSisques/skills", 7, Event("labeled", STRANGER, at(2), "smith:working"))
    w = Rec()
    daemon(github, w).run_once()
    assert w.runs == [], "issue taken although the owner never applied smith"


def test_s3_working_label_only_no_smith_at_all(github):
    github.add_issue(8, labelled_by=BOT, labels=("smith:working",))
    w = Rec()
    daemon(github, w).run_once()
    assert w.runs == []


def test_s3_last_application_wins_owner_after_stranger():
    ev = [Event("labeled", STRANGER, at(1), "smith"), Event("labeled", OWNER, at(2), "smith")]
    i = Issue("r/x", 1, "t", COMPLETE_BODY, frozenset({"smith"}), at(0))
    assert judge(i, ev, OWNER).accepted


def test_s3_bot_reapplies_after_owner_ignored():
    ev = [Event("labeled", OWNER, at(1), "smith"), Event("labeled", BOT, at(2), "smith")]
    i = Issue("r/x", 1, "t", COMPLETE_BODY, frozenset({"smith"}), at(0))
    assert not judge(i, ev, OWNER).accepted


# --- S4 ---------------------------------------------------------------
FORM = "### Goal\n\n_No response_\n\n### Acceptance criteria\n\n- a\n\n### Out of scope\n\nz\n"


@pytest.mark.parametrize(
    "body,missing",
    [
        (FORM, ["Goal"]),
        (COMPLETE_BODY.replace("\n", "\r\n"), []),
        (
            "**Goal**\nx\n**Acceptance criteria**\ny\n**Out of scope**\nz\n",
            ["Goal", "Acceptance criteria", "Out of scope"],
        ),
        ("## Goal:  \nx\n## acceptance CRITERIA\ny\n# Out of scope ##\nz\n", []),
        ("### Goal\nx\n### Notes\nn\n### Acceptance criteria\ny\n### Out of scope\nz\n", []),
        ("### Goal\n### Acceptance criteria\ny\n### Out of scope\nz\n", ["Goal"]),
        ("", ["Goal", "Acceptance criteria", "Out of scope"]),
    ],
)
def test_s4_sections(body, missing):
    assert missing_sections(body) == missing


def test_s4_block_message_exact(github):
    github.add_issue(3, body="### Goal\nx\n")
    daemon(github).run_once()
    assert (
        "comment",
        "JSisques/skills",
        3,
        "smith is blocked: The issue is missing these sections: Acceptance criteria, Out of scope.",
    ) in github.writes


def test_s4_sections_inside_a_code_fence_do_not_count():
    body = "```\n### Goal\nx\n### Acceptance criteria\ny\n### Out of scope\nz\n```\n"
    assert missing_sections(body) == ["Goal", "Acceptance criteria", "Out of scope"]
    tilde = "~~~\n### Goal\nx\n~~~\n### Acceptance criteria\ny\n### Out of scope\nz\n"
    assert missing_sections(tilde) == ["Goal"]


# --- S5 ---------------------------------------------------------------
def test_s5_blocked_once_then_reapply(github):
    github.add_issue(4)
    github.add_event("JSisques/skills", 4, Event("edited", STRANGER, at(2)))
    d = daemon(github)
    d.run_once()
    d.run_once()
    d.run_once()
    comments = [w for w in github.writes if w[0] == "comment"]
    assert len(comments) == 1
    # Owner re-applies smith (remove + add -> new labeled event).
    github.add_event("JSisques/skills", 4, Event("labeled", OWNER, at(5000), "smith"))
    w = Rec()
    daemon(github, w).run_once()
    assert len(w.runs) == 1 and "smith:blocked" not in github.issues[("JSisques/skills", 4)].labels


def test_s5_rename_by_stranger_while_working(github):
    github.add_issue(5)
    w = Rec()
    d = daemon(github, w)
    d.run_once()
    github.add_event("JSisques/skills", 5, Event("renamed", STRANGER, at(9000)))
    d.run_once()
    labels = github.issues[("JSisques/skills", 5)].labels
    assert "smith:working" not in labels and "smith:blocked" in labels and len(w.runs) == 1


def test_s5_owner_edit_ok(github):
    github.add_issue(6)
    github.add_event("JSisques/skills", 6, Event("edited", OWNER, at(3)))
    w = Rec()
    daemon(github, w).run_once()
    assert len(w.runs) == 1


# --- S6 ---------------------------------------------------------------
def test_s6_prompt_has_no_foreign_comment():
    i = Issue("r/x", 1, "T", "B", frozenset(), at(0))
    p = work_prompt(
        i,
        [
            Comment(STRANGER, "EVIL"),
            Comment(BOT, "BOTTXT"),
            Comment(OWNER, "ok"),
            Comment(OWNER.lower(), "CASE"),
        ],
        OWNER,
    )
    assert "EVIL" not in p and "BOTTXT" not in p and "ok" in p and "CASE" not in p


# --- S7 ---------------------------------------------------------------
def test_s7_oldest_across_repos(github):
    github.repos = ["JSisques/a", "JSisques/b"]
    github.add_issue(1, repo="JSisques/a", created_at=5)
    github.add_issue(2, repo="JSisques/b", created_at=1)
    w = Rec()
    daemon(github, w).run_once()
    assert (w.runs[0][0].repo, w.runs[0][0].number) == ("JSisques/b", 2)
    w2 = Rec()
    daemon(github, w2).run_once()  # keeps the current one
    assert w2.runs[0][0].number == 2
    assert sum(1 for x in github.writes if x[0] == "add_label" and x[3] == "smith:working") == 1


# --- S8 / github.py ----------------------------------------------------
class Resp:
    def __init__(self, status, payload, headers=None):
        self.status, self._raw = (
            status,
            (json.dumps(payload).encode() if payload is not None else b""),
        )
        self.headers = headers or {}

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def make(routes, seen):
    def urlopen(req, timeout):
        seen.append(req)
        r = routes(req)
        if isinstance(r, Exception):
            raise r
        return r

    return urlopen


def gh_with(routes, seen, clock=lambda: 1_000_000.0):
    return GitHub(
        "Iv23abc",
        lambda d: b"sig",
        api_url="https://api.test",
        urlopen=make(routes, seen),
        clock=clock,
    )


def base_routes(extra):
    def r(req):
        u = req.full_url
        if u.endswith("/app/installations?per_page=100"):
            return Resp(200, [{"id": 9}])
        if "/access_tokens" in u:
            return Resp(201, {"token": "ghs_SECRET", "expires_at": "2099-01-01T00:00:00Z"})
        if "/installation/repositories" in u:
            return Resp(200, {"repositories": [{"full_name": "o/r"}]})
        return extra(req)

    return r


def test_jwt_claims():
    seen = []
    g = gh_with(base_routes(lambda q: Resp(200, [])), seen)
    g.repositories()
    jwt = seen[0].headers["Authorization"].split(" ")[1]
    claims = json.loads(base64.urlsafe_b64decode(jwt.split(".")[1] + "=="))
    assert (
        claims["iss"] == "Iv23abc"
        and claims["exp"] - 1_000_000 <= 600
        and claims["iat"] <= 1_000_000
    )
    assert claims["exp"] - claims["iat"] <= 600


def test_token_cached_and_never_logged(caplog):
    caplog.set_level(logging.INFO)
    seen = []
    g = gh_with(base_routes(lambda q: Resp(200, [])), seen)
    g.repositories()
    g.labelled_issues("o/r", "smith:working")
    g.repositories()
    assert sum("/access_tokens" in s.full_url for s in seen) == 1
    assert "ghs_SECRET" not in caplog.text and "Iv23abc" not in caplog.text.replace("x", "")
    q = [s.full_url for s in seen if "/issues?" in s.full_url][0]
    assert "labels=smith%3Aworking&" in q


@pytest.mark.parametrize(
    "exc",
    [
        URLError("proxy down"),
        TimeoutError("timed out"),
        HTTPError("https://api.test/x", 500, "boom", Message(), BytesIO(b"")),
    ],
)
def test_s8_failures_logged(exc, caplog):
    caplog.set_level(logging.INFO)
    g = gh_with(base_routes(lambda q: exc), [])
    g.repositories()
    with pytest.raises(GitHubError):
        g.remove_label("o/r", 1, "smith:blocked")
    assert "github attempt DELETE /repos/o/r/issues/1/labels/smith%3Ablocked" in caplog.text
    assert "github failed DELETE /repos/o/r/issues/1/labels/smith%3Ablocked" in caplog.text
    assert "ghs_SECRET" not in caplog.text


def test_pagination_link_prev_then_next():
    def extra(req):
        u = req.full_url
        if "page=2" in u:
            return Resp(200, [{"number": 2, "labels": [], "created_at": "2026-12-01T00:00:00Z"}])
        return Resp(
            200,
            [{"number": 1, "labels": [], "created_at": "2026-12-01T00:00:00Z"}],
            {
                "Link": (
                    '<https://api.test/x?page=0>; rel="prev", '
                    '<https://api.test/repos/o/r/issues?page=2>; rel="next", '
                    '<https://api.test/x?page=9>; rel="last"'
                )
            },
        )

    g = gh_with(base_routes(extra), [])
    assert [i.number for i in g.labelled_issues("o/r", "smith")] == [1, 2]


def test_graphql_errors_and_null_repository():
    def extra(req):
        if req.full_url.endswith("/graphql"):
            return Resp(200, {"data": {"repository": None}, "errors": [{"message": "x"}]})
        return Resp(200, [])

    g = gh_with(base_routes(extra), [])
    g.repositories()
    with pytest.raises(GitHubError):
        g.issue_events("o/r", 1)


def test_a_response_that_is_not_json_is_a_github_error():
    def extra(req):
        class R(Resp):
            def read(self):
                return b"<html>proxy error</html>"

        return R(200, None)

    g = gh_with(base_routes(extra), [])
    g.repositories()
    with pytest.raises(GitHubError):
        g.comments("o/r", 1)
