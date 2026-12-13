"""The GitHub client against a fake API: the App's authentication, the
mapping of GitHub's answers, and the log of every request it attempts."""

import base64
import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.error import HTTPError

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from smith_daemon.github import GitHub, GitHubError, rsa_signer

CLIENT_ID = "Iv23libDuy8tPAEXmGXi"


@dataclass
class Response:
    payload: object
    status: int = 200
    link: str = ""

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()

    @property
    def headers(self) -> dict[str, str]:
        return {"Link": self.link} if self.link else {}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@dataclass
class FakeAPI:
    routes: dict[tuple[str, str], object] = field(default_factory=dict)
    seen: list[tuple[str, str, dict, object]] = field(default_factory=list)

    def __call__(self, request, timeout):
        path = request.full_url.removeprefix("https://api.github.com")
        body = json.loads(request.data) if request.data else None
        self.seen.append((request.get_method(), path, dict(request.header_items()), body))
        answer = self.routes.get((request.get_method(), path))
        if answer is None:
            raise HTTPError(request.full_url, 404, "Not Found", {}, None)
        return answer if isinstance(answer, Response) else Response(answer)


def installed(api: FakeAPI) -> FakeAPI:
    api.routes[("GET", "/app/installations?per_page=100")] = [{"id": 11}]
    api.routes[("POST", "/app/installations/11/access_tokens")] = {
        "token": "ghs_installation",
        "expires_at": "2099-01-01T00:00:00Z",
    }
    api.routes[("GET", "/installation/repositories?per_page=100")] = {
        "repositories": [{"full_name": "JSisques/skills"}]
    }
    return api


def client(api: FakeAPI) -> GitHub:
    return GitHub(client_id=CLIENT_ID, sign=lambda data: b"signature", urlopen=api)


def test_the_app_signs_a_jwt_with_its_private_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    sign = rsa_signer(base64.b64encode(pem).decode())
    api = installed(FakeAPI())
    GitHub(client_id=CLIENT_ID, sign=sign, urlopen=api).repositories()

    jwt = api.seen[0][2]["Authorization"].removeprefix("Bearer ")
    header, payload, signature = jwt.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    assert claims["iss"] == CLIENT_ID
    assert claims["exp"] - claims["iat"] <= 600
    key.public_key().verify(
        base64.urlsafe_b64decode(signature + "=="),
        f"{header}.{payload}".encode(),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )


def test_a_private_key_that_is_not_base64_pem_is_refused():
    with pytest.raises(ValueError, match="base64"):
        rsa_signer("not a key")


def test_the_installations_are_the_allowlist():
    api = installed(FakeAPI())
    assert client(api).repositories() == ["JSisques/skills"]
    token_header = api.seen[-1][2]["Authorization"]
    assert token_header == "token ghs_installation"


def test_the_installation_token_is_reused_until_it_expires():
    api = installed(FakeAPI())
    github = client(api)
    github.repositories()
    github.repositories()
    posts = [s for s in api.seen if s[0] == "POST"]
    assert len(posts) == 1


def test_a_new_installation_token_is_asked_for_before_it_expires():
    api = installed(FakeAPI())
    api.routes[("POST", "/app/installations/11/access_tokens")] = {
        "token": "ghs_installation",
        "expires_at": "2026-12-01T10:00:00Z",
    }
    now = [datetime(2026, 12, 1, 9, 0, tzinfo=UTC).timestamp()]
    github = GitHub(client_id=CLIENT_ID, sign=lambda d: b"s", urlopen=api, clock=lambda: now[0])
    github.repositories()
    now[0] += 54 * 60  # 6 minutes before it expires: still used
    github.repositories()
    now[0] += 2 * 60  # 4 minutes before: a new one
    github.repositories()
    assert len([s for s in api.seen if s[0] == "POST"]) == 2


