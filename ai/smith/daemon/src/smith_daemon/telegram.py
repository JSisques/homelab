"""smith's notification bot (ADR-0030, ADR-0071): it only sends.

The daemon calls `sendMessage` and nothing else of the Telegram Bot API
(https://core.telegram.org/bots/api), so a message sent to the bot is never
read and changes nothing. It reaches api.telegram.org through the egress
proxy named by HTTPS_PROXY (ADR-0032).
"""

import http.client
import json
import logging
import urllib.error
import urllib.request

from smith_daemon.logs import fields

log = logging.getLogger("smith_daemon")

API_URL = "https://api.telegram.org"
# The most sendMessage accepts.
MAX_LENGTH = 4096


class TelegramError(Exception):
    """A send failed. The message never holds the token, which is part of the URL."""


class Telegram:
    def __init__(
        self,
        token: str,
        chat_id: int,
        api_url: str = API_URL,
        urlopen=urllib.request.urlopen,
        timeout: float = 30,
    ) -> None:
        self._token = token
        self._url = f"{api_url.rstrip('/')}/bot{token}/sendMessage"
        self._chat_id = chat_id
        self._urlopen = urlopen
        self._timeout = timeout

    def send(self, text: str) -> None:
        """Sends plain text to the owner's chat."""
        request = urllib.request.Request(
            self._url,
            data=json.dumps(
                {
                    "chat_id": self._chat_id,
                    "text": text[:MAX_LENGTH],
                    "link_preview_options": {"is_disabled": True},
                }
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with self._urlopen(request, timeout=self._timeout) as answer:
                body = json.load(answer)
        except urllib.error.HTTPError as error:
            try:
                description = json.load(error).get("description", "")
            except (ValueError, AttributeError, OSError, http.client.HTTPException):
                description = ""
            raise TelegramError(self._clean(f"HTTP {error.code} {description}".rstrip())) from None
        except (OSError, ValueError, http.client.HTTPException) as error:
            # URLError, a proxy's refusal and timeouts are OSErrors.
            reason = getattr(error, "reason", error)
            raise TelegramError(self._clean(f"{type(error).__name__}: {reason}")) from None
        if not isinstance(body, dict):
            raise TelegramError("the answer is not a JSON object")
        if not body.get("ok"):
            raise TelegramError(self._clean(str(body.get("description", "not ok"))))

    def _clean(self, text: str) -> str:
        return text.replace(self._token, "<token>")


class TelegramNotifier:
    """Logs every notification, then sends it. A failed send is logged and
    never stops the cycle. It is not retried: a ready pull request and a
    block are also on GitHub, an exhausted quota only in the log (ADR-0071)."""

    def __init__(self, telegram: Telegram) -> None:
        self._telegram = telegram

    def notify(self, message: str) -> None:
        log.info("notify %s", message, extra=fields(event="notify"))
        try:
            self._telegram.send(message)
        except TelegramError as error:
            log.warning("notify failed: %s", error, extra=fields(event="notify_failed"))
