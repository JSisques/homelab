"""The owner's Gmail, as far as Hermes may reach it (ADR-0095).

The token's scope, gmail.modify, can also send email as the owner: no Gmail
scope changes messages without sending. So the limit lives here. Every request
passes ALLOWED, one list of method and path, before any call to Google: read
messages and labels, create a label, change labels, move a message to the
trash. There is no operation that sends, replies, drafts, forwards, deletes
for good or takes a message out of the trash, and a path outside the list is
refused without reaching the network.

Labels change only within LABEL rules: user labels freely, and of the system
labels only INBOX (archive) and UNREAD (mark as read), and only removed.
Moving to the trash is a plan the owner approves (plans.py), never a label.
"""

import base64
import html.parser
import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable

API_URL = "https://gmail.googleapis.com/gmail/v1/users/me"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/gmail.modify"
TIMEOUT_SECONDS = 20
# At most this many messages in one search, change or trash plan.
MAX_MESSAGES = 100
# A body is cut after this many characters: enough to summarize, never the whole mailbox.
MAX_BODY = 20_000
MAX_LABEL_NAME = 225

_MESSAGE_ID = re.compile(r"[A-Za-z0-9]{1,64}")
_USER_LABEL = re.compile(r"Label_[0-9]{1,32}")
# Every request the gateway may make to the Gmail API, by method and path
# below /users/me. Nothing else exists: see the module's docstring.
ALLOWED = (
    ("GET", re.compile(r"messages")),
    ("GET", re.compile(r"messages/[A-Za-z0-9]{1,64}")),
    ("GET", re.compile(r"labels")),
    ("POST", re.compile(r"labels")),
    ("POST", re.compile(r"messages/batchModify")),
    ("POST", re.compile(r"messages/[A-Za-z0-9]{1,64}/trash")),
)
_HEADERS = ("From", "To", "Subject", "Date")


class GmailError(Exception):
    """A request refused or failed. The message never holds a token or the client secret."""


# (method, url, headers, data, timeout) -> (status, body); raises OSError when unreachable.
Transport = Callable[[str, str, dict, bytes | None, float], tuple[int, bytes]]


def _urlopen(method: str, url: str, headers: dict, data: bytes | None, timeout: float):
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return answer.status, answer.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def check_message_ids(ids) -> list[str]:
    if not isinstance(ids, list) or not 0 < len(ids) <= MAX_MESSAGES:
        raise GmailError(f"messages must be a list of 1 to {MAX_MESSAGES} message IDs")
    for id_ in ids:
        check_message_id(id_)
    return list(ids)


def check_message_id(id_) -> str:
    if not isinstance(id_, str) or not _MESSAGE_ID.fullmatch(id_):
        raise GmailError(f"not a message ID: {id_!r}")
    return id_


class _Text(html.parser.HTMLParser):
    """The text of an HTML body, without its scripts and styles."""

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        self._skip += tag in ("script", "style")

    def handle_endtag(self, tag):
        self._skip -= tag in ("script", "style") and self._skip > 0

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def _decode(part: dict) -> str:
    data = part.get("body", {}).get("data", "")
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode(errors="replace")


def _walk(part: dict):
    yield part
    for child in part.get("parts", []):
        yield from _walk(child)


def _body(payload: dict) -> tuple[str, list[str]]:
    parts = list(_walk(payload))
    attachments = [p["filename"] for p in parts if p.get("filename")]
    inline = [p for p in parts if not p.get("filename")]
    plain = [_decode(p) for p in inline if p.get("mimeType") == "text/plain"]
    if plain:
        text = "\n".join(plain)
    else:
        parser = _Text()
        for part in inline:
            if part.get("mimeType") == "text/html":
                parser.feed(_decode(part))
        text = re.sub(r"\s+", " ", "".join(parser.parts)).strip()
    if len(text) > MAX_BODY:
        text = f"{text[:MAX_BODY]}\n[cut: {len(text) - MAX_BODY} more characters]"
    return text, attachments


