"""GitHub, as smith's work app `jsisques-smith` sees it (ADR-0066).

The App authenticates with a JWT signed by its private key, and acts on each
repository with the token of the installation that holds it: the repositories
it is installed on are the allowlist (ADR-0030). Every request is logged
before it is sent and again with its result, so an attempted merge is in the
journal even when GitHub refuses it (ADR-0030). Tokens are never logged.
"""

import base64
import binascii
import json
import logging
import re
import time
import urllib.request
from collections.abc import Callable
from datetime import datetime
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote

from smith_daemon.logs import fields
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
from smith_daemon.rules import issue_number

API_URL = "https://api.github.com"
log = logging.getLogger("smith_daemon")

_NEXT = re.compile(r'<([^>]+)>;\s*rel="next"')
_EDITS = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      userContentEdits(last: 100) { nodes { editedAt editor { login } } }
    }
  }
}
"""
# Comments with who last edited them, which the REST API does not give (S7).
# The last 100 of each list: older ones were answered long ago.
_COMMENT_FIELDS = "author { login __typename } body createdAt editor { login __typename }"
_COMMENTS = f"""
query($owner: String!, $name: String!, $number: Int!) {{
  repository(owner: $owner, name: $name) {{
    issueOrPullRequest(number: $number) {{
      ... on Issue {{ comments(last: 100) {{ nodes {{ {_COMMENT_FIELDS} }} }} }}
      ... on PullRequest {{ comments(last: 100) {{ nodes {{ {_COMMENT_FIELDS} }} }} }}
    }}
  }}
}}
"""
_FEEDBACK = f"""
query($owner: String!, $name: String!, $number: Int!) {{
  repository(owner: $owner, name: $name) {{
    issueOrPullRequest(number: $number) {{
      ... on PullRequest {{
        comments(last: 100) {{ nodes {{ {_COMMENT_FIELDS} }} }}
        reviews(last: 100) {{
          nodes {{
            author {{ login __typename }} body submittedAt editor {{ login __typename }}
            comments(first: 100) {{ nodes {{ {_COMMENT_FIELDS} path line originalLine }} }}
          }}
        }}
      }}
    }}
  }}
}}
"""
# An installation token lasts an hour; a new one is asked for 5 minutes before.
_TOKEN_MARGIN = 300


class GitHubError(Exception):
    """A request GitHub refused or that did not reach it."""


def rsa_signer(key_base64: str) -> Callable[[bytes], bytes]:
    """Signs with the App's private key, stored base64-encoded on one line
    (ADR-0066). RS256, the only algorithm GitHub accepts for an App's JWT."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    try:
        pem = base64.b64decode(key_base64, validate=True)
        key = serialization.load_pem_private_key(pem, password=None)
    except (binascii.Error, ValueError, TypeError) as error:
        raise ValueError("the private key must be a base64-encoded PEM (ADR-0066)") from error
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("the private key must be a base64-encoded PEM (ADR-0066) of an RSA key")
    return lambda data: key.sign(data, padding.PKCS1v15(), hashes.SHA256())


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _login(user: dict | None) -> str:
    # A deleted account shows as null; GitHub calls it ghost.
    return user["login"] if user else "ghost"


def _actor(actor: dict | None) -> str:
    """A GraphQL actor's login as REST writes it: GraphQL leaves out the
    `[bot]` of an app, so smith would not know its own comments."""
    login = _login(actor)
    return f"{login}[bot]" if actor and actor.get("__typename") == "Bot" else login


def _editor(node: dict) -> str | None:
    return _actor(node["editor"]) if node.get("editor") else None


def _comment(node: dict) -> Comment:
    return Comment(
        author=_actor(node.get("author")),
        body=node.get("body") or "",
        at=_time(node["createdAt"]),
        editor=_editor(node),
    )


def _review(node: dict) -> Review:
    return Review(
        author=_actor(node.get("author")),
        body=node.get("body") or "",
        at=_time(node["submittedAt"]),
        editor=_editor(node),
    )


def _review_comment(node: dict) -> ReviewComment:
    return ReviewComment(
        author=_actor(node.get("author")),
        body=node.get("body") or "",
        path=node.get("path") or "",
        line=node.get("line") or node.get("originalLine") or 0,
        at=_time(node["createdAt"]),
        editor=_editor(node),
    )


def _issue(repo: str, item: dict) -> Issue:
    return Issue(
        repo=repo,
        number=item["number"],
        title=item.get("title") or "",
        body=item.get("body") or "",
        labels=frozenset(label["name"] for label in item["labels"]),
        created_at=_time(item["created_at"]),
    )


