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

from smith_daemon.model import Comment, Event, Issue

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
        log.info("github attempt %s %s", method, path)
        try:
            with self._urlopen(request, timeout=self._timeout) as response:
                status, raw, response_headers = response.status, response.read(), response.headers
            payload = json.loads(raw) if raw else None
        except HTTPError as error:
            log.warning("github failed %s %s status=%s", method, path, error.code)
            raise GitHubError(f"{method} {path} -> {error.code}") from error
        # A refused connection, a cut answer, or one that is not JSON, such as
        # an error page of the proxy.
        except (URLError, OSError, HTTPException, ValueError) as error:
            log.warning("github failed %s %s error=%s", method, path, error)
            raise GitHubError(f"{method} {path} -> {error}") from error
        log.info("github done %s %s status=%s", method, path, status)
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
            Issue(
                repo=repo,
                number=item["number"],
                title=item.get("title") or "",
                body=item.get("body") or "",
                labels=frozenset(label["name"] for label in item["labels"]),
                created_at=_time(item["created_at"]),
            )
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

    def comments(self, repo: str, number: int) -> list[Comment]:
        path = f"/repos/{repo}/issues/{number}/comments?per_page=100"
        return [
            Comment(author=_login(item.get("user")), body=item.get("body") or "")
            for item in self._all(path, self._auth(repo))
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
