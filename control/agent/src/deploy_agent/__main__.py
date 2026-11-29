"""Entry point of the deploy agent: `python -m deploy_agent` or `deploy-agent`."""

import argparse
import sys
from pathlib import Path

from deploy_agent.config import ConfigError, load_config
from deploy_agent.release import (
    ReleaseError,
    deployed_version,
    failed_versions,
    is_on_main,
    latest_release,
    record_pending,
)


def report(message: str) -> None:
    print(f"deploy-agent: {message}")


def fail(message: str) -> int:
    print(f"deploy-agent: {message}", file=sys.stderr)
    return 1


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
    parser.add_argument(
        "--repo-dir",
        type=Path,
        default=Path(),
        help="the clone of the homelab repository (default: the current directory)",
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=Path("/var/lib/deploy-agent"),
        help="where the agent records the deployed version (default: /var/lib/deploy-agent)",
    )
    args = parser.parse_args(argv)

    try:
        config = load_config(args.env_file)
    except ConfigError as error:
        return fail(str(error))

    try:
        latest = latest_release()
        if latest is None:
            report("no release published yet, nothing to do")
            return 0

        deployed = deployed_version(args.state_dir)
        if deployed == latest:
            record_pending(args.state_dir, None)
            report(f"{latest} is already deployed, nothing to do")
            return 0
        if deployed is not None and latest < deployed:
            record_pending(args.state_dir, None)
            print(
                f"deploy-agent: the latest release {latest} is older than "
                f"the deployed {deployed}, nothing to do",
                file=sys.stderr,
            )
            return 0
        if latest in failed_versions(args.state_dir):
            record_pending(args.state_dir, None)
            print(
                f"deploy-agent: {latest} failed before and is not retried, nothing to do",
                file=sys.stderr,
            )
            return 0

        if not is_on_main(args.repo_dir, latest):
            return fail(f"release {latest} is not deployed: its commit is not on origin/main")

        # A higher major needs manual steps first; the owner then raises the limit (ADR-0008).
        if latest.major > config.max_major:
            record_pending(args.state_dir, latest)
            print(
                f"deploy-agent: release {latest} is held: its major version is above "
                f"DEPLOY_MAX_MAJOR={config.max_major}, recorded as pending",
                file=sys.stderr,
            )
            return 0
        record_pending(args.state_dir, None)
    except ReleaseError as error:
        return fail(str(error))

    report(f"{latest} selected for deployment (deployed: {deployed or 'none'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