class Gmail:
    """The Gmail API with the owner's refresh token, limited to ALLOWED."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        refresh_token: str,
        api_url: str = API_URL,
        token_url: str = TOKEN_URL,
        transport: Transport = _urlopen,
        clock: Callable[[], float] = time.time,
    ):
        self._client = {"client_id": client_id, "client_secret": client_secret}
        self._refresh_token = refresh_token
        self._api_url = api_url.rstrip("/")
        self._token_url = token_url
        self._transport = transport
        self._clock = clock
        self._lock = threading.Lock()
        self._access: tuple[str, float] | None = None

    def _call(self, what: str, method: str, url: str, headers: dict, data: bytes | None):
        try:
            status, body = self._transport(method, url, headers, data, TIMEOUT_SECONDS)
        # URLError and timeouts are OSErrors, whose text names only the host; a
        # broken answer is an HTTPException or a ValueError. None holds a token.
        except (OSError, ValueError, http.client.HTTPException) as error:
            reason = getattr(error, "reason", error)
            raise GmailError(f"{what}: {type(error).__name__}: {reason}") from None
        try:
            answer = json.loads(body) if body else {}
        except ValueError:
            answer = {}
        return status, answer

    def _token(self) -> str:
        with self._lock:
            if self._access and self._access[1] > self._clock():
                return self._access[0]
            form = {**self._client, "refresh_token": self._refresh_token}
            data = urllib.parse.urlencode({**form, "grant_type": "refresh_token"}).encode()
            headers = {"Content-Type": "application/x-www-form-urlencoded"}
            status, answer = self._call("token", "POST", self._token_url, headers, data)
            token = answer.get("access_token") if isinstance(answer, dict) else None
            if status != 200 or not isinstance(token, str):
                # Google's error codes, such as invalid_grant, never hold the secrets.
                error = answer.get("error", "") if isinstance(answer, dict) else ""
                error = error if isinstance(error, str) else ""
                raise GmailError(f"token: HTTP {status} {error}".rstrip())
            # A minute early, so a token never expires during a request.
            try:
                expires = float(answer.get("expires_in", 3600))
            except (TypeError, ValueError):
                expires = 3600.0
            self._access = (token, self._clock() + expires - 60)
            return token

    def _request(self, method: str, path: str, query: dict | None = None, body=None):
        if not any(method == m and pattern.fullmatch(path) for m, pattern in ALLOWED):
            raise GmailError(f"{method} {path} is not allowed")
        url = f"{self._api_url}/{path}"
        if query:
            url += "?" + urllib.parse.urlencode(query, doseq=True)
        data = json.dumps(body).encode() if body is not None else None
        for attempt in (1, 2):
            headers = {"Authorization": f"Bearer {self._token()}"}
            if data is not None:
                headers["Content-Type"] = "application/json"
            status, answer = self._call(f"{method} {path}", method, url, headers, data)
            if status == 401 and attempt == 1:
                # Revoked or expired early: ask for a new access token, once.
                with self._lock:
                    self._access = None
                continue
            break
        if not 200 <= status < 300:
            error = answer.get("error") if isinstance(answer, dict) else None
            message = error.get("message", "") if isinstance(error, dict) else ""
            raise GmailError(f"{method} {path}: HTTP {status} {message}".rstrip())
        return answer

    def _view(self, message: dict) -> dict:
        headers = {
            h.get("name", "").lower(): h.get("value", "")
            for h in message.get("payload", {}).get("headers", [])
        }
        return {
            "id": message.get("id"),
            "thread": message.get("threadId"),
            **{name.lower(): headers.get(name.lower(), "") for name in _HEADERS},
            "snippet": message.get("snippet", ""),
            "labels": message.get("labelIds", []),
        }

    def metadata(self, message_id: str) -> dict:
        """The headers, snippet and labels of one message."""
        query = {"format": "metadata", "metadataHeaders": list(_HEADERS)}
        return self._view(self._request("GET", f"messages/{check_message_id(message_id)}", query))

    def search(self, query: str, max_results: int) -> list[dict]:
        """The newest messages matching a Gmail search, with their headers."""
        if not isinstance(query, str):
            raise GmailError("query must be a string")
        if type(max_results) is not int or not 0 < max_results <= MAX_MESSAGES:
            raise GmailError(f"max_results must be 1 to {MAX_MESSAGES}")
        found = self._request("GET", "messages", {"q": query, "maxResults": max_results})
        return [self.metadata(m["id"]) for m in found.get("messages", [])]

    def read(self, message_id: str) -> dict:
        """One message with its text body, cut at MAX_BODY, and its attachments' names."""
        message = self._request(
            "GET", f"messages/{check_message_id(message_id)}", {"format": "full"}
        )
        body, attachments = _body(message.get("payload", {}))
        return {**self._view(message), "body": body, "attachments": attachments}

    def labels(self) -> list[dict]:
        answer = self._request("GET", "labels")
        return [
            {"id": label.get("id"), "name": label.get("name"), "type": label.get("type")}
            for label in answer.get("labels", [])
        ]

    def create_label(self, name: str) -> dict:
        if not isinstance(name, str) or not 0 < len(name.strip()) <= MAX_LABEL_NAME:
            raise GmailError(f"a label name must have 1 to {MAX_LABEL_NAME} characters")
        body = {
            "name": name.strip(),
            "labelListVisibility": "labelShow",
            "messageListVisibility": "show",
        }
        label = self._request("POST", "labels", body=body)
        return {"id": label.get("id"), "name": label.get("name")}

    def _change(self, ids, add: list[str], remove: list[str]) -> None:
        body = {"ids": check_message_ids(ids), "addLabelIds": add, "removeLabelIds": remove}
        self._request("POST", "messages/batchModify", body=body)

    def label(self, ids, add, remove) -> None:
        """Puts and removes user labels, the IDs of gmail_labels such as Label_12."""
        if not isinstance(add, list) or not isinstance(remove, list) or not add + remove:
            raise GmailError("give at least one label to add or remove")
        for label in add + remove:
            if not isinstance(label, str) or not _USER_LABEL.fullmatch(label):
                raise GmailError(f"only user labels, such as Label_12, change: not {label!r}")
        self._change(ids, add, remove)

    def archive(self, ids) -> None:
        self._change(ids, [], ["INBOX"])

    def mark_read(self, ids) -> None:
        self._change(ids, [], ["UNREAD"])

    def trash(self, message_id: str) -> None:
        """Moves one message to the trash, where Gmail keeps it 30 days. Only for approved plans."""
        self._request("POST", f"messages/{check_message_id(message_id)}/trash")