def test_every_request_it_attempts_is_logged(caplog):
    caplog.set_level(logging.INFO, logger="smith_daemon")
    api = installed(FakeAPI())
    api.routes[("POST", "/repos/JSisques/skills/issues/7/labels")] = [{"name": "smith:working"}]
    github = client(api)
    github.add_label("JSisques/skills", 7, "smith:working")
    with pytest.raises(GitHubError):
        github.remove_label("JSisques/skills", 7, "smith:blocked")

    lines = [r.getMessage() for r in caplog.records]
    assert "github attempt POST /repos/JSisques/skills/issues/7/labels" in lines
    assert "github done POST /repos/JSisques/skills/issues/7/labels status=200" in lines
    assert "github attempt DELETE /repos/JSisques/skills/issues/7/labels/smith%3Ablocked" in lines
    assert any(
        line.startswith("github failed DELETE /repos/JSisques/skills/issues/7/labels/smith%3A")
        and "404" in line
        for line in lines
    )
    assert all("ghs_installation" not in line for line in lines)


def test_labelled_issues_skip_pull_requests_and_follow_pages():
    api = installed(FakeAPI())
    first = (
        "/repos/JSisques/skills/issues?labels=smith"
        "&state=open&sort=created&direction=asc&per_page=100"
    )
    api.routes[("GET", first)] = Response(
        [
            {
                "number": 1,
                "title": "One",
                "body": None,
                "labels": [{"name": "smith"}],
                "created_at": "2026-12-01T09:00:00Z",
            },
            {"number": 2, "pull_request": {}, "labels": [], "created_at": "2026-12-01T09:00:00Z"},
        ],
        link='<https://api.github.com/repositories/9/issues?page=2>; rel="next"',
    )
    api.routes[("GET", "/repositories/9/issues?page=2")] = [
        {
            "number": 3,
            "title": "Three",
            "body": "x",
            "labels": [{"name": "smith"}, {"name": "smith:working"}],
            "created_at": "2026-12-01T10:00:00Z",
        }
    ]
    issues = client(api).labelled_issues("JSisques/skills", "smith")
    assert [(i.number, i.body, sorted(i.labels)) for i in issues] == [
        (1, "", ["smith"]),
        (3, "x", ["smith", "smith:working"]),
    ]


def test_issue_events_join_the_timeline_and_the_body_edits():
    api = installed(FakeAPI())
    api.routes[("GET", "/repos/JSisques/skills/issues/7/timeline?per_page=100")] = [
        {
            "event": "labeled",
            "actor": {"login": "JSisques"},
            "created_at": "2026-12-01T09:01:00Z",
            "label": {"name": "smith"},
        },
        {"event": "renamed", "actor": {"login": "mallory"}, "created_at": "2026-12-01T09:02:00Z"},
        {"event": "commented", "actor": {"login": "mallory"}, "created_at": "2026-12-01T09:03:00Z"},
    ]
    api.routes[("POST", "/graphql")] = {
        "data": {
            "repository": {
                "issue": {
                    "userContentEdits": {
                        "nodes": [
                            {"editedAt": "2026-12-01T09:04:00Z", "editor": {"login": "mallory"}},
                            {"editedAt": "2026-12-01T09:05:00Z", "editor": None},
                        ]
                    }
                }
            }
        }
    }
    events = client(api).issue_events("JSisques/skills", 7)
    assert [(e.kind, e.actor, e.label, e.at.minute) for e in events] == [
        ("labeled", "JSisques", "smith", 1),
        ("renamed", "mallory", "", 2),
        ("edited", "mallory", "", 4),
        ("edited", "ghost", "", 5),
    ]
    query = [s for s in api.seen if s[1] == "/graphql"][0][3]
    assert query["variables"] == {"owner": "JSisques", "name": "skills", "number": 7}


def test_comments_keep_their_author_and_last_editor():
    api = installed(FakeAPI())
    api.routes[("POST", "/graphql")] = {
        "data": {
            "repository": {
                "issueOrPullRequest": {
                    "comments": {
                        "nodes": [
                            {
                                "author": {"login": "JSisques"},
                                "body": "hi",
                                "createdAt": "2026-12-01T09:01:00Z",
                                "editor": {"login": "mallory"},
                            },
                            {
                                "author": None,
                                "body": "old",
                                "createdAt": "2026-12-01T09:02:00Z",
                                "editor": None,
                            },
                        ]
                    }
                }
            }
        }
    }
    comments = client(api).comments("JSisques/skills", 7)
    assert [(c.author, c.body, c.editor) for c in comments] == [
        ("JSisques", "hi", "mallory"),
        ("ghost", "old", None),
    ]
    assert api.seen[-1][3]["variables"]["number"] == 7


