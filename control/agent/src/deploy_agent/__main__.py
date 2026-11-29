"""Entry point of the deploy agent: `python -m deploy_agent` or `deploy-agent`."""

import argparse
import sys
from pathlib import Path

from deploy_agent.config import ConfigError, load_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="deploy-agent",
        description="Apply the latest homelab release with OpenTofu and Ansible.",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=Path(".env"),
        help="the .env with every setting (default: ./.env)",
    )
    args = parser.parse_args(argv)

    try:
        load_config(args.env_file)
    except ConfigError as error:
        print(f"deploy-agent: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
