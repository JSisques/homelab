"""Runs the gateway: `python -m hermes_gateway --listen 0.0.0.0:8000`.

The bot's token, the owner's chat and the Gmail OAuth client and refresh
token come from the environment, which systemd
reads from the secrets of the LXC (ADR-0034). Everything is logged to stderr,
which systemd sends to the journal, and Grafana Alloy from there to Loki.
"""

import argparse
import logging
import os
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from hermes_gateway import gmail_tools, mcp
from hermes_gateway.gmail import API_URL as GMAIL_API_URL
from hermes_gateway.gmail import TOKEN_URL, Gmail
from hermes_gateway.plans import TEST, Gateway, Kind, log
from hermes_gateway.telegram import API_URL, Telegram, TelegramError

TOKEN = "HERMES_GATEWAY_TELEGRAM_BOT_TOKEN"
CHAT_ID = "HERMES_GATEWAY_TELEGRAM_CHAT_ID"
GMAIL = (
    "HERMES_GATEWAY_GMAIL_CLIENT_ID",
    "HERMES_GATEWAY_GMAIL_CLIENT_SECRET",
    "HERMES_GATEWAY_GMAIL_REFRESH_TOKEN",
)


def kinds(gmail: Gmail) -> tuple[Kind, ...]:
    """Every kind of plan the gateway carries out. The tests run each one at its
    longest input, so a new kind must be added here to be registered."""
    return (TEST, gmail_tools.trash_kind(gmail))


def _address(value: str) -> tuple[str, int]:
    host, _, port = value.rpartition(":")
    if not host or not port.isdigit() or not 0 < int(port) < 65536:
        raise argparse.ArgumentTypeError(f"not HOST:PORT: {value!r}")
    return host, int(port)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="hermes_gateway", description=__doc__.splitlines()[0])
    parser.add_argument("--listen", type=_address, default=("0.0.0.0", 8000))
    parser.add_argument("--state", type=Path, default=Path("/var/lib/hermes-gateway/state.json"))
    parser.add_argument(
        "--metrics",
        type=Path,
        default=Path("/var/lib/alloy/textfile/hermes-gateway.prom"),
        help="the textfile metrics of the heartbeat and the plans",
    )
    parser.add_argument("--api-url", default=API_URL, help="the Telegram Bot API")
    parser.add_argument("--gmail-api-url", default=GMAIL_API_URL, help="the Gmail API")
    parser.add_argument("--gmail-token-url", default=TOKEN_URL, help="Google's token endpoint")
    parser.add_argument(
        "--poll", type=int, default=10, help="seconds to wait for a Telegram update"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    # The steps of the plans are JSON lines, which Loki parses as they are.
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    args = _parse_args(argv)
    token, chat_id = os.environ.get(TOKEN, ""), os.environ.get(CHAT_ID, "")
    if not token or not chat_id.lstrip("-").isdigit():
        log.error("%s and %s must be set, the chat ID as a number (ADR-0034)", TOKEN, CHAT_ID)
        return 1
    gmail_secrets = [os.environ.get(key, "") for key in GMAIL]
    if not all(gmail_secrets):
        log.error("%s must be set (ADR-0034)", ", ".join(GMAIL))
        return 1

    telegram = Telegram(token, args.api_url)
    gmail = Gmail(*gmail_secrets, api_url=args.gmail_api_url, token_url=args.gmail_token_url)
    gateway = Gateway(
        telegram=telegram,
        owner_chat_id=int(chat_id),
        state_path=args.state,
        metrics_path=args.metrics,
        kinds=kinds(gmail),
    )
    httpd = mcp.server(gateway, *args.listen, tools=gmail_tools.tools(gmail))
    serving = threading.Thread(target=httpd.serve_forever, name="mcp", daemon=True)
    serving.start()
    log.info("started listen=%s:%s", *args.listen)
    return serve(gateway, telegram, serving.is_alive, args.poll)


def serve(
    gateway: Gateway,
    telegram,
    alive: Callable[[], bool],
    poll: int,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """The bot's loop. Returns 1 once the MCP server, which `alive` reports, stops."""
    while True:
        # The heartbeat stops with the MCP server: a gateway Hermes cannot reach is down.
        running = alive()
        gateway.tick(alive=running)
        if not running:
            log.error("the MCP server stopped")
            return 1
        try:
            updates = telegram.get_updates(gateway.offset, poll)
        except TelegramError as error:
            log.warning("could not read Telegram updates: %s", error)
            sleep(poll)
            continue
        for update in updates:
            gateway.on_update(update)


if __name__ == "__main__":
    sys.exit(main())