def test_an_app_author_from_graphql_gets_its_bot_suffix():
    # GraphQL writes an app's login without the `[bot]` REST adds, so smith
    # would not know its own attempt comments.
    api = installed(FakeAPI())
    api.routes[("POST", "/graphql")] = {
        "data": {
            "repository": {
                "issueOrPullRequest": {
                    "comments": {
                        "nodes": [
                            {
                                "author": {"login": "jsisques-smith", "__typename": "Bot"},
                                "body": "smith pushed abc: CI attempt 1 of 3.",
                                "createdAt": "2026-12-01T09:01:00Z",
                                "editor": None,
                            },
                            {
                                "author": {"login": "JSisques", "__typename": "User"},
                                "body": "ok",
                                "createdAt": "2026-12-01T09:02:00Z",
                                "editor": {"login": "jsisques-smith", "__typename": "Bot"},
                            },
                        ]
                    }
                }
            }
        }
    }
    comments = client(api).comments("JSisques/skills", 9)
    assert [(c.author, c.editor) for c in comments] == [
        ("jsisques-smith[bot]", None),
        ("JSisques", "jsisques-smith[bot]"),
    ]
    assert "__typename" in api.seen[-1][3]["query"]


def test_smith_pull_requests_carry_what_the_review_queue_reads():
    api = installed(FakeAPI())
    repo = "/repos/JSisques/skills"
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    api.routes[("GET", f"{repo}/pulls?state=open&per_page=100")] = [
        {"number": 9, "head": {"ref": "smith/7"}, "user": {"login": "jsisques-smith[bot]"}},
        {"number": 10, "head": {"ref": "feature"}, "user": {"login": "jsisques-smith[bot]"}},
        {"number": 11, "head": {"ref": "feat/8-mine"}, "user": {"login": "JSisques"}},
    ]
    api.routes[("GET", f"{repo}/pulls/9")] = {
        "head": {"ref": "smith/7", "sha": "abc"},
        "base": {"ref": "main"},
        "user": {"login": "jsisques-smith[bot]"},
        "created_at": "2026-12-01T09:00:00Z",
        "mergeable": False,
        "labels": [{"name": "smith:blocked"}],
    }
    api.routes[("GET", f"{repo}/issues/9/timeline?per_page=100")] = [
        {
            "event": "labeled",
            "actor": {"login": "jsisques-smith[bot]"},
            "created_at": "2026-12-01T09:05:00Z",
            "label": {"name": "smith:blocked"},
        }
    ]
    api.routes[("GET", f"{repo}/commits/abc/check-runs?per_page=100")] = {
        "check_runs": [{"name": "python", "conclusion": "failure"}, {"name": "lint"}]
    }
    api.routes[("POST", "/graphql")] = {
        "data": {
            "repository": {
                "issueOrPullRequest": {
                    "comments": {"nodes": []},
                    "reviews": {
                        "nodes": [
                            {
                                "author": {"login": "JSisques"},
                                "body": "Needs work.",
                                "submittedAt": "2026-12-01T09:06:00Z",
                                "editor": None,
                                "comments": {
                                    "nodes": [
                                        {
                                            "author": {"login": "JSisques"},
                                            "body": "Off by one.",
                                            "createdAt": "2026-12-01T09:06:00Z",
                                            "editor": None,
                                            "path": "a.py",
                                            "line": None,
                                            "originalLine": 3,
                                        }
                                    ]
                                },
                            }
                        ]
                    },
                }
            }
        }
    }
    [pr] = client(api).smith_pull_requests("JSisques/skills")
    assert (pr.number, pr.head, pr.base, pr.mergeable) == (9, "smith/7", "main", False)
    assert pr.labels == frozenset({"smith:blocked"})
    assert [(e.label, e.actor) for e in pr.events] == [("smith:blocked", "jsisques-smith[bot]")]
    assert [(c.name, c.conclusion) for c in pr.checks] == [("python", "failure"), ("lint", "")]
    assert [r.body for r in pr.reviews] == ["Needs work."]
    assert [(c.path, c.line, c.body) for c in pr.review_comments] == [("a.py", 3, "Off by one.")]


