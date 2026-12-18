"""Asks the owner about denied domains and keeps the temporary allowlists (ADR-0032, ADR-0062).

Every client of the proxy the bot watches has its own temporary list,
`temporary-<client>.txt` (#290): an approval for one client never opens a
domain to another. The state file is the source of those lists: every approved
domain of each client with its expiry, the requests still waiting for an
answer, and the offset of the next Telegram update. Each list file is
rewritten from it whenever they differ, so an entry the bot did not approve,
which has no expiry, is removed. Every approval, refusal and expiry is logged,
and the journal reaches Loki.
"""

import json
import logging
import os
import subprocess
import tempfile
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from approval_bot.telegram import TelegramError

DAY_SECONDS = 24 * 60 * 60
# An unanswered request is dropped after this long, so a later denial asks again.
REQUEST_SECONDS = DAY_SECONDS
CLOSED = "This request is no longer open"

log = logging.getLogger("approval_bot")
# A failed call to Telegram or to Squid is logged, and retried later.
_FAILURES = (TelegramError, OSError, subprocess.SubprocessError)


def _utc(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _duration(seconds: int) -> str:
    if seconds % 3600:
        return f"{seconds} seconds"
    hours = seconds // 3600
    return "1 hour" if hours == 1 else f"{hours} hours"


def _write_atomically(path: Path, text: str) -> None:
    """Replaces the file at once, so Squid never reads half of it."""
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        Path(temporary).chmod(0o644)
        Path(temporary).replace(path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


class Bot:
    def __init__(
        self,
        telegram,
        owner_chat_id: int,
        state_path: Path,
        lists_dir: Path,
        clients: Sequence[str],
        reconfigure: Callable[[], None],
        clock: Callable[[], float] = time.time,
        ttl_seconds: int = DAY_SECONDS,
    ):
        self._telegram = telegram
        self._owner = owner_chat_id
        self._state_path = state_path
        self._lists_dir = lists_dir
        self._clients = tuple(clients)
        self._reconfigure = reconfigure
        self._clock = clock
        self._ttl = ttl_seconds
        # Squid is reloaded once on start: a reconfigure that failed before a
        # restart would otherwise never run, since the list already matches.
        self._reconfigure_pending = True
        try:
            state = json.loads(state_path.read_text())
        except FileNotFoundError:
            state = {}
        except ValueError as error:
            # Starting empty empties the list: it fails closed.
            log.error("unreadable state in %s, starting empty: %s", state_path, error)
            state = {}
        self._offset: int = state.get("offset", 0)
        self._next_id: int = state.get("next_id", 1)
        self._approved: dict[str, dict[str, float]] = {client: {} for client in self._clients}
        self._requests: dict[str, dict] = {}
        # Set when the state read differs from the one to save: an old format,
        # or a client no longer watched. The next tick saves it.
        self._changed = False
        # Before #290 one list served every client: its domains and questions
        # carry no client, and belong to the first one, smith's.
        first = self._clients[0]
        for key, value in state.get("approved", {}).items():
            if isinstance(value, dict):
                self._keep(key, value)
            else:
                self._keep(first, {key: value})
                self._changed = True
        for request_id, request in state.get("requests", {}).items():
            self._changed |= "client" not in request
            client = request.setdefault("client", first)
            if client in self._approved:
                self._requests[request_id] = request
            else:
                self._changed = True
                log.warning("dropped the request of a client no longer watched: %s", client)

    def _keep(self, client: str, approved: dict[str, float]) -> None:
        if client in self._approved:
            self._approved[client].update(approved)
        else:
            self._changed = True
            log.warning("dropped the approvals of a client no longer watched: %s", client)

    @property
    def offset(self) -> int:
        """The ID of the next Telegram update to ask for."""
        return self._offset

    def _save(self) -> None:
        state = {
            "offset": self._offset,
            "next_id": self._next_id,
            "approved": self._approved,
            "requests": self._requests,
        }
        _write_atomically(self._state_path, json.dumps(state, indent=2, sort_keys=True) + "\n")

    def _sync_list(self) -> None:
        """Writes each client's approved domains to its list, and reloads Squid if one changed."""
        for client, approved in self._approved.items():
            path = self._lists_dir / f"temporary-{client}.txt"
            wanted = "".join(f"{domain}\n" for domain in sorted(approved))
            try:
                current = path.read_text()
            except FileNotFoundError:
                current = None
            if current != wanted:
                _write_atomically(path, wanted)
                self._reconfigure_pending = True
        if self._reconfigure_pending:
            try:
                self._reconfigure()
            except _FAILURES as error:
                log.error("squid -k reconfigure failed, retrying later: %s", error)
                return
            self._reconfigure_pending = False

    def on_denial(self, client: str, domain: str) -> None:
        """Asks the owner about a domain denied to a client, unless approved or already asked."""
        if domain in self._approved[client] or any(
            request["client"] == client and request["domain"] == domain
            for request in self._requests.values()
        ):
            return
        request_id = str(self._next_id)
        text = (
            f"The egress proxy denied {domain} to {client}\n\n"
            f"Allow it for {_duration(self._ttl)}? Read the domain before you answer."
        )
        buttons = [
            {"text": f"Allow for {_duration(self._ttl)}", "callback_data": f"approve:{request_id}"},
            {"text": "Deny", "callback_data": f"deny:{request_id}"},
        ]
        try:
            message_id = self._telegram.send_message(self._owner, text, buttons)
        except _FAILURES as error:
            log.warning(
                "could not ask about client=%s domain=%s, asking on its next denial: %s",
                client,
                domain,
                error,
            )
            return
        self._next_id += 1
        self._requests[request_id] = {
            "client": client,
            "domain": domain,
            "asked": self._clock(),
            "message_id": message_id,
        }
        self._save()
        log.info("asked client=%s domain=%s", client, domain)

    def on_update(self, update: dict) -> None:
        """Handles one Telegram update. Only a button pressed in the owner's chat acts."""
        self._offset = max(self._offset, update.get("update_id", -1) + 1)
        callback = update.get("callback_query")
        message = (callback.get("message") if callback else update.get("message")) or {}
        chat = message.get("chat", {}).get("id")
        if chat != self._owner:
            log.warning("ignored update from chat=%s", chat)
        elif callback:
            self._answer(callback)
        self._save()

    def _answer(self, callback: dict) -> None:
        action, _, request_id = callback.get("data", "").partition(":")
        request = self._requests.pop(request_id, None) if action in ("approve", "deny") else None
        if request is None:
            self._reply(callback, CLOSED)
            return
        client, domain = request["client"], request["domain"]
        if action == "approve":
            expires = self._clock() + self._ttl
            self._approved[client][domain] = expires
            self._save()
            self._sync_list()
            log.info("approved client=%s domain=%s expires=%s", client, domain, _utc(expires))
            text = f"Allowed {domain} to {client} until {_utc(expires)}"
            answer = f"Allowed for {_duration(self._ttl)}"
        else:
            self._save()
            log.info("refused client=%s domain=%s", client, domain)
            text, answer = f"Denied {domain} to {client}", "Denied"
        try:
            self._telegram.edit_message(self._owner, request["message_id"], text)
        except _FAILURES as error:
            log.warning("could not edit the message about domain=%s: %s", domain, error)
        self._reply(callback, answer)

    def _reply(self, callback: dict, text: str) -> None:
        try:
            self._telegram.answer_callback(callback["id"], text)
        except _FAILURES as error:
            log.warning("could not answer a button press: %s", error)

    def tick(self) -> None:
        """Removes expired domains and requests, and keeps the lists in step with the state."""
        now = self._clock()
        expired = sorted(
            (client, domain)
            for client, approved in self._approved.items()
            for domain, expires in approved.items()
            if expires <= now
        )
        for client, domain in expired:
            del self._approved[client][domain]
            log.info("expired client=%s domain=%s", client, domain)
        stale = [
            request_id
            for request_id, request in self._requests.items()
            if request["asked"] + REQUEST_SECONDS <= now
        ]
        for request_id in stale:
            request = self._requests.pop(request_id)
            log.info(
                "dropped unanswered request client=%s domain=%s",
                request["client"],
                request["domain"],
            )
        if expired or stale or self._changed:
            self._save()
            self._changed = False
        self._sync_list()