class GitHub:
    def __init__(
        self,
        client_id: str,
        sign: Callable[[bytes], bytes],
        api_url: str = API_URL,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        clock: Callable[[], float] = time.time,
        timeout: float = 30,
    ) -> None:
        self._client_id = client_id
        self._sign = sign
        self._api_url = api_url.rstrip("/")
        self._urlopen = urlopen
        self._clock = clock
        self._timeout = timeout
        self._tokens: dict[int, tuple[str, float]] = {}
        self._installation_of: dict[str, int] = {}
        self._bot: str | None = None
        self._identities: dict[str, tuple[str, str]] = {}

    # Transport

    def _send(self, method: str, target: str, auth: str, body: object = None) -> tuple[Any, Any]:
        url = target if target.startswith("http") else self._api_url + target
        path = url.removeprefix(self._api_url)
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "smith-daemon",
            "Authorization": auth,
        }
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        log.info(
            "github attempt %s %s",
            method,
            path,
            extra=fields(event="github_attempt", method=method, path=path),
        )
        try:
            with self._urlopen(request, timeout=self._timeout) as response:
                status, raw, response_headers = response.status, response.read(), response.headers
            payload = json.loads(raw) if raw else None
        except HTTPError as error:
            log.warning(
                "github failed %s %s status=%s",
                method,
                path,
                error.code,
                extra=fields(event="github_failed", method=method, path=path, status=error.code),
            )
            raise GitHubError(f"{method} {path} -> {error.code}") from error
        # A refused connection, a cut answer, or one that is not JSON, such as
        # an error page of the proxy.
        except (URLError, OSError, HTTPException, ValueError) as error:
            log.warning(
                "github failed %s %s error=%s",
                method,
                path,
                error,
                extra=fields(event="github_failed", method=method, path=path),
            )
            raise GitHubError(f"{method} {path} -> {error}") from error
        log.info(
            "github done %s %s status=%s",
            method,
            path,
            status,
            extra=fields(event="github_done", method=method, path=path, status=status),
        )
        return payload, response_headers

    def _all(self, path: str, auth: str, key: str | None = None) -> list[Any]:
        """Every item of a list, following GitHub's pages."""
        items: list[Any] = []
        target: str | None = path
        while target:
            payload, headers = self._send("GET", target, auth)
            items += payload[key] if key else payload
            match = _NEXT.search(headers.get("Link", "") if headers else "")
            target = match.group(1) if match else None
        return items

    # Authentication

    def _jwt(self) -> str:
        now = int(self._clock())
        header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
        # Issued a minute early for clock drift; GitHub allows 10 minutes at most.
        claims = {"iat": now - 60, "exp": now + 540, "iss": self._client_id}
        payload = _b64url(json.dumps(claims).encode())
        signature = _b64url(self._sign(f"{header}.{payload}".encode()))
        return f"{header}.{payload}.{signature}"

    def _token(self, installation: int) -> str:
        cached = self._tokens.get(installation)
        if cached and cached[1] - _TOKEN_MARGIN > self._clock():
            return cached[0]
        answer, _ = self._send(
            "POST", f"/app/installations/{installation}/access_tokens", f"Bearer {self._jwt()}"
        )
        token, expires = answer["token"], _time(answer["expires_at"]).timestamp()
        self._tokens[installation] = (token, expires)
        return token

    def _auth(self, repo: str) -> str:
        if repo not in self._installation_of:
            self.repositories()
        if repo not in self._installation_of:
            raise GitHubError(f"the work app is not installed on {repo}")
        return f"token {self._token(self._installation_of[repo])}"

    # Reads

    def repositories(self) -> list[str]:
        """The repositories the work app is installed on: the allowlist."""
        installations = self._all("/app/installations?per_page=100", f"Bearer {self._jwt()}")
        found: dict[str, int] = {}
        for installation in installations:
            token = self._token(installation["id"])
            for repo in self._all(
                "/installation/repositories?per_page=100", f"token {token}", "repositories"
            ):
                found[repo["full_name"]] = installation["id"]
        self._installation_of = found
        return sorted(found)

    def labelled_issues(self, repo: str, label: str) -> list[Issue]:
        """Open issues with `label`, oldest first. Pull requests are left out."""
        path = (
            f"/repos/{repo}/issues?labels={quote(label, safe='')}"
            "&state=open&sort=created&direction=asc&per_page=100"
        )
        return [
            _issue(repo, item)
            for item in self._all(path, self._auth(repo))
            if "pull_request" not in item
        ]

    def issue_events(self, repo: str, number: int) -> list[Event]:
        """Labels applied and title changes from the timeline, and body edits,
        which only the GraphQL API lists, in the order they happened."""
        auth = self._auth(repo)
        events = [
            Event(
                kind=item["event"],
                actor=_login(item.get("actor")),
                at=_time(item["created_at"]),
                label=(item.get("label") or {}).get("name", ""),
            )
            for item in self._all(f"/repos/{repo}/issues/{number}/timeline?per_page=100", auth)
            if item.get("event") in ("labeled", "renamed")
        ]
        owner, name = repo.split("/", 1)
        answer, _ = self._send(
            "POST",
            "/graphql",
            auth,
            {"query": _EDITS, "variables": {"owner": owner, "name": name, "number": number}},
        )
        if answer.get("errors"):
            raise GitHubError(f"POST /graphql -> {answer['errors']}")
        edits = answer["data"]["repository"]["issue"]["userContentEdits"]["nodes"]
        events += [
            Event(kind="edited", actor=_login(edit.get("editor")), at=_time(edit["editedAt"]))
            for edit in edits
        ]
        return sorted(events, key=lambda e: e.at)

    def _graphql(self, repo: str, query: str, number: int) -> Any:
        owner, name = repo.split("/", 1)
        answer, _ = self._send(
            "POST",
            "/graphql",
            self._auth(repo),
            {"query": query, "variables": {"owner": owner, "name": name, "number": number}},
        )
        if answer.get("errors"):
            raise GitHubError(f"POST /graphql -> {answer['errors']}")
        return answer["data"]["repository"]["issueOrPullRequest"]

    def comments(self, repo: str, number: int) -> list[Comment]:
        """The comments of an issue or a pull request, with who last edited
        each one: the REST API does not say (S7)."""
        node = self._graphql(repo, _COMMENTS, number)
        return [_comment(item) for item in node["comments"]["nodes"]]

    def bot_login(self) -> str:
        """The login the work app writes as: `<slug>[bot]`."""
        if self._bot is None:
            answer, _ = self._send("GET", "/app", f"Bearer {self._jwt()}")
            self._bot = f"{answer['slug']}[bot]"
        return self._bot

    def identity(self, repo: str, login: str) -> tuple[str, str]:
        """The name and the noreply email of the GitHub user `login`: smith's
        commits carry the owner's as author and committer (ADR-0074). Its
        profile name, or the login when it has none. Read once."""
        if login not in self._identities:
            answer, _ = self._send("GET", f"/users/{quote(login, safe='')}", self._auth(repo))
            name = answer.get("name") or answer["login"]
            email = f"{answer['id']}+{answer['login']}@users.noreply.github.com"
            self._identities[login] = (name, email)
        return self._identities[login]

    def git_token(self, repo: str) -> str:
        """The installation token git pushes and clones with. Never logged."""
        if repo not in self._installation_of:
            self.repositories()
        return self._token(self._installation_of[repo])

    def default_branch(self, repo: str) -> str:
        answer, _ = self._send("GET", f"/repos/{repo}", self._auth(repo))
        return answer["default_branch"]

    def issue(self, repo: str, number: int) -> Issue:
        item, _ = self._send("GET", f"/repos/{repo}/issues/{number}", self._auth(repo))
        return _issue(repo, item)

    def issue_branch(self, repo: str, number: int) -> str | None:
        """The branch on GitHub whose name names issue `number`
        (`<type>/<n>-<slug>`, or `smith/<n>` of earlier releases), if any.
        matching-refs with an empty prefix answers every head, never 404.
        The head of a pull request of smith closed without merging is
        skipped (ADR-0080): the branch of the closed pull request does not
        block the redo; a push to a name that exists is still refused and
        blocks."""
        path = f"/repos/{repo}/git/matching-refs/heads/"
        answer, _ = self._send("GET", path, self._auth(repo))
        candidates: list[str] = []
        for ref in answer or []:
            name = (ref.get("ref") or "").removeprefix("refs/heads/")
            if issue_number(name) == number:
                candidates.append(name)
        if not candidates:
            return None
        bot = self.bot_login()
        closed = {
            item["head"]["ref"]
            for item in self._all(
                f"/repos/{repo}/pulls?state=closed&per_page=100", self._auth(repo)
            )
            if _login(item.get("user")) == bot
            and item["state"] == "closed"
            and not item.get("merged_at")
            and issue_number(item["head"]["ref"]) == number
        }
        return next((name for name in candidates if name not in closed), None)

    def smith_pull_request(self, repo: str, number: int) -> SmithPullRequest | None:
        """The newest pull request of smith's app whose head names issue
        `number`, with its state (ADR-0080): when it was closed without
        merging, who closed it and when, from its timeline. The owner's own
        are never smith's."""
        bot = self.bot_login()
        newest: dict | None = None
        for item in self._all(f"/repos/{repo}/pulls?state=all&per_page=100", self._auth(repo)):
            if _login(item.get("user")) != bot or issue_number(item["head"]["ref"]) != number:
                continue
            if newest is None or item["number"] > newest["number"]:
                newest = item
        if newest is None:
            return None
        if newest["state"] == "open":
            state = "open"
        elif newest.get("merged_at"):
            state = "merged"
        else:
            state = "closed"
        closed_by, closed_at = "", None
        if state == "closed":
            path = f"/repos/{repo}/issues/{newest['number']}/timeline?per_page=100"
            for event in self._all(path, self._auth(repo)):
                if event.get("event") == "closed":
                    closed_by = _login(event.get("actor"))
                    closed_at = _time(event["created_at"])
        return SmithPullRequest(
            number=newest["number"],
            head=newest["head"]["ref"],
            state=state,
            closed_by=closed_by,
            closed_at=closed_at,
        )

    def smith_pull_requests(self, repo: str) -> list[PullRequest]:
        """The open pull requests of smith's app whose head names an issue,
        with what the review queue reads: mergeability, labels, comments,
        reviews and checks."""
        auth = self._auth(repo)
        bot = self.bot_login()
        found = []
        for item in self._all(f"/repos/{repo}/pulls?state=open&per_page=100", auth):
            if _login(item.get("user")) != bot or issue_number(item["head"]["ref"]) is None:
                continue
            number = item["number"]
            detail, _ = self._send("GET", f"/repos/{repo}/pulls/{number}", auth)
            node = self._graphql(repo, _FEEDBACK, number)
            sha = detail["head"]["sha"]
            checks_path = f"/repos/{repo}/commits/{sha}/check-runs?per_page=100"
            checks = self._all(checks_path, auth, "check_runs")
            found.append(
                PullRequest(
                    repo=repo,
                    number=number,
                    head=detail["head"]["ref"],
                    author=_login(detail.get("user")),
                    created_at=_time(detail["created_at"]),
                    mergeable=detail.get("mergeable"),
                    base=detail["base"]["ref"],
                    labels=frozenset(label["name"] for label in detail.get("labels", [])),
                    events=tuple(self._label_events(repo, number)),
                    comments=tuple(_comment(c) for c in node["comments"]["nodes"]),
                    reviews=tuple(_review(r) for r in node["reviews"]["nodes"]),
                    review_comments=tuple(
                        _review_comment(c)
                        for r in node["reviews"]["nodes"]
                        for c in r["comments"]["nodes"]
                    ),
                    checks=tuple(
                        CheckRun(name=c["name"], conclusion=c.get("conclusion") or "")
                        for c in checks
                    ),
                )
            )
        return found

    def _label_events(self, repo: str, number: int) -> list[Event]:
        path = f"/repos/{repo}/issues/{number}/timeline?per_page=100"
        return [
            Event(
                kind="labeled",
                actor=_login(item.get("actor")),
                at=_time(item["created_at"]),
                label=(item.get("label") or {}).get("name", ""),
            )
            for item in self._all(path, self._auth(repo))
            if item.get("event") == "labeled"
        ]

    # Writes

    def add_label(self, repo: str, number: int, label: str) -> None:
        self._send(
            "POST", f"/repos/{repo}/issues/{number}/labels", self._auth(repo), {"labels": [label]}
        )

    def remove_label(self, repo: str, number: int, label: str) -> None:
        path = f"/repos/{repo}/issues/{number}/labels/{quote(label, safe='')}"
        self._send("DELETE", path, self._auth(repo))

    def comment(self, repo: str, number: int, body: str) -> None:
        self._send(
            "POST", f"/repos/{repo}/issues/{number}/comments", self._auth(repo), {"body": body}
        )

    def create_pull_request(self, repo: str, head: str, base: str, title: str, body: str) -> int:
        answer, _ = self._send(
            "POST",
            f"/repos/{repo}/pulls",
            self._auth(repo),
            {"head": head, "base": base, "title": title, "body": body},
        )
        return answer["number"]

    def request_review(self, repo: str, number: int, login: str) -> None:
        self._send(
            "POST",
            f"/repos/{repo}/pulls/{number}/requested_reviewers",
            self._auth(repo),
            {"reviewers": [login]},
        )