def test_an_issue_without_a_pull_request_of_smith_has_none():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    api.routes[("GET", "/repos/JSisques/skills/pulls?state=all&per_page=100")] = [
        {
            "number": 3,
            "state": "open",
            "head": {"ref": "feat/8-mine"},
            "user": {"login": "JSisques"},
        },
        {
            "number": 4,
            "state": "open",
            "head": {"ref": "feat/9-theirs"},
            "user": {"login": "jsisques-smith[bot]"},
        },
    ]
    github = client(api)
    assert github.smith_pull_request("JSisques/skills", 8) is None, "the owner's own"
    assert github.smith_pull_request("JSisques/skills", 7) is None


def test_the_newest_pull_request_of_smith_for_an_issue_is_the_one_that_counts():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    repo = "/repos/JSisques/skills"
    api.routes[("GET", f"{repo}/pulls?state=all&per_page=100")] = [
        {
            "number": 4,
            "state": "closed",
            "head": {"ref": "feat/7-old"},
            "user": {"login": "jsisques-smith[bot]"},
        },
        {
            "number": 5,
            "state": "closed",
            "head": {"ref": "feat/7-new"},
            "user": {"login": "jsisques-smith[bot]"},
        },
        {
            "number": 6,
            "state": "open",
            "head": {"ref": "feat/7-mine"},
            "user": {"login": "JSisques"},
        },
        {
            "number": 9,
            "state": "open",
            "head": {"ref": "feat/8-theirs"},
            "user": {"login": "jsisques-smith[bot]"},
        },
    ]
    api.routes[("GET", f"{repo}/issues/5/timeline?per_page=100")] = [
        {"event": "closed", "actor": {"login": "JSisques"}, "created_at": "2026-12-01T09:00:00Z"},
    ]
    pr = client(api).smith_pull_request("JSisques/skills", 7)
    assert (pr.number, pr.head, pr.state, pr.closed_by) == (5, "feat/7-new", "closed", "JSisques")


def test_an_open_pull_request_of_smith_is_open():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    api.routes[("GET", "/repos/JSisques/skills/pulls?state=all&per_page=100")] = [
        {
            "number": 7,
            "state": "open",
            "head": {"ref": "feat/7-live"},
            "user": {"login": "jsisques-smith[bot]"},
        },
    ]
    pr = client(api).smith_pull_request("JSisques/skills", 7)
    assert (pr.number, pr.state, pr.closed_by, pr.closed_at) == (7, "open", "", None)
    assert not [s for s in api.seen if "timeline" in s[1]], "no timeline read while open"


def test_a_merged_pull_request_of_smith_is_merged():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    api.routes[("GET", "/repos/JSisques/skills/pulls?state=all&per_page=100")] = [
        {
            "number": 7,
            "state": "closed",
            "merged_at": "2026-12-01T10:00:00Z",
            "head": {"ref": "feat/7-live"},
            "user": {"login": "jsisques-smith[bot]"},
        },
    ]
    pr = client(api).smith_pull_request("JSisques/skills", 7)
    assert (pr.number, pr.state, pr.closed_by, pr.closed_at) == (7, "merged", "", None)
    assert not [s for s in api.seen if "timeline" in s[1]], "no timeline read while merged"


def test_a_pull_request_closed_without_merging_carries_the_last_closer():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    repo = "/repos/JSisques/skills"
    api.routes[("GET", f"{repo}/pulls?state=all&per_page=100")] = [
        {
            "number": 7,
            "state": "closed",
            "head": {"ref": "feat/7-live"},
            "user": {"login": "jsisques-smith[bot]"},
        },
    ]
    api.routes[("GET", f"{repo}/issues/7/timeline?per_page=100")] = [
        {
            "event": "labeled",
            "actor": {"login": "jsisques-smith[bot]"},
            "created_at": "2026-12-01T08:00:00Z",
            "label": {"name": "smith"},
        },
        {"event": "closed", "actor": {"login": "mallory"}, "created_at": "2026-12-01T09:00:00Z"},
        {"event": "closed", "actor": {"login": "JSisques"}, "created_at": "2026-12-02T10:30:00Z"},
    ]
    pr = client(api).smith_pull_request("JSisques/skills", 7)
    assert pr.state == "closed"
    assert pr.closed_by == "JSisques", "the last closed event"
    assert pr.closed_at == datetime(2026, 12, 2, 10, 30, tzinfo=UTC)


