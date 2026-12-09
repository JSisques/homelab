"""Configuration of the deploy agent, read from the .env of the control LXC (ADR-0006)."""

from dataclasses import dataclass
from pathlib import Path

# Settings the agent cannot run without. An empty value counts as missing,
# since .env.example lists every key with an empty value.
REQUIRED_SETTINGS = (
    # Highest major version the agent applies (ADR-0008); 0 at first (ADR-0013).
    "DEPLOY_MAX_MAJOR",
    # OpenTofu: state bucket (ADR-0018), state encryption (ADR-0007), Proxmox
    # API, and the Tailscale API of the tailnet policy (ADR-0082).
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "TF_ENCRYPTION",
    "PROXMOX_VE_API_TOKEN",
    "TAILSCALE_OAUTH_CLIENT_ID",
    "TAILSCALE_OAUTH_CLIENT_SECRET",
    # Ansible logs in to the host, and through it to every LXC (ADR-0038).
    "PROXMOX_ROOT_PASSWORD",
)


class ConfigError(Exception):
    """The .env is missing, malformed, or lacks a required setting."""


@dataclass(frozen=True)
class Config:
    max_major: int
    # Every key of the .env, passed to tofu and ansible-playbook.
    env: dict[str, str]


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines, as `set -a; . ./.env` reads them in the docs.

    Blank lines and lines starting with `#` are ignored. A value wrapped in
    matching single or double quotes is unquoted; nothing is expanded.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ConfigError(f"cannot read the env file {path}: {error.strerror}") from error

    values: dict[str, str] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not key:
            raise ConfigError(f"{path}, line {number}: expected KEY=VALUE")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


def load_config(path: Path) -> Config:
    env = parse_env_file(path)

    missing = [key for key in REQUIRED_SETTINGS if not env.get(key)]
    if missing:
        raise ConfigError(f"missing required settings in {path}: {', '.join(missing)}")

    raw_max_major = env["DEPLOY_MAX_MAJOR"]
    if not (raw_max_major.isascii() and raw_max_major.isdecimal()):
        raise ConfigError(f"DEPLOY_MAX_MAJOR must be a non-negative integer, got {raw_max_major!r}")

    return Config(max_major=int(raw_max_major), env=env)
