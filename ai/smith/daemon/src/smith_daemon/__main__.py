"""Runs smith's daemon: `python3 -m smith_daemon --owner JSisques --client-id Iv23... --image ...`.

The work app's private key, the notification bot's token and the owner's
chat, and the two credentials of the work container come from the
environment, which systemd reads from the secrets of the LXC (ADR-0034,
ADR-0066). GitHub and Telegram are reached through the egress proxy named by
HTTPS_PROXY (ADR-0032, ADR-0071). Everything is logged to stderr as one JSON
object per line, which systemd sends to the journal, and Grafana Alloy from
there to Loki.
"""

import argparse
import logging
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from smith_daemon import telegram
from smith_daemon.daemon import Daemon, QuotaPause, log
from smith_daemon.github import API_URL, GitHub, rsa_signer
from smith_daemon.heartbeat import Heartbeat
from smith_daemon.logs import JsonFormatter
from smith_daemon.runner import TOKENS, Docker
from smith_daemon.worker import Smith
from smith_daemon.workspace import Workspace

PRIVATE_KEY = "SMITH_WORK_APP_PRIVATE_KEY"
TELEGRAM_TOKEN = "SMITH_TELEGRAM_BOT_TOKEN"
TELEGRAM_CHAT = "SMITH_TELEGRAM_CHAT_ID"


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="smith_daemon", description=__doc__.splitlines()[0])
    parser.add_argument(
        "--owner", required=True, help="the only login whose label and comments count"
    )
    parser.add_argument("--client-id", required=True, help="the Client ID of the work app")
    parser.add_argument("--interval", type=float, default=300, help="seconds between idle polls")
    parser.add_argument("--api-url", default=API_URL, help="the GitHub REST API")
    parser.add_argument("--image", required=True, help="the work container image, with its tag")
    parser.add_argument(
        "--state-dir", type=Path, default=Path("/var/lib/smith-daemon"), help="clones and the pause"
    )
    parser.add_argument("--run-timeout", type=float, default=7200, help="seconds a run may last")
    parser.add_argument("--cpus", default="2", help="CPUs a run may use")
    parser.add_argument("--memory", default="3g", help="memory a run may use")
    parser.add_argument("--engram-ip", help="the address of engram.homelab.jsisques.net")
    parser.add_argument("--proxy", help="the egress proxy the work container uses")
    parser.add_argument(
        "--git-url", default="https://github.com", help="where repositories are cloned from"
    )
    parser.add_argument("--telegram-api-url", default=telegram.API_URL, help="the Telegram Bot API")
    return parser.parse_args(argv)


def _log_to_stderr() -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def main(argv: list[str] | None = None) -> int:
    _log_to_stderr()
    args = _parse_args(argv)
    try:
        sign = rsa_signer(os.environ.get(PRIVATE_KEY, ""))
    except ValueError as error:
        log.error("%s: %s", PRIVATE_KEY, error)
        return 1
    required = (*TOKENS.values(), TELEGRAM_TOKEN, TELEGRAM_CHAT)
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        log.error("missing in the environment: %s", ", ".join(missing))
        return 1
    chat = os.environ[TELEGRAM_CHAT]
    if not chat.removeprefix("-").isdigit():
        log.error("%s must be the number of the owner's chat with the bot", TELEGRAM_CHAT)
        return 1
    github = GitHub(client_id=args.client_id, sign=sign, api_url=args.api_url)
    notifier = telegram.TelegramNotifier(
        telegram.Telegram(os.environ[TELEGRAM_TOKEN], int(chat), api_url=args.telegram_api_url)
    )
    pause = QuotaPause(args.state_dir / "quota-paused-until", notifier)
    # Published by smith-heartbeat.timer, as root (ADR-0072).
    heartbeat = Heartbeat(args.state_dir / "heartbeat")
    docker = Docker(
        beat=heartbeat.beat,
        image=args.image,
        environ=os.environ,
        timeout=args.run_timeout,
        cpus=args.cpus,
        memory=args.memory,
        engram_ip=args.engram_ip,
        proxy=args.proxy,
    )
    # A run the daemon did not see end, after a crash or a restart.
    docker.remove_leftovers()
    smith = Smith(
        github=github,
        owner=args.owner,
        clones=Workspace(args.state_dir, remote=args.git_url),
        container=docker,
        notifier=notifier,
        pause=pause,
        clock=lambda: datetime.now(UTC),
    )
    daemon = Daemon(
        github=github,
        owner=args.owner,
        worker=smith,
        review_queue=smith,
        notifier=notifier,
        pause=pause,
        beat=heartbeat.beat,
    )
    log.info("started owner=%s interval=%ss image=%s", args.owner, args.interval, args.image)
    daemon.serve(interval=args.interval, sleep=time.sleep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