def test_a_reopened_pull_request_closed_again_carries_the_last_closer():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    repo = "/repos/JSisques/skills"
    api.routes[("GET", f"{repo}/pulls?state=all&per_page=100")] = [
        {
            "number": 7,
            "state": "closed",
            "head": {"ref": "feat/7-live"},
            "user": {"login": "jsisques-smith[bot]"},
        },
    ]
    api.routes[("GET", f"{repo}/issues/7/timeline?per_page=100")] = [
        {"event": "closed", "actor": {"login": "JSisques"}, "created_at": "2026-12-01T09:00:00Z"},
        {"event": "reopened", "actor": {"login": "JSisques"}, "created_at": "2026-12-01T10:00:00Z"},
        {"event": "closed", "actor": {"login": "mallory"}, "created_at": "2026-12-01T11:00:00Z"},
    ]
    pr = client(api).smith_pull_request("JSisques/skills", 7)
    assert pr.state == "closed"
    assert pr.closed_by == "mallory", "the last closed event, after the reopen"
    assert pr.closed_at == datetime(2026, 12, 1, 11, 0, tzinfo=UTC)


def test_the_newest_pull_request_is_found_across_pages():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    repo = "/repos/JSisques/skills"
    api.routes[("GET", f"{repo}/pulls?state=all&per_page=100")] = Response(
        [
            {
                "number": 4,
                "state": "closed",
                "merged_at": "2026-12-01T09:00:00Z",
                "head": {"ref": "feat/7-old"},
                "user": {"login": "jsisques-smith[bot]"},
            }
        ],
        link=f'<https://api.github.com{repo}/pulls?state=all&page=2>; rel="next"',
    )
    api.routes[("GET", f"{repo}/pulls?state=all&page=2")] = [
        {
            "number": 9,
            "state": "open",
            "head": {"ref": "feat/7-new"},
            "user": {"login": "jsisques-smith[bot]"},
        },
    ]
    pr = client(api).smith_pull_request("JSisques/skills", 7)
    assert (pr.number, pr.state) == (9, "open")


def test_the_branch_that_names_an_issue_is_found_among_every_head():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    api.routes[("GET", "/repos/JSisques/skills/git/matching-refs/heads/")] = [
        {"ref": "refs/heads/main"},
        {"ref": "refs/heads/feature-7"},
        {"ref": "refs/heads/fix/7-a-bug"},
        {"ref": "refs/heads/smith/9"},
    ]
    api.routes[("GET", "/repos/JSisques/skills/pulls?state=closed&per_page=100")] = []
    github = client(api)
    assert github.issue_branch("JSisques/skills", 7) == "fix/7-a-bug"
    assert github.issue_branch("JSisques/skills", 9) == "smith/9"
    assert github.issue_branch("JSisques/skills", 8) is None


def test_the_branch_of_a_pull_request_of_smith_closed_without_merging_is_skipped():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    repo = "/repos/JSisques/skills"
    api.routes[("GET", f"{repo}/git/matching-refs/heads/")] = [
        {"ref": "refs/heads/main"},
        {"ref": "refs/heads/feat/7-closed"},
        {"ref": "refs/heads/feat/7-kept"},
    ]
    api.routes[("GET", f"{repo}/pulls?state=closed&per_page=100")] = [
        {
            "number": 4,
            "state": "closed",
            "head": {"ref": "feat/7-closed"},
            "user": {"login": "jsisques-smith[bot]"},
        },
    ]
    assert client(api).issue_branch("JSisques/skills", 7) == "feat/7-kept"


def test_the_only_branch_of_an_issue_closed_with_its_pull_request_of_smith_leaves_none():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    repo = "/repos/JSisques/skills"
    api.routes[("GET", f"{repo}/git/matching-refs/heads/")] = [
        {"ref": "refs/heads/feat/7-closed"},
    ]
    api.routes[("GET", f"{repo}/pulls?state=closed&per_page=100")] = [
        {
            "number": 4,
            "state": "closed",
            "head": {"ref": "feat/7-closed"},
            "user": {"login": "jsisques-smith[bot]"},
        },
    ]
    assert client(api).issue_branch("JSisques/skills", 7) is None


