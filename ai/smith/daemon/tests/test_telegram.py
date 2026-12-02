"""smith's notification bot (#154, S1, AC2): it only sends to the owner's
chat, never reads a message, and a failure never stops the daemon."""

import io
import json
import logging
import urllib.error

import pytest

from smith_daemon.telegram import Telegram, TelegramError, TelegramNotifier

TOKEN = "123:secret-token"
CHAT = 1001


class Answer(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeAPI:
    def __init__(self, answer=None):
        self.requests: list[tuple[str, dict]] = []
        ok = json.dumps({"ok": True, "result": {}}).encode()
        self.answer = answer or (lambda url: Answer(ok))

    def __call__(self, request, timeout):
        self.requests.append((request.full_url, json.loads(request.data)))
        return self.answer(request.full_url)


def test_a_message_goes_to_the_owners_chat_with_sendmessage():
    api = FakeAPI()
    Telegram(TOKEN, CHAT, api_url="http://telegram", urlopen=api).send("JSisques/skills#7 blocked")
    ((url, body),) = api.requests
    assert url == f"http://telegram/bot{TOKEN}/sendMessage"
    assert body["chat_id"] == CHAT and body["text"] == "JSisques/skills#7 blocked"


def test_the_bot_only_sends_and_has_no_way_to_read_messages():
    api = FakeAPI()
    notifier = TelegramNotifier(Telegram(TOKEN, CHAT, urlopen=api))
    for message in ("ready", "blocked", "quota"):
        notifier.notify(message)
    assert {url.rsplit("/", 1)[1] for url, _ in api.requests} == {"sendMessage"}
    reading = [name for name in dir(Telegram) if "update" in name.lower() or "read" in name.lower()]
    assert reading == []


def test_a_long_message_is_cut_to_what_telegram_accepts():
    api = FakeAPI()
    Telegram(TOKEN, CHAT, urlopen=api).send("x" * 5000)
    assert len(api.requests[0][1]["text"]) == 4096


def test_an_error_never_holds_the_token():
    def refuse(url):
        raise urllib.error.HTTPError(
            url, 401, "Unauthorized", {}, io.BytesIO(b'{"description": "no"}')
        )

    with pytest.raises(TelegramError) as raised:
        Telegram(TOKEN, CHAT, urlopen=FakeAPI(refuse)).send("hi")
    assert "secret-token" not in str(raised.value)
    assert "401" in str(raised.value)


def test_a_failed_send_is_logged_and_the_daemon_goes_on(caplog):
    def unreachable(url):
        raise urllib.error.URLError(f"cannot reach {url}")

    notifier = TelegramNotifier(Telegram(TOKEN, CHAT, urlopen=FakeAPI(unreachable)))
    with caplog.at_level(logging.INFO, logger="smith_daemon"):
        notifier.notify("JSisques/skills#7 blocked")
    assert any(
        r.levelname == "WARNING" and "notify failed" in r.getMessage() for r in caplog.records
    )
    assert "secret-token" not in caplog.text


@pytest.mark.parametrize("raw", [b"null", b"[]", b'"ok"'])
def test_a_reply_that_is_not_an_object_is_a_failed_send(raw):  # verifier advisory
    api = FakeAPI(lambda url: Answer(raw))
    with pytest.raises(TelegramError) as raised:
        Telegram(TOKEN, CHAT, urlopen=api).send("hi")
    assert "secret-token" not in str(raised.value)


def test_an_error_body_that_cannot_be_read_is_still_a_failed_send():
    class Broken(io.BytesIO):
        def read(self, *args):
            raise OSError("connection reset")

    def refuse(url):
        raise urllib.error.HTTPError(url, 502, "Bad Gateway", {}, Broken())

    with pytest.raises(TelegramError) as raised:
        Telegram(TOKEN, CHAT, urlopen=FakeAPI(refuse)).send("hi")
    assert "502" in str(raised.value)
