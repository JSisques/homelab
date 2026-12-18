import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hermes_gateway.telegram import Telegram, TelegramError

TOKEN = "123:secret"


class FakeApi:
    """A local HTTP server standing in for the Telegram Bot API."""

    def __init__(self):
        self.requests = []
        self.result = True
        self.ok = True
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append((self.path, body))
                answer = {"ok": fake.ok, "result": fake.result, "description": "Bad Request"}
                self.send_response(200 if fake.ok else 400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(answer).encode())

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def api():
    fake = FakeApi()
    yield fake
    fake.server.shutdown()


def test_send_message_posts_the_text_and_the_buttons(api):
    api.result = {"message_id": 7}
    telegram = Telegram(TOKEN, api.url)
    buttons = [{"text": "Allow", "callback_data": "approve:1"}]

    assert telegram.send_message(1001, "example.com", buttons) == 7
    path, body = api.requests[0]
    assert path == f"/bot{TOKEN}/sendMessage"
    assert body == {
        "chat_id": 1001,
        "text": "example.com",
        "reply_markup": {"inline_keyboard": [buttons]},
    }


def test_get_updates_asks_for_callbacks_and_messages_after_the_offset(api):
    api.result = [{"update_id": 3}]
    telegram = Telegram(TOKEN, api.url)

    assert telegram.get_updates(offset=3, timeout=0) == [{"update_id": 3}]
    path, body = api.requests[0]
    assert path == f"/bot{TOKEN}/getUpdates"
    assert body == {"offset": 3, "timeout": 0, "allowed_updates": ["message", "callback_query"]}


def test_an_error_answer_raises_without_the_token(api):
    api.ok = False
    telegram = Telegram(TOKEN, api.url)

    with pytest.raises(TelegramError) as raised:
        telegram.answer_callback("cb", "Denied")
    assert "answerCallbackQuery" in str(raised.value)
    assert TOKEN not in str(raised.value)


def test_a_malformed_token_raises_without_the_token(api):
    token = "123:bad token\n"
    telegram = Telegram(token, api.url)

    with pytest.raises(TelegramError) as raised:
        telegram.get_updates(offset=0, timeout=0)
    assert "bad token" not in str(raised.value)


def test_an_unreachable_api_raises_without_the_token():
    telegram = Telegram(TOKEN, "http://127.0.0.1:9")

    with pytest.raises(TelegramError) as raised:
        telegram.edit_message(1001, 7, "Allowed")
    assert TOKEN not in str(raised.value)
