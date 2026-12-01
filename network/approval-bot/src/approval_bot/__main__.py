"""Runs the approval bot: `python -m approval_bot --clients 192.168.0.207`.

The token and the owner's chat come from the environment, which systemd reads
from the secrets of the LXC (ADR-0034). Everything is logged to stderr, which
systemd sends to the journal, and Grafana Alloy from there to Loki.
"""

import argparse
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from approval_bot.access_log import AccessLog, parse_denial
from approval_bot.bot import DAY_SECONDS, Bot, log
from approval_bot.telegram import API_URL, Telegram, TelegramError

TOKEN = "EGRESS_APPROVAL_TELEGRAM_BOT_TOKEN"
CHAT_ID = "EGRESS_APPROVAL_TELEGRAM_CHAT_ID"


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="approval_bot", description=__doc__.splitlines()[0])
    parser.add_argument(
        "--clients", nargs="+", required=True, help="the addresses whose denials are asked about"
    )
    parser.add_argument("--access-log", type=Path, default=Path("/var/log/squid/access.log"))
    parser.add_argument(
        "--temporary-list", type=Path, default=Path("/etc/squid/allowlist/temporary.txt")
    )
    parser.add_argument("--state", type=Path, default=Path("/var/lib/approval-bot/state.json"))
    parser.add_argument("--ttl", type=int, default=DAY_SECONDS, help="seconds an approval lasts")
    parser.add_argument("--api-url", default=API_URL, help="the Telegram Bot API")
    parser.add_argument(
        "--poll", type=int, default=10, help="seconds to wait for a Telegram update"
    )
    return parser.parse_args(argv)


def _reconfigure() -> None:
    subprocess.run(["squid", "-k", "reconfigure"], check=True, capture_output=True, timeout=60)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    args = _parse_args(argv)
    token, chat_id = os.environ.get(TOKEN, ""), os.environ.get(CHAT_ID, "")
    if not token or not chat_id.lstrip("-").isdigit():
        log.error("%s and %s must be set, the chat ID as a number (ADR-0034)", TOKEN, CHAT_ID)
        return 1

    telegram = Telegram(token, args.api_url)
    bot = Bot(
        telegram=telegram,
        owner_chat_id=int(chat_id),
        state_path=args.state,
        list_path=args.temporary_list,
        reconfigure=_reconfigure,
        ttl_seconds=args.ttl,
    )
    access_log = AccessLog(args.access_log)
    clients = frozenset(args.clients)
    log.info("started clients=%s", ",".join(sorted(clients)))
    while True:
        for line in access_log.read_lines():
            domain = parse_denial(line, clients)
            if domain:
                bot.on_denial(domain)
        bot.tick()
        try:
            updates = telegram.get_updates(bot.offset, args.poll)
        except TelegramError as error:
            log.warning("could not read Telegram updates: %s", error)
            time.sleep(args.poll)
            continue
        for update in updates:
            bot.on_update(update)


if __name__ == "__main__":
    sys.exit(main())