def test_the_branch_of_a_merged_pull_request_of_smith_still_blocks():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    repo = "/repos/JSisques/skills"
    api.routes[("GET", f"{repo}/git/matching-refs/heads/")] = [
        {"ref": "refs/heads/feat/7-live"},
    ]
    api.routes[("GET", f"{repo}/pulls?state=closed&per_page=100")] = [
        {
            "number": 4,
            "state": "closed",
            "merged_at": "2026-12-01T10:00:00Z",
            "head": {"ref": "feat/7-live"},
            "user": {"login": "jsisques-smith[bot]"},
        },
    ]
    assert client(api).issue_branch("JSisques/skills", 7) == "feat/7-live"


def test_the_branch_of_a_pull_request_of_the_owner_closed_still_blocks():
    api = installed(FakeAPI())
    api.routes[("GET", "/app")] = {"slug": "jsisques-smith"}
    repo = "/repos/JSisques/skills"
    api.routes[("GET", f"{repo}/git/matching-refs/heads/")] = [
        {"ref": "refs/heads/feat/7-live"},
    ]
    api.routes[("GET", f"{repo}/pulls?state=closed&per_page=100")] = [
        {
            "number": 4,
            "state": "closed",
            "head": {"ref": "feat/7-live"},
            "user": {"login": "JSisques"},
        },
    ]
    assert client(api).issue_branch("JSisques/skills", 7) == "feat/7-live"


def test_no_pulls_are_read_when_no_branch_names_the_issue():
    api = installed(FakeAPI())
    api.routes[("GET", "/repos/JSisques/skills/git/matching-refs/heads/")] = [
        {"ref": "refs/heads/main"},
        {"ref": "refs/heads/feature-7"},
    ]
    assert client(api).issue_branch("JSisques/skills", 7) is None
    assert not [s for s in api.seen if "pulls" in s[1]]


def test_the_identity_is_the_users_name_and_noreply_email():
    api = installed(FakeAPI())
    api.routes[("GET", "/users/JSisques")] = {"login": "JSisques", "id": 44, "name": "Javier P"}
    api.routes[("GET", "/users/nameless")] = {"login": "nameless", "id": 45, "name": None}
    github = client(api)
    assert github.identity("JSisques/skills", "JSisques") == (
        "Javier P",
        "44+JSisques@users.noreply.github.com",
    )
    assert github.identity("JSisques/skills", "nameless") == (
        "nameless",
        "45+nameless@users.noreply.github.com",
    )
    github.identity("JSisques/skills", "JSisques")
    assert [p for _, p, *_ in api.seen].count("/users/JSisques") == 1, "read once"


def test_the_git_token_is_the_installation_token_and_is_never_logged(caplog):
    api = installed(FakeAPI())
    with caplog.at_level("INFO", logger="smith_daemon"):
        token = client(api).git_token("JSisques/skills")
    assert token == "ghs_installation"
    assert "ghs_installation" not in caplog.text


def test_a_pull_request_is_opened_and_the_owner_asked_to_review():
    api = installed(FakeAPI())
    repo = "/repos/JSisques/skills"
    api.routes[("POST", f"{repo}/pulls")] = {"number": 9}
    api.routes[("POST", f"{repo}/pulls/9/requested_reviewers")] = {}
    github = client(api)
    number = github.create_pull_request(
        "JSisques/skills", "smith/7", "main", "feat: x", "Closes #7"
    )
    github.request_review("JSisques/skills", number, "JSisques")
    assert number == 9
    assert api.seen[-2][3] == {
        "head": "smith/7",
        "base": "main",
        "title": "feat: x",
        "body": "Closes #7",
    }
    assert api.seen[-1][3] == {"reviewers": ["JSisques"]}


def test_a_comment_is_posted_as_the_app():
    api = installed(FakeAPI())
    api.routes[("POST", "/repos/JSisques/skills/issues/7/comments")] = {"id": 1}
    client(api).comment("JSisques/skills", 7, "smith is blocked")
    assert api.seen[-1][3] == {"body": "smith is blocked"}
