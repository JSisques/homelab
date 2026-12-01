"""Runs smith's daemon: `python3 -m smith_daemon --owner JSisques --client-id Iv23...`.

The work app's private key comes from the environment, which systemd reads
from the secrets of the LXC (ADR-0034, ADR-0066). GitHub is reached through
the egress proxy named by HTTPS_PROXY (ADR-0032). Everything is logged to
stderr, which systemd sends to the journal, and Grafana Alloy from there to
Loki.
"""

import argparse
import logging
import os
import sys
import time

from smith_daemon.daemon import Daemon, EmptyReviewQueue, LogNotifier, PendingWorker, log
from smith_daemon.github import API_URL, GitHub, rsa_signer

PRIVATE_KEY = "SMITH_WORK_APP_PRIVATE_KEY"


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="smith_daemon", description=__doc__.splitlines()[0])
    parser.add_argument(
        "--owner", required=True, help="the only login whose label and comments count"
    )
    parser.add_argument("--client-id", required=True, help="the Client ID of the work app")
    parser.add_argument("--interval", type=float, default=300, help="seconds between idle polls")
    parser.add_argument("--api-url", default=API_URL, help="the GitHub REST API")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    args = _parse_args(argv)
    try:
        sign = rsa_signer(os.environ.get(PRIVATE_KEY, ""))
    except ValueError as error:
        log.error("%s: %s", PRIVATE_KEY, error)
        return 1
    daemon = Daemon(
        github=GitHub(client_id=args.client_id, sign=sign, api_url=args.api_url),
        owner=args.owner,
        worker=PendingWorker(),
        review_queue=EmptyReviewQueue(),
        notifier=LogNotifier(),
    )
    log.info("started owner=%s interval=%ss", args.owner, args.interval)
    daemon.serve(interval=args.interval, sleep=time.sleep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
