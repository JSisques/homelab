"""Runs the approval bot: `python -m approval_bot --client smith=192.168.0.207`.

The token and the owner's chat come from the environment, which systemd reads
from the secrets of the LXC (ADR-0034). Everything is logged to stderr, which
systemd sends to the journal, and Grafana Alloy from there to Loki.
"""

import argparse
import ipaddress
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from approval_bot.access_log import AccessLog, parse_denial
from approval_bot.bot import DAY_SECONDS, Bot, log
from approval_bot.telegram import API_URL, Telegram, TelegramError

TOKEN = "EGRESS_APPROVAL_TELEGRAM_BOT_TOKEN"
CHAT_ID = "EGRESS_APPROVAL_TELEGRAM_CHAT_ID"


# A client name becomes part of a file name, temporary-<name>.txt.
_NAME = re.compile(r"[a-z][a-z0-9-]{0,62}")


def _client(value: str) -> tuple[str, str]:
    name, _, address = value.partition("=")
    if not _NAME.fullmatch(name):
        raise argparse.ArgumentTypeError(f"not a client name: {name!r}")
    try:
        ipaddress.ip_address(address)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an address: {address!r}") from None
    return name, address


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="approval_bot", description=__doc__.splitlines()[0])
    parser.add_argument(
        "--client",
        type=_client,
        action="append",
        required=True,
        help="NAME=ADDRESS of a client whose denials are asked about; one temporary list each",
    )
    parser.add_argument("--access-log", type=Path, default=Path("/var/log/squid/access.log"))
    parser.add_argument(
        "--lists-dir",
        type=Path,
        default=Path("/etc/squid/allowlist"),
        help="where temporary-<name>.txt of each client is written",
    )
    parser.add_argument("--state", type=Path, default=Path("/var/lib/approval-bot/state.json"))
    parser.add_argument("--ttl", type=int, default=DAY_SECONDS, help="seconds an approval lasts")
    parser.add_argument("--api-url", default=API_URL, help="the Telegram Bot API")
    parser.add_argument(
        "--poll", type=int, default=10, help="seconds to wait for a Telegram update"
    )
    args = parser.parse_args(argv)
    names = [name for name, _ in args.client]
    addresses = [address for _, address in args.client]
    if len(set(names)) != len(names) or len(set(addresses)) != len(addresses):
        parser.error("each client needs a name and an address of its own")
    return args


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
        lists_dir=args.lists_dir,
        clients=[name for name, _ in args.client],
        reconfigure=_reconfigure,
        ttl_seconds=args.ttl,
    )
    access_log = AccessLog(args.access_log)
    clients = {address: name for name, address in args.client}
    log.info("started clients=%s", ",".join(f"{n}={a}" for n, a in args.client))
    while True:
        for line in access_log.read_lines():
            denial = parse_denial(line, clients)
            if denial:
                bot.on_denial(*denial)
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
