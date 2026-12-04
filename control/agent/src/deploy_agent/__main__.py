"""Entry point of the deploy agent: `python -m deploy_agent` or `deploy-agent`."""

import argparse
import functools
import sys
from pathlib import Path

from deploy_agent import deploy, progress
from deploy_agent.config import ConfigError, load_config
from deploy_agent.deploy import (
    DeployError,
    PlanRefused,
    adopt_lock,
    apply_release,
    check_out,
    deploy_lock,
    exit_on_sigterm,
)
from deploy_agent.health import Unhealthy
from deploy_agent.metrics import MetricsError, publish
from deploy_agent.release import (
    ReleaseError,
    Version,
    deployed_version,
    failed_versions,
    is_on_main,
    latest_release,
    mark_failed,
    record_deployed,
    record_latest,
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
    parser.add_argument(
        "--lock-file",
        type=Path,
        default=Path("/run/deploy-agent/deploy.lock"),
        help="exists only while a deploy runs (default: /run/deploy-agent/deploy.lock)",
    )
    parser.add_argument(
        "--textfile-dir",
        type=Path,
        default=Path("/var/lib/alloy/textfile"),
        help=(
            "where the agent writes deploy.prom and deploy-progress.prom for Alloy "
            "(default: /var/lib/alloy/textfile)"
        ),
    )
    parser.add_argument(
        "--deploy",
        metavar="TAG",
        help=(
            "apply TAG, already checked out under a deploy lock that holds it; "
            "the agent passes it to the agent of the release it starts (ADR-0055)"
        ),
    )
    args = parser.parse_args(argv)

    try:
        status = run(args)
    finally:
        # Also when systemd stops the run. A lock left in place is another deploy's,
        # whose progress stays (ADR-0087).
        if not args.lock_file.exists():
            progress.end(args.state_dir, args.textfile_dir)
    # Every run ends with its metrics, a failed one too (ADR-0005).
    try:
        publish(args.state_dir, args.textfile_dir, status)
    except MetricsError as error:
        return fail(str(error))
    return status


def run(args: argparse.Namespace) -> int:
    if args.deploy is not None:
        return apply(args)
    try:
        config = load_config(args.env_file)
    except ConfigError as error:
        return fail(str(error))

    try:
        latest = latest_release()
        # Before any other check, so a run that fails later still records it (ADR-0054).
        record_latest(args.state_dir, latest)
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

    report(f"deploying {latest} (deployed: {deployed or 'none'})")
    exit_on_sigterm()
    try:
        with deploy_lock(args.lock_file, latest):
            progress.first_step(args.state_dir, args.textfile_dir, latest, "checkout")
            check_out(args.repo_dir, latest)
            # The release is applied by its own code, so a step it adds runs now (ADR-0055).
            report(f"starting the agent of {latest}")
            progress.step(args.state_dir, args.textfile_dir, latest, "agent")
            deploy.relaunch([*_options(args), "--deploy", str(latest)])
    except DeployError as error:
        return fail(f"release {latest} is not deployed: {error}")
    except OSError as error:
        reason = error.strerror or error
        return fail(
            f"release {latest} is not deployed: cannot start the agent of {latest}: {reason}"
        )


def _options(args: argparse.Namespace) -> list[str]:
    """The options of this run, for the agent of the release."""
    return [
        "--env-file",
        str(args.env_file),
        "--repo-dir",
        str(args.repo_dir),
        "--state-dir",
        str(args.state_dir),
        "--lock-file",
        str(args.lock_file),
        "--textfile-dir",
        str(args.textfile_dir),
    ]


def apply(args: argparse.Namespace) -> int:
    """Apply the release the agent that started this one checked out (ADR-0055)."""
    latest = Version.parse(args.deploy)
    if latest is None:
        return fail(f"--deploy {args.deploy!r} is not a vMAJOR.MINOR.PATCH tag")
    exit_on_sigterm()
    try:
        # The configuration is read under the lock, so a .env this release cannot use
        # still ends the deploy and removes the lock.
        with adopt_lock(args.lock_file, latest):
            env = load_config(args.env_file).env
            changed = apply_release(
                args.repo_dir,
                args.state_dir,
                env,
                functools.partial(progress.step, args.state_dir, args.textfile_dir, latest),
                progress.ansible_env(args.state_dir, args.textfile_dir, latest),
            )
            # Recorded only once healthy: a version that fails is not the deployed one.
            record_deployed(args.state_dir, latest)
            progress.deployed(args.state_dir, latest)
    except (PlanRefused, Unhealthy) as error:
        outcome = "is not applied" if isinstance(error, PlanRefused) else "failed its health check"
        try:
            mark_failed(args.state_dir, latest)
        except ReleaseError as mark_error:
            return fail(f"release {latest} {outcome}: {error}; {mark_error}")
        return fail(f"release {latest} {outcome}: {error}; marked as failed")
    except (DeployError, ConfigError) as error:
        return fail(f"release {latest} is not deployed: {error}")
    except ReleaseError as error:
        return fail(str(error))

    if changed:
        report(f"changed containers healthy: {', '.join(str(c) for c in changed)}")
    else:
        report("no container changed")
    report(f"{latest} deployed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
