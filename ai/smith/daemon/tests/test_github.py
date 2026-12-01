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


def test_comments_keep_their_author():
    api = installed(FakeAPI())
    api.routes[("GET", "/repos/JSisques/skills/issues/7/comments?per_page=100")] = [
        {"user": {"login": "mallory"}, "body": "hi"}
    ]
    comments = client(api).comments("JSisques/skills", 7)
    assert [(c.author, c.body) for c in comments] == [("mallory", "hi")]


def test_a_comment_is_posted_as_the_app():
    api = installed(FakeAPI())
    api.routes[("POST", "/repos/JSisques/skills/issues/7/comments")] = {"id": 1}
    client(api).comment("JSisques/skills", 7, "smith is blocked")
    assert api.seen[-1][3] == {"body": "smith is blocked"}
