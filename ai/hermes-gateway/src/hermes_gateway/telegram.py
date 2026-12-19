"""The few Telegram Bot API methods the gateway's bot uses (https://core.telegram.org/bots/api).

The same client as the egress proxy's approval bot (network/approval-bot/), kept
apart because each runs in its own LXC with no package shared between them.
"""

import http.client
import json
import urllib.error
import urllib.request

API_URL = "https://api.telegram.org"
# Added to the long-poll timeout of getUpdates, so the request is not cut short.
_TIMEOUT_MARGIN_SECONDS = 10


class TelegramError(Exception):
    """A call failed. The message never holds the token, which is part of the URL."""


class Telegram:
    def __init__(self, token: str, api_url: str = API_URL):
        self._base = f"{api_url.rstrip('/')}/bot{token}"

    def _call(self, method: str, payload: dict, timeout: float = 0):
        request = urllib.request.Request(
            f"{self._base}/{method}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        timeout += _TIMEOUT_MARGIN_SECONDS
        try:
            with urllib.request.urlopen(request, timeout=timeout) as answer:
                body = json.load(answer)
        except urllib.error.HTTPError as error:
            try:
                description = json.load(error).get("description", "")
            except ValueError:
                description = ""
            raise TelegramError(f"{method}: HTTP {error.code} {description}".rstrip()) from None
        except http.client.InvalidURL:
            # Its text holds the whole path, and so the token.
            raise TelegramError(f"{method}: the token is not valid in a URL") from None
        except (OSError, ValueError, http.client.HTTPException) as error:
            # URLError and timeouts are OSErrors; their text names only the host.
            reason = getattr(error, "reason", error)
            raise TelegramError(f"{method}: {type(error).__name__}: {reason}") from None
        if not body.get("ok"):
            raise TelegramError(f"{method}: {body.get('description', 'not ok')}")
        return body["result"]

    def get_updates(self, offset: int, timeout: int) -> list[dict]:
        """The updates from `offset` on, waiting up to `timeout` seconds for one."""
        payload = {
            "offset": offset,
            "timeout": timeout,
            "allowed_updates": ["message", "callback_query"],
        }
        return self._call("getUpdates", payload, timeout=timeout)

    def send_message(self, chat_id: int, text: str, buttons: list[dict]) -> int:
        """Sends plain text with one row of inline buttons, and returns the message ID."""
        message = self._call(
            "sendMessage",
            {"chat_id": chat_id, "text": text, "reply_markup": {"inline_keyboard": [buttons]}},
        )
        return message["message_id"]

    def edit_message(self, chat_id: int, message_id: int, text: str) -> None:
        """Replaces the text of a message, which also removes its buttons."""
        self._call("editMessageText", {"chat_id": chat_id, "message_id": message_id, "text": text})

    def answer_callback(self, callback_id: str, text: str) -> None:
        self._call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})
