import base64
import json
import urllib.parse

import pytest

from hermes_gateway.gmail import API_URL, TOKEN_URL, Gmail
from hermes_gateway.plans import Gateway

OWNER = 1234
SECRET, REFRESH, ACCESS = "the-client-secret", "the-refresh-token", "the-access-token"
API_PATH = urllib.parse.urlsplit(API_URL).path


class FakeTelegram:
    """Records what the gateway sends; `fail` makes every call raise."""

    def __init__(self):
        self.sent = []
        self.edited = []
        self.answered = []
        self.fail = False
        self._next_message = 100

    def _check(self):
        if self.fail:
            from hermes_gateway.telegram import TelegramError

            raise TelegramError("sendMessage: URLError: down")

    def send_message(self, chat_id, text, buttons):
        self._check()
        self._next_message += 1
        self.sent.append((chat_id, text, buttons, self._next_message))
        return self._next_message

    def edit_message(self, chat_id, message_id, text):
        self._check()
        self.edited.append((chat_id, message_id, text))

    def answer_callback(self, callback_id, text):
        self._check()
        self.answered.append((callback_id, text))


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def telegram():
    return FakeTelegram()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def make_gateway(tmp_path, telegram, clock):
    def make(**kwargs):
        return Gateway(
            telegram=kwargs.pop("telegram", telegram),
            owner_chat_id=OWNER,
            state_path=tmp_path / "state.json",
            metrics_path=tmp_path / "hermes-gateway.prom",
            clock=clock,
            **kwargs,
        )

    return make


def press(update_id, data, chat=OWNER, user=OWNER, callback_id="cb", message_id=None):
    """A button press, as Telegram sends it. By default on the message FakeTelegram
    sent for the plan of `data` when every plan was sent at once: 101 for plan 1."""
    if message_id is None:
        message_id = 100 + int(data.partition(":")[2] or 0)
    return {
        "update_id": update_id,
        "callback_query": {
            "id": callback_id,
            "from": {"id": user},
            "data": data,
            "message": {"message_id": message_id, "chat": {"id": chat}},
        },
    }


def text_message(update_id, text, chat=OWNER, user=OWNER):
    return {
        "update_id": update_id,
        "message": {"message_id": 2, "from": {"id": user}, "chat": {"id": chat}, "text": text},
    }


class FakeGoogle:
    """Answers the token endpoint and the Gmail API, recording every request."""

    def __init__(self):
        self.calls = []
        self.answers = {}
        self.token_answer = (200, {"access_token": ACCESS, "expires_in": 3600})

    def answer(self, method, path, status=200, body=None):
        self.answers[(method, path)] = (status, body)

    def __call__(self, method, url, headers, data, timeout):
        split = urllib.parse.urlsplit(url)
        self.calls.append((method, url, headers, data))
        if url == TOKEN_URL:
            status, body = self.token_answer
        else:
            path = split.path.removeprefix(API_PATH + "/")
            status, body = self.answers.get((method, path), (404, {"error": {"message": "nope"}}))
        if callable(body):
            status, body = body()
        return status, b"" if body is None else json.dumps(body).encode()

    def api_calls(self):
        return [(m, u, h, d) for m, u, h, d in self.calls if u != TOKEN_URL]


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def gmail(google, clock):
    return Gmail("the-client-id", SECRET, REFRESH, transport=google, clock=clock)


def b64(text):
    return base64.urlsafe_b64encode(text.encode()).decode()


def gmail_message(id_, subject="Hello", sender="a@example.com", payload=None):
    headers = [
        {"name": "From", "value": sender},
        {"name": "To", "value": "owner@example.com"},
        {"name": "Subject", "value": subject},
        {"name": "Date", "value": "Mon, 1 Jan 2026 10:00:00 +0000"},
    ]
    return {
        "id": id_,
        "threadId": "t" + id_,
        "labelIds": ["INBOX", "UNREAD"],
        "snippet": "Hi there",
        "payload": {"headers": headers, **(payload or {})},
    }
